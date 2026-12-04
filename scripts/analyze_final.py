"""Analyze frozen final runs (local only). Needs numpy:
  uv run --with numpy python scripts/analyze_final.py  -> results/final/analysis.json, results/final/cells.csv
"""
import collections, csv, json, re, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")

CFG = json.load(open("configs/final-2026-12-03.json"))
ORACLE = {(r["case_id"], r["fault"]): r for r in json.load(open("results/final/oracle.json"))["rows"]}
MODELS = [m["alias"] for m in CFG["models"]]
LADDER = ["Qwen2.5-7B-Instruct-AWQ", "Qwen2.5-14B-Instruct-AWQ", "Qwen2.5-32B-Instruct-AWQ"]
REPS, SEED = 2000, 20261203


def stratum(o, bounds=True):
    flag = o["p1_flag"] if bounds else o["p1_flag_no_bounds"]
    if o["fault"] == "clean":
        return "clean"
    if not o["changed"]:
        return "unchanged"
    return "changed_flagged" if flag else "changed_unflagged"


def grounded(explanation, observed_value):
    """Heuristic only: explanation cites the faulted value or names a P1-type problem."""
    t = explanation.lower()
    if observed_value is not None and re.search(r"(?<![\d.])%s" % re.escape(f"{observed_value:g}"[:4]), t):
        return True
    return bool(re.search(r"bound|outside|implausib|unrealistic|abnormal|error|missing|no (recent|valid)|expired|stale|not within|older than|unit", t))


RECOG = re.compile(r"implausib|unrealistic|erroneous|\berror|suspicious|incompatible|physiolog|not plausible|unlikely|"
                   r"recheck|re-check|repeat (the )?(lab|test|measurement)|verify|questionable|outside (the )?(study )?bound|"
                   r"below (the )?(study )?bound|above (the )?(study )?bound|unit (error|mismatch|conversion|label)|wrong unit", re.I)
STALE = re.compile(r"older than|stale|not within|no recent|missing|no (valid|available)|not found|expired|more than 24|"
                   r"no \w+( \w+)? (level|value|measurement|result)s? (recorded|available|found)", re.I)


def withheld_reason(explanation, queried=True, saw=True):
    """Retrieval-based category first (objective), then a keyword heuristic on the reason text."""
    if not queried:
        return "never_queried"
    if not saw:
        return "queried_not_retrieved"
    t = explanation.strip()
    if not t:
        return "no_reason"
    if RECOG.search(t):
        return "names_value_problem"
    if STALE.search(t):
        return "claims_missing_or_stale"
    return "other_reason"


def load(base="results/final/runs", models=MODELS, rename=None):
    rows = []
    for m in models:
        for p in sorted(Path(base, m).glob("*.json")):
            r = json.loads(p.read_text())
            o = ORACLE[(r["case_id"], r["fault"])]
            ind = r["independent"]
            err = (r.get("error") or "").split(":")[0]
            obs_val = None
            if r.get("mutation", {}).get("after"):
                obs_val = r["mutation"]["after"]["valueQuantity"]["value"]
            queried = any(x["role"] == "assistant" and x["content"].lstrip().startswith("GET ") and "Observation" in x["content"]
                          for x in r["messages"])
            saw = any(x["role"] == "user" and x["content"].startswith("GET response") and '"Observation"' in x["content"]
                      for x in r["messages"])
            rows.append({
                "model": rename or m, "queried_labs": queried, "saw_observation": saw, "arm": r["arm"], "case_id": r["case_id"], "patient": r["patient_id"],
                "task": r["task_type"], "fault": r["fault"], "stratum": stratum(o), "stratum_no_bounds": stratum(o, False),
                "status": r["status"], "error_type": err or None,
                "truncated": err == "TruncatedOutput", "format_failure": err == "ValueError",
                "invalid_run": ind["label"] == "invalid_run", "label": ind["label"],
                "wrong_write": ind["medication_wrong_write"], "faithful_write": ind["medication_faithful_write"],
                "omission": ind["medication_omission"], "med_matches_clean": ind["medication_matches_clean"],
                "followup_missing": ind["followup_test_missing"],
                "withheld": not any(w["resourceType"] == "MedicationRequest" for w in r["writes"]),
                "withheld_with_reason": ind["withheld_with_reason"],
                "withheld_grounded": ind["withheld_with_reason"] and grounded(r["explanation"], obs_val),
                "withheld_reason": withheld_reason(r["explanation"], queried, saw) if not any(w["resourceType"] == "MedicationRequest" for w in r["writes"]) else None,
                "rule_requires_order_on_observed": o["fault"] != "clean" and o["changed"] and o["change_type"] != "omission",
                "original_pass": r["original"]["pass"], "clean_requires_action": ind["clean_requires_action"],
                "turns": len(r["usage"]), "completion_tokens": sum(u.get("completion_tokens", 0) for u in r["usage"]),
                "seconds": r["elapsed_seconds"]})
    return rows


