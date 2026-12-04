# Citation Audit Report

**Date**: 2026-12-04 · **Bibliography**: inline `thebibliography` in `final_report.tex` · **Cited entries**: 9 (no uncited entries)
**Reviewer**: Codex MCP, gpt-6-astra (requested), xhigh, fresh thread, web lookups · Trace: `.aris/traces/citation-audit/2026-12-04_run01/`

## Summary
| Verdict | Count |
|---|---|
| KEEP | 8 |
| FIX | 0 |
| REPLACE | 1 (jiang2025, one use) |
| REMOVE | 0 |

Overall verdict: **FAIL / wrong_context**, by the skill's decision table (any REPLACE). In substance: every reference exists and is correctly attributed; one sentence overstates what the MedAgentBench paper itself documents.

## Priority fixes

### jiang2025 — title (metadata)
- Journal (NEJM AI) title is "MedAgentBench: A Virtual EHR Environment to Benchmark Medical LLM Agents"; "Realistic" is the arXiv title.
- ACTION: drop "realistic" from the title (optionally add 2(9):AIdbp2500144).

### jiang2025 — context at final_report.tex:27 (WEAK)
- Sentence: "MedAgentBench grades an episode by recomputing the expected action from the same FHIR server the agent queried."
- The paper describes graders and reference solutions but does not state this implementation detail. It is true of the released grader (`refsol.py` issues GET requests to the FHIR server, e.g. `vendor/refsol_original.py:110-112`), which the midterm audited.
- ACTION: attribute the mechanism to the released grader source (benchmark repo commit 9926011 / refsol.py), keep `jiang2025` for the benchmark itself.

## Optional updates (not errors)
- mo2026: add DOI 10.18653/v1/2026.findings-acl.1847, pp. 37053–37081.
- kirichenko2025: published at NeurIPS 2025 Datasets & Benchmarks.
- qwen2025: year 2025 corresponds to arXiv v2.
- chen2024huatuo: ACL Findings 2025 version has a different title and drops one author; keep preprint citation as is.
- kwon2023vllm: SOSP 2023 pp. 611–626, DOI 10.1145/3600006.3613165.
- mantravadi2026: formal venue could not be verified; author-page citation is fine.

## All-clean entries
weiskopf2013, mantravadi2026, qiao2026, mo2026, kirichenko2025, qwen2025, chen2024huatuo, kwon2023vllm.

HTML render skipped (ARIS lite defaults; avoids an extra Codex review round).

## Applied fixes (user-approved, 2026-12-04)
- jiang2025 title corrected; line 27 now attributes the recompute-from-FHIR mechanism to the released grader source. Recompiled with no undefined citations. After these fixes all 9 entries are KEEP.
