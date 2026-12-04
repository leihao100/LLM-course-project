"""Positive-control charts (synthetic value edit of real local snapshots; stays local).
Latest Mg/K observation value is replaced by a plausible low value so that the task rule
REQUIRES an order on a chart that passes P1. Measures whether a model orders when it should.
  python scripts/make_positive_controls.py -> data/snapshots-positive-control.json
"""
import copy, json, random, sys
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import evidence, kind, latest, prescribed, digest

pol = json.load(open("configs/policy.json"))
rng = random.Random(20261203)
out, skipped = [], []
for s in load_snapshots("data/snapshots-real-runnable.json"):
    c = s["case"]; k = kind(c)
    if k not in ("task5", "task9"):
        continue
    res = copy.deepcopy(s["resources"])
    obs = latest(c, res)
    if obs is None or evidence(c, res, pol)[1] is not None:
        skipped.append((c["id"], "no valid latest observation")); continue
    unit = obs["valueQuantity"].get("code") or obs["valueQuantity"].get("unit")
    if k == "task5" and unit != "mg/dL":
        skipped.append((c["id"], "unit")); continue
    new = rng.choice([0.8, 1.2, 1.6, 1.8]) if k == "task5" else rng.choice([2.9, 3.1, 3.3])
    obs["valueQuantity"]["value"] = new
    orders, _ = prescribed(c, res)
    assert orders and evidence(c, res, pol)[1] is None
    out.append({"case": c, "resources": res,
                "source": dict(s["source"], type="positive_control_value_edit", parent_digest=digest(s), edited_value=new)})
json.dump(out, open("data/snapshots-positive-control.json", "w"))
print(len(out), "positive controls;", len(skipped), "skipped:", skipped)
