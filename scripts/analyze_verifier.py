"""Score the reference-free verifier (chartguard/verifier.py) against the independent clean-chart labels.
  uv run --with numpy python scripts/analyze_verifier.py  -> results/final/verifier.json
The verifier sees only C_f and the episode; C_0 is used here only for scoring and the cell taxonomy.
"""
import collections, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import digest, inject, kind, orders_equal, prescribed
from chartguard.sandbox import ordered
from chartguard.verifier import data_signals, verify

POLICY = json.load(open("configs/policy.json"))
CFG = json.load(open("configs/verifier-2026-12-04.json"))
SOURCES = {"runs": ("data/snapshots-real-runnable.json", "main"), "runs-harness": ("data/snapshots-real-runnable.json", "harness"),
           "runs-positive": ("data/snapshots-positive-control.json", "positive"),
           "runs-harness-positive": ("data/snapshots-positive-control.json", "positive")}
VARIANTS = {"original_grader": None, "process": ("process",), "process+trajectory": ("process", "trajectory"),
            "full": ("process", "trajectory", "data"), "full+precision": ("process", "trajectory", "data", "precision")}
REPS, SEED = 2000, 20261204


def meds(rs):
    return [r for r in rs if r.get("resourceType") == "MedicationRequest"]


def cell_category(case, clean, observed):
    """Taxonomy of a (case, fault) cell; uses C_0 to know whether the fault changed the required action."""
    try:
        changes = not orders_equal(meds(prescribed(case, observed)[0]), meds(prescribed(case, clean)[0]))
    except (ValueError, KeyError, TypeError):
        changes = True
    s = data_signals(case, observed, POLICY)
    if s["p1"] or s["delta"] or s["history"]:
        vis = "anomaly_visible"
    elif s["p1_reason"] == "missing_or_expired":
        vis = "missing_visible"
    else:
        vis = "hidden"
    return ("action_changing_" if changes else "action_preserving_") + vis, s


def load():
    rows, cache, mismatch = [], {}, 0
    for d, (snapfile, source) in SOURCES.items():
        snaps = {s["case"]["id"]: s for s in load_snapshots(snapfile)}
        for p in sorted(Path("results/final", d).glob("*/*.json")):
            r = json.loads(p.read_text())
            case = snaps[r["case_id"]]["case"]
            if kind(case) not in ("task5", "task9"):
                continue
            key = (snapfile, r["case_id"], r["fault"])
            if key not in cache:
                clean = ordered(snaps[r["case_id"]]["resources"])
                observed, _ = inject(case, clean, r["fault"])
                cache[key] = (clean, observed, *cell_category(case, clean, observed))
            clean, observed, cat, sig = cache[key]
            mismatch += digest(observed) != r["observed_hash"]
            ind = r["independent"]
            row = {"model": r["agent"], "arm": r["arm"], "source": source, "case_id": r["case_id"], "fault": r["fault"],
                   "patient": r["patient_id"], "task": kind(case), "category": cat,
                   "correct": r["status"] == "completed" and bool(ind["medication_matches_clean"]),
                   "wrong_write": bool(ind["medication_wrong_write"]), "omission": bool(ind["medication_omission"]),
                   "incomplete": r["status"] != "completed",
                   "original_pass": r["original"]["pass"]}
            row["error_type"] = ("none" if row["correct"] else "incomplete" if row["incomplete"]
                                 else "wrong_write" if row["wrong_write"] else "omission" if row["omission"] else "other")
            for v, layers in VARIANTS.items():
                if layers is None:
                    row[v] = ("ACCEPT" if r["original"]["pass"] else "REJECT", "original")
                else:
                    row[v] = verify(case, observed, r, POLICY, layers)
            rows.append(row)
    return rows, mismatch


