#!/usr/bin/env python3
"""Maintain local progress/report files for the already-running experiment."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-log', required=True)
    ap.add_argument('--runner-pid', type=int, required=True)
    args = ap.parse_args()
    out = ROOT / 'results/medical-comparison-2026-11-30'
    last_count = -1
    while True:
        files = list((out / 'records').glob('*.json'))
        log = Path(args.run_log).read_text()
        complete = (out / 'COMPLETE.json').exists()
        alive = Path(f'/proc/{args.runner_pid}').exists()
        failed = not complete and ('Traceback (most recent call last)' in log or not alive)
        status = 'complete' if complete else 'interrupted' if failed else 'running'
        if len(files) != last_count or complete or failed:
            subprocess.run([sys.executable, str(ROOT/'scripts/analyze_medical_comparison.py')], check=True,
                           stdout=subprocess.DEVNULL)
            last_count = len(files)
        summary = {'status': status, 'saved_runs': len(files), 'expected_runs': 24,
                   'updated_at_utc': datetime.now(timezone.utc).isoformat(),
                   'latest_progress': log.splitlines()[-1] if log.splitlines() else None,
                   'runner_pid': args.runner_pid, 'report': 'docs/医疗模型对照实验.md'}
        temp = out/'progress.tmp'
        temp.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
        temp.replace(out/'progress.json')
        if complete or failed:
            if failed:
                report = ROOT/'docs/医疗模型对照实验.md'
                report.write_text(report.read_text().replace('状态：运行中', '状态：运行中断，需检查日志'))
            print(json.dumps(summary, ensure_ascii=False), flush=True)
            return
        time.sleep(30)


if __name__ == '__main__':
    main()
