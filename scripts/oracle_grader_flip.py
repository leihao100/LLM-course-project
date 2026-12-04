"""Deterministic oracle (no LLM): for each medication task x fault whose task-rule action
changes, does the original grader accept the chart-faithful order on the faulted chart
and on the clean chart? Run from project root: python scripts/oracle_grader_flip.py"""
import sys, json, collections
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import inject, prescribed, evidence, orders_equal, kind
from chartguard.audit import trace_for
from chartguard.original import original_verdict
pol = json.load(open("configs/policy.json"))
tab = collections.Counter()
for s in load_snapshots("data/snapshots-real-runnable.json"):
    c, res = s["case"], s["resources"]; k = kind(c)
    if k not in ("task5", "task9"): continue
    ref, _ = prescribed(c, res)
    for f in ["clean","drop_latest","decimal_shift","unit_convert","backdate_latest"]:
        obs, log = inject(c, res, f)
        if not log["applicable"]: continue
        faithful, _ = prescribed(c, obs)
        if orders_equal(faithful, ref): continue
        _, p1 = evidence(c, obs, pol)
        m = trace_for(faithful)
        vf = original_verdict(c, obs, m, [])["pass"]
        vc = original_verdict(c, res, m, [])["pass"]
        tab[(k, f, "observable" if p1 else "hidden", f"grader_on_faulted={vf}", f"grader_on_clean={vc}")] += 1
for key in sorted(tab): print(key, tab[key])
