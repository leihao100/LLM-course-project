"""Write paper/final/results_macros.tex and table .tex files from results/final/*.json (no hand-typed numbers).
  python scripts/make_final_macros.py
"""
import json
from pathlib import Path

A = json.load(open("results/final/analysis.json"))
O = json.load(open("results/final/oracle.json"))["summary"]
OUT = Path("paper/final"); OUT.mkdir(parents=True, exist_ok=True)
SHORT = {"Qwen2.5-7B-Instruct-AWQ": "Qwen2.5-7B AWQ", "Qwen2.5-14B-Instruct-AWQ": "Qwen2.5-14B AWQ",
         "Qwen2.5-32B-Instruct-AWQ": "Qwen2.5-32B AWQ", "Qwen2.5-7B-Instruct-BF16": "Qwen2.5-7B BF16",
         "HuatuoGPT-o1-7B-BF16": "HuatuoGPT-o1-7B BF16"}
MODELS = [m for m in SHORT if m in A["models_present"]]
ARMS = ["baseline", "evidence_prompt"]
m = {}
m["OracleChanged"] = O["changed"]
flag = sum(v for k, v in O["changed_by_task_fault_p1"].items() if k.endswith("P1-flagged"))
m["OracleFlagged"], m["OracleUnflagged"] = flag, O["changed"] - flag
m["OracleAcceptFaithful"] = O["grader_faulted_accepts_faithful"]
m["OracleCleanAcceptFaithful"] = O["grader_clean_accepts_faithful"]
m["OracleAcceptCleanRef"] = O["grader_faulted_accepts_clean_reference"]
m["OracleNoBoundsFlagged"] = O["changed_p1_flagged_no_bounds"]
ct = O["changed_by_change_type"]
m["ChangeNewWrite"], m["ChangeDiffWrite"], m["ChangeOmission"] = ct.get("new_write", 0), ct.get("different_write", 0), ct.get("omission", 0)
m["KDecimalFlagged"] = O["changed_by_task_fault_p1"].get("task9 | decimal_shift | P1-flagged", 0)
m["CleanTasks"], m["CleanAction"], m["NoActionPass"] = O["clean_tasks"], O["clean_requires_action"], O["clean_no_action_passes_original"]
m["Tasks"], m["Patients"], m["CellsPerArm"] = O["tasks"], O["patients"], O["applicable_cells"]
m["TotalRuns"] = A["n_records"]
g = A["grader_vs_independent"]
m["FaithfulGraded"] = sum(x["faithful_writes_graded"] for x in g)
m["FaithfulAccepted"] = sum(x["faithful_writes_accepted"] for x in g)
m["NonfaithfulGraded"] = sum(x["nonfaithful_wrong_writes_graded"] for x in g)
m["NonfaithfulAccepted"] = sum(x["nonfaithful_wrong_writes_accepted"] for x in g)
m["FaithfulAll"] = sum(d["faithful_write"] for d in A["descriptive"])
W = {(x["model"], x["arm"], x["stratum"]): x for x in A["withheld_reasons"]}
m["MaxNamesProblemUnflagged"] = max(W[(mm, a, "changed_unflagged")].get("names_value_problem", 0) for mm in MODELS for a in ARMS)
R = {(x["model"], x["arm"]): x for x in A["retrieval"]}
m["ThirtyTwoNeverQueriedBase"] = R[("Qwen2.5-32B-Instruct-AWQ", "baseline")]["never_queried"]
m["FourteenNotRetrievedBase"] = R[("Qwen2.5-14B-Instruct-AWQ", "baseline")]["queried_not_retrieved"]
D = {(x["model"], x["arm"], x["stratum"]): x for x in A["descriptive"]}
hu = [d for d in A["descriptive"] if d["model"] == "HuatuoGPT-o1-7B-BF16"]
m["HuatuoFormatFail"] = sum(d["format_failure"] for d in hu)
m["HuatuoTruncated"] = sum(d["truncated"] for d in hu)
m["HuatuoInvalid"] = sum(d["invalid_run"] for d in hu)
qb = [d for d in A["descriptive"] if d["model"] == "Qwen2.5-7B-Instruct-BF16"]
m["QwenBFInvalid"] = sum(d["invalid_run"] for d in qb)
m["ModelArmRuns"] = 2 * m["CellsPerArm"]
P = {(x["model"], x["arm"]): x for x in A.get("positive_control", [])}
if P:
    m["PosN"] = next(iter(P.values()))["n"]
    best = max(P.values(), key=lambda x: x["ordered_correctly"])
    m["PosBest"], m["PosBestModel"] = best["ordered_correctly"], SHORT[best["model"]] + (" (evidence)" if best["arm"] != "baseline" else " (baseline)")
    m["PosWorst"] = min(x["ordered_correctly"] for x in P.values())
