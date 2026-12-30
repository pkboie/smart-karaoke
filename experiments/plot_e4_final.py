"""E4 最終比較圖（簡報用）：overall 目標的每首歌平均 Spearman ρ。

讀 train.py 產生的正式結果（不重新訓練）：
- experiments/results/e4_e4_v4_overall.csv      v4：10 個特徵
- experiments/results/e4_e4_v4_vib_overall.csv  v4 + 4–8 Hz 顫音：14 個特徵（最終版）

用法：python experiments/plot_e4_final.py
輸出：experiments/results/e4_final_overall_rho.png
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

RESULTS = Path(__file__).resolve().parent / "results"
OUT = RESULTS / "e4_final_overall_rho.png"

TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
GRAY, ORANGE, BLUE = "#9c9c9c", "#f47230", "#257de0"


def load(name):
    df = pd.read_csv(RESULTS / name, encoding="utf-8-sig").set_index("model")
    return df


def main():
    v4, vib = load("e4_e4_v4_overall.csv"), load("e4_e4_v4_vib_overall.csv")
    base = vib.loc["Baseline (Pitch-only)"]
    assert abs(base["per_song_rho"] - v4.loc["Baseline (Pitch-only)", "per_song_rho"]) < 1e-9

    # (x 位置, 資料列, 顏色)
    bars = [
        (0.0, base, GRAY),
        (1.4, v4.loc["Ridge"], ORANGE), (1.8, vib.loc["Ridge"], BLUE),
        (3.2, v4.loc["RandomForest"], ORANGE), (3.6, vib.loc["RandomForest"], BLUE),
    ]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12})
    fig, ax = plt.subplots(figsize=(10, 5.8), dpi=200)
    width = 0.36
    for x, row, color in bars:
        rho, lo, hi = row["per_song_rho"], row["per_song_ci_low"], row["per_song_ci_high"]
        ax.bar(x, rho, width, color=color, zorder=2)
        ax.errorbar(x, rho, yerr=[[rho - lo], [hi - rho]], fmt="none",
                    ecolor=TEXT, elinewidth=1.2, capsize=4, zorder=3)
        bold = color == BLUE and x > 3
        ax.text(x, hi + 0.025, f"{rho:.2f}", ha="center", va="bottom", color=TEXT,
                fontsize=13 if bold else 11.5, fontweight="bold" if bold else "normal")

    ax.set_xticks([0.0, 1.6, 3.4])
    ax.set_xticklabels(["Baseline\n(pitch-only Ridge)", "Ridge", "Random Forest"], color=TEXT)
    ax.set_xlim(-0.5, 4.1)
    ax.set_ylim(-0.15, 1.0)
    ax.set_ylabel("Mean per-song Spearman ρ", color=MUTED)
    ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.tick_params(colors=MUTED, length=0)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)

    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (GRAY, ORANGE, BLUE)]
    ax.legend(handles, ["Baseline: 1 pitch feature",
                        "10 features (pitch, rhythm, contour, expression)",
                        "14 features = 10 + 4–8 Hz vibrato  (final)"],
              loc="upper left", frameon=False, fontsize=10.5, labelcolor=TEXT)

    fig.suptitle("Adding 4–8 Hz vibrato features: per-song ρ 0.32 → 0.68 (Random Forest)",
                 x=0.07, ha="left", fontsize=15, fontweight="bold", color=TEXT)
    ax.set_title("E4 · overall score vs. human judges · Acapella, 132 recordings (6 songs × 22 singers) · "
                 "leave-one-song-out\nError bars: 95% stratified bootstrap CI (singers resampled within each song)",
                 loc="left", fontsize=9.5, color=MUTED, pad=10)
    fig.text(0.07, 0.015,
             "ρ is computed within each song, then averaged over the 6 songs. Mean-prediction baseline is undefined per song "
             "(constant prediction).\nBest model picked on the same LOSO run → slightly optimistic.",
             fontsize=8.5, color=MUTED)
    fig.subplots_adjust(left=0.07, right=0.98, top=0.82, bottom=0.19)
    fig.savefig(OUT, facecolor="white")
    print(f"已輸出：{OUT}")


if __name__ == "__main__":
    main()
