"""把特徵轉成分數與建議（負責人：#3）。

目前預設為「規則式」分數，確保 demo 一定能動。
訓練好模型後（scoring/train.py 會存 models/<target>.joblib），
overall、pitch、rhythm、expression 會自動改由對應模型預測（contour 維持規則式）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .features import flatten

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"


def lin(x, good, bad):
    """x 在 good 時給 100 分、在 bad 時給 0 分，中間線性內插。"""
    s = (x - bad) / (good - bad) * 100
    return float(np.clip(s, 0, 100))


def band(x, lo_bad, lo_good, hi_good, hi_bad):
    """x 在 [lo_good, hi_good] 區間給 100 分，向兩側線性遞減至 0 分。"""
    if x < lo_good:
        return lin(x, lo_good, lo_bad)
    if x > hi_good:
        return lin(x, hi_good, hi_bad)
    return 100.0


def rule_scores(f, strict=True):
    tol = 50 if strict else 100
    # 按結束前漏唱的音符視為沒唱到（錯誤），依 note_coverage 扣減各面向得分。
    cov = float(np.clip(f["contour"]["note_coverage"], 0.0, 1.0))
    pitch = (0.5 * lin(f["pitch"]["median_abs_cents"], 10, tol * 2) +
             0.5 * (f["pitch"]["hit_rate_50c" if strict else "hit_rate_100c"] * 100)) * cov
    rhythm = lin(f["rhythm"]["median_abs_onset_ms"], 40, 400) * cov
    contour = 0.6 * f["contour"]["interval_accuracy"] * 100 + 0.4 * cov * 100
    expr = f["expression"]
    if "vibrato_band_energy" in expr:
        vib_score = 0.7 * lin(expr["vibrato_band_energy"], 0.45, 0.12) + \
            0.3 * lin(expr.get("vibrato_band_rms_cents", 0.0), 20.0, 4.0)
        dyn_score = band(expr["dynamics_std"], 0.10, 0.45, 0.95, 1.45)
        expression = (0.6 * vib_score + 0.4 * dyn_score) * cov
    else:
        expression = (0.5 * band(expr["vibrato_cents"], 0, 20, 110, 230) +
                      0.5 * band(expr["dynamics_std"], 0.10, 0.50, 0.95, 1.45)) * cov
    return {"pitch": round(pitch), "rhythm": round(rhythm),
            "contour": round(contour), "expression": round(expression)}


def _predict_with_model(target: str, row: dict[str, float]) -> float | None:
    """若 models/<target>.joblib 存在則載入預測並縮放至 0–100，否則回傳 None。"""
    model_path = MODELS_DIR / f"{target}.joblib"
    if not model_path.exists():
        return None
    import joblib
    bundle = joblib.load(model_path)
    x = np.array([[row[c] for c in bundle["columns"]]])
    pred = float(bundle["model"].predict(x)[0] * bundle.get("scale", 1.0))
    return float(np.clip(pred, 0, 100))


LOW_COVERAGE_TIP = "有效收音太少，大部分音符沒有唱到，請檢查麥克風並靠近收音"


def make_tips(f, scores, max_tips=3):
    """依各面向特徵與分數產生最多 max_tips 條具體建議。"""
    if f["contour"]["note_coverage"] < 0.25:
        return [LOW_COVERAGE_TIP]
    aspect_tips = []
    if f["rhythm"]["early_rate"] > 0.2:
        aspect_tips.append("常常搶拍，試著等伴奏的拍點再進")
    elif f["rhythm"]["late_rate"] > 0.2:
        aspect_tips.append("常常拖拍，進拍可以再早一點")
    if f["contour"]["note_coverage"] < 0.7:
        aspect_tips.append("有不少段落沒有唱到，記得跟著音準線唱完整")
    if scores["expression"] < 50:
        aspect_tips.append("長音可以加一點顫音或音量變化，聽起來會比較有感情")

    pitch_tips = []
    sung_errs = [
        p["cent_error"] for p in f["per_note"]
        if p["cent_error"] is not None and p.get("coverage", 1.0) >= 0.3
    ]
    if len(sung_errs) >= 4:
        med_err = float(np.median(sung_errs))
        if abs(med_err) >= 35:
            direction = "偏高" if med_err > 0 else "偏低"
            pitch_tips.append(f"整體音準{direction}約 {abs(med_err):.0f} cent，可對照伴奏微調音高")

    bad_pitch = sorted(
        [p for p in f["per_note"] if p["cent_error"] is not None and abs(p["cent_error"]) >= 50],
        key=lambda p: -abs(p["cent_error"]),
    )
    for p in bad_pitch[:2]:
        direction = "偏高" if p["cent_error"] > 0 else "偏低"
        label = f"「{p['lyric']}」" if p["lyric"] else f"第 {p['index'] + 1} 個音"
        pitch_tips.append(f"{p['start']:.1f} 秒的{label}{direction} {abs(p['cent_error']):.0f} cent")

    # 保留名額給非音準面向，避免單音異常擠掉節奏／漏唱／表現力建議
    pitch_slots = max(1, max_tips - len(aspect_tips)) if pitch_tips else 0
    tips = pitch_tips[:pitch_slots] + aspect_tips
    return tips[:max_tips] or ["表現很穩定，可以挑戰困難模式！"]


NO_NOTES_TIP = "唱的時間太短，還沒有可以評分的音符"


def score(features, strict=True):
    if features.get("no_notes"):
        return {"overall": 0, "pitch": 0, "rhythm": 0, "contour": 0, "expression": 0, "tips": [NO_NOTES_TIP]}
    s = rule_scores(features, strict=strict)
    row = None

    for target in ("pitch", "rhythm", "expression"):
        if (MODELS_DIR / f"{target}.joblib").exists():
            if row is None:
                row = flatten(features)
            pred = _predict_with_model(target, row)
            if pred is not None:
                s[target] = round(pred)

    overall = 0.4 * s["pitch"] + 0.25 * s["rhythm"] + 0.2 * s["contour"] + 0.15 * s["expression"]
    if (MODELS_DIR / "overall.joblib").exists():
        if row is None:
            row = flatten(features)
        pred_overall = _predict_with_model("overall", row)
        if pred_overall is not None:
            overall = pred_overall

    return {"overall": round(overall), **s, "tips": make_tips(features, s)}