"""Voicing 實驗的三張簡報圖（英文，沿用 plot_e1.py 的配色與字色）。

用法：python experiments/voicing/plot.py
輸入：experiments/results/voicing/ 的 thr_summary_causal.csv、compare_training.csv、
      importance_causal.csv、e1_link_summary.csv
輸出：同一資料夾的 voicing_snr.png、voicing_importance.png、voicing_e1_rpa.png
      加 --slides：簡報版 *_slide.png（無圖內標題與註腳、字放大）
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "experiments" / "results" / "voicing"
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
# 配色已用 dataviz validate_palette.js 檢查（light，surface #fcfcfb）：CVD、normal-vision 都 PASS；
# 橘、綠對比 < 3:1 → 每條線都在線尾直接標名稱。
C_RULE, C_TUNED, C_MODEL, C_CLEAN_ONLY = "#257de0", "#f47230", "#00b894", "#6a4ce2"
SNRS = ["clean", "20", "10", "5", "0"]
# 簡報版（--slides）：拿掉圖內標題與註腳、字放大，輸出 *_slide.png
SLIDE = False
S = 1.0


def title(ax, text):
    if not SLIDE:
        ax.set_title(text, loc="left", fontsize=S * 12, color=INK, fontweight="bold")


def note(fig, text):
    if not SLIDE:
        fig.text(0.01, 0.01, text, fontsize=S * 7.5, color=INK_2)


def save(fig, name):
    fig.tight_layout(rect=(0, 0 if SLIDE else 0.07, 1, 1))
    fig.savefig(OUT / (name.replace(".png", "_slide.png") if SLIDE else name), dpi=200, facecolor=SURFACE)
    plt.close(fig)
XLAB = ["clean", "20", "10", "5", "0"]


def style(ax, title_text, ylabel):
    ax.set_facecolor(SURFACE)
    title(ax, title_text)
    ax.set_xlabel("Accompaniment SNR (dB)   cleaner → noisier", color=INK_2, fontsize=S * 9.5)
    ax.set_ylabel(ylabel, color=INK_2, fontsize=S * 9.5)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=S * 9, length=0)
    ax.set_xticks(range(len(SNRS)), XLAB)
    ax.set_xlim(-0.3, len(SNRS) - 1 + (1.75 if SLIDE else 1.25))       # 右邊留空間給線尾標籤


def line(ax, y, color, label, lo=None, hi=None, dashed=False, dy=0.0):
    x = range(len(y))
    if lo is not None:
        ax.fill_between(x, lo, hi, color=color, alpha=0.15, linewidth=0)
    ax.plot(x, y, color=color, linewidth=2, linestyle="--" if dashed else "-",
            marker=None if dashed else "o", markersize=6, markeredgecolor=SURFACE, markeredgewidth=1.5)
    ax.annotate(label, (len(y) - 1, y[-1]), xytext=(8, dy), textcoords="offset points",
                va="center", fontsize=S * 9, color=INK)


def get(df, col, method_col, method):
    g = df[df[method_col] == method].set_index("snr").loc[SNRS]
    return g[col].values, g.get(col + "_lo", pd.Series(dtype=float)).values, g.get(col + "_hi", pd.Series(dtype=float)).values


def fig_snr():
    summ = pd.read_csv(OUT / "thr_summary_causal.csv", dtype={"snr": str})
    ct = pd.read_csv(OUT / "compare_training.csv", dtype={"snr": str})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=SURFACE)

    for method, color, label, dy in [
        ("Rule: frontend fixed", C_RULE, "Rule (current frontend)", -6),
        ("Rule: RMS tuned", C_TUNED, "Rule, threshold tuned", 6),
        ("GradBoost", C_MODEL, "Learned (GradBoost)", 0),
    ]:
        y, lo, hi = get(summ, "bal_acc", "method", method)
        line(a1, y, color, label, lo, hi, dy=dy)
    style(a1, "A learned detector beats every rule", "Balanced accuracy (0.5 = chance)")
    a1.set_ylim(0.45, 1.0)
    a1.axhline(0.5, color=INK_2, linewidth=0.8, linestyle=":")

    g = ct[ct.method == "GradBoost"].groupby(["train", "snr"])["bal_acc"].mean().unstack("snr")[SNRS]
    line(a2, g.loc["clean-only"].values, C_CLEAN_ONLY, "Trained on clean only", dy=-6)
    line(a2, g.loc["noise-aug"].values, C_MODEL, "Trained with noise\naugmentation", dy=8)
    style(a2, "Noise augmentation is what makes it robust", "Balanced accuracy (0.5 = chance)")
    a2.set_ylim(0.45, 1.0)
    a2.axhline(0.5, color=INK_2, linewidth=0.8, linestyle=":")

    note(fig, "MIR-1K, 1000 clips, 19 singers; 5-fold cross-validation grouped by singer. "
             "Left: real-time features, threshold chosen on held-out singers, band = 95% CI (bootstrap over singers). "
             "Right: threshold 0.5.")
    save(fig, "voicing_snr.png")


def fig_importance():
    imp = pd.read_csv(OUT / "importance_causal.csv", dtype={"snr": str})
    imp = imp[imp.feature != "rms_rel_db"]       # causal 版沒有用這個特徵
    t = imp.groupby(["feature", "snr"])["auc_drop"].mean().unstack("snr")
    t = t.sort_values("10")
    names = {"rms_db": "loudness (RMS dB)", "aperiodicity": "aperiodicity (YIN)", "lag": "period length",
             "centroid": "spectral centroid", "rolloff": "spectral rolloff", "clarity": "clarity (current rule)",
             "zcr": "zero-crossing rate", "flatness": "spectral flatness"}
    fig, ax = plt.subplots(figsize=(7.5, 4.2), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    y = range(len(t))
    h = 0.38
    ax.barh([i + h / 2 + 0.02 for i in y], t["clean"], height=h, color="#a8a6a0", label="clean vocals")
    ax.barh([i - h / 2 - 0.02 for i in y], t["10"], height=h, color=C_MODEL, label="10 dB accompaniment")
    ax.set_yticks(list(y), [names.get(f, f) for f in t.index])
    for i, v in enumerate(t["10"]):
        if v >= 0.02:
            ax.annotate(f"{v:.3f}", (v, i - h / 2 - 0.02), xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=S * 8.5, color=INK)
    title(ax, "What the detector relies on")
    ax.set_xlabel("AUC drop when the feature is shuffled", color=INK_2, fontsize=S * 9.5)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ["top", "right", "bottom"]:
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=S * 9, length=0)
    ax.legend(frameon=False, fontsize=S * 9, loc="lower right", labelcolor=INK)
    note(fig, "Real-time GradBoost model; each feature shuffled together with its ±2 neighbouring frames; "
             "mean of 5 singer-grouped folds.")
    save(fig, "voicing_importance.png")


def fig_rpa():
    s = pd.read_csv(OUT / "e1_link_summary.csv", dtype={"snr": str})
    fig, ax = plt.subplots(figsize=(7.5, 4.4), facecolor=SURFACE)
    rows = {}
    for v, color, label, dashed, dy in [
        ("Oracle voicing", INK_2, "Perfect voicing (upper bound)", True, 14),
        ("Model causal (real-time)", C_MODEL, "Learned voicing", False, -3),
        ("Frontend rule (fixed)", C_RULE, "Current rule", False, -7),
    ]:
        y, lo, hi = get(s, "rpa", "voicing", v)
        rows[v] = y
        line(ax, y, color, label, None if dashed else lo, None if dashed else hi, dashed=dashed, dy=dy)
    style(ax, "Better voicing → better pitch accuracy", "Raw pitch accuracy (±50 cents)")
    ax.set_ylim(0, 1.0)
    i = SNRS.index("10")
    r, m, o = rows["Frontend rule (fixed)"][i], rows["Model causal (real-time)"][i], rows["Oracle voicing"][i]
    ax.annotate(f"{(m - r) / (o - r):.0%} of the gap\nto the upper bound\nrecovered at 10 dB", (i, (r + m) / 2),
                xytext=(0.15, 0.28), textcoords="data", fontsize=S * 8.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK_2, linewidth=0.8))
    note(fig, "Same pitchy (frontend) pitch estimates; only the voiced/unvoiced decision changes.\n"
             "MIR-1K, 1000 clips; band = 95% CI (bootstrap over singers).")
    save(fig, "voicing_e1_rpa.png")


if __name__ == "__main__":
    import sys
    if "--slides" in sys.argv:
        SLIDE, S = True, 1.35
    fig_snr()
    fig_importance()
    fig_rpa()
    print("saved:", *sorted(p.name for p in OUT.glob("voicing_*.png")))