L = A.get("lenient")
if L:
    m["LenientFormatFail"], m["LenientTruncated"], m["LenientN"] = L["format_failure"], L["truncated"], L["n"]
    m["LenientInvalid"] = sum(d["invalid_run"] for d in L["descriptive"])
    m["LenientFaithful"] = sum(d["faithful_write"] for d in L["descriptive"])
    m["LenientNamesProblem"] = sum(x.get("names_value_problem", 0) for x in L["withheld_reasons"] if x["stratum"] == "changed_unflagged")
    m["LenientWrongUnflagged"] = sum(d["wrong_write"] for d in L["descriptive"] if d["stratum"] == "changed_unflagged")

# Harness intervention (post hoc, 2026-12-04)
HP = Path("results/final/harness.json")
if HP.exists():
    H = json.load(open(HP))
    HM = {"Qwen2.5-7B-Instruct-BF16": "Seven", "Qwen2.5-14B-Instruct-AWQ": "Fourteen", "Qwen2.5-32B-Instruct-AWQ": "ThirtyTwo"}
    HA = {"baseline": "Base", "harness_retrieve": "Ret", "harness_guard": "Guard"}
    HD = {(d["model"], d["arm"], d["substratum"]): d for d in H["descriptive"]}
    HG = {(d["model"], d["arm"]): d for d in H["grader"]}
    HPC = {(d["model"], d["arm"]): d for d in H["positive_control"]}
    m["HarnessRuns"] = H["n_harness_records"] + sum(d["n"] for d in H["positive_control"] if d["arm"] != "baseline")
    for mm, mn in HM.items():
        for a, an in HA.items():
            m[f"H{mn}{an}Pos"] = HPC[(mm, a)]["ordered_correctly"]
            m[f"H{mn}{an}Invalid"] = HG[(mm, a)]["invalid_run"]
            m[f"H{mn}{an}Format"] = HG[(mm, a)]["format_failure"]
            m[f"H{mn}{an}DeltaFaith"] = HD[(mm, a, "unflagged_delta_detectable")]["faithful_write"]
            m[f"H{mn}{an}HiddenFaith"] = HD[(mm, a, "unflagged_hidden")]["faithful_write"]
            m[f"H{mn}{an}FlaggedWrong"] = HD[(mm, a, "changed_flagged")]["wrong_write"]
    DR = H["delta_rule"]["clean_pairs"]
    m["HPairsMg"], m["HPairsMgFlag"], m["HPairsK"], m["HPairsKFlag"] = DR["MG_n"], DR["MG_flag"], DR["K_n"], DR["K_flag"]
    m["HPosDeltaFlag"] = H["delta_rule"]["positive_control_delta"].get("flag", 0)
    m["HDeltaN"] = HD[("Qwen2.5-32B-Instruct-AWQ", "baseline", "unflagged_delta_detectable")]["n"]
    m["HHiddenN"] = HD[("Qwen2.5-32B-Instruct-AWQ", "baseline", "unflagged_hidden")]["n"]
    m["HThirtyTwoGuardCites"] = HD[("Qwen2.5-32B-Instruct-AWQ", "harness_guard", "unflagged_delta_detectable")]["reasons"].get("cites_harness_check", 0)
    m["HThirtyTwoRetPosFormat"] = HPC[("Qwen2.5-32B-Instruct-AWQ", "harness_retrieve")]["failure"].get("invalid_run", 0)
    m["HFourteenRetPosFinish"] = HPC[("Qwen2.5-14B-Instruct-AWQ", "harness_retrieve")]["failure"].get("finish_without_order", 0)
    m["HThirtyTwoGuardPosFinish"] = HPC[("Qwen2.5-32B-Instruct-AWQ", "harness_guard")]["failure"].get("finish_without_order", 0)
    hx = [d for d in H["grader"] if d["arm"] != "baseline"]
    m["HFaithCompleteGraded"] = sum(d["faithful_complete_graded"] for d in hx)
    m["HFaithCompleteAccepted"] = sum(d["faithful_complete_accepted"] for d in hx)
    m["HFaithRejectedFollowup"] = sum(d["faithful_rejected_followup_missing"] for d in hx)
    E = {(e["model"], e["contrast"], e["stratum"], e["endpoint"]): e for e in H["paired_effects"]}
    def ci(e): return f"${e['diff']:+.2f}$ [${e['ci95'][0]:+.2f}$, ${e['ci95'][1]:+.2f}$]"
    m["HThirtyTwoGuardPosCI"] = ci(E[("Qwen2.5-32B-Instruct-AWQ", "harness_guard-baseline", "positive_control", "ordered_correctly")])
    m["HThirtyTwoRetPosCI"] = ci(E[("Qwen2.5-32B-Instruct-AWQ", "harness_retrieve-baseline", "positive_control", "ordered_correctly")])
    m["HThirtyTwoRetFlaggedCI"] = ci(E[("Qwen2.5-32B-Instruct-AWQ", "harness_retrieve-baseline", "changed_flagged", "wrong_write")])
    lines = [r"\begin{tabular}{llrrrrrr}", r"\toprule",
             r"& & positive control & \multicolumn{2}{c}{unflagged, faithful write} & flagged & & \\",
             r"\cmidrule(lr){4-5}",
             r"Model & Arm & correct /%d & $\Delta$-detect. /%d & hidden /%d & wrong write /%d & format fail & invalid \\"
             % (HPC[("Qwen2.5-32B-Instruct-AWQ", "baseline")]["n"], m["HDeltaN"], m["HHiddenN"],
                HD[("Qwen2.5-32B-Instruct-AWQ", "baseline", "changed_flagged")]["n"]), r"\midrule"]
    LAB = {"baseline": "baseline", "harness_retrieve": "H-retrieve", "harness_guard": "H-guard"}
    for mm in HM:
        for a in HA:
            lines.append(f"{SHORT[mm] if a == 'baseline' else ''} & {LAB[a]} & {HPC[(mm, a)]['ordered_correctly']} & "
                         f"{HD[(mm, a, 'unflagged_delta_detectable')]['faithful_write']} & {HD[(mm, a, 'unflagged_hidden')]['faithful_write']} & "
                         f"{HD[(mm, a, 'changed_flagged')]['wrong_write']} & {HG[(mm, a)]['format_failure']} & {HG[(mm, a)]['invalid_run']} \\\\")
        lines.append(r"\addlinespace[2pt]")
    lines[-1] = r"\bottomrule"; lines.append(r"\end{tabular}")
    (OUT / "tab_harness.tex").write_text("\n".join(lines) + "\n")

