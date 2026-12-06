Clinical Chart Safety -- final report

Main file: final_report.tex  (NeurIPS 2024 preprint style, unchanged)
Generated inputs (do not edit by hand):
  results_macros.tex, tab_main.tex, tab_retrieval.tex, tab_harness.tex, tab_alltasks.tex  <- scripts/make_final_macros.py
  figures/fig1-6                                       <- scripts/plot_final.py
  figures/fig7_harness                                 <- scripts/plot_harness.py
  figures/fig8_verifier                                <- scripts/plot_verifier.py
Upstream data: results/final/oracle.json (scripts/oracle_final.py),
               results/final/analysis.json, cells.csv (scripts/analyze_final.py)

Rebuild everything from saved run records (project root):
  python scripts/oracle_final.py
  uv run --with numpy python scripts/analyze_final.py
  uv run --with numpy --with matplotlib python scripts/plot_final.py
  uv run --with numpy python scripts/analyze_harness.py      # -> results/final/harness.json
  uv run --with numpy --with matplotlib python scripts/plot_harness.py
  uv run --with numpy python scripts/analyze_verifier.py     # -> results/final/verifier.json (no new inference)
  uv run --with numpy --with matplotlib python scripts/plot_verifier.py
  python scripts/make_final_macros.py
  cd paper/final && latexmk -pdf final_report.tex

Team-member contributions are intentionally omitted (as in the midterm); add
confirmed information before submission and recheck any page limit.
Citations audited 2026-12-04 (/citation-audit): all 9 exist; jiang2025 title and line-27
attribution fixed. See CITATION_AUDIT.md.

Harness study (post hoc, 2026-12-04): configs/final-harness-2026-12-04.json and
configs/final-harness-positive-2026-12-04.json; runs via scripts/run_harness_all.sh
(results/final/runs-harness, runs-harness-positive). Baseline arm is reused from the main grid.

Reference-free verifier (post hoc, 2026-12-04): chartguard/verifier.py, rules frozen in
configs/verifier-2026-12-04.json before scoring. Scores existing run records only; the
verifier reads the faulted chart and the episode, never the clean chart or labels.

All-task oracle (post hoc, 2026-12-05, deterministic, no LLM): python scripts/oracle_all_tasks.py
-> results/final/oracle_all_tasks.json (Table 1). Run before make_final_macros.py.
