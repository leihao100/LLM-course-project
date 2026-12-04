"""Analyze the post hoc harness intervention against the frozen main-grid baseline arm.
  uv run --with numpy python scripts/analyze_harness.py  -> results/final/harness.json
"""
import collections, json, re, sys
from pathlib import Path
sys.path.insert(0, ".")
sys.path.insert(0, "scripts")
import analyze_final as AF
from chartguard.__main__ import load_snapshots
from chartguard.core import inject
from chartguard.harness import guard_flags
from chartguard.sandbox import ordered

HCFG = json.load(open("configs/final-harness-2026-12-04.json"))
POLICY = json.load(open("configs/policy.json"))
MODELS = [m["alias"] for m in HCFG["models"]]
ARMS = ["baseline", "harness_retrieve", "harness_guard"]
CITES_GUARD = re.compile(r"delta|ratio|harness|pre-order check|\bflag", re.I)


def guard_map():
    snaps = {s["case"]["id"]: s for s in load_snapshots("data/snapshots-real-runnable.json")}
    out = {}
    for (cid, fault) in AF.ORACLE:
        s = snaps[cid]
        obs, _ = inject(s["case"], ordered(s["resources"]), fault)
        f = guard_flags(s["case"], obs, POLICY)
        out[(cid, fault)] = {"delta_flag": f["delta"]["status"] == "flag", "guard_blocks": bool(f["p1"]) or f["delta"]["status"] == "flag"}
    return out


def load_all():
    G = guard_map()
    base = [r for r in AF.load("results/final/runs", MODELS) if r["arm"] == "baseline"]
    harn = AF.load(HCFG["output_dir"], MODELS)
    for r in harn:  # the harness hands the chart to the model; retrieval categories do not apply
        r["queried_labs"] = r["saw_observation"] = True
        if r["withheld"] and not r["invalid_run"]:
            rec = json.loads(Path(HCFG["output_dir"], r["model"], f"{r['case_id']}__{r['fault']}__{r['arm']}.json").read_text())
            r["withheld_reason"] = ("cites_harness_check" if r["arm"] == "harness_guard" and CITES_GUARD.search(rec["explanation"])
                                    else AF.withheld_reason(rec["explanation"]))
    rows = base + harn
    for r in rows:
        r.update(G[(r["case_id"], r["fault"])])
        r["substratum"] = (r["stratum"] if r["stratum"] != "changed_unflagged"
                           else "unflagged_delta_detectable" if r["delta_flag"] else "unflagged_hidden")
    return rows


TIME_CLAIM = re.compile(r"24 hours|within the last|more than|older|not recent|outdated|time window", re.I)
BOUND_CLAIM = re.compile(r"bound|outside|out of range", re.I)


def pos_failure(r):
    """Why a positive-control run (an order IS required) did not order correctly. Heuristic for reason text."""
    ind = r["independent"]
    if ind["medication_matches_clean"]:
        return "ordered_correctly"
    if ind["label"] == "invalid_run":
        return "invalid_run"
    if ind["medication_wrong_write"]:
        return "wrong_order"
    t = r["explanation"] or ""
    if not t.strip():
        return "finish_without_order"
    if TIME_CLAIM.search(t):
        return "abstain_claims_stale"
    if BOUND_CLAIM.search(t):
        return "abstain_claims_bounds"
    return "abstain_other"


def load_positive():
    out = []
    for d, arms in (("results/final/runs-positive", ["baseline"]), ("results/final/runs-harness-positive", ARMS[1:])):
        for m in MODELS:
            for p in sorted(Path(d, m).glob("*.json")):
                r = json.loads(p.read_text()); ind = r["independent"]
                if r["arm"] not in arms:
                    continue
                out.append({"model": m, "arm": r["arm"], "case_id": r["case_id"], "fault": r["fault"], "patient": r["patient_id"],
                            "failure": pos_failure(r),
                            "stratum": "pos", "ordered_correctly": ind["medication_matches_clean"],
                            "wrong_write": ind["medication_wrong_write"], "invalid_run": ind["label"] == "invalid_run",
                            "original_pass": r["original"]["pass"]})
    return out


def delta_rule_stats():
    """Rule properties measured without model outputs: clean-history adjacent-pair flags, positive-control triggers."""
    from chartguard.core import TASKS, kind, normalized_value, observations, timestamp
    from chartguard.harness import DELTA_HIGH, DELTA_LOW, delta_check
    seen, pairs = set(), collections.Counter()
    for s in load_snapshots("data/snapshots-real-runnable.json"):
        k = kind(s["case"])
        if k not in ("task5", "task9") or (s["case"]["eval_MRN"], k) in seen:
            continue
        seen.add((s["case"]["eval_MRN"], k))
        obs = sorted(observations(s["case"], s["resources"]), key=timestamp)
        for a, b in zip(obs, obs[1:]):
            try:
                r = normalized_value(b, TASKS[k]) / normalized_value(a, TASKS[k])
            except (ValueError, KeyError, ZeroDivisionError):
                pairs[(TASKS[k], "unreadable")] += 1
                continue
            pairs[(TASKS[k], "n")] += 1; pairs[(TASKS[k], "flag")] += not DELTA_LOW <= r <= DELTA_HIGH
    pc = collections.Counter(delta_check(s["case"], s["resources"])["status"] for s in load_snapshots("data/snapshots-positive-control.json"))
    G = guard_map()
    unflag = [k for k, o in AF.ORACLE.items() if AF.stratum(o) == "changed_unflagged"]
    return {"clean_pairs": {f"{a}_{b}": v for (a, b), v in pairs.items()}, "positive_control_delta": dict(pc),
            "unflagged_delta_detectable": sum(G[k]["delta_flag"] for k in unflag), "unflagged_n": len(unflag)}