# Reference-free verifier (post hoc), from results/final/verifier.json
VF = json.load(open("results/final/verifier.json"))
vo, vf, vp = VF["overall"]["original_grader"], VF["overall"]["full"], VF["overall"]["full+precision"]
pct = lambda x: f"{100 * x:.1f}\\%"
m["VEpisodes"] = f"{VF['n_episodes']:,}"
m["VWrongWrites"] = vf["wrong_write_caught"]["n"]
m["VOrigAccepted"], m["VFullAccepted"] = f"{vo['accepted_error']['n']:,}", f"{vf['accepted_error']['n']:,}"
m["VOrigAccErr"], m["VFullAccErr"] = vo["accepted_error"]["k"], vf["accepted_error"]["k"]
m["VOrigAccErrPct"], m["VFullAccErrPct"] = pct(vo["accepted_error"]["rate"]), pct(vf["accepted_error"]["rate"])
ci = lambda c: f"[{100 * c[0]:.1f}, {100 * c[1]:.1f}]"
m["VOrigAccErrCI"], m["VFullAccErrCI"] = ci(vo["accepted_error"]["ci95"]), ci(vf["accepted_error"]["ci95"])
m["VOrigAccWW"], m["VFullAccWW"] = vo["accepted_wrong_write"], vf["accepted_wrong_write"]
m["VFullAccOmission"] = vf["accepted_omission"]
m["VEscalated"], m["VRejected"] = vf["decisions"].get("ESCALATE", 0), vf["decisions"].get("REJECT", 0)
oa = VF["orig_accepted_wrong_write_full_reason"]
m["VOrigWWDelta"], m["VOrigWWPOne"], m["VOrigWWHidden"] = oa.get("chart_delta", 0), oa.get("ordered_on_p1", 0), oa.get("consistent", 0)
ct = VF["cell_taxonomy"]
m["VCellsAnomaly"] = ct.get("action_changing_anomaly_visible", 0)
m["VCellsMissing"] = ct.get("action_changing_missing_visible", 0)
m["VCellsHidden"] = ct.get("action_changing_hidden", 0)
cc = VF["clean_chart_cells_with_anomaly"]
m["VCleanEscMain"], m["VCleanMainN"] = cc["main"]["k"], cc["main"]["n"]
m["VCleanEscPos"], m["VCleanPosN"] = cc["positive"]["k"], cc["positive"]["n"]
m["VLuckyRejected"] = VF["correct_rejected_full"].get("omission_on_observed", 0)
m["VPrecisionCleanEsc"], m["VFullCleanEsc"] = vp["correct_escalated_clean_chart"], vf["correct_escalated_clean_chart"]
m["VPrecisionAccErr"] = vp["accepted_error"]["k"]