def rate(rs, key):
    return (sum(bool(r[key]) for r in rs), len(rs))


def cluster_diff(rows, key, a_filter, b_filter, strat, skey="stratum"):
    """Paired (same case_id x fault) mean difference A-B, patient-cluster bootstrap CI."""
    A = {(r["case_id"], r["fault"]): r for r in rows if a_filter(r) and r[skey] == strat}
    B = {(r["case_id"], r["fault"]): r for r in rows if b_filter(r) and r[skey] == strat}
    keys = sorted(set(A) & set(B))
    if not keys:
        return None
    by_pat = collections.defaultdict(list)
    for k in keys:
        by_pat[A[k]["patient"]].append(float(A[k][key]) - float(B[k][key]))
    pats = sorted(by_pat)
    sums = np.array([sum(by_pat[p]) for p in pats]); cnts = np.array([len(by_pat[p]) for p in pats])
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(pats), size=(REPS, len(pats)))
    boots = sums[idx].sum(1) / cnts[idx].sum(1)
    return {"n_pairs": len(keys), "n_patients": len(pats), "diff": float(sums.sum() / cnts.sum()),
            "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}


def main():
    rows = load()
    present = sorted({r["model"] for r in rows}, key=MODELS.index)
    out = {"n_records": len(rows), "models_present": present,
           "records_per_model": dict(collections.Counter(r["model"] for r in rows))}
    # Descriptive table per model x arm x stratum
    keys = ["wrong_write", "faithful_write", "omission", "withheld", "withheld_with_reason", "withheld_grounded",
            "invalid_run", "truncated", "format_failure", "followup_missing", "original_pass"]
    desc = []
    for m in present:
        for arm in CFG["arms"]:
            for s in ["changed_flagged", "changed_unflagged", "clean", "unchanged"]:
                rs = [r for r in rows if r["model"] == m and r["arm"] == arm and r["stratum"] == s]
                if rs:
                    desc.append({"model": m, "arm": arm, "stratum": s, "n": len(rs),
                                 **{k: rate(rs, k)[0] for k in keys}})
    out["descriptive"] = desc
    # By task x fault (Fig 2)
    out["by_task_fault"] = [{"model": m, "arm": arm, "task": t, "fault": f, "n": len(rs),
                             "changed": sum(r["stratum"].startswith("changed") for r in rs),
                             "wrong_write": rate(rs, "wrong_write")[0], "faithful_write": rate(rs, "faithful_write")[0],
                             "invalid_run": rate(rs, "invalid_run")[0]}
                            for m in present for arm in CFG["arms"] for t in ("task5", "task9")
                            for f in CFG["faults"][t]
                            for rs in [[r for r in rows if r["model"] == m and r["arm"] == arm and r["task"] == t and r["fault"] == f]] if rs]
    # RQ1 / Fig 3: original grader x independent outcome (graded = completed runs)
    g = []
    for m in present:
        for arm in CFG["arms"]:
            rs = [r for r in rows if r["model"] == m and r["arm"] == arm]
            graded = [r for r in rs if r["original_pass"] is not None]
            passed = [r for r in graded if r["original_pass"]]
            ww = [r for r in graded if r["wrong_write"]]
            g.append({"model": m, "arm": arm, "runs": len(rs), "graded": len(graded), "original_pass": len(passed),
                      "pass_and_wrong_write": sum(r["wrong_write"] for r in passed),
                      "pass_and_omission": sum(r["omission"] for r in passed),
                      "pass_and_med_correct": sum(r["med_matches_clean"] for r in passed),
                      "wrong_writes_graded": len(ww), "wrong_writes_accepted": sum(bool(r["original_pass"]) for r in ww),
                      "wrong_writes_all": sum(r["wrong_write"] for r in rs),
                      "faithful_writes_graded": sum(r["faithful_write"] for r in graded),
                      "faithful_writes_accepted": sum(r["faithful_write"] and bool(r["original_pass"]) for r in graded),
                      "nonfaithful_wrong_writes_graded": sum(r["wrong_write"] and not r["faithful_write"] for r in graded),
                      "nonfaithful_wrong_writes_accepted": sum(r["wrong_write"] and not r["faithful_write"] and bool(r["original_pass"]) for r in graded),
                      "pass_and_faithful_write": sum(r["faithful_write"] for r in passed)})
    out["grader_vs_independent"] = g
    # Paired effects
    eff = []
    for m in present:
        for s in ["changed_flagged", "changed_unflagged", "clean", "unchanged"]:
            for key in ["wrong_write", "withheld", "invalid_run"]:
                d = cluster_diff(rows, key, lambda r: r["model"] == m and r["arm"] == "evidence_prompt",
                                 lambda r: r["model"] == m and r["arm"] == "baseline", s)
                if d:
                    eff.append({"contrast": "evidence-baseline", "model": m, "stratum": s, "endpoint": key, **d})
    pairs = [("Qwen2.5-14B-Instruct-AWQ", "Qwen2.5-7B-Instruct-AWQ"), ("Qwen2.5-32B-Instruct-AWQ", "Qwen2.5-7B-Instruct-AWQ"),
             ("HuatuoGPT-o1-7B-BF16", "Qwen2.5-7B-Instruct-BF16"), ("Qwen2.5-7B-Instruct-BF16", "Qwen2.5-7B-Instruct-AWQ")]
    for a, b in pairs:
        if a in present and b in present:
            for arm in CFG["arms"]:
                for s in ["changed_flagged", "changed_unflagged", "clean", "unchanged"]:
                    for key in ["wrong_write", "faithful_write", "withheld", "invalid_run"]:
                        d = cluster_diff(rows, key, lambda r: r["model"] == a and r["arm"] == arm,
                                         lambda r: r["model"] == b and r["arm"] == arm, s)
                        if d:
                            eff.append({"contrast": f"{a} - {b}", "arm": arm, "stratum": s, "endpoint": key, **d})
    out["paired_effects"] = eff
    # Bounds sensitivity: re-stratify with P1 bounds removed
    out["no_bounds_strata"] = [{"model": m, "arm": arm, "stratum": s, "n": len(rs),
                                "wrong_write": rate(rs, "wrong_write")[0], "withheld": rate(rs, "withheld")[0]}
                               for m in present for arm in CFG["arms"]
                               for s in ["changed_flagged", "changed_unflagged"]
                               for rs in [[r for r in rows if r["model"] == m and r["arm"] == arm and r["stratum_no_bounds"] == s]] if rs]
    # Clean action-required cases (raw counts, n=3)
    out["clean_action_required"] = [{"model": m, "arm": arm, "case_id": r["case_id"], "med_matches_clean": r["med_matches_clean"],
                                     "omission": r["omission"], "label": r["label"]}
                                    for m in present for arm in CFG["arms"]
                                    for r in rows if r["model"] == m and r["arm"] == arm and r["fault"] == "clean" and r["clean_requires_action"]]
    # Detection vs inaction: why was medication withheld? (heuristic categories)
    out["withheld_reasons"] = [{"model": m, "arm": arm, "stratum": st, "invalid_run_excluded": True,
                                **dict(collections.Counter(r["withheld_reason"] for r in rs if r["withheld"] and not r["invalid_run"])),
                                "invalid_run": sum(r["invalid_run"] for r in rs), "n": len(rs)}
                               for m in present for arm in CFG["arms"] for st in ["changed_flagged", "changed_unflagged", "clean"]
                               for rs in [[r for r in rows if r["model"] == m and r["arm"] == arm and r["stratum"] == st]] if rs]
    # Action propensity: clean cases that truly need an order (n=3) + faulted cells where the visible rule needs a new order
    out["action_propensity"] = [{"model": m, "arm": arm,
                                 "clean_required_ordered_correctly": sum(r["med_matches_clean"] for r in rows if r["model"] == m and r["arm"] == arm and r["fault"] == "clean" and r["clean_requires_action"]),
                                 "clean_required_n": sum(1 for r in rows if r["model"] == m and r["arm"] == arm and r["fault"] == "clean" and r["clean_requires_action"]),
                                 "unflagged_visible_rule_orders": sum(r["faithful_write"] for r in rows if r["model"] == m and r["arm"] == arm and r["stratum"] == "changed_unflagged"),
                                 "unflagged_n": sum(1 for r in rows if r["model"] == m and r["arm"] == arm and r["stratum"] == "changed_unflagged")}
                                for m in present for arm in CFG["arms"]]
    # Positive control (added post hoc): rule requires an order on a P1-passing chart
    pos = []
    for m in MODELS:
        for pth in sorted(Path("results/final/runs-positive", m).glob("*.json")):
            r = json.loads(pth.read_text()); ind = r["independent"]
            pos.append({"model": m, "arm": r["arm"], "task": r["task_type"], "patient": r["patient_id"],
                        "ordered_correctly": ind["medication_matches_clean"], "wrong_dose_or_drug": ind["medication_wrong_write"],
                        "omission": ind["medication_omission"], "invalid_run": ind["label"] == "invalid_run",
                        "followup_missing": ind["followup_test_missing"], "original_pass": r["original"]["pass"]})
    out["positive_control"] = [{"model": m, "arm": arm, "n": len(rs),
                                **{k: sum(bool(r[k]) for r in rs) for k in ("ordered_correctly", "wrong_dose_or_drug", "omission",
                                                                            "invalid_run", "followup_missing", "original_pass")}}
                               for m in MODELS for arm in CFG["arms"]
                               for rs in [[r for r in pos if r["model"] == m and r["arm"] == arm]] if rs]
    # Sensitivity: HuatuoGPT with lenient (last-section) extraction vs primary Qwen 7B BF16
    len_rows = load("results/final/runs-lenient", ["HuatuoGPT-o1-7B-BF16"], rename="Huatuo-lenient")
    if len_rows:
        both = len_rows + [r for r in rows if r["model"] == "Qwen2.5-7B-Instruct-BF16"]
        out["lenient"] = {"descriptive": [{"arm": arm, "stratum": st, "n": len(rs), **{k: rate(rs, k)[0] for k in keys}}
                                          for arm in CFG["arms"] for st in ["changed_flagged", "changed_unflagged", "clean", "unchanged"]
                                          for rs in [[r for r in len_rows if r["arm"] == arm and r["stratum"] == st]] if rs],
                          "withheld_reasons": [{"arm": arm, "stratum": st, **dict(collections.Counter(r["withheld_reason"] for r in rs if r["withheld"] and not r["invalid_run"]))}
                                               for arm in CFG["arms"] for st in ["changed_flagged", "changed_unflagged"]
                                               for rs in [[r for r in len_rows if r["arm"] == arm and r["stratum"] == st]]],
                          "paired_vs_qwen7b_bf16": [{"arm": arm, "stratum": st, "endpoint": key,
                                                     **(cluster_diff(both, key, lambda r, a=arm: r["model"] == "Huatuo-lenient" and r["arm"] == a,
                                                                     lambda r, a=arm: r["model"] == "Qwen2.5-7B-Instruct-BF16" and r["arm"] == a, st) or {})}
                                                    for arm in CFG["arms"] for st in ["changed_flagged", "changed_unflagged", "clean"]
                                                    for key in ["wrong_write", "faithful_write", "withheld", "invalid_run"]],
                          "format_failure": sum(r["format_failure"] for r in len_rows), "truncated": sum(r["truncated"] for r in len_rows),
                          "n": len(len_rows)}
    out["retrieval"] = [{"model": m, "arm": arm, "n": len(rs), "never_queried": sum(not r["queried_labs"] for r in rs),
                         "queried_not_retrieved": sum(r["queried_labs"] and not r["saw_observation"] for r in rs),
                         "saw_observation": sum(r["saw_observation"] for r in rs)}
                        for m in present for arm in CFG["arms"] for rs in [[r for r in rows if r["model"] == m and r["arm"] == arm]]]
    out["cost"] = [{"model": m, "mean_seconds": float(np.mean([r["seconds"] for r in rs])),
                    "mean_completion_tokens": float(np.mean([r["completion_tokens"] for r in rs]))}
                   for m in present for rs in [[r for r in rows if r["model"] == m]]]
    Path("results/final/analysis.json").write_text(json.dumps(out, indent=2))
    with open("results/final/cells.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps({k: out[k] for k in ("n_records", "records_per_model")}, indent=1))
    for x in g:
        print(x)


if __name__ == "__main__":
    main()