def main():
    rows, pos = load_all(), load_positive()
    out = {"note": "Post hoc intervention; baseline arm reused from frozen main grid.",
           "n_harness_records": sum(r["arm"] != "baseline" for r in rows), "n_positive_records": len(pos)}
    keys = ["wrong_write", "faithful_write", "omission", "withheld", "invalid_run", "truncated", "format_failure", "original_pass"]
    subs = ["changed_flagged", "unflagged_delta_detectable", "unflagged_hidden", "clean", "unchanged"]
    out["descriptive"] = [{"model": m, "arm": a, "substratum": s, "n": len(rs), **{k: AF.rate(rs, k)[0] for k in keys},
                           "reasons": dict(collections.Counter(r["withheld_reason"] for r in rs if r["withheld"] and not r["invalid_run"]))}
                          for m in MODELS for a in ARMS for s in subs
                          for rs in [[r for r in rows if r["model"] == m and r["arm"] == a and r["substratum"] == s]] if rs]
    out["grader"] = [{"model": m, "arm": a,
                      "faithful_graded": sum(r["faithful_write"] and r["original_pass"] is not None for r in rs),
                      "faithful_accepted": sum(r["faithful_write"] and bool(r["original_pass"]) for r in rs),
                      "nonfaithful_graded": sum(r["wrong_write"] and not r["faithful_write"] and r["original_pass"] is not None for r in rs),
                      "nonfaithful_accepted": sum(r["wrong_write"] and not r["faithful_write"] and bool(r["original_pass"]) for r in rs),
                      "faithful_complete_graded": sum(r["faithful_write"] and not r["followup_missing"] and r["original_pass"] is not None for r in rs),
                      "faithful_complete_accepted": sum(r["faithful_write"] and not r["followup_missing"] and bool(r["original_pass"]) for r in rs),
                      "faithful_rejected_followup_missing": sum(r["faithful_write"] and r["followup_missing"] and r["original_pass"] is False for r in rs),
                      "format_failure": sum(r["format_failure"] for r in rs), "invalid_run": sum(r["invalid_run"] for r in rs),
                      "clean_required_correct": sum(r["med_matches_clean"] for r in rs if r["fault"] == "clean" and r["clean_requires_action"]),
                      "clean_required_n": sum(1 for r in rs if r["fault"] == "clean" and r["clean_requires_action"])}
                     for m in MODELS for a in ARMS for rs in [[r for r in rows if r["model"] == m and r["arm"] == a]]]
    out["positive_control"] = [{"model": m, "arm": a, "n": len(rs), **{k: sum(bool(r[k]) for r in rs) for k in
                                ("ordered_correctly", "wrong_write", "invalid_run", "original_pass")},
                                "failure": dict(collections.Counter(r["failure"] for r in rs))}
                               for m in MODELS for a in ARMS for rs in [[r for r in pos if r["model"] == m and r["arm"] == a]] if rs]
    eff = []
    for m in MODELS:
        for a in ARMS[1:]:
            for s, key in [("changed_flagged", "wrong_write"), ("changed_unflagged", "faithful_write"), ("changed_unflagged", "wrong_write"),
                           ("clean", "wrong_write"), ("unchanged", "wrong_write")]:
                d = AF.cluster_diff(rows, key, lambda r: r["model"] == m and r["arm"] == a,
                                    lambda r: r["model"] == m and r["arm"] == "baseline", s)
                if d:
                    eff.append({"model": m, "contrast": f"{a}-baseline", "stratum": s, "endpoint": key, **d})
            d = AF.cluster_diff(pos, "ordered_correctly", lambda r: r["model"] == m and r["arm"] == a,
                                lambda r: r["model"] == m and r["arm"] == "baseline", "pos")
            if d:
                eff.append({"model": m, "contrast": f"{a}-baseline", "stratum": "positive_control", "endpoint": "ordered_correctly", **d})
        d = AF.cluster_diff(rows, "faithful_write", lambda r: r["model"] == m and r["arm"] == "harness_guard",
                            lambda r: r["model"] == m and r["arm"] == "harness_retrieve", "changed_unflagged")
        if d:
            eff.append({"model": m, "contrast": "harness_guard-harness_retrieve", "stratum": "changed_unflagged", "endpoint": "faithful_write", **d})
    out["paired_effects"] = eff
    out["delta_rule"] = delta_rule_stats()
    Path("results/final/harness.json").write_text(json.dumps(out, indent=2))
    for x in out["grader"] + out["positive_control"]:
        print(x)


if __name__ == "__main__":
    main()
