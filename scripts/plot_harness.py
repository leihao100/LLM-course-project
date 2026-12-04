"""Fig 7: harness intervention. uv run --with numpy --with matplotlib python scripts/plot_harness.py"""
import json, sys
import numpy as np
sys.path.insert(0, "scripts")
import plot_final as PF  # reuses palette/rcParams/save (module only defines functions at import)
import matplotlib.pyplot as plt

H = json.load(open("results/final/harness.json"))
MODELS = ["Qwen2.5-7B-Instruct-BF16", "Qwen2.5-14B-Instruct-AWQ", "Qwen2.5-32B-Instruct-AWQ"]
ARMS = [("baseline", "baseline"), ("harness_retrieve", "H-retrieve"), ("harness_guard", "H-guard")]
COL = [PF.MUTED, PF.C[0], PF.C[1]]
D = {(d["model"], d["arm"], d["substratum"]): d for d in H["descriptive"]}
P = {(d["model"], d["arm"]): d for d in H["positive_control"]}
G = {(d["model"], d["arm"]): d for d in H["grader"]}

panels = [
    ("Positive control: correct order", lambda m, a: (P[(m, a)]["ordered_correctly"], P[(m, a)]["n"])),
    ("Unflagged, delta-detectable:\nchart-faithful write", lambda m, a: (D[(m, a, "unflagged_delta_detectable")]["faithful_write"], D[(m, a, "unflagged_delta_detectable")]["n"])),
    ("Unflagged, hidden:\nchart-faithful write", lambda m, a: (D[(m, a, "unflagged_hidden")]["faithful_write"], D[(m, a, "unflagged_hidden")]["n"])),
    ("Invalid runs, all 266 cells\n(format failure or no completion)", lambda m, a: (G[(m, a)]["invalid_run"], 266)),
]
fig, axes = plt.subplots(1, 4, figsize=(10, 2.6))
x = np.arange(len(MODELS)); w = 0.26
for ax, (title, fn) in zip(axes, panels):
    for i, ((a, lab), c) in enumerate(zip(ARMS, COL)):
        vals = [fn(m, a) for m in MODELS]
        rate = [k / n if n else 0 for k, n in vals]
        bars = ax.bar(x + (i - 1) * w, rate, w * 0.92, color=c, label=lab)
        for b, (k, n) in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.02, f"{k}/{n}" if n else "–",
                    ha="center", va="bottom", fontsize=5.5, color=PF.INK, rotation=90)
    ax.set_xticks(x, [PF.SHORT[m].replace("Qwen ", "") for m in MODELS])
    ax.set_ylim(0, 1.3); ax.set_yticks([0, .25, .5, .75, 1]); ax.set_title(title, fontsize=7.5)
axes[0].set_ylabel("fraction of runs")
axes[0].legend(loc="upper left", fontsize=6.5, ncol=1)
fig.tight_layout()
PF.save(fig, "fig7_harness")
