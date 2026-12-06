# Clinical Chart Safety

**The Grader Reads the Same Broken Chart: Fault Acceptance and Inaction in Clinical LLM Agents**

LLM 课程项目（Jingjie Qian, Yuhao Lei, Northeastern University）。研究对象是 MedAgentBench：当病历本身有错时，读同一份病历打分的原评分器会接受什么样的医嘱，临床智能体又会怎么做。所有结论只针对 benchmark 声明的规则，不涉及临床伤害。

| 阶段 | 交付物 |
|---|---|
| **Final（2026-12）** | [英文报告 PDF](paper/final/final_report.pdf)（NeurIPS 2024 样式，11 页含附录）· [LaTeX 源文件](paper/final/final_report.tex) · [图](paper/final/figures/) · [引用核查](paper/final/CITATION_AUDIT.md) |
| 中期（2026-11-05） | [四页报告](paper/midterm/midterm_report.pdf) · [评分要求与复现说明](docs/中期报告说明.md) |

## Final 主要成果

实验范围：在 149 个可运行任务中选取 **59 个用药任务**，即补镁（task5，30 个）和补钾并复查（task9，29 个），共 53 名患者。注入 4 种病历故障：删除最新值、数值缩小 10 倍、镁单位错误、日期前移 400 天。智能体只能看到故障病历；独立评分器保留冻结的干净病历作为参考。

**1. 评分耦合在这个任务切片上是全覆盖的（确定性分析，不调用 LLM）。** 在 67 个故障改变应下医嘱的 (任务, 故障) 组合中，原评分器读故障病历时，67/67 接受"照着坏病历开的医嘱"，0/67 接受干净参考要求的医嘱。由于评分器从同一份病历重新推算目标，这属于一致性论证，而不是意外发现。它的意义在于说明范围：这个切片上没有任何一种改变医嘱的故障能被原评分器拦住。另外，该基准的分支严重不平衡：干净病历下 59 个用药任务中只有 3 个需要开药，"什么都不做"的对照能通过 56/59。

**扩展到全部 149 个可运行任务后结论不变（事后补充，确定性分析）。** 范围覆盖查镁、查血糖两类只读任务和 HbA1c 任务，共 86 名患者。在 291 个"故障改变了评分内容"的组合中，原评分器读故障病历时接受照坏病历的回答 289/291，接受干净参考 0/291。2 个例外来自同一名患者的两条同一时间戳血糖记录，此时"照坏病历的回答"本身不唯一。可见耦合并不限于用药任务；智能体实验仍只在用药切片上进行。

| 任务类型 | 任务数 | 评分内容被改变的组合 | 读故障病历时接受照坏病历的回答 | 读故障病历时接受干净参考 |
|---|---|---|---|---|
| task4 查镁 | 30 | 40 | 40 | 0 |
| task5 补镁 | 30 | 32 | 32 | 0 |
| task7 查血糖 | 30 | 87 | 85 | 0 |
| task9 补钾并复查 | 29 | 81 | 81 | 0 |
| task10 HbA1c | 30 | 51 | 51 | 0 |
| **合计** | **149** | **291** | **289** | **0** |

![Fig 1 oracle](paper/final/figures/fig1_oracle.png)

**2. 原评分器恰好放过故障病历诱发的错误。** 共运行 2,660 个完全本地的智能体 episode。模型为 Qwen2.5-Instruct 7B/14B/32B AWQ、Qwen2.5-7B BF16 和 HuatuoGPT-o1-7B BF16，每个模型分别在有、无证据引用提示的条件下运行。完成运行的"照坏病历开药"医嘱，原评分器接受了 7/8，唯一被拒的那次是因为最终回答格式不对。其他偏离参考的医嘱（剂量错误、不必要的医嘱），原评分器接受了 0/205。

