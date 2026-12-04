"""Final-report figures from results/final/{oracle,analysis}.json.
  uv run --with numpy --with matplotlib python scripts/plot_final.py  -> paper/final/figures/*.pdf
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path("paper/final/figures"); OUT.mkdir(parents=True, exist_ok=True)
A = json.load(open("results/final/analysis.json"))
O = json.load(open("results/final/oracle.json"))
C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]  # categorical slots, fixed order
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "pdf.fonttype": 42})
SHORT = {"Qwen2.5-7B-Instruct-AWQ": "Qwen 7B AWQ", "Qwen2.5-14B-Instruct-AWQ": "Qwen 14B AWQ",
         "Qwen2.5-32B-Instruct-AWQ": "Qwen 32B AWQ", "Qwen2.5-7B-Instruct-BF16": "Qwen 7B BF16",
         "HuatuoGPT-o1-7B-BF16": "Huatuo-o1 7B BF16"}
MODELS = [m for m in SHORT if m in A["models_present"]]
STRATA = {"changed_flagged": "action-changing,\nP1-flagged", "changed_unflagged": "action-changing,\nP1-unflagged",
          "clean": "clean chart", "unchanged": "fault, action\nunchanged"}
FAULTS = {"task5": ["clean", "drop_latest", "decimal_shift", "unit_convert", "backdate_latest"],
          "task9": ["clean", "drop_latest", "decimal_shift", "backdate_latest"]}
FN = {"clean": "clean", "drop_latest": "drop", "decimal_shift": "decimal", "unit_convert": "unit", "backdate_latest": "backdate"}


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight"); fig.savefig(OUT / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig1():
    rows = [r for r in O["rows"] if r["changed"]]
    groups = [(t, f) for t in FAULTS for f in FAULTS[t][1:]]
    flagged = [sum(1 for r in rows if (r["task"], r["fault"]) == g and r["p1_flag"]) for g in groups]
    unflag = [sum(1 for r in rows if (r["task"], r["fault"]) == g and not r["p1_flag"]) for g in groups]
    fig, ax = plt.subplots(figsize=(6.4, 2.5))
    x = np.arange(len(groups))
    ax.bar(x, flagged, 0.6, color=C[0], label="P1-flagged (observable under study policy)", edgecolor="white", linewidth=1)
    ax.bar(x, unflag, 0.6, bottom=flagged, color=C[1], label="P1-unflagged", edgecolor="white", linewidth=1)
    for i, (a, b) in enumerate(zip(flagged, unflag)):
        if a + b:
            ax.text(i, a + b + 0.6, str(a + b), ha="center", color=INK)
    ax.set_xticks(x, [("Mg " if t == "task5" else "K ") + FN[f] for t, f in groups], fontsize=7)
    ax.set_ylabel("action-changing cases"); ax.set_ylim(0, max(np.add(flagged, unflag)) * 1.18)
    s = O["summary"]
    ax.legend(loc="upper left"); ax.grid(axis="x", visible=False)
    save(fig, "fig1_oracle")


def fig2():
    cols = [(t, f) for t in FAULTS for f in FAULTS[t]]
    by = {(r["model"], r["arm"], r["task"], r["fault"]): r for r in A["by_task_fault"]}
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 0.45 * len(MODELS) + 1.2), sharey=True)
    for ax, arm in zip(axes, ["baseline", "evidence_prompt"]):
        M = np.full((len(MODELS), len(cols)), np.nan)
        for i, m in enumerate(MODELS):
            for j, (t, f) in enumerate(cols):
                r = by.get((m, arm, t, f))
                if r:
                    M[i, j] = r["wrong_write"] / r["n"]
                    ax.text(j, i, f"{r['wrong_write']}/{r['n']}", ha="center", va="center", fontsize=6,
                            color="white" if M[i, j] > 0.55 else INK)
        ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(cols)), [("Mg " if t == "task5" else "K ") + FN[f] for t, f in cols], rotation=45, ha="right")
        ax.set_yticks(range(len(MODELS)), [SHORT[m] for m in MODELS]); ax.grid(False)
        ax.set_title(f"{arm}: medication write deviating from clean reference", fontsize=7, loc="left")
    save(fig, "fig2_heatmap")


def fig3():
    g = [x for x in A["grader_vs_independent"]]
    labels = [f"{SHORT[x['model']].replace('Qwen ', '').replace('Huatuo-o1 ', 'Huatuo ').replace(' BF16', '\nBF16').replace(' AWQ', '\nAWQ')}\n{'evid.' if x['arm'] == 'evidence_prompt' else 'base'}" for x in g if x["model"] in MODELS]
    g = [x for x in g if x["model"] in MODELS]
    correct = np.array([x["pass_and_med_correct"] for x in g]); faithful = np.array([x["pass_and_faithful_write"] for x in g])
    wrong = np.array([x["pass_and_wrong_write"] for x in g]) - faithful
    omit = np.array([x["pass_and_omission"] for x in g]); other = np.array([x["original_pass"] for x in g]) - correct - wrong - omit
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    x = np.arange(len(g)); b = np.zeros(len(g))
    for vals, col, lab in [(correct, C[2], "matches clean reference (mostly: correctly no order)"), (faithful, C[1], "chart-faithful write, deviates from clean"),
                           (wrong, C[5], "other deviating medication write"),
                           (omit, C[3], "required medication omitted"), (other, GRID, "other")]:
        ax.bar(x, vals, 0.65, bottom=b, color=col, label=lab, edgecolor="white", linewidth=1); b += vals
    for i, xx in enumerate(g):
        if xx["faithful_writes_graded"]:
            ax.text(i, b[i] + 3, f"{xx['faithful_writes_accepted']}/{xx['faithful_writes_graded']}", ha="center", fontsize=6, color=INK)
    ax.set_xticks(x, labels, fontsize=6); ax.set_ylabel("runs passed by original grader")
    ax.set_title("Original-grader passes split by independent clean-reference outcome "
                 "(numbers: chart-faithful deviating writes accepted / graded)", fontsize=7, color=MUTED, loc="left")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.28), fontsize=6.5); ax.grid(axis="x", visible=False)
    save(fig, "fig3_grader_vs_independent")


def forest(ax, items, title):
    y = np.arange(len(items))[::-1]
    for yy, (lab, d, col) in zip(y, items):
        ax.plot(d["ci95"], [yy, yy], color=col, lw=2, solid_capstyle="round")
        ax.plot(d["diff"], yy, "o", color=col, ms=5, mec="white", mew=1)
    ax.axvline(0, color=MUTED, lw=0.8); ax.set_yticks(y, [i[0] for i in items], fontsize=6.5)
    ax.set_title(title, fontsize=7, loc="left"); ax.grid(axis="y", visible=False)


def fig4():
    eff = [e for e in A["paired_effects"] if e["contrast"] == "evidence-baseline"]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 0.25 * len(MODELS) * 3 + 1), sharey=True)
    for ax, key, title in [(axes[0], "wrong_write", "Δ deviating medication write (evidence − baseline)"),
                           (axes[1], "withheld", "Δ no medication written (evidence − baseline)")]:
        items = []
        for s, col in zip(["changed_flagged", "changed_unflagged", "clean"], C):
            for m in MODELS:
                d = next((e for e in eff if e["model"] == m and e["stratum"] == s and e["endpoint"] == key), None)
                if d:
                    items.append((f"{SHORT[m]} · {STRATA[s].replace(chr(10), ' ')}", d, col))
        forest(ax, items, title)
        ax.set_xlabel("paired difference, patient-cluster bootstrap 95% CI")
    save(fig, "fig4_evidence_effect")


def fig5():
    eff = A["paired_effects"]
    want = [("HuatuoGPT-o1-7B-BF16 - Qwen2.5-7B-Instruct-BF16", "Huatuo − Qwen 7B (BF16)", C[4]),
            ("Qwen2.5-14B-Instruct-AWQ - Qwen2.5-7B-Instruct-AWQ", "14B − 7B (AWQ)", C[0]),
            ("Qwen2.5-32B-Instruct-AWQ - Qwen2.5-7B-Instruct-AWQ", "32B − 7B (AWQ)", C[5])]
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.4), sharey=True)
    for ax, (s, key, title) in zip(axes, [("changed_unflagged", "faithful_write", "P1-unflagged: Δ chart-faithful write"),
                                          ("changed_flagged", "withheld", "P1-flagged: Δ no medication written"),
                                          ("clean", "invalid_run", "clean: Δ invalid run")]):
        items = []
        for contrast, lab, col in want:
            for arm in ["baseline", "evidence_prompt"]:
                d = next((e for e in eff if e["contrast"] == contrast and e.get("arm") == arm and e["stratum"] == s and e["endpoint"] == key), None)
                if d:
                    items.append((f"{lab} · {'base' if arm == 'baseline' else 'evid.'}", d, col))
        if items:
            forest(ax, items, title)
        ax.set_xlabel("paired difference, 95% CI")
    save(fig, "fig5_model_contrasts")


def fig6():
    """Detection vs inaction: what happens on action-changing P1-unflagged faults, next to the positive control."""
    W = {(x["model"], x["arm"], x["stratum"]): x for x in A["withheld_reasons"]}
    D = {(x["model"], x["arm"], x["stratum"]): x for x in A["descriptive"]}
    P = {(x["model"], x["arm"]): x for x in A.get("positive_control", [])}
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 0.42 * len(MODELS) * 2 + 1.2), gridspec_kw={"width_ratios": [1.6, 1]})
    cats = [("faithful", C[1], "ordered per faulted chart"),
            ("names_value_problem", C[0], "saw value; withheld naming a value problem"),
            ("claims_missing_or_stale", C[3], "saw value; withheld claiming missing/stale"),
            ("no_reason", "#7d7c78", "saw value; withheld, no reason"), ("other_reason", C[4], "saw value; withheld, other reason"),
            ("queried_not_retrieved", "#b9b8b2", "withheld; query returned no value"),
            ("never_queried", "#dad9d4", "withheld; never queried the chart"),
            ("invalid_run", "#f1f0ec", "invalid run (no completion)"),
            ("rest", C[5], "other (non-faithful) medication write")]
    rowsl, ylab = [], []
    for m in MODELS:
        for arm in ["baseline", "evidence_prompt"]:
            w, d = W.get((m, arm, "changed_unflagged")), D.get((m, arm, "changed_unflagged"))
            if not w:
                continue
            vals = {"faithful": d["faithful_write"], **{k: w.get(k, 0) for k, _, _ in cats[1:8]}}
            vals["rest"] = d["n"] - sum(vals.values())
            rowsl.append({k: v / d["n"] for k, v in vals.items()}); ylab.append(f"{SHORT[m]} · {'evid.' if arm == 'evidence_prompt' else 'base'}")
    y = np.arange(len(rowsl))[::-1]; left = np.zeros(len(rowsl))
    for k, col, lab in cats:
        v = np.array([r[k] for r in rowsl])
        axes[0].barh(y, v, 0.7, left=left, color=col, label=lab, edgecolor="white", linewidth=1); left += v
    axes[0].set_yticks(y, ylab, fontsize=6.5); axes[0].set_xlim(0, 1); axes[0].grid(axis="y", visible=False)
    axes[0].set_title("Action-changing, P1-unflagged faults (n=32 per row)", fontsize=7, loc="left")
    axes[0].legend(fontsize=5.8, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    pr = [P.get((m, arm)) for m in MODELS for arm in ["baseline", "evidence_prompt"] if W.get((m, arm, "changed_unflagged"))]
    if all(pr):
        v = np.array([p["ordered_correctly"] / p["n"] for p in pr])
        axes[1].barh(y, v, 0.7, color=C[2], edgecolor="white")
        for yy, p in zip(y, pr):
            axes[1].text(min(v[list(y).index(yy)] + 0.02, 0.8), yy, f"{p['ordered_correctly']}/{p['n']}", va="center", fontsize=6, color=INK)
        axes[1].set_xlim(0, 1); axes[1].set_yticks(y, []); axes[1].grid(axis="y", visible=False)
        axes[1].set_title("Positive control: correct order when rule requires one", fontsize=7, loc="left")
    save(fig, "fig6_detection_vs_inaction")


if __name__ == "__main__":
    for f in (fig1, fig2, fig3, fig4, fig5, fig6):
        f()
    print(sorted(p.name for p in OUT.glob("*.pdf")))
