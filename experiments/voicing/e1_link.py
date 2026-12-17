"""接回 E1：同一份 pitchy 音高，換不同的有聲判斷，看 RPA／OA。

有聲判斷：
  Frontend rule   rms > 0.01 & clarity > 0.85（= E1 的 pitchy、demo 現況）
  Model (full)    GradBoost out-of-fold 判斷（含 rms_rel_db，離線可用）
  Model (causal)  GradBoost，不用 rms_rel_db（即時可用）
  Oracle          用標準答案的有聲（上限：只剩音高本身的錯）
都要求 60 < hz < 1100（同前端）。

用法：python experiments/voicing/e1_link.py（先跑 evaluate.py full/causal 和 pitchy_frames.py）
"""
import sys

import numpy as np
import pandas as pd

from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]
DATA = ROOT / "data" / "voicing"          # 中間產物（npz，不進 git）
OUT = ROOT / "experiments" / "results" / "voicing"
sys.path.insert(0, str(ROOT / "experiments"))
from pitch_benchmark import compare_to_reference  # noqa: E402  （使用者寫的 E1 指標）

MIR = ROOT / "data" / "datasets" / "mir1k" / "MIR-1K"
SNR_NAME = {-99: "clean", 20: "20", 10: "10", 5: "5", 0: "0"}


def key(d):
    return pd.MultiIndex.from_arrays([d["clip"].astype(str), d["snr"].astype(int), d["frame"].astype(int)])


def main():
    p = np.load(DATA / "pitchy_raw.npz")
    df = pd.DataFrame({"hz": p["hz"], "clarity": p["clarity"], "rms": p["rms"]}, index=key(p))
    for tag in ["full", "causal"]:
        o = np.load(DATA / f"oof_{tag}.npz")
        s = pd.Series(o["pred_GradBoost"].astype(bool), index=key(o))
        df[f"model_{tag}"] = s.reindex(df.index).values
        if tag == "full":
            df["y"] = pd.Series(o["y"], index=key(o)).reindex(df.index).values
            df["singer"] = pd.Series(o["singer"], index=key(o)).reindex(df.index).values
    assert df["y"].notna().all(), "pitchy 與特徵的格子對不上"
    in_range = (df.hz > 60) & (df.hz < 1100)
    voicing = {
        "Frontend rule (fixed)": (df.rms > 0.01) & (df.clarity > 0.85),
        "Model causal (real-time)": df["model_causal"].astype(bool),
        "Model full (offline)": df["model_full"].astype(bool),
        "Oracle voicing": df["y"] == 1,
    }
    est_midi_all = 69 + 12 * np.log2(np.maximum(df.hz.values, 1e-6) / 440)

    # 參考音高（小數 MIDI）
    ref = {}
    for clip in df.index.get_level_values(0).unique():
        pv = np.loadtxt(f"{MIR}/PitchLabel/{clip}.pv", ndmin=1)
        ref[clip] = np.where(pv > 0, pv, np.nan)

    rows = []
    for (clip, snr), g in df.groupby(level=[0, 1], sort=False):
        idx = df.index.get_indexer(g.index)
        r = ref[clip][g.index.get_level_values(2)]
        for name, v in voicing.items():
            vv = v.values[idx] & in_range.values[idx]
            est = np.where(vv, est_midi_all[idx], np.nan)
            m = compare_to_reference(r, est)
            ok_voiced = ~np.isnan(r) & ~np.isnan(est) & (np.abs(est - r) * 100 < 50)
            ok_unvoiced = np.isnan(r) & np.isnan(est)
            m["oa"] = np.mean(ok_voiced | ok_unvoiced)        # MIREX overall accuracy
            rows.append({"clip": clip, "singer": clip.split("_")[0], "snr": SNR_NAME[snr],
                         "voicing": name, **m})
    res = pd.DataFrame(rows)
    res.to_csv(DATA / "e1_link_clips.csv", index=False)

    # 歌手平均 + 重抽歌手 95% CI
    rng = np.random.default_rng(0)
    summ = []
    for (v, s), g in res.groupby(["voicing", "snr"]):
        per = g.groupby("singer")[["rpa", "oa", "voicing_recall", "voicing_fa"]].mean()
        row = {"voicing": v, "snr": s}
        for c in per.columns:
            boots = [per[c].values[rng.integers(0, len(per), len(per))].mean() for _ in range(2000)]
            row[c] = per[c].mean()
            row[c + "_lo"], row[c + "_hi"] = np.quantile(boots, [0.025, 0.975])
        summ.append(row)
    summ = pd.DataFrame(summ)
    summ.to_csv(OUT / "e1_link_summary.csv", index=False)
    order = ["clean", "20", "10", "5", "0"]
    for c in ["rpa", "oa"]:
        t = summ.assign(cell=summ.apply(lambda r: f"{r[c]:.3f} [{r[c + '_lo']:.2f},{r[c + '_hi']:.2f}]", axis=1))
        print(f"\n== {c.upper()}（歌手平均 [95% CI]）==")
        print(t.pivot(index="voicing", columns="snr", values="cell")[order].to_string())
    for c in ["voicing_recall", "voicing_fa"]:
        print(f"\n== {c} ==")
        print(summ.pivot(index="voicing", columns="snr", values=c)[order].round(3).to_string())
    # 對照 E1（每段平均，和 E1 報告一樣的算法）
    print("\nclip-mean RPA (E1 style):")
    print(res.groupby(["voicing", "snr"])["rpa"].mean().unstack("snr")[order].round(3).to_string())


if __name__ == "__main__":
    main()