**3. "不安全医嘱少"主要来自不作为，而不是识别出了故障。** 在 32 个按研究策略看不出问题但会改变医嘱的故障组合上，各模型照坏病历开药的次数只有 0–4 次。但同样，每个模型、每个实验臂中，"看到数值后指出数值有问题并暂缓"的也最多只有 4 次。多数暂缓来自根本没查病历（32B 基线臂 266 个组合中有 243 个没有查询）、查询用错编码导致取回为空（14B），或者没有给出理由就结束。正对照的结果印证了这一点：在 43 个需要开药的正对照中，任何模型最多只开对 3 个。证据提示对偏离医嘱没有一致的影响。医疗微调模型 HuatuoGPT-o1 也没有更好地识别不合理的数值。

![Fig 3 detection vs inaction](paper/final/figures/fig6_detection_vs_inaction.png)

**4. 事后 harness 实验：让模型行动之后，故障病历诱发的错误重新出现。** 这一部分是看到主实验结果之后设计的，属于探索性分析，共 1,854 次运行。把病历数值直接给到提示里之后，Qwen2.5-32B 在正对照上开对的医嘱从 2/43 提高到 12/43（H-retrieve）和 23/43（H-guard）。但它一旦开始行动，也会照着坏病历开药，原评分器接受了所有 11 个完成运行的这类医嘱。基于患者历史值的 delta 检查，能拦住历史数据暴露出问题的 22 个组合中的大部分；对剩下 10 个历史数据也看不出问题的组合，这类检查无能为力。

![Fig 7 harness](paper/final/figures/fig7_harness.png)

**5. 不用干净病历，也能把能查出的错误全部拦住（离线分析，不调用 LLM）。** 我们做了一个只看故障病历和运行轨迹的验证器（`chartguard/verifier.py`），给出"接受 / 拒绝 / 转人工核查"三种结论。它有三层检查：按故障病历重算应开的医嘱、核对模型是否看到了最新数值、检查病历本身的异常（超出研究边界、与上次相比突变、与历史中位数相比突变）。规则在打分前已冻结在 `configs/verifier-2026-12-04.json` 中，没有根据结果调参。我们在已有的 4,944 次用药 episode 上离线评估：

- 289 个偏离干净参考的医嘱中，原评分器放过 18 个，验证器放过 8 个。这 8 个全部来自病历里看不出任何问题的组合。
- 验证器放过的 57 次漏开，全部来自"故障让病历看起来像没有最近化验值"的组合。在这些组合里，任务规则本来就要求不开药。
- 上限：67 个会改变医嘱的组合中，53 个在故障病历里留下了异常，4 个看起来像缺数据，10 个完全看不出。任何只读故障病历的检查，包括 LLM 审核员，在后两类上都不可能做得更好，所以我们没有再跑 LLM 审核员。
- 代价：干净病历上的误报为 1/59（主实验病历）和 6/43（正对照病历），另有 55 次"碰巧做对"的运行被判为错误。整体接受错误率从 3.5% 降到 2.9%，但置信区间重叠，所以真正的提升是错误医嘱从 18 降到 8。

![Fig 8 verifier](paper/final/figures/fig8_verifier.png)

**结论。** 评估模型对病历故障的鲁棒性时，需要同时报告三样东西：相对冻结干净参考的、会改变医嘱的组合；能证明模型确实取到了数值的轨迹证据；以及"应当行动"的正对照。只看原评分器的通过率，或者只看不安全医嘱率，都区分不了"不作为"和"识别出故障"。在没有干净参考的场景下，就我们注入的故障类型而言，只读故障病历的检查能拦住所有在病历里留下痕迹的错误；剩下的错误只有独立参考才能发现。

**局限。** 只覆盖两个用药任务，每个组合只运行一次。研究策略里的数值边界未经临床验证；如果去掉这些边界，67 个组合中只有 4 个会被判定为可察觉。暂缓原因的分类用的是轨迹事实加关键词规则，没有经过人工裁决。正对照是在主实验之后添加的。本地 7–32B 模型远弱于前沿模型；对更强、更愿意行动的智能体，评分耦合的影响会更大。详见报告第 5 节。

## 隐私与数据边界

