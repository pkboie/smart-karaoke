"""訓練評分模型並和 baseline 比較（負責人：#3）。

輸入：一個 CSV，每列是一次演唱，欄位包含
    song（用來做 leave-one-song-out）、特徵欄位（pitch.* rhythm.* contour.* expression.*）、
    以及目標分數欄位（例如 overall，用 --target 指定）

用法：
    python scoring/train.py data/features/all.csv --target overall
    python scoring/train.py data/features/all.csv --target pitch
    python scoring/train.py data/features/all.csv --target overall --drop-group pitch
    python scoring/train.py --demo --plot          # 用假資料測試流程並輸出圖表

輸出：每個模型的 Spearman ρ（主指標：每首歌平均；合併 ρ 僅供參考）、MAE、
      分層 bootstrap 95% CI；
      結果存到 experiments/results/；最佳模型存到 models/<target>.joblib
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "experiments" / "results"
PITCH_ONLY = ["pitch.hit_rate_100c"]  # baseline：只看音準（模擬一般 KTV）


def models():
    out = {
        "Ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "RandomForest": RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0),
    }
    try:
        from xgboost import XGBRegressor
        out["XGBoost"] = XGBRegressor(
            n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=0
        )
    except ImportError:
        pass
    return out


def _safe_spearman(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return float("nan")
    return float(spearmanr(x, y).correlation)


def _per_song_rho(preds: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:
    rhos = [_safe_spearman(preds[groups == s], y[groups == s]) for s in np.unique(groups)]
    return float(np.nanmean(rhos)) if not np.all(np.isnan(rhos)) else float("nan")


def _ci(vals):
    vals = [v for v in vals if not np.isnan(v)]
    return tuple(np.percentile(vals, [2.5, 97.5])) if vals else (float("nan"), float("nan"))


def _bootstrap_ci(preds: np.ndarray, y: np.ndarray, groups: np.ndarray, n_boot: int = 1000, seed: int = 42):
    """分層 bootstrap：每首歌各自重抽歌手，保留「同一首歌的資料彼此相關」的結構。

    逐筆重抽會把同一首歌的資料當成互相獨立，在只有 6 首歌時會低估不確定性。
    回傳合併 ρ、每首歌平均 ρ、MAE 三者的 95% CI。
    """
    rng = np.random.default_rng(seed)
    song_idx = [np.flatnonzero(groups == s) for s in np.unique(groups)]
    pooled, per_song, maes = [], [], []
    for _ in range(n_boot):
        idx = np.concatenate([rng.choice(ix, size=len(ix), replace=True) for ix in song_idx])
        p, t, g = preds[idx], y[idx], groups[idx]
        pooled.append(_safe_spearman(p, t))
        per_song.append(_per_song_rho(p, t, g))
        maes.append(float(np.mean(np.abs(p - t))))
    return _ci(pooled), _ci(per_song), _ci(maes)


def evaluate(df: pd.DataFrame, feature_cols: list[str], target_col: str):
    """leave-one-song-out：每次留一首歌完全不看，測試能不能套用到新歌。"""
    X = df[feature_cols].to_numpy()
    y = df[target_col].to_numpy()
    g = df["song"].to_numpy()

    candidates = {
        "Baseline (Mean)": "mean",
        "Baseline (Pitch-only)": "pitch",
        **models(),
    }

    records = []
    oof_preds = {}

    # 主指標是「每首歌平均 ρ」：合併 ρ 會混進歌與歌之間的平均分差異
    # （例如 Baseline (Mean) 理論上應為 0，合併 ρ 卻可能不是 0），只當參考。
    header = f"{'模型':<24} {'每首平均 ρ (95% CI)':<24} {'合併 ρ (95% CI)':<24} {'MAE (95% CI)':<22}"
    print(header)
    print("-" * len(header))

    def fmt(v, ci):
        return "   N/A" if np.isnan(v) else f"{v:6.3f} [{ci[0]:.2f}, {ci[1]:.2f}]"

    for name, model in candidates.items():
        preds = np.zeros_like(y, dtype=float)

        for tr, te in LeaveOneGroupOut().split(X, y, g):
            if model == "mean":
                preds[te] = float(np.mean(y[tr]))
            elif model == "pitch":
                p = make_pipeline(StandardScaler(), Ridge()).fit(df.iloc[tr][PITCH_ONLY], y[tr])
                preds[te] = p.predict(df.iloc[te][PITCH_ONLY])
            else:
                preds[te] = model.fit(X[tr], y[tr]).predict(X[te])

        pooled_rho = _safe_spearman(preds, y)
        per_song_rho = _per_song_rho(preds, y, g)
        mae = float(np.mean(np.abs(preds - y)))
        rho_ci, song_ci, mae_ci = _bootstrap_ci(preds, y, g)

        oof_preds[name] = preds
        records.append({
            "model": name,
            "per_song_rho": round(per_song_rho, 4),
            "per_song_ci_low": round(song_ci[0], 4),
            "per_song_ci_high": round(song_ci[1], 4),
            "pooled_rho": round(pooled_rho, 4),
            "rho_ci_low": round(rho_ci[0], 4),
            "rho_ci_high": round(rho_ci[1], 4),
            "mae": round(mae, 4),
            "mae_ci_low": round(mae_ci[0], 4),
            "mae_ci_high": round(mae_ci[1], 4),
        })

        print(f"{name:<24} {fmt(per_song_rho, song_ci):<24} {fmt(pooled_rho, rho_ci):<24} {fmt(mae, mae_ci):<22}")

    return pd.DataFrame(records), oof_preds


def pick_best(res_df: pd.DataFrame) -> str:
    """依每首歌平均 ρ 挑最佳非 Baseline 模型。

    注意：模型是用同一組 LOSO 結果挑的，挑出來的那個數字會偏樂觀；
    報告請列出所有模型，不要只報最佳者。
    """
    ml_rows = res_df[~res_df["model"].str.startswith("Baseline")]
    return ml_rows.loc[ml_rows["per_song_rho"].idxmax(), "model"]


def save_plots(res_df: pd.DataFrame, oof_preds: dict[str, np.ndarray], df: pd.DataFrame, target_col: str, tag: str):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # 圖 1：各模型「每首歌平均」Spearman ρ 長條圖（含分層 bootstrap 95% CI）
    # Baseline (Mean) 在同一首歌內預測值都相同，ρ 無定義，畫成 0 並標 N/A。
    fig, ax = plt.subplots(figsize=(8, 4.8))
    x = np.arange(len(res_df))
    rhos = res_df["per_song_rho"].to_numpy(dtype=float)
    heights = np.nan_to_num(rhos)
    yerr_low = np.nan_to_num(np.maximum(0, rhos - res_df["per_song_ci_low"].to_numpy(dtype=float)))
    yerr_high = np.nan_to_num(np.maximum(0, res_df["per_song_ci_high"].to_numpy(dtype=float) - rhos))

    colors = ["#95A5A6" if m.startswith("Baseline") else "#4C72B0" for m in res_df["model"]]
    bars = ax.bar(x, heights, yerr=[yerr_low, yerr_high], capsize=5, color=colors, edgecolor="black", alpha=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(res_df["model"], rotation=15, ha="right")
    ax.set_ylabel("Mean per-song Spearman ρ (LOSO)")
    ax.set_title(f"Model Comparison — Target: {tag} (95% stratified bootstrap CI)", fontweight="bold")
    ax.set_ylim(min(0, float(np.nanmin(heights)) - 0.1), 1.05)
    ax.grid(axis="y", linestyle="--", alpha=0.5)

    for bar, r in zip(bars, rhos):
        label = "N/A" if np.isnan(r) else f"{r:.3f}"
        ax.text(bar.get_x() + bar.get_width() / 2, max(r, 0) + 0.03 if not np.isnan(r) else 0.03,
                label, ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    bar_path = RESULTS_DIR / f"e4_{tag}_rho_bar.png"
    plt.savefig(bar_path, dpi=150)
    plt.close()

    # 圖 2：最佳非 Baseline 模型的「預測 vs. 人類評分」散佈圖（依歌曲著色）
    best_name = pick_best(res_df)
    best_preds = oof_preds[best_name]
    y_true = df[target_col].to_numpy()

    fig, ax = plt.subplots(figsize=(6, 6))
    for song_name, grp in df.groupby("song"):
        idx = grp.index.to_numpy()
        ax.scatter(y_true[idx], best_preds[idx], label=song_name, alpha=0.75, s=40)

    lo = min(y_true.min(), best_preds.min()) - 0.3
    hi = max(y_true.max(), best_preds.max()) + 0.3
    ax.plot([lo, hi], [lo, hi], "k--", linewidth=1.2, label="Ideal (y = x)")
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("Human Score")
    ax.set_ylabel(f"Predicted Score ({best_name})")
    ax.set_title(f"Predicted vs. Human — {tag} ({best_name})", fontweight="bold")
    ax.legend(loc="upper left", fontsize=8, ncol=2)
    ax.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    scatter_path = RESULTS_DIR / f"e4_{tag}_scatter.png"
    plt.savefig(scatter_path, dpi=150)
    plt.close()

    print(f"圖表已輸出至：\n- {bar_path}\n- {scatter_path}")


def make_demo_data(n_songs=6, n_singers=22, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_songs):
        for _ in range(n_singers):
            skill = rng.normal()
            r = {
                "song": f"song{s + 1}",
                "pitch.median_abs_cents": max(5, 60 - 20 * skill + rng.normal(0, 10)),
                "pitch.hit_rate_50c": np.clip(0.6 + 0.15 * skill + rng.normal(0, 0.05), 0, 1),
                "pitch.hit_rate_100c": np.clip(0.8 + 0.1 * skill + rng.normal(0, 0.05), 0, 1),
                "rhythm.median_abs_onset_ms": max(10, 150 - 40 * skill + rng.normal(0, 30)),
                "rhythm.early_rate": np.clip(0.1 - 0.05 * skill + rng.normal(0, 0.03), 0, 1),
                "rhythm.late_rate": np.clip(0.1 - 0.05 * skill + rng.normal(0, 0.03), 0, 1),
                "contour.interval_accuracy": np.clip(0.7 + 0.1 * skill + rng.normal(0, 0.05), 0, 1),
                "contour.note_coverage": np.clip(0.9 + 0.05 * skill, 0, 1),
                "expression.vibrato_cents": max(0, 20 + 8 * skill + rng.normal(0, 5)),
                "expression.dynamics_std": max(0, 0.3 + 0.05 * skill + rng.normal(0, 0.05)),
                "expression.vibrato_band_energy": np.clip(0.35 + 0.15 * skill + rng.normal(0, 0.05), 0, 1),
                "expression.vibrato_band_rms_cents": max(0, 12 + 6 * skill + rng.normal(0, 3)),
                "expression.vibrato_periodicity": np.clip(0.75 + 0.08 * skill + rng.normal(0, 0.04), 0, 1),
                "expression.vibrato_detected_ratio": np.clip(0.15 + 0.10 * skill + rng.normal(0, 0.04), 0, 1),
            }
            r["overall"] = float(np.clip(5 + 2.0 * skill + rng.normal(0, 0.5), 1, 10))
            r["pitch"] = float(np.clip(5.2 + 2.1 * skill + rng.normal(0, 0.5), 1, 10))
            r["rhythm"] = float(np.clip(5.1 + 1.9 * skill + rng.normal(0, 0.5), 1, 10))
            r["expression"] = float(np.clip(4.0 + 1.8 * skill + rng.normal(0, 0.6), 1, 10))
            rows.append(r)
    return pd.DataFrame(rows)


def resolve_target_column(df: pd.DataFrame, target: str) -> str:
    """自動對應 labels.csv 與模型目標名稱。"""
    if target in df.columns:
        return target
    if target == "overall" and "overall_performance" in df.columns:
        return "overall_performance"
    if target == "expression" and {"vibrato", "dynamic"}.issubset(df.columns):
        df["expression"] = (df["vibrato"] + df["dynamic"]) / 2.0
        return "expression"
    raise KeyError(f"找不到目標欄位 '{target}'，目前 CSV 欄位有：{list(df.columns)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", type=Path)
    ap.add_argument("--target", default="overall", choices=["overall", "pitch", "rhythm", "expression"])
    ap.add_argument("--drop-group", nargs="*", default=[], help="排除指定特徵群組（pitch / rhythm / contour / expression）")
    ap.add_argument("--demo", action="store_true", help="用假資料測試流程（數字沒有意義）")
    ap.add_argument("--plot", action="store_true", help="輸出 ρ 長條圖與預測散佈圖至 experiments/results/")
    ap.add_argument("--scale", type=float, default=10.0, help="把模型輸出換算成 0–100 分（Acapella 是 0–10 分，所以 ×10）")
    ap.add_argument("--prefix", default="", help="輸出檔名前綴（例如 v2_），避免覆蓋既有實驗結果")
    ap.add_argument("--no-save-model", action="store_true", help="只輸出評估與圖表，不覆寫 models/*.joblib")
    args = ap.parse_args()

    if not args.demo and args.csv is None:
        ap.error("請提供特徵 CSV 路徑，或加上 --demo 執行示範測試")

    df = make_demo_data() if args.demo else pd.read_csv(args.csv)
    target_col = resolve_target_column(df, args.target)

    valid_groups = {"pitch", "rhythm", "contour", "expression"} - set(args.drop_group)
    feature_cols = [
        c for c in df.columns
        if "." in c and c.split(".", 1)[0] in valid_groups
    ]

    drop_suffix = f"_drop_{'_'.join(args.drop_group)}" if args.drop_group else ""
    tag = f"{args.prefix}{args.target}{drop_suffix}"

    print(f"目標：{args.target}（欄位：{target_col}）| 排除群組：{args.drop_group or '無'}")
    print(f"{len(df)} 筆資料、{df['song'].nunique()} 首歌、{len(feature_cols)} 個特徵\n")

    res_df, oof_preds = evaluate(df, feature_cols, target_col)

    best = pick_best(res_df)
    print("\n（最佳模型是用同一組 LOSO 結果挑的，數字偏樂觀；報告請列出所有模型。）")
    model = models()[best].fit(df[feature_cols].to_numpy(), df[target_col].to_numpy())

    if args.plot or not args.demo:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        csv_out = RESULTS_DIR / f"e4_{tag}.csv"
        res_df.to_csv(csv_out, index=False, encoding="utf-8-sig")
        print(f"\n評估結果已存至：{csv_out}")
        save_plots(res_df, oof_preds, df, target_col, tag)

    if args.demo or args.no_save_model:
        if args.demo:
            print(f"\n（demo 模式不存模型）最佳：{best}")
        return

    import joblib
    (ROOT / "models").mkdir(exist_ok=True)
    model_path = ROOT / "models" / f"{args.target}.joblib"
    joblib.dump({"model": model, "columns": feature_cols, "scale": args.scale}, model_path)
    print(f"\n最佳模型 {best} 已存到 {model_path}")


if __name__ == "__main__":
    main()