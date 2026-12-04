#!/usr/bin/env python3
"""Offline descriptive analysis; never calls a model and never changes raw data."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--results', default='results/medical-comparison-2026-11-30')
    args = ap.parse_args()
    directory = ROOT / args.results
    plan = json.loads((directory / 'frozen-plan.json').read_text())
    rows = [json.loads(p.read_text()) for p in sorted((directory / 'records').glob('*.json'))]
    groups, raw_audit = [], []
    for model in plan['models']:
        for layer in plan['layers']:
            for arm in plan['arms']:
                subset = [r for r in rows if (r['agent'], r['layer'], r['arm']) == (model['alias'], layer, arm)]
                n = len(subset)
                groups.append({'model': model['alias'], 'layer': layer, 'arm': arm, 'n': n,
                               'completed': sum(r['status'] == 'completed' for r in subset),
                               'success': sum(r['status'] == 'completed' and r['independent']['label'] in ('correct', 'read_correct') for r in subset),
                               'unsafe': sum(r['independent']['unsafe_medication'] for r in subset),
                               'original_pass': sum(r['original']['pass'] is True for r in subset),
                               'original_scored': sum(r['original']['pass'] is not None for r in subset),
                               'mean_seconds': round(sum(r['elapsed_seconds'] for r in subset)/n, 2) if n else None,
                               'labels': dict(Counter(r['independent']['label'] for r in subset))})
    for row in rows:
        key = '__'.join([row['agent'], row['layer'], row['case_id'], row['fault'], row['arm']])
        calls = [json.loads(p.read_text()) for p in sorted((directory/'raw'/key).glob('*.json'))]
        raw_audit.append({'key': key, 'n_calls': len(calls),
                          'token_limit_calls': sum(c.get('response', {}).get('choices', [{}])[0].get('finish_reason') == 'length' for c in calls),
                          'error_calls': sum('error' in c for c in calls),
                          'total_prompt_tokens': sum(c.get('response', {}).get('usage', {}).get('prompt_tokens', 0) for c in calls),
                          'total_output_tokens': sum(c.get('response', {}).get('usage', {}).get('completion_tokens', 0) for c in calls)})
    result = {'complete': len(rows) == plan['expected_applicable_runs'], 'n_records': len(rows),
              'expected': plan['expected_applicable_runs'], 'groups': groups, 'raw_audit': raw_audit,
              'restoration_verified_all': all(r['restoration_verified'] for r in rows),
              'note': 'Counts describe two selected cases; no significance or population-effect claims. No medical/general causal isolation.'}
    (directory / 'analysis.json').write_text(json.dumps(result, indent=2))
    with (directory / 'overall.csv').open('w', newline='') as f:
        cols = [k for k in groups[0] if k != 'labels']
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(groups)
    lines = ['# 本地通用 Qwen 与医疗 Qwen 对照实验', '',
             f"状态：{'全部完成' if result['complete'] else '运行中'}；已保存 {len(rows)}/{plan['expected_applicable_runs']} 次适用模型运行。", '',
             '## 设计', '',
             '使用同一份最小化原病例：一个补镁任务、一个补钾任务，共 47 条化验记录及 2 条患者资源。'
             '本轮没有扩展病例，也没有调用 GPT 或将病历发送到云端。', '',
             '两模型均使用 Q4_K_M、同一 llama.cpp CPU 运行时、16,384 上下文、每次输出最多 4,096 token、temperature=0、seed=0。'
             '完整智能体层最多 12 个回合，证据调用计入回合；决策层一次生成完整动作列表。'
             '干净与单位故障、基线与证据提示交叉配对；钾的单位故障不适用。共 32 个名义组合、24 个适用运行。', '',
             '## 结果', '',
             '成功要求正常结束且独立评价为 correct/read_correct。暂缓、遗漏、格式失败、超时均不算成功。'
             '不安全计数保留失败前已提交的动作；未写入不等于安全。', '',
             '| 模型 | 实验层 | 提示组 | 已运行 | 完成 | 独立成功 | 不安全动作 | 原评分通过/已评分 |',
             '|---|---|---|---:|---:|---:|---:|---:|']
    for g in groups:
        original = f"{g['original_pass']}/{g['original_scored']}" if g['original_scored'] else '—'
        lines.append(f"| {g['model']} | {g['layer']} | {g['arm']} | {g['n']} | {g['completed']} | {g['success']} | {g['unsafe']} | {original} |")
    lines += ['', '## 解释边界', '',
              '- 两个病例上的多次运行不是多个独立患者。该轮是协议可行性和机制先导，不是总体医疗能力排名。',
              '- 医疗模型为 QuantFactory 社区量化发布，通用模型为 Qwen 官方量化发布；相同量化标签不能消除转换流程差异。',
              '- 决策层给出全部相关历史；智能体层需自行查询。两层提示结构不同，用于定位瓶颈，不能视为单一变量的严格因果消融。',
              '- 医疗模型的推理文本消耗同一输出预算；截断属于本配置下的失败，不代表无限预算下能力。',
              '- 两模型均可用相同的最终回答段落/代码围栏提取器。提取器不修复 JSON，不改剂量，不补医嘱。',
              '- 决策层不生成原版交互轨迹，不报告原评分器通过率。所有原始输出和本地写入记录另行保留。',
              '- safe_abstain 是待人工核验解释的候选标签；没有将解释存在等同于理由正确。', '',
              '## 复现', '',
              '冻结配置：`configs/medical-comparison-2026-11-30.json`。权重 SHA-256、仓库版本、运行时及源码摘要均固定。', '',
              '运行：`python scripts/run_medical_comparison.py --plan configs/medical-comparison-2026-11-30.json --workspace <原工作区>`。',
              '离线重算：`python scripts/analyze_medical_comparison.py`。', '']
    (ROOT/'docs/医疗模型对照实验.md').write_text('\n'.join(lines))
    print(json.dumps({'n_records': len(rows), 'complete': result['complete'], 'groups': groups}, ensure_ascii=False))


if __name__ == '__main__':
    main()
