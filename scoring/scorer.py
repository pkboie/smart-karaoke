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


FULL_COVERAGE = 0.85  # 正常演唱（含原唱）覆蓋率約 0.93–0.97，達此值即視為唱完整


def coverage_factor(f) -> float:
    """漏唱扣分係數：覆蓋率 ≥ FULL_COVERAGE 不扣，以下線性扣到 0。

    直接乘 note_coverage 會讓唱完整的人也每面向少 3–7 分，
    並讓音準／節奏分數混進「有沒有唱到」。
    """
    cov = float(np.clip(f["contour"]["note_coverage"], 0.0, 1.0))
    return min(1.0, cov / FULL_COVERAGE)


# 顫音的滿分／0 分門檻。固定門檻依 Acapella 人評校正（和人評每首平均 ρ = +0.64）。
VIB_ENERGY_GOOD, VIB_ENERGY_BAD = 0.45, 0.12
VIB_RMS_GOOD, VIB_RMS_BAD = 20.0, 4.0
VIB_ENERGY_FLOOR, VIB_RMS_FLOOR = 0.10, 2.0   # 原唱幾乎沒顫音時，門檻不再往下降


def vibrato_targets(ref):
    """回傳 ((energy 滿分, energy 0 分), (rms 滿分, rms 0 分))。

    song.json 有原唱的 ref_expression 時「和原唱比」：滿分門檻 = min(固定門檻, 原唱的量)，
    0 分門檻依同比例縮小。原唱顫音多的歌（song2、song6）門檻和固定門檻相同；
    不太需要顫音的歌（weimong、simple_love），唱到跟原唱一樣多就滿分，
    不會連原唱也被提示「加一點顫音」。沒有 ref_expression 的舊歌維持固定門檻。
    """
    e_good, r_good = VIB_ENERGY_GOOD, VIB_RMS_GOOD
    if isinstance(ref, dict):
        e_ref, r_ref = ref.get("vibrato_band_energy"), ref.get("vibrato_band_rms_cents")
        if isinstance(e_ref, (int, float)) and np.isfinite(e_ref):
            e_good = float(np.clip(e_ref, VIB_ENERGY_FLOOR, VIB_ENERGY_GOOD))
        if isinstance(r_ref, (int, float)) and np.isfinite(r_ref):
            r_good = float(np.clip(r_ref, VIB_RMS_FLOOR, VIB_RMS_GOOD))
    return ((e_good, e_good * VIB_ENERGY_BAD / VIB_ENERGY_GOOD),
            (r_good, r_good * VIB_RMS_BAD / VIB_RMS_GOOD))


def rule_scores(f, strict=True):
    tol = 50 if strict else 100
    # 按結束前漏唱的音符視為沒唱到（錯誤）：覆蓋率過低時扣減各面向得分。
    cov = float(np.clip(f["contour"]["note_coverage"], 0.0, 1.0))
    k = coverage_factor(f)
    pitch = (0.5 * lin(f["pitch"]["median_abs_cents"], 10, tol * 2) +
             0.5 * (f["pitch"]["hit_rate_50c" if strict else "hit_rate_100c"] * 100)) * k
    rhythm = lin(f["rhythm"]["median_abs_onset_ms"], 40, 400) * k
    contour = 0.6 * f["contour"]["interval_accuracy"] * 100 + 0.4 * cov * 100
    expr = f["expression"]
    if "vibrato_band_energy" in expr:
        (e_good, e_bad), (r_good, r_bad) = vibrato_targets(f.get("ref_expression"))
        vib_score = 0.7 * lin(expr["vibrato_band_energy"], e_good, e_bad) + \
            0.3 * lin(expr.get("vibrato_band_rms_cents", 0.0), r_good, r_bad)
        dyn_score = band(expr["dynamics_std"], 0.10, 0.45, 0.95, 1.45)
        expression = (0.6 * vib_score + 0.4 * dyn_score) * k
    else:
        expression = (0.5 * band(expr["vibrato_cents"], 0, 20, 110, 230) +
                      0.5 * band(expr["dynamics_std"], 0.10, 0.50, 0.95, 1.45)) * k
    return {"pitch": round(pitch), "rhythm": round(rhythm),
            "contour": round(contour), "expression": round(expression)}


_MODEL_CACHE: dict[Path, tuple[float, dict]] = {}


def _load_bundle(model_path: Path) -> dict:
    """載入並快取模型；檔案更新（mtime 改變）時自動重新載入。"""
    mtime = model_path.stat().st_mtime
    cached = _MODEL_CACHE.get(model_path)
    if cached is None or cached[0] != mtime:
        import joblib
        _MODEL_CACHE[model_path] = (mtime, joblib.load(model_path))
    return _MODEL_CACHE[model_path][1]


def _predict_with_model(target: str, row: dict[str, float]) -> float | None:
    """若 models/<target>.joblib 存在則載入預測並縮放至 0–100，否則回傳 None。

    模型需要的特徵欄位缺少或不是有限值時也回傳 None（退回規則式），不讓評分當掉。
    """
    model_path = MODELS_DIR / f"{target}.joblib"
    if not model_path.exists():
        return None
    bundle = _load_bundle(model_path)
    values = [row.get(c) for c in bundle["columns"]]
    if any(v is None or not np.isfinite(v) for v in values):
        return None
    pred = float(bundle["model"].predict(np.array([values], dtype=float))[0] * bundle.get("scale", 1.0))
    return float(np.clip(pred, 0, 100))


MAX_TIP_CENTS = 400
LOW_COVERAGE_TIP ="有效收音太少，大部分音符沒有唱到，請檢查麥克風並靠近收音"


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

    # 單音建議只挑「真的有唱到、且誤差合理」的音：
    # 覆蓋率太低的音多半只收到零星雜訊；誤差 ≥ 400 cent（接近折疊上限 ±600）
    # 多半是對齊錯或偵測跳音，報出來反而誤導。
    bad_pitch = sorted(
        [p for p in f["per_note"]
         if p["cent_error"] is not None and p.get("coverage", 1.0) >= 0.3
         and 50 <= abs(p["cent_error"]) < MAX_TIP_CENTS],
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
    k = coverage_factor(features)  # 模型是用唱完整的資料訓練的，漏唱扣分要另外套上
    row = None

    for target in ("pitch", "rhythm", "expression"):
        if (MODELS_DIR / f"{target}.joblib").exists():
            if row is None:
                row = flatten(features)
            pred = _predict_with_model(target, row)
            if pred is not None:
                s[target] = round(pred * k)

    overall = 0.4 * s["pitch"] + 0.25 * s["rhythm"] + 0.2 * s["contour"] + 0.15 * s["expression"]
    if (MODELS_DIR / "overall.joblib").exists():
        if row is None:
            row = flatten(features)
        pred_overall = _predict_with_model("overall", row)
        if pred_overall is not None:
            overall = pred_overall * k

    return {"overall": round(overall), **s, "tips": make_tips(features, s)}