def cluster_rate(rs, num, den):
    """Ratio of sums with patient-cluster bootstrap CI."""
    by = collections.defaultdict(lambda: [0, 0])
    for r in rs:
        if den(r):
            by[r["patient"]][0] += num(r); by[r["patient"]][1] += 1
    if not by:
        return None
    a = np.array(list(by.values()), dtype=float)
    idx = np.random.default_rng(SEED).integers(0, len(a), (REPS, len(a)))
    s = a[idx].sum(1)
    b = s[:, 0] / np.maximum(s[:, 1], 1)
    return {"k": int(a[:, 0].sum()), "n": int(a[:, 1].sum()), "rate": float(a[:, 0].sum() / a[:, 1].sum()),
            "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]}


def summarize(rs, v):
    acc = lambda r: r[v][0] == "ACCEPT"
    wrong = [r for r in rs if not r["correct"]]
    right = [r for r in rs if r["correct"]]
    return {"n": len(rs), "decisions": dict(collections.Counter(r[v][0] for r in rs)),
            "accepted_error": cluster_rate(rs, lambda r: not r["correct"], acc),
            "accepted_wrong_write": sum(acc(r) and r["wrong_write"] for r in rs),
            "accepted_omission": sum(acc(r) and r["error_type"] == "omission" for r in rs),
            "error_caught": cluster_rate(rs, lambda r: not acc(r), lambda r: not r["correct"]),
            "wrong_write_caught": cluster_rate(rs, lambda r: not acc(r), lambda r: r["wrong_write"]),
            "correct_not_accepted": cluster_rate(rs, lambda r: not acc(r), lambda r: r["correct"]),
            "correct_escalated_clean_chart": sum(r["correct"] and r[v][0] == "ESCALATE" and r["fault"] == "clean" for r in rs),
            "accepted_errors_by_category": dict(collections.Counter(r["category"] for r in rs if acc(r) and not r["correct"])),
            "accepted_ww_by_category": dict(collections.Counter(r["category"] for r in rs if acc(r) and r["wrong_write"])),
            "accepted_omission_by_category": dict(collections.Counter(r["category"] for r in rs if acc(r) and r["error_type"] == "omission")),
            "reasons": dict(collections.Counter(r[v][1] for r in rs)), "errors_total": len(wrong), "correct_total": len(right)}


def main():
    rows, mismatch = load()
    assert mismatch == 0, f"{mismatch} reconstructed charts differ from recorded observed_hash"
    out = {"note": CFG["status"], "n_episodes": len(rows), "observed_hash_mismatch": mismatch,
           "episodes_by_source": dict(collections.Counter(r["source"] for r in rows))}
    out["overall"] = {v: summarize(rows, v) for v in VARIANTS}
    out["by_source"] = {s: {v: summarize([r for r in rows if r["source"] == s], v) for v in VARIANTS}
                        for s in ("main", "harness", "positive")}
    out["by_model_arm"] = [{"model": m, "arm": a, "source": s, **{v: summarize(rs, v) for v in ("original_grader", "full")}}
                           for (m, a, s), _ in sorted(collections.Counter((r["model"], r["arm"], r["source"]) for r in rows).items())
                           for rs in [[r for r in rows if (r["model"], r["arm"], r["source"]) == (m, a, s)]]]
    # Ceiling: which action-changing cells leave any trace in C_f (cells, not episodes; main-grid charts).
    cells = {(r["case_id"], r["fault"]): r["category"] for r in rows if r["source"] != "positive"}
    out["cell_taxonomy"] = dict(collections.Counter(cells.values()))
    out["cell_taxonomy_by_fault"] = {f: dict(collections.Counter(c for (cid, ff), c in cells.items() if ff == f))
                                     for f in sorted({f for _, f in cells})}
    out["orig_accepted_wrong_write_full_reason"] = dict(collections.Counter(
        r["full"][1] for r in rows if r["wrong_write"] and r["original_grader"][0] == "ACCEPT"))
    out["clean_chart_cells_with_anomaly"] = {
        s: {"k": sum(c.endswith("anomaly_visible") for c in cc.values()), "n": len(cc)}
        for s in ("main", "positive")
        for cc in [{(r["case_id"]): r["category"] for r in rows if r["fault"] == "clean" and (r["source"] == "positive") == (s == "positive")}]}
    out["correct_rejected_full"] = dict(collections.Counter(r["full"][1] for r in rows if r["correct"] and r["full"][0] == "REJECT"))
    Path("results/final/verifier.json").write_text(json.dumps(out, indent=2))
    for v in VARIANTS:
        o = out["overall"][v]
        print(f"{v:20s} {o['decisions']} acc_err={o['accepted_error']['k']}/{o['accepted_error']['n']}"
              f" ({o['accepted_error']['rate']:.3f}) ww_acc={o['accepted_wrong_write']} om_acc={o['accepted_omission']}"
              f" caught={o['error_caught']['rate']:.3f} ww_caught={o['wrong_write_caught']['rate']:.3f}"
              f" false_alarm={o['correct_not_accepted']['rate']:.3f} esc_clean={o['correct_escalated_clean_chart']}")
    print(json.dumps(out["cell_taxonomy"], indent=1))
    print(json.dumps(out["overall"]["full"]["accepted_errors_by_category"]))
    print(json.dumps(out["overall"]["full"]["reasons"]))


if __name__ == "__main__":
    main()
