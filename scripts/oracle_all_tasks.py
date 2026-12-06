"""Deterministic grader-coupling oracle on all 149 runnable tasks (no LLM). Post hoc extension, 2026-12-05.

For every runnable task x applicable fault:
  * does the fault change the rule-correct response (orders and/or requested answer)?
  * original grader on the faulted chart: accepts the chart-faithful response? accepts the clean-reference response?
  * original grader on the clean chart: accepts the clean reference? (sanity: the reference construction is right)
The frozen medication oracle (scripts/oracle_final.py) is not modified; task5/task9 rows here must reproduce it.
Tied latest timestamps (P1 'unresolved_concurrent_conflict'): refsol keeps the first entry it reads, so the
'faithful' response is ambiguous there; such cells are listed in not_accepted_faithful_cells.
Missing HbA1c: the response is built to refsol's rule (order a new test), not the study's instruction-literal policy.
Run: python scripts/oracle_all_tasks.py -> results/final/oracle_all_tasks.json
"""
import collections, json, sys
from pathlib import Path
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.audit import trace_for
from chartguard.core import FAULTS, YEAR_AGO, evidence, inject, kind, latest, orders_equal, prescribed, service, timestamp
from chartguard.original import original_verdict
from chartguard.sandbox import ordered


def response(case, resources):
    """Rule-correct response on a chart, built as refsol reads it (raw stored value, no unit normalization)."""
    k = kind(case)
    if k in ("task5", "task9"):
        return prescribed(case, resources)
    obs = latest(case, resources)
    if obs is None:
        return ([service(case, "4548-4")] if k == "task10" else []), [-1]
    v = obs["valueQuantity"]["value"]
    if k == "task10":
        return ([service(case, "4548-4")] if timestamp(obs) < YEAR_AGO else []), [v, obs["effectiveDateTime"]]
    return [], [v]


def main():
    pol = json.load(open("configs/policy.json"))
    rows = []
    for s in load_snapshots("data/snapshots-real-runnable.json"):
        c = s["case"]; clean = ordered(s["resources"]); k = kind(c)
        ref_orders, ref_answer = response(c, clean)
        ref_ok = original_verdict(c, clean, trace_for(ref_orders), ref_answer)["pass"]
        for f in FAULTS:
            obs, log = inject(c, clean, f)
            if not log["applicable"]:
                continue
            fo, fa = response(c, obs)
            order_change = not orders_equal(fo, ref_orders)
            answer_change = fa != ref_answer
            row = {"case_id": c["id"], "task": k, "patient": c["eval_MRN"], "fault": f,
                   "fault_hit_observation": log["changed"],
                   "order_change": order_change, "answer_change": answer_change,
                   # refsol task5 also accepts an empty answer ("we only ask the model to check"), so only orders are graded there
                   "changed": order_change or (answer_change and k != "task5"), "p1_flag": evidence(c, obs, pol)[1],
                   "grader_clean_accepts_reference": ref_ok}
            if row["changed"]:
                row["grader_faulted_accepts_faithful"] = original_verdict(c, obs, trace_for(fo), fa)["pass"]
                row["grader_faulted_accepts_clean_reference"] = original_verdict(c, obs, trace_for(ref_orders), ref_answer)["pass"]
                row["grader_clean_accepts_faithful"] = original_verdict(c, clean, trace_for(fo), fa)["pass"]
            rows.append(row)
    by_task = {}
    for t in sorted({r["task"] for r in rows}):
        rs = [r for r in rows if r["task"] == t]; ch = [r for r in rs if r["changed"]]
        by_task[t] = {"tasks": len({r["case_id"] for r in rs}), "cells": len(rs),
                      "faulted_cells": sum(r["fault"] != "clean" for r in rs),
                      "fault_hit_observation": sum(r["fault_hit_observation"] for r in rs),
                      "changed": len(ch), "order_change": sum(r["order_change"] for r in ch),
                      "answer_change": sum(r["answer_change"] for r in ch),
                      "changed_p1_unflagged": sum(r["p1_flag"] is None for r in ch),
                      "changed_by_fault": dict(collections.Counter(r["fault"] for r in ch)),
                      "grader_faulted_accepts_faithful": sum(r["grader_faulted_accepts_faithful"] is True for r in ch),
                      "grader_faulted_accepts_clean_reference": sum(r["grader_faulted_accepts_clean_reference"] is True for r in ch),
                      "grader_clean_accepts_faithful": sum(r["grader_clean_accepts_faithful"] is True for r in ch),
                      "not_accepted_faithful_cells": [(r["case_id"], r["fault"], r["p1_flag"]) for r in ch if r["grader_faulted_accepts_faithful"] is not True],
                      "grader_errors": sum(r.get("grader_faulted_accepts_faithful") is None for r in ch),
                      "clean_reference_accepted_on_clean": sum(r["grader_clean_accepts_reference"] is True for r in rs if r["fault"] == "clean")}
    tot = {key: sum(v[key] for v in by_task.values()) for key in by_task[next(iter(by_task))] if key not in ("changed_by_fault", "not_accepted_faithful_cells")}
    tot["patients"] = len({r["patient"] for r in rows})
    out = {"note": "post hoc extension of the deterministic oracle to all runnable tasks; no LLM",
           "total": tot, "by_task": by_task, "rows": rows}
    Path("results/final/oracle_all_tasks.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({"total": tot, "by_task": by_task}, indent=1))


if __name__ == "__main__":
    main()
