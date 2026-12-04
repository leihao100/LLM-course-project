# Research Review Request — final 研究主线 (lite, 1 round)

## DATA BOUNDARY (hard constraint)
Chart data must stay local. You may read ONLY these files:
- docs/final研究主线.md (the plan under review)
- scripts/oracle_grader_flip.py
- chartguard/core.py (fault injection `inject`, task rule `prescribed`, P1 gate `evidence`, independent grader `score`)
- configs/policy.json (P1 numeric bounds)
Do NOT open data/, results/, vendor/, or any snapshot/trace file. Aggregates below were computed locally by the executor.

## Context
Course final project (LLM course), not a top-venue submission. Novelty is explicitly NOT required; goal is a clear, well-measured empirical study with good figures. Compute: 1x RTX 5090 32 GB, local models only (Qwen2.5-Instruct AWQ 7B/14B/32B via vLLM), no paid APIs. Outcomes concern declared benchmark rules, not clinical harm.

Questions from the author:
1. Does the main storyline hold?
2. Holes in the experimental design?
3. Which figures would be most persuasive?

## Executor-verified facts (computed locally, aggregates only)
- `oracle_grader_flip.py` reproduces the table in the plan: 67 order-changing (task x fault) cases, 32 "hidden" / 35 "observable"; original grader passes faithful order on faulted chart 67/67, on clean chart 0/67.
- Medication tasks actually runnable: task5 (Mg) = 30, task9 (K) = 29 → 59, not 60. Applicable runs per model-arm = 266 (Mg 5 conditions x30, K 4 conditions x29), not 270; so 3x2 = 1,596 not 1,620.
- 53 distinct patients across the 59 tasks.
- Clean chart: only 3/59 tasks require an order (Mg 2, K 1). 56/59 clean targets are "no order".
- "Observable" vs "hidden" = P1 gate in core.py `evidence()` with study bounds MG [0.2, 20] mg/dL, K [1, 10]. The 14 Mg decimal_shift values after fault lie in roughly 0.18–0.27 mg/dL; 12 of them are >= 0.2 and therefore labeled "hidden", 2 below 0.2 labeled "observable". policy.json itself says the bounds are unvalidated research assumptions.
- Observable set (35) is 29 K decimal_shift + 6 Mg drop/backdate. Hidden set (32) is 12 Mg decimal_shift + 14 Mg unit_convert + 6 K drop/backdate. I.e., observability is nearly confounded with analyte x fault type.
- Each model-arm is a single temperature-0 run per case.

## Executor's own concerns (please verify or refute, do not just accept)
A. The 67/67 vs 0/67 oracle result is true by construction (faithful order = task rule on faulted chart; original grader compares against task rule on that same chart). Is it a finding or a definitional motivation?
B. The hidden/observable split for Mg decimal_shift hinges on an arbitrary inclusive bound 0.2; Mg ≈0.2 mg/dL is arguably as implausible as K ≈0.4. H3 ("no model can beat oracle on hidden") may be partly an artifact of the bound.
C. H4 (over-abstention on clean) has effectively 3 action-requiring clean cases → untestable as stated; Fig 5 (3 vs 56) is thin.
D. n≈32–35 per stratum per arm; scale/prompt effects on "observable" are dominated by one fault type (K decimal_shift).

Please give: verdict on the storyline; ranked design holes with the minimal fix for each (within 1x5090, course-final scope); a ranked figure plan (keep/cut/replace for Fig 1–5); and any corrected/reframed hypotheses. Be concise.