- 所有 final 实验都在本机单张 RTX 5090 上通过 vLLM 运行，**病历数据没有离开本机**。
- 云端推理（Codex）只用过中期阶段经明确授权的两例最小化输入。
- 本仓库**不包含**病历快照（包括由真实病历改值得到的正对照）、逐条运行记录和模型权重。所以报告中的数字和图无法只用本仓库重新计算，需要先按[运行指南](docs/运行指南.md)导出快照并重新运行。仓库里包含的是代码、冻结的实验配置、报告、图和审计结果。

## 立即运行（不需要 GPU 或病历）

Python 3.10 以上即可，研究框架只依赖标准库：

```bash
python -m unittest discover -s tests -v   # 69 项测试，其中 6 项需要本地病历快照，会自动跳过
python -m chartguard audit                # 用原作者评分器复现 8 个审计现象
python -m chartguard demo                 # 合成病例 + 编程基线（不是 LLM 成绩）
```

## 复现 final 实验（需要本地病历快照和 GPU）

```bash
bash scripts/run_final_all.sh             # 主实验，冻结配置 configs/final-2026-12-03.json
bash scripts/run_positive_all.sh          # 正对照
bash scripts/run_harness_all.sh           # 事后 harness 实验
python scripts/oracle_final.py
python scripts/oracle_all_tasks.py       # 全部 149 个任务的确定性检查
uv run --with numpy python scripts/analyze_final.py
uv run --with numpy --with matplotlib python scripts/plot_final.py
uv run --with numpy python scripts/analyze_harness.py
uv run --with numpy --with matplotlib python scripts/plot_harness.py
uv run --with numpy python scripts/analyze_verifier.py        # 验证器离线评估，不需要 GPU
uv run --with numpy --with matplotlib python scripts/plot_verifier.py
python scripts/make_final_macros.py       # 报告中所有数字都由此生成
cd paper/final && latexmk -pdf final_report.tex
```

运行脚本默认 vLLM 环境在 `$HOME/venvs/vllm-final`，模型权重在 `$HOME/models`。

## 相对原计划的偏离

- 72B 放不进 32 GB 显存，规模梯度改为 7B/14B/32B AWQ。
- 输出上限从 4,096 提高到 8,192 token，原因是 HuatuoGPT 出现截断。32B 的上下文长度改为 24,576。
- 正对照、HuatuoGPT 宽松抽取的敏感性分析、harness 实验和无参考验证器都是在主实验之后添加的，在报告中与冻结的主实验分开报告。

## 阅读顺序

1. [Final 报告](paper/final/final_report.pdf)
2. [实验协议](docs/实验协议.md)：故障定义、研究策略、指标与统计方法
3. [中文研究报告](docs/研究报告.md)：源码审计以及对原计划的修订（中期阶段）
4. [Final 研究主线](docs/final研究主线.md)：运行前的计划和预先声明的预期；其中部分计数在评审后有更正，以报告为准
5. [本地医疗模型对照先导](docs/医疗模型对照实验.md)、[双路径实测报告](docs/双路径实测报告.md)
6. [来源清单](docs/来源核验.md) 与 [源码来源](vendor/PROVENANCE.json)

## 项目结构

```text
chartguard/        故障注入、独立评分、SQLite 沙盒、harness、无参考验证器、模型客户端和统计
configs/           研究策略与各阶段冻结的实验配置
data/              任务清单与合成/最小化输入（真实病历快照不在仓库中）
docs/              中文说明、协议、运行指南
paper/final/       final 报告、图、表、引用核查
paper/midterm/     中期报告
scripts/           实验运行、oracle、分析、画图、宏生成
tests/             自动检查
vendor/            未修改的原始评分器、工具定义和原 runner
```

## 实验边界

每个 episode 在独立的 SQLite 资源库中运行，资源库的内容来自原 MedAgentBench FHIR 服务的只读导出。POST 会真正提交到本地资源库并读回验证，但这**不是完整的 FHIR R4 服务，也不是在外部 EHR 上执行**。原 v1 harness 的 POST 只解析 JSON，不写库。两个实验臂使用相同的研究策略和数值边界；证据提示只要求在写入前引用证据，不会拦截医嘱。

上游代码与数据保留原 MIT 声明。扩展代码的许可证见 [LICENSE](LICENSE)。
