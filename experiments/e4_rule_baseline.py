"""E4 補充：規則式評分的人評基準（報告表 13 的規則式兩列）。

同一份 Acapella 132 筆、同一指標（每首歌平均 Spearman ρ、分層 bootstrap 95% CI）下，
不需訓練的規則式評分（scoring/scorer.py 的 rule_scores）和人評的相關有多高？
簡單（±100 cent）與困難（±50 cent）模式各算一次，目標為總分、音準、節奏、表現力。

模型在固定錯誤輸入上的給分（表 14）見 experiments/compare_model_vs_rules.py。

用法：python experiments/e4_rule_baseline.py [data/features/all_e4_v4_vibrato.csv]
輸出：experiments/results/e4_rule_baseline.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring import train  # noqa: E402
from scoring.scorer import rule_scores  # noqa: E402

RESULTS_DIR = ROOT / "experiments" / "results"
GROUPS = {"pitch", "rhythm", "contour", "expression"}
TARGETS = {"overall": "overall_performance", "pitch": "pitch", "rhythm": "rhythm", "expression": None}


def nested(row: pd.Series, cols: list[str]) -> dict:
    out: dict = {}
    for c in cols:
        group, name = c.split(".", 1)
        out.setdefault(group, {})[name] = float(row[c])
    return out


def rule_baseline(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    g = df["song"].to_numpy()
    records = []
    for strict, mode in ((False, "easy"), (True, "hard")):
        scores = []
        for _, r in df.iterrows():
            s = rule_scores(nested(r, cols), strict=strict)
            s["overall"] = 0.4 * s["pitch"] + 0.25 * s["rhythm"] + 0.2 * s["contour"] + 0.15 * s["expression"]
            scores.append(s)
        sc = pd.DataFrame(scores)
        for target, col in TARGETS.items():
            # Acapella 的 expression 定義為 (vibrato + dynamic) / 2
            y = df[col].to_numpy() if col else ((df["vibrato"] + df["dynamic"]) / 2).to_numpy()
            p = sc[target].to_numpy(dtype=float)
            per_song = [train._safe_spearman(p[g == s], y[g == s]) for s in np.unique(g)]
            _, ci, _ = train._bootstrap_ci(p, y, g)
            records.append({
                "mode": mode, "target": target,
                "per_song_rho": round(train._per_song_rho(p, y, g), 4),
                "per_song_ci_low": round(ci[0], 4), "per_song_ci_high": round(ci[1], 4),
                "median_rule_score": float(np.median(p)),
                **{f"rho_{s}": round(v, 4) for s, v in zip(np.unique(g), per_song)},
            })
    return pd.DataFrame(records)


def main():
    csv = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "features" / "all_e4_v4_vibrato.csv"
    df = pd.read_csv(csv, encoding="utf-8-sig")
    cols = [c for c in df.columns if "." in c and c.split(".", 1)[0] in GROUPS]
    print(f"{len(df)} 筆、{df['song'].nunique()} 首歌、{len(cols)} 個特徵\n")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    base = rule_baseline(df, cols)
    base.to_csv(RESULTS_DIR / "e4_rule_baseline.csv", index=False, encoding="utf-8-sig")
    print("規則式 vs. 人評（每首平均 ρ，95% CI 為分層 bootstrap）")
    print(base[["mode", "target", "per_song_rho", "per_song_ci_low", "per_song_ci_high", "median_rule_score"]]
          .to_string(index=False))



if __name__ == "__main__":
    main()