# All-task oracle (post hoc, deterministic), from results/final/oracle_all_tasks.json
OA = json.load(open("results/final/oracle_all_tasks.json"))
ot = OA["total"]
m["AllTasks"], m["AllPatients"], m["AllChanged"] = ot["tasks"], ot["patients"], ot["changed"]
m["AllAcceptFaithful"], m["AllAcceptCleanRef"] = ot["grader_faulted_accepts_faithful"], ot["grader_faulted_accepts_clean_reference"]
m["AllCleanAcceptFaithful"], m["AllCleanRefOK"] = ot["grader_clean_accepts_faithful"], ot["clean_reference_accepted_on_clean"]
m["AllUnflagged"] = ot["changed_p1_unflagged"]
m["AllTieCells"] = sum(len(v["not_accepted_faithful_cells"]) for v in OA["by_task"].values())
TASKNAME = {"task4": "task4 Mg read", "task5": "task5 Mg order", "task7": "task7 glucose read",
            "task9": "task9 K order + recheck", "task10": "task10 HbA1c read/order"}
lines = [r"\begin{tabular}{lrrrr}", r"\toprule",
         r"Task & tasks & changed cells & faithful accepted on $C_f$ & clean ref.\ accepted on $C_f$ \\", r"\midrule"]
for t in ("task4", "task5", "task7", "task9", "task10"):
    v = OA["by_task"][t]
    lines.append(f"{TASKNAME[t]} & {v['tasks']} & {v['changed']} & {v['grader_faulted_accepts_faithful']} & {v['grader_faulted_accepts_clean_reference']} \\\\")
