"""Run the frozen final medication grid for ONE model against a local vLLM endpoint.
Resumable: a record is reused only if its identity (config + code hash) matches.
  python scripts/run_final.py --alias NAME --port 8031
"""
import argparse, json, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import digest, kind
from chartguard.runner import ChatClient, code_hash, run_episode

CONFIG = "configs/final-2026-12-03.json"
_SNAP = {}


def work(args):
    case_id, fault, arm, endpoint, cfg, policy, identity, path = args
    if not _SNAP:
        _SNAP.update({s["case"]["id"]: s for s in load_snapshots(cfg["snapshot_file"])})
    rec = run_episode(_SNAP[case_id], fault, endpoint["model"], policy, arm, cfg["seed"], cfg["max_rounds"],
                      ChatClient(endpoint), cfg["protocol_version"])
    rec.update(identity=identity, run_id=digest(identity))
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    tmp.replace(path)
    return rec["status"], rec["independent"]["label"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", required=True)
    ap.add_argument("--port", type=int, default=8031)
    ap.add_argument("--config", default=CONFIG)
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    model = next(m for m in cfg["models"] if m["alias"] == a.alias)
    policy = json.load(open(cfg["policy_file"]))
    endpoint = dict(cfg["endpoint_template"], base_url=f"http://127.0.0.1:{a.port}/v1", model=a.alias)
    out = Path(cfg.get("output_dir", "results/final/runs")) / a.alias
    out.mkdir(parents=True, exist_ok=True)
    fingerprint = code_hash()
    cases = sorted((s["case"]["id"] for s in load_snapshots(cfg["snapshot_file"]) if kind(s["case"]) in cfg["tasks"]),
                   key=lambda x: (x.split("_")[0], int(x.split("_")[1])))
    jobs, reused = [], 0
    for cid in cases:
        for fault in cfg["faults"][kind({"id": cid})]:
            for arm in cfg["arms"]:
                identity = {"case_id": cid, "fault": fault, "arm": arm, "model": model, "config": cfg,
                            "code_hash": fingerprint}
                path = out / f"{cid}__{fault}__{arm}.json"
                if path.exists() and json.loads(path.read_text()).get("identity") == identity:
                    reused += 1
                    continue
                jobs.append((cid, fault, arm, endpoint, cfg, policy, identity, str(path)))
    print(f"{a.alias}: {len(jobs)} to run, {reused} reused", flush=True)
    start, done = time.monotonic(), 0
    with ProcessPoolExecutor(cfg["serving"]["client_processes"]) as pool:
        for fut in as_completed([pool.submit(work, j) for j in jobs]):
            fut.result()
            done += 1
            if done % 50 == 0 or done == len(jobs):
                el = time.monotonic() - start
                print(f"{a.alias}: {done}/{len(jobs)} in {el/60:.1f} min (eta {(len(jobs)-done)*el/done/60:.0f} min)", flush=True)


if __name__ == "__main__":
    main()
