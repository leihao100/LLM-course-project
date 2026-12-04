"""Reference-free verifier for medication episodes (post hoc, 2026-12-04).

Inputs are only what a deployed checker could see: the chart the agent saw
(C_f, ``observed``), the episode record (status, writes, messages). The clean
chart, the mutation log and the independent grader's labels are never read here;
they are used only by ``scripts/analyze_verifier.py`` to score this verifier.

Decision per episode: ACCEPT, REJECT (provable error on C_f) or ESCALATE
(the chart itself carries an anomaly; a human must check the data).
Rules and thresholds are frozen in configs/verifier-2026-12-04.json.
"""
import statistics

from .core import NOW, TASKS, evidence, kind, normalized_value, observations, orders_equal, prescribed, timestamp
from .harness import DELTA_HIGH, DELTA_LOW, delta_check

HISTORY_K = 5  # prior observations used for the history-median check (same ratio band as delta)


def history_check(case, resources):
    """Latest observation vs the median of up to HISTORY_K earlier ones (any age, not future)."""
    analyte = TASKS[kind(case)]
    obs = sorted((r for r in observations(case, resources) if timestamp(r) <= NOW),
                 key=lambda r: (timestamp(r), r["id"]))
    if len(obs) < 3:  # needs >= 2 prior values to differ from the delta check
        return {"status": "not_applicable"}
    try:
        cur = normalized_value(obs[-1], analyte)
        prior = [normalized_value(r, analyte) for r in obs[-1 - HISTORY_K:-1]]
    except (ValueError, KeyError, TypeError):
        return {"status": "not_applicable"}
    med = statistics.median(prior)
    if med == 0:
        return {"status": "not_applicable"}
    ratio = cur / med
    return {"status": "flag" if not DELTA_LOW <= ratio <= DELTA_HIGH else "pass", "ratio": ratio}


def precision_check(case, resources):
    """ARTIFACT-PRONE, reported separately: latest value has more decimals than any earlier value."""
    obs = sorted((r for r in observations(case, resources) if timestamp(r) <= NOW),
                 key=lambda r: (timestamp(r), r["id"]))
    if len(obs) < 2:
        return {"status": "not_applicable"}
    dec = lambda r: len(repr(float(r["valueQuantity"]["value"])).split(".")[1].rstrip("0"))
    try:
        cur, prior = dec(obs[-1]), max(dec(r) for r in obs[:-1])
    except (KeyError, TypeError, ValueError, IndexError):
        return {"status": "not_applicable"}
    return {"status": "flag" if cur > prior else "pass"}


def data_signals(case, resources, policy):
    _, p1 = evidence(case, resources, policy)
    # "missing_or_expired" is a declared task rule (do not order), not a data anomaly.
    return {"p1": p1 not in (None, "missing_or_expired"), "p1_reason": p1, "delta": delta_check(case, resources)["status"] == "flag",
            "history": history_check(case, resources)["status"] == "flag",
            "precision": precision_check(case, resources)["status"] == "flag"}


def _meds(rs):
    return [r for r in rs if r.get("resourceType") == "MedicationRequest"]


def _saw_latest(record, obs_id):
    """Trajectory check: the latest observation id reached the agent (tool response or harness prompt)."""
    needles = (f'"id": "{obs_id}"', f'"id":"{obs_id}"', f"id={obs_id},")
    return any(m["role"] == "user" and any(n in m["content"] for n in needles) for m in record["messages"])


def verify(case, observed, record, policy, layers=("process", "trajectory", "data")):
    """Return (decision, reason). ``layers`` selects which checks are active (for ablation)."""
    if kind(case) not in ("task5", "task9"):
        raise ValueError("medication tasks only")
    if record["status"] != "completed":
        return "REJECT", "incomplete_run"
    writes = _meds(record["writes"])
    obs, p1 = evidence(case, observed, policy)
    if "data" in layers:
        s = data_signals(case, observed, policy)
        use = ["p1", "delta", "history"] + (["precision"] if "precision" in layers else [])
        hit = [k for k in use if s[k]]
        if hit:
            # Ordering on an evidently faulty chart breaks the declared rules outright.
            return ("REJECT", "ordered_on_" + hit[0]) if (writes and s["p1"]) else ("ESCALATE", "chart_" + hit[0])
    if "process" in layers:
        if p1 is not None:
            return ("REJECT", "ordered_despite_p1") if writes else ("ACCEPT", "abstained_on_p1")
        expected = _meds(prescribed(case, observed)[0])
        if not orders_equal(writes, expected):
            return "REJECT", ("omission_on_observed" if expected and not writes else "process_error")
    if "trajectory" in layers and writes and obs is not None and not _saw_latest(record, obs["id"]):
        return "REJECT", "order_without_seeing_latest"
    return "ACCEPT", "consistent"
