"""模型評分 vs. 規則式評分：同一段原唱人聲做四種模擬演唱，比較兩者給的總分。

模型用 E4 最終設定（14 個特徵，data/features/all_e4_v4_vibrato.csv，目標 overall_performance）
在記憶體中訓練，不寫入 models/（不影響 Demo 的規則式評分）。

用法：python experiments/compare_model_vs_rules.py
需要本機的 data/songs/<song>/vocals.wav 與 song.json（不在 git 裡）。
輸出：experiments/results/model_vs_rules.csv、model_vs_rules.png（中文）、model_vs_rules_en.png（英文）
只重畫圖：python experiments/compare_model_vs_rules.py --from-csv
"""
import json
import sys
from pathlib import Path

import librosa
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features, flatten  # noqa: E402
from scoring.pitch_utils import detect_pitch, hz_to_midi  # noqa: E402
from scoring.scorer import score  # noqa: E402
from tests.simulate_singing import frames_from  # noqa: E402

RESULTS = ROOT / "experiments" / "results"
SONGS = ["song6_full", "demo"]
CASES = ["正常唱", "整首偏高半音", "整首拖拍 0.35 秒", "亂唱"]  # CSV 裡的 case 欄位一律用這組
SCORERS = [("rule", "#257de0"), ("ridge", "#f47230"), ("rf", "#00b894")]
LABELS = {
    "zh": {"songs": ["月亮代表我的心（原唱人聲）", "小星星（合成示範歌）"],
           "cases": CASES,
           "scorers": ["規則式（Demo 採用）", "模型：Ridge", "模型：Random Forest"],
           "ylabel": "總分（0–100）",
           "title": "規則式分數隨錯誤類型合理下降；模型給原唱低分，且順序錯亂",
           "note": "同一段原唱人聲做四種模擬演唱。模型 = E4 最終設定（14 個特徵，Acapella 132 筆訓練），輸出 ×10 換成 0–100。",
           "font": ["Microsoft JhengHei", "DejaVu Sans"], "out": "model_vs_rules.png"},
    "en": {"songs": ["The Moon Represents My Heart (original vocals)", "Twinkle Twinkle (synthetic demo song)"],
           "cases": ["Normal", "Whole song\n+1 semitone", "Whole song\n0.35 s late", "Random notes"],
           "scorers": ["Rule-based (used in demo)", "Model: Ridge", "Model: Random Forest"],
           "ylabel": "Overall score (0–100)",
           "title": "Rule-based scores drop as expected; the models score the original low and misorder errors",
           "note": "Four simulated performances built from the same original vocals. Models = final E4 setup "
                   "(14 features, trained on 132 Acapella recordings); output ×10 to 0–100.",
           "font": ["Segoe UI", "DejaVu Sans"], "out": "model_vs_rules_en.png"},
}
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"


def train_models():
    df = pd.read_csv(ROOT / "data/features/all_e4_v4_vibrato.csv")
    cols = [c for c in df.columns
            if "." in c and c.split(".", 1)[0] in {"pitch", "rhythm", "contour", "expression"}]
    y = df["overall_performance"].to_numpy()
    models = {"ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
              "rf": RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0)}
    for m in models.values():
        m.fit(df[cols].to_numpy(), y)
    return models, cols


def simulated_cases(song_id):
    song = json.loads((ROOT / "data/songs" / song_id / "song.json").read_text(encoding="utf-8"))
    y, sr = librosa.load(ROOT / "data/songs" / song_id / "vocals.wav", sr=22050)
    t, f0, _, rms = detect_pitch(y, sr, method="yin")
    midi = hz_to_midi(f0)
    rng = np.random.default_rng(0)
    rnd = midi.copy()
    seg = np.repeat(rng.integers(57, 72, size=len(midi) // 25 + 1), 25)[:len(midi)]
    rnd[~np.isnan(midi)] = seg[~np.isnan(midi)]
    tracks = [(t, midi), (t, midi + 1.0), (t + 0.35, midi), (t, rnd)]
    return song, {name: frames_from(tt, mm, rms) for name, (tt, mm) in zip(CASES, tracks)}


def main():
    models, cols = train_models()
    rows = []
    for song_id in SONGS:
        song, cases = simulated_cases(song_id)
        for case, frames in cases.items():
            f = extract_features(song, frames)
            x = np.array([[flatten(f)[c] for c in cols]], dtype=float)
            row = {"song": song_id, "case": case, "rule": score(f)["overall"]}
            for k, m in models.items():  # 人評是 0–10 分，×10 換成 0–100
                row[k] = round(float(np.clip(m.predict(x)[0] * 10, 0, 100)), 1)
            rows.append(row)
    res = pd.DataFrame(rows)
    RESULTS.mkdir(parents=True, exist_ok=True)
    res.to_csv(RESULTS / "model_vs_rules.csv", index=False, encoding="utf-8-sig")
    print(res.to_string(index=False))
    return res


def plot(res, lang):
    L = LABELS[lang]
    plt.rcParams.update({"font.family": L["font"], "font.size": 12})
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.6), dpi=200, sharey=True)
    width, gap = 0.26, 0.02
    for ax, song_id, title in zip(axes, SONGS, L["songs"]):
        sub = res[res.song == song_id].set_index("case").loc[CASES]
        x = np.arange(len(CASES))
        for i, (key, color) in enumerate(SCORERS):
            xs = x + (i - 1) * (width + gap)
            ax.bar(xs, sub[key], width, color=color, zorder=2)
            for xi, v in zip(xs, sub[key]):
                ax.text(xi, v + 1.5, f"{v:.0f}", ha="center", va="bottom", fontsize=9.5, color=TEXT)
        ax.set_title(title, loc="left", fontsize=12.5, color=TEXT, fontweight="bold", pad=12)
        ax.set_xticks(x)
        ax.set_xticklabels(L["cases"], color=TEXT)
        ax.set_ylim(0, 108)
        ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(colors=MUTED, length=0)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.axhline(0, color=MUTED, linewidth=0.8)
    axes[0].set_ylabel(L["ylabel"], color=MUTED)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in SCORERS]
    fig.legend(handles, L["scorers"], loc="upper left", ncol=3,
               frameon=False, bbox_to_anchor=(0.05, 0.925), fontsize=11, labelcolor=TEXT)
    fig.suptitle(L["title"], x=0.055, ha="left", fontsize=16, fontweight="bold", color=TEXT)
    fig.text(0.055, 0.02, L["note"], fontsize=9.5, color=MUTED)
    fig.subplots_adjust(left=0.055, right=0.99, top=0.76, bottom=0.15, wspace=0.06)
    out = RESULTS / L["out"]
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    print(f"已輸出：{out}")


def cli():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=["zh", "en", "all"], default="all")
    ap.add_argument("--from-csv", action="store_true", help="只用既有的 model_vs_rules.csv 重畫圖，不重新訓練")
    args = ap.parse_args()
    res = (pd.read_csv(RESULTS / "model_vs_rules.csv", encoding="utf-8-sig") if args.from_csv else main())
    for lang in (["zh", "en"] if args.lang == "all" else [args.lang]):
        plot(res, lang)

if __name__ == "__main__":
    cli()
