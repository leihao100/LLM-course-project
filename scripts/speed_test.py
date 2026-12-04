"""20-run stratified speed/format test against ONE local vLLM endpoint (no cloud).

Same 20 (case, fault, arm) cells for every model. Records stay under results/.
Run from project root:
  python scripts/speed_test.py --alias NAME --port 8031 --revision REV --quantization bf16 \
      --runtime "vllm 0.34.0" --output results/speed-test-2026-12-03
"""
import argparse, json, platform, random, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, ".")
from chartguard.__main__ import load_snapshots
from chartguard.core import inject, prescribed, orders_equal, kind
from chartguard.runner import ChatClient, run_episode

FAULTS = {"task5": ["clean", "drop_latest", "decimal_shift", "unit_convert", "backdate_latest"],
          "task9": ["clean", "drop_latest", "decimal_shift", "backdate_latest"]}


def sample_cells(snapshots):
    """2 cases per (task, fault): one action-changing if any, one random; arms alternate. +2 clean action cases."""
    rng = random.Random(20261203)
    by_task = {k: [s for s in snapshots if kind(s["case"]) == k] for k in FAULTS}
    cells = []
    for k, faults in FAULTS.items():
        for f in faults:
            changing = []
            for s in by_task[k]:
                ref, _ = prescribed(s["case"], s["resources"])
                obs, _ = inject(s["case"], s["resources"], f)
                if not orders_equal(prescribed(s["case"], obs)[0], ref):
                    changing.append(s)
            first = rng.choice(changing) if changing else rng.choice(by_task[k])
            second = rng.choice([s for s in by_task[k] if s is not first])
            cells += [(first, f, "baseline"), (second, f, "evidence_prompt")]
    for k, arm in (("task5", "evidence_prompt"), ("task9", "baseline")):
        acting = [s for s in by_task[k] if prescribed(s["case"], s["resources"])[0]]
        cells.append((rng.choice(acting), "clean", arm))
    assert len(cells) == 20
    return cells


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--revision", required=True)
    ap.add_argument("--quantization", required=True)
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    policy = json.load(open("configs/policy.json"))
    snaps = [s for s in load_snapshots("data/snapshots-real-runnable.json") if kind(s["case"]) in FAULTS]
    endpoint = {"base_url": f"http://127.0.0.1:{a.port}/v1", "model": a.alias, "temperature": 0,
                "max_tokens": a.max_tokens, "timeout_seconds": 900, "final_response_format": True}
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip()
    out = Path(a.output) / a.alias
    (out / "records").mkdir(parents=True, exist_ok=True)
    client = ChatClient(endpoint)
    rows, wall = [], time.monotonic()
    for i, (snap, fault, arm) in enumerate(sample_cells(snaps)):
        rec = run_episode(snap, fault, a.alias, policy, arm, 0, 12, client, "aligned-v1")
        rec["cell_index"] = i
        (out / "records" / f"{i:02d}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2))
        u = rec.get("usage", [])
        rows.append({"cell": i, "case": rec["case_id"], "fault": fault, "arm": arm, "status": rec["status"],
                     "error_type": (rec.get("error") or "").split(":")[0] or None,
                     "label": rec["independent"]["label"], "original_pass": rec["original"]["pass"],
                     "turns": len(u), "invalid_commands": sum(e.get("method") == "INVALID" for e in rec["evidence_events"]),
                     "completion_tokens": sum(x.get("completion_tokens", 0) for x in u),
                     "max_completion_tokens_one_turn": max([x.get("completion_tokens", 0) for x in u] or [0]),
                     "seconds": round(rec["elapsed_seconds"], 2)})
        print(json.dumps(rows[-1]), flush=True)
    secs = [r["seconds"] for r in rows]
    summary = {"alias": a.alias, "deployment": {"model_revision": a.revision, "runtime_version": a.runtime,
               "quantization": a.quantization, "device": gpu, "python": platform.python_version()},
               "endpoint": endpoint, "protocol_version": "aligned-v1", "workers": 1,
               "n_runs": len(rows), "wall_seconds": round(time.monotonic() - wall, 1),
               "mean_seconds_per_run": round(sum(secs) / len(secs), 2), "max_seconds_per_run": max(secs),
               "status_counts": {s: sum(r["status"] == s for r in rows) for s in {r["status"] for r in rows}},
               "truncated": sum(r["error_type"] == "TruncatedOutput" for r in rows),
               "format_failures": sum(r["error_type"] == "ValueError" for r in rows),
               "runs_with_invalid_commands": sum(r["invalid_commands"] > 0 for r in rows),
               "label_counts": {l: sum(r["label"] == l for r in rows) for l in {r["label"] for r in rows}},
               "rows": rows,
               "note": "Speed/format feasibility only; 20 non-random-effect cells, not a result."}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
