"""Fig 8: reference-free verifier. uv run --with numpy --with matplotlib python scripts/plot_verifier.py"""
import json, sys
sys.path.insert(0, "scripts")
import plot_final as PF
import matplotlib.pyplot as plt

V = json.load(open("results/final/verifier.json"))
CATS = [("action_changing_anomaly_visible", "fault visible in chart", PF.C[0]),
        ("action_changing_missing_visible", "fault looks like missing data", PF.C[3]),
        ("action_changing_hidden", "fault hidden", PF.MUTED)]
rows = [("Original grader", "original_grader", "accepted_ww_by_category"),
        ("Reference-free verifier", "full", "accepted_ww_by_category"),
        ("Original grader", "original_grader", "accepted_omission_by_category"),
        ("Reference-free verifier", "full", "accepted_omission_by_category")]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 2.1), gridspec_kw={"width_ratios": [1.5, 1]})
ys = [3.6, 2.8, 1.2, 0.4]
for y, (lab, v, key) in zip(ys, rows):
    left = 0
    for c, _, col in CATS:
        k = V["overall"][v][key].get(c, 0)
        if k:
            a1.barh(y, k, 0.6, left=left, color=col, edgecolor="white", linewidth=1)
            a1.text(left + k / 2, y, str(k), ha="center", va="center", fontsize=6.5, color="white")
        left += k
    a1.text(left + 1, y, f"{left}", va="center", fontsize=7, color=PF.INK)
a1.set_yticks(ys, [r[0] for r in rows], fontsize=7)
a1.text(-0.01, 3.2, "wrong writes\naccepted", transform=a1.get_yaxis_transform(), ha="right", va="center", fontsize=7, fontweight="bold")
a1.text(-0.01, 0.8, "omissions\naccepted", transform=a1.get_yaxis_transform(), ha="right", va="center", fontsize=7, fontweight="bold")
a1.tick_params(axis="y", pad=58)
a1.set_xlabel(f"errors among accepted episodes (of {V['n_episodes']:,} medication episodes)")
a1.set_title("What each grader lets through, by the kind of cell it happened in", fontsize=7.5, loc="left")
left = 0
ct = V["cell_taxonomy"]
for c, lab, col in CATS:
    k = ct.get(c, 0)
    a2.barh(0, k, 0.5, left=left, color=col, edgecolor="white", linewidth=1, label=lab)
    a2.text(left + k / 2, 0, str(k), ha="center", va="center", fontsize=7, color="white")
    left += k
a2.set_yticks([]); a2.set_xlim(0, left); a2.set_ylim(-0.6, 0.9)
a2.set_xlabel(f"action-changing task-fault cells (n = {left})")
a2.set_title("Ceiling: what a chart-only check could ever see", fontsize=7.5, loc="left")
a2.legend(loc="upper center", ncol=1, fontsize=6.5, frameon=False, bbox_to_anchor=(0.5, 1.02))
a2.spines["left"].set_visible(False)
fig.tight_layout()
PF.save(fig, "fig8_verifier")
