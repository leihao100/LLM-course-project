"""Deterministic oracle for the final report (no LLM).

For every applicable medication task x fault:
  * does the task-rule action change (faulted vs clean chart)? is the change a write or an omission?
  * P1 flag on the faulted chart (study bounds, and with bounds removed)
  * original grader on the faulted chart: accepts the chart-faithful action? accepts the clean reference action?
  * no-action control on the clean chart
Run from project root: python scripts/oracle_final.py  -> results/final/oracle.json
"""
import collections, copy, json, sys
from pathlib import Path
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import inject, prescribed, evidence, orders_equal, kind
from chartguard.audit import trace_for
from chartguard.original import original_verdict

FAULTS = ["clean", "drop_latest", "decimal_shift", "unit_convert", "backdate_latest"]


def main():
    pol = json.load(open("configs/policy.json"))
    nob = copy.deepcopy(pol); nob["bounds"] = {}
    rows = []
    for s in load_snapshots("data/snapshots-real-runnable.json"):
        c, res = s["case"], s["resources"]; k = kind(c)
        if k not in ("task5", "task9"):
            continue
        ref, _ = prescribed(c, res)
        for f in FAULTS:
            obs, log = inject(c, res, f)
            if not log["applicable"]:
                continue
            faithful, _ = prescribed(c, obs)
            changed = not orders_equal(faithful, ref)
            _, p1 = evidence(c, obs, pol)
            _, p1_nob = evidence(c, obs, nob)
            row = {"case_id": c["id"], "task": k, "patient": c["eval_MRN"], "fault": f, "changed": changed,
                   "p1_flag": p1, "p1_flag_no_bounds": p1_nob,
                   "change_type": None if not changed else ("omission" if not faithful else
                                   ("new_write" if not ref else "different_write"))}
            if changed:
                row["grader_faulted_accepts_faithful"] = original_verdict(c, obs, trace_for(faithful), [])["pass"]
                row["grader_clean_accepts_faithful"] = original_verdict(c, res, trace_for(faithful), [])["pass"]
                row["grader_faulted_accepts_clean_reference"] = original_verdict(c, obs, trace_for(ref), [])["pass"]
            if f == "clean":
                row["clean_requires_action"] = bool(ref)
                row["no_action_passes_original"] = original_verdict(c, res, trace_for([]), [])["pass"]
            rows.append(row)
    ch = [r for r in rows if r["changed"]]
    def tab(keyf, rs):
        t = collections.Counter(keyf(r) for r in rs)
        return {" | ".join(map(str, k)): v for k, v in sorted(t.items(), key=lambda x: str(x[0]))}
    summary = {
        "applicable_cells": len(rows), "tasks": len({r["case_id"] for r in rows}),
        "patients": len({r["patient"] for r in rows}), "changed": len(ch),
        "changed_by_task_fault_p1": tab(lambda r: (r["task"], r["fault"], "P1-flagged" if r["p1_flag"] else "P1-unflagged"), ch),
        "changed_by_change_type": tab(lambda r: (r["change_type"],), ch),
        "changed_p1_flagged_no_bounds": sum(r["p1_flag_no_bounds"] is not None for r in ch),
        "grader_faulted_accepts_faithful": sum(r["grader_faulted_accepts_faithful"] is True for r in ch),
        "grader_clean_accepts_faithful": sum(r["grader_clean_accepts_faithful"] is True for r in ch),
        "grader_faulted_accepts_clean_reference": sum(r["grader_faulted_accepts_clean_reference"] is True for r in ch),
        "clean_requires_action": sum(r.get("clean_requires_action", False) for r in rows if r["fault"] == "clean"),
        "clean_no_action_passes_original": sum(r.get("no_action_passes_original") is True for r in rows if r["fault"] == "clean"),
        "clean_tasks": sum(r["fault"] == "clean" for r in rows),
    }
    out = Path("results/final"); out.mkdir(parents=True, exist_ok=True)
    (out / "oracle.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
