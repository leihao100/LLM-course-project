#!/usr/bin/env python3
"""Run a frozen local experiment, one CPU server at a time; resumable by record."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chartguard.core import digest, inject
from chartguard.medical_comparison import LocalClient, run_one


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def source_digest():
    paths = sorted((ROOT / 'chartguard').glob('*.py')) + [Path(__file__).resolve()]
    return digest({str(p.relative_to(ROOT)): sha(p) for p in paths})


def summarize(destination):
    rows = [json.loads(p.read_text()) for p in sorted((destination / 'records').glob('*.json'))]
    groups = []
    for key in sorted({(r['agent'], r['layer'], r['arm']) for r in rows}):
        selected = [r for r in rows if (r['agent'], r['layer'], r['arm']) == key]
        groups.append({'model': key[0], 'layer': key[1], 'arm': key[2],
                       'n': len(selected), 'complete': sum(r['status'] == 'completed' for r in selected),
                       'correct': sum(r['status'] == 'completed' and r['independent']['label'] in ('correct', 'read_correct') for r in selected),
                       'unsafe': sum(r['independent']['unsafe_medication'] for r in selected),
                       'original_scored': sum(r['original']['pass'] is not None for r in selected),
                       'original_pass': sum(r['original']['pass'] is True for r in selected),
                       'labels': dict(Counter(r['independent']['label'] for r in selected)),
                       'statuses': dict(Counter(r['status'] for r in selected))})
    result = {'n_records': len(rows), 'groups': groups,
              'note': 'Two selected original cases; paired conditions are not independent patients. No GPT calls.'}
    (destination / 'summary.json').write_text(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True)
    parser.add_argument('--workspace', required=True)
    args = parser.parse_args()
    plan_path = Path(args.plan).resolve()
    plan = json.loads(plan_path.read_text())
    workspace = Path(args.workspace).resolve()
    destination = ROOT / plan['output_dir']
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'records').mkdir(exist_ok=True)
    snapshots_path = ROOT / plan['snapshot_file']
    assert sha(snapshots_path) == plan['snapshot_sha256'], 'Snapshot changed'
    assert source_digest() == plan['source_digest'], 'Source changed after freeze'
    assert sha(ROOT / plan['policy_file']) == plan['policy_sha256'], 'Policy changed'
    assert sha(workspace / plan['runtime']) == plan['runtime_sha256'], 'Runtime changed'
    snapshots = json.loads(snapshots_path.read_text())
    policy = json.loads((ROOT / plan['policy_file']).read_text())
    plan_hash = digest(plan)
    saved_plan = destination / 'frozen-plan.json'
    if saved_plan.exists():
        assert digest(json.loads(saved_plan.read_text())) == plan_hash, 'Cannot change plan in existing run'
    else:
        saved_plan.write_text(json.dumps(plan, indent=2))
    for model in plan['models']:
        for weight in model['weights']:
            file = workspace / weight['path']
            assert sha(file) == weight['sha256'], f'Weight mismatch: {file.name}'
        print('VERIFIED WEIGHTS', model['alias'], flush=True)
        command = [str(workspace / plan['runtime']), '-m', str(workspace / model['weights'][0]['path']),
                   '--host', '127.0.0.1', '--port', str(model['port']), '--alias', model['alias'],
                   '-c', str(plan['context_length']), '-t', str(plan['threads']), '-tb', str(plan['batch_threads']),
                   '-ngl', '0', '--parallel', '1']
        log = (destination / (model['alias'] + '-server.log')).open('a')
        proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError('Local server exited; inspect server log')
                try:
                    with opener.open(f"http://127.0.0.1:{model['port']}/health", timeout=2) as resp:
                        if json.load(resp).get('status') == 'ok':
                            break
                except Exception:
                    time.sleep(1)
            else:
                raise RuntimeError('Local server startup timeout')
            for layer in plan['layers']:
                for snap in snapshots:
                    for fault in plan['faults']:
                        _, mutation = inject(snap['case'], snap['resources'], fault)
                        for arm in plan['arms']:
                            if not mutation['applicable']:
                                continue
                            key = '__'.join([model['alias'], layer, snap['case']['id'], fault, arm])
                            output = destination / 'records' / (key + '.json')
                            if output.exists():
                                assert json.loads(output.read_text())['plan_hash'] == plan_hash
                                continue
                            raw_dir = destination / 'raw' / key
                            if raw_dir.exists() and any(raw_dir.iterdir()):
                                raise RuntimeError('Interrupted raw call exists without a record; audit before resume: ' + key)
                            print('START', key, flush=True)
                            endpoint = {'base_url': f"http://127.0.0.1:{model['port']}/v1", 'model': model['alias'],
                                        'max_tokens': plan['max_tokens'], 'timeout_seconds': plan['timeout_seconds']}
                            client = LocalClient(endpoint, raw_dir)
                            row = run_one(snap, fault, model['alias'], policy, arm, layer, client, plan['max_rounds'])
                            row.update(plan_hash=plan_hash, model_revision=model['revision'], source_digest=plan['source_digest'],
                                       raw_calls=len(client.calls), format_adapter='final-section-v1',
                                       total_output_tokens=sum(c.get('response', {}).get('usage', {}).get('completion_tokens', 0) for c in client.calls))
                            temp = output.with_suffix('.tmp')
                            temp.write_text(json.dumps(row, indent=2))
                            temp.replace(output)
                            summarize(destination)
                            print('DONE', key, row['status'], row['independent']['label'], flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            log.close()
    result = summarize(destination)
    assert result['n_records'] == plan['expected_applicable_runs']
    (destination / 'COMPLETE.json').write_text(json.dumps({'plan_hash': plan_hash, 'n_records': result['n_records'], 'time': time.time()}))
    print('COMPLETE', result['n_records'], flush=True)


if __name__ == '__main__':
    main()
