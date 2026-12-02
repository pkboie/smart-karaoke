"""難度門檻分析（W3，#6）：簡單 ±100 cent、困難 ±50 cent 這兩個門檻合不合理？

兩個問題：
  A. 門檻的效果：原唱整段偏 c cent（錯誤注入、瀏覽器重播）時，前端和後端的命中率怎麼變？
     → 讀 experiments/frontend_consistency.py 產生的 data/replay/song6_{c:+d}c_tol100.json。
       難度只影響「怎麼判」，不影響錄到的格子，所以同一份重播用兩種難度各判一次。
  B. 真人會偏多少：MIR-1K（19 位業餘歌手跟著卡拉 OK 伴奏唱，有人工音高標註）
     - 伴奏的調音：librosa.estimate_tuning(左聲道) → 伴奏偏離 A440 幾 cent
     - 歌手整段偏移：標註 MIDI 的小數部分取圓周平均（-0.3 和 +0.7 是同一個方向，不能直接平均）
     - 每個音符偏移：segment_notes_v2 切音符 → 音符內標註的中位數 − 最近的半音
     都扣掉伴奏調音 → 「相對伴奏」偏多少。
     限制：只看得到離最近半音的距離（±50 cent 內），唱錯成隔壁半音的音符會被當成偏 50 以內。

用法：
  .venv/bin/python experiments/difficulty_threshold.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.frontend_consistency import MIN_COVERAGE, WORK, front_judge  # noqa: E402
from scoring.features import extract_features  # noqa: E402
from scoring.pitch_utils import segment_notes_v2  # noqa: E402

RESULTS = ROOT / "experiments" / "results"
CENTS = [-150, -100, -75, -50, -25, 0, 25, 50, 75, 100, 150]
TOLERANCES = {100: "簡單 ±100", 50: "困難 ±50"}
MIR1K = ROOT / "data" / "datasets" / "mir1k" / "MIR-1K"


def wrap(c):
    """cent 折到 [-50, 50)：離最近半音的距離。"""
    return (np.asarray(c) + 50) % 100 - 50


# ---------- A. 錯誤注入曲線 ----------

def curve(song_name="song6", stop_margin=0.5) -> pd.DataFrame:
    song = json.loads((ROOT / "data" / "songs" / song_name / "song.json").read_text(encoding="utf-8"))
    rows = []
    for c in CENTS:
        run = json.loads((WORK / f"{song_name}_{c:+d}c_tol100.json").read_text())
        notes = [n for n in song["notes"] if n["end"] <= run["stopSec"] - stop_margin]
        back = extract_features(song, run["frames"])["per_note"][:len(notes)]
        for tol in TOLERANCES:
            front = [front_judge(m, n["midi"], tol, (n["end"] - n["start"]) / run["hopSec"])
                     for n, m in zip(notes, run["replayMidis"])]
            f_judged = [r for r in front if r is not None]
            b_judged = [p for p in back if p["abs_cent_error"] is not None and p["coverage"] >= MIN_COVERAGE]
            rows.append({
                "cents": c, "tolerance": tol, "notes": len(notes),
                # 命中率 = 已判定的音符中命中幾個（和畫面上的「即時命中率」、後端 hit_rate 同定義）
                "front_hit_rate": np.mean([r["hit"] for r in f_judged]),
                "back_hit_rate": np.mean([p["abs_cent_error"] < tol for p in b_judged]),
                "front_unjudged": len(notes) - len(f_judged),
                "back_unjudged": len(notes) - len(b_judged),
            })
    return pd.DataFrame(rows)


# ---------- B. MIR-1K 真人偏移 ----------

def mir1k() -> tuple[pd.DataFrame, pd.DataFrame]:
    import librosa
    import soundfile as sf

    clips, notes = [], []
    for wav in sorted(glob.glob(str(MIR1K / "Wavfile" / "*.wav"))):
        name = Path(wav).stem
        m = np.loadtxt(MIR1K / "PitchLabel" / f"{name}.pv")
        m = np.where(m > 0, m, np.nan)                     # 0 = 無聲
        v = m[~np.isnan(m)]
        if len(v) < 20:
            continue
        y, sr = sf.read(wav)
        tuning = librosa.estimate_tuning(y=y[:, 0].astype(float), sr=sr) * 100   # 左聲道 = 伴奏
        # 圓周平均：把小數部分當成角度（0.0 和 0.99 很近），平均完再換回 cent
        singer = np.angle(np.mean(np.exp(2j * np.pi * v))) / (2 * np.pi) * 100
        clips.append({"clip": name, "singer": name.split("_")[0], "acc_tuning": tuning,
                      "singer_offset": singer, "rel_offset": float(wrap(singer - tuning))})
        t = 0.02 * (np.arange(len(m)) + 1)                 # MIR-1K：每 20 ms 一筆、第一筆在 20 ms
        for n in segment_notes_v2(t, m):
            w = (t >= n["start"]) & (t < n["end"]) & ~np.isnan(m)
            if w.sum() >= 3:
                dev = np.median(m[w] - n["midi"]) * 100
                notes.append({"clip": name, "dur": n["end"] - n["start"],
                              "rel_dev": float(wrap(dev - tuning))})
    return pd.DataFrame(clips), pd.DataFrame(notes)


# ---------- 圖 ----------

BLUE, ORANGE = "#2a78d6", "#eb6834"     # 和 plot_e1.py 同一組（已驗證色盲可分）
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def plot(cv: pd.DataFrame, clips: pd.DataFrame, notes: pd.DataFrame, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "Droid Sans Fallback", "sans-serif"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), facecolor=SURFACE)
    for ax in (ax1, ax2):
        ax.set_facecolor(SURFACE)
        ax.grid(color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(INK_2)
        ax.tick_params(colors=INK_2)

    # 左：命中率 vs 注入偏移
    for tol, color in [(100, BLUE), (50, ORANGE)]:
        d = cv[cv.tolerance == tol].sort_values("cents")
        ax1.plot(d.cents, d.front_hit_rate * 100, color=color, lw=2, marker="o", ms=6,
                 label=f"{TOLERANCES[tol]}・前端即時")
        ax1.plot(d.cents, d.back_hit_rate * 100, color=color, lw=2, ls="--", marker="s", ms=6,
                 mfc=SURFACE, label=f"{TOLERANCES[tol]}・後端")
        ax1.axvspan(-tol, tol, color=color, alpha=0.06, lw=0)
    ax1.set_xlabel("整段音高偏移（cent，錯誤注入）", color=INK)
    ax1.set_ylabel("命中率（%，已判定的音符）", color=INK)
    ax1.set_title("A. song6 原唱 + 已知偏移：命中率怎麼掉", color=INK, loc="left")
    ax1.set_xticks(CENTS)
    ax1.set_ylim(0, 102)
    ax1.legend(frameon=False, fontsize=9, loc="lower center")

    # 右：MIR-1K 真人偏移的累積分布（相對伴奏）
    for x, label, ls in [(notes.rel_dev.abs(), f"每個音符（{len(notes)} 個）", "-"),
                         (clips.rel_offset.abs(), f"整段平均（{len(clips)} 段）", "--")]:
        xs = np.sort(x.to_numpy())
        ax2.plot(xs, np.arange(1, len(xs) + 1) / len(xs) * 100, color=INK, lw=2, ls=ls, label=label)
    for v in (25, 50):
        ax2.axvline(v, color=INK_2, lw=1, ls=":")
    ax2.set_xlim(0, 50)
    ax2.set_ylim(0, 102)
    ax2.set_xlabel("|偏離伴奏的最近半音|（cent）", color=INK)
    ax2.set_ylabel("累積比例（%）", color=INK)
    ax2.set_title("B. MIR-1K 業餘歌手相對伴奏偏多少", color=INK, loc="left")
    ax2.legend(frameon=False, fontsize=9, loc="lower right")

    fig.tight_layout()
    fig.savefig(out, dpi=150, facecolor=SURFACE)
    print(f"→ {out}")


def main():
    cv = curve()
    cv.to_csv(RESULTS / "difficulty_curve_song6.csv", index=False)
    show = cv.assign(front=(cv.front_hit_rate * 100).round(), back=(cv.back_hit_rate * 100).round())
    print(show.pivot(index="cents", columns="tolerance", values=["front", "back"]).to_string())

    clips, notes = mir1k()
    clips.to_csv(RESULTS / "difficulty_mir1k_clips.csv", index=False)
    for name, x in [("每個音符", notes.rel_dev.abs()), ("整段平均", clips.rel_offset.abs())]:
        print(f"MIR-1K {name}：中位數 {x.median():.1f}、P75 {x.quantile(.75):.1f}、P90 {x.quantile(.9):.1f} cent；"
              f">25 {np.mean(x > 25):.0%}、>40 {np.mean(x > 40):.0%}")
    print(f"伴奏調音 |偏離 A440| 中位數 {clips.acc_tuning.abs().median():.1f} cent")
    plot(cv, clips, notes, RESULTS / "difficulty_threshold.png")


if __name__ == "__main__":
    main()
