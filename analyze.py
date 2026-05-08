import os

import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BG, TXT, GRID = "#FAF7F2", "#2C2016", "#D4C4B0"
COLORS = {"A": "#8B6F47", "B": "#4A3728", "C": "#2C5F2D", "D": "#A0522D"}
plt.rcParams.update({
    "font.family": "serif", "font.size": 11,
    "axes.facecolor": BG, "figure.facecolor": BG,
    "text.color": TXT, "axes.labelcolor": TXT,
    "xtick.color": TXT, "ytick.color": TXT,
    "axes.edgecolor": GRID, "grid.color": GRID, "grid.alpha": .5,
})


def main():
    if not os.path.exists("data/simulation_results.csv"):
        print("No data. Run: python run_simulation.py")
        return
    df = pd.read_csv("data/simulation_results.csv")
    print(f"Loaded {len(df)} rows\n")
    for co in sorted(df["company"].unique()):
        s = df[df["company"] == co]
        print(f"  {co}: Acc={s['both_correct'].mean()*100:.1f}% Cost=${s['total_cost'].mean():.2f} Cascade={s['cascaded'].mean()*100:.1f}%")

    cos = sorted(df["company"].unique())
    if "B" in cos and "A" in cos:
        b, a = df[df["company"] == "B"], df[df["company"] == "A"]
        t, p = stats.ttest_ind(b["both_correct"], a["both_correct"])
        print(f"\n  B vs A accuracy: t={t:.2f} p={p:.6f} {'***' if p<.001 else 'n.s.'}")
    if "B" in cos and "D" in cos:
        b, d = df[df["company"] == "B"], df[df["company"] == "D"]
        t, p = stats.ttest_ind(b["both_correct"], d["both_correct"])
        print(f"  B vs D accuracy: t={t:.2f} p={p:.6f} {'***' if p<.001 else 'n.s.'}")

    os.makedirs("data/charts", exist_ok=True)
    plots = [
        ("both_correct", "Accuracy (%)", "Classification Accuracy", "accuracy.png", True, False),
        ("total_cost", "Cost (USD)", "Cost per Order", "cost.png", False, True),
        ("cascaded", "Rate (%)", "Cascading Error Rate", "cascade.png", True, False),
    ]
    for metric, ylabel, title, fname, pct, dollar in plots:
        means = [df[df["company"] == c][metric].mean() * (100 if pct else 1) for c in cos]
        sems = [df[df["company"] == c][metric].sem() * (100 if pct else 1) for c in cos]
        fig, ax = plt.subplots(figsize=(max(6, len(cos) * 1.5), 4.5))
        bars = ax.bar(range(len(cos)), means, yerr=sems, capsize=4,
                      color=[COLORS.get(c.split()[0], "#666") for c in cos],
                      width=.55, error_kw={"elinewidth": 1, "color": TXT})
        for bar, m in zip(bars, means):
            lbl = f"{m:.1f}%" if pct else f"${m:.2f}" if dollar else f"{m:.2f}"
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max(sems) * .4,
                    lbl, ha="center", va="bottom", fontsize=10, fontweight="bold")
        ax.set_xticks(range(len(cos)))
        ax.set_xticklabels(cos, fontsize=10)
        ax.set_ylabel(ylabel)
        ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
        ax.grid(axis="y", lw=.5)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        plt.tight_layout()
        plt.savefig(f"data/charts/{fname}", dpi=200, bbox_inches="tight", facecolor=BG)
        plt.close()
        print(f"  Chart: data/charts/{fname}")
    print("\nDone.")


if __name__ == "__main__":
    main()