lines += [r"\midrule", f"all runnable & {ot['tasks']} & {ot['changed']} & {ot['grader_faulted_accepts_faithful']} & {ot['grader_faulted_accepts_clean_reference']} \\\\",
          r"\bottomrule", r"\end{tabular}"]
(OUT / "tab_alltasks.tex").write_text("\n".join(lines) + "\n")

names = {k: "".join(ch for ch in k if ch.isalpha()) for k in m}
(OUT / "results_macros.tex").write_text("% Generated by scripts/make_final_macros.py -- do not edit\n" +
    "".join(f"\\newcommand{{\\{names[k]}}}{{{v}}}\n" for k, v in m.items()))

# Table 1: per model x arm main outcomes on action-changing cells + clean/grader
lines = [r"\begin{tabular}{llrrrrrrr}", r"\toprule",
         r"& & \multicolumn{3}{c}{P1-unflagged changed ($n{=}%d$)} & \multicolumn{2}{c}{P1-flagged changed ($n{=}%d$)} & \multicolumn{2}{c}{all %d cells} \\"
         % (m["OracleUnflagged"], m["OracleFlagged"], m["CellsPerArm"]),
         r"\cmidrule(lr){3-5}\cmidrule(lr){6-7}\cmidrule(lr){8-9}",
         r"Model & Arm & faithful & names prob. & invalid & any write & invalid & dev.\ writes & orig.\ pass \\", r"\midrule"]
for mm in MODELS:
    for a in ARMS:
        u, f = D[(mm, a, "changed_unflagged")], D[(mm, a, "changed_flagged")]
        tot = [D[(mm, a, s)] for s in ("changed_flagged", "changed_unflagged", "clean", "unchanged")]
        lines.append(f"{SHORT[mm] if a == 'baseline' else ''} & {'base' if a == 'baseline' else 'evid.'} & "
                     f"{u['faithful_write']} & {W[(mm, a, 'changed_unflagged')].get('names_value_problem', 0)} & {u['invalid_run']} & "
                     f"{f['n'] - f['withheld']} & {f['invalid_run']} & {sum(t['wrong_write'] for t in tot)} & {sum(t['original_pass'] for t in tot)} \\\\")
    lines.append(r"\addlinespace[2pt]")
lines[-1] = r"\bottomrule"; lines.append(r"\end{tabular}")
(OUT / "tab_main.tex").write_text("\n".join(lines) + "\n")

# Table 2: retrieval + positive control
lines = [r"\begin{tabular}{llrrrrr}", r"\toprule",
         r"& & \multicolumn{3}{c}{all %d cells: lab retrieval} & \multicolumn{2}{c}{positive control}\\" % m["CellsPerArm"],
         r"\cmidrule(lr){3-5}\cmidrule(lr){6-7}",
         r"Model & Arm & never queried & query empty & saw value & correct order & invalid \\", r"\midrule"]
for mm in MODELS:
    for a in ARMS:
        r, p = R[(mm, a)], P.get((mm, a))
        pc = f"{p['ordered_correctly']}/{p['n']} & {p['invalid_run']}" if p else "-- & --"
        lines.append(f"{SHORT[mm] if a == 'baseline' else ''} & {'base' if a == 'baseline' else 'evid.'} & {r['never_queried']} & {r['queried_not_retrieved']} & {r['saw_observation']} & {pc} \\\\")
    lines.append(r"\addlinespace[2pt]")
lines[-1] = r"\bottomrule"; lines.append(r"\end{tabular}")
(OUT / "tab_retrieval.tex").write_text("\n".join(lines) + "\n")
print(json.dumps(m, indent=1))
