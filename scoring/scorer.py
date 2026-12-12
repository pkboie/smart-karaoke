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


DYN_LO_GOOD, DYN_HI_GOOD = 0.45, 0.95


def expression_parts(f):
    """回傳 (顫音分, 音量起伏分, 顫音權重)，rule_scores 與 make_tips 共用。"""
    expr = f["expression"]
    if "vibrato_band_energy" in expr:
        (e_good, e_bad), (r_good, r_bad) = vibrato_targets(f.get("ref_expression"))
        vib_score = 0.7 * lin(expr["vibrato_band_energy"], e_good, e_bad) + \
            0.3 * lin(expr.get("vibrato_band_rms_cents", 0.0), r_good, r_bad)
        dyn_score = band(expr["dynamics_std"], 0.10, DYN_LO_GOOD, DYN_HI_GOOD, 1.45)
        return vib_score, dyn_score, 0.6
    return (band(expr["vibrato_cents"], 0, 20, 110, 230),
            band(expr["dynamics_std"], 0.10, 0.50, DYN_HI_GOOD, 1.45), 0.5)


def rule_scores(f, strict=True):
    tol = 50 if strict else 100
    # 按結束前漏唱的音符視為沒唱到（錯誤）：覆蓋率過低時扣減各面向得分。
    cov = float(np.clip(f["contour"]["note_coverage"], 0.0, 1.0))
    k = coverage_factor(f)
    pitch = (0.5 * lin(f["pitch"]["median_abs_cents"], 10, tol * 2) +
             0.5 * (f["pitch"]["hit_rate_50c" if strict else "hit_rate_100c"] * 100)) * k
    rhythm = lin(f["rhythm"]["median_abs_onset_ms"], 40, 400) * k
    contour = 0.6 * f["contour"]["interval_accuracy"] * 100 + 0.4 * cov * 100
    vib_score, dyn_score, w_vib = expression_parts(f)
    expression = (w_vib * vib_score + (1 - w_vib) * dyn_score) * k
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
LOW_COVERAGE_TIP = "有效收音太少，大部分音符沒有唱到，請檢查麥克風並靠近收音"

ASPECTS = ("pitch", "rhythm", "contour", "expression")
ASPECT_LABELS = {"pitch": "音準", "rhythm": "節奏", "contour": "旋律走向", "expression": "表現力"}
SEMITONE_HINT = "（1 個半音＝鋼琴上相鄰兩個琴鍵）"


def semitone_text(cents) -> str:
    """把 cent 換成一般人看得懂的「半音」說法（100 cent = 1 個半音）。"""
    c = abs(float(cents))
    if c < 45:
        return "一點點（不到半個半音）"
    if c < 75:
        return "約半個半音"
    n = round(c / 50) / 2  # 取到 0.5 個半音
    return f"約 {n:g} 個半音"


def seconds_text(ms) -> str:
    """把毫秒換成秒，最小顯示到 0.1 秒。"""
    sec = abs(float(ms)) / 1000
    return "不到 0.1 秒" if sec < 0.1 else f"約 {sec:.1f} 秒"


def _pitch_advice(f, score):
    tips = []
    sung = [p for p in f["per_note"]
            if p["cent_error"] is not None and p.get("coverage", 1.0) >= 0.3]
    if len(sung) >= 4:
        med_err = float(np.median([p["cent_error"] for p in sung]))
        if abs(med_err) >= 35:
            direction = "偏高" if med_err > 0 else "偏低"
            tips.append(f"整首歌整體{direction}{semitone_text(med_err)}{SEMITONE_HINT}，"
                        "開口前先聽清楚伴奏的音，再對準起音")

    # 單音建議只挑「真的有唱到、且誤差合理」的音：
    # 覆蓋率太低的音多半只收到零星雜訊；誤差 ≥ 400 cent（接近折疊上限 ±600）
    # 多半是對齊錯或偵測跳音，報出來反而誤導。
    bad = sorted([p for p in sung if 50 <= abs(p["cent_error"]) < MAX_TIP_CENTS],
                 key=lambda p: -abs(p["cent_error"]))
    # 整首偏移時每個音都會偏，再列單音只是重複，所以只在沒有整體偏移時列出
    if bad and not tips:
        parts = []
        for p in bad[:2]:
            direction = "偏高" if p["cent_error"] > 0 else "偏低"
            label = f"「{p['lyric']}」" if p["lyric"] else f"第 {p['index'] + 1} 個音"
            parts.append(f"{p['start']:.1f} 秒的{label}{direction}{semitone_text(p['cent_error'])}")
        tips.append("、".join(parts) + SEMITONE_HINT + "，可以針對這幾句多練幾次")

    if not tips:
        if score >= 80:
            tips.append("音準很穩，大部分的音都唱在正確的高度")
        else:
            tips.append("不少音沒有完全對準，可以放慢速度、看著音準線一句一句練")
    return tips


def _rhythm_advice(f, score):
    r = f["rhythm"]
    onsets = [p["onset_ms"] for p in f["per_note"]
              if p.get("onset_ms") is not None and p.get("coverage", 1.0) >= 0.3]
    early = [o for o in onsets if o < -150]
    late = [o for o in onsets if o > 150]
    if r["early_rate"] > 0.2 and r["early_rate"] >= r["late_rate"]:
        avg = seconds_text(np.median(early)) if early else ""
        return [f"常常搶拍，大約每 {_one_in(r['early_rate'])} 個音就有 1 個太早進，"
                f"平均早了{avg}，試著等伴奏的拍點再開口"]
    if r["late_rate"] > 0.2:
        avg = seconds_text(np.median(late)) if late else ""
        return [f"常常拖拍，大約每 {_one_in(r['late_rate'])} 個音就有 1 個太晚進，"
                f"平均晚了{avg}，可以提早一點吸氣準備"]
    if r["median_abs_onset_ms"] > 150:
        return [f"進拍時間不太穩定，有時早有時晚（平均差{seconds_text(r['median_abs_onset_ms'])}），"
                "可以跟著伴奏的鼓聲打拍子練習"]
    if score >= 80:
        return ["節奏很準，進拍時間幾乎都跟上伴奏"]
    return [f"進拍時間平均差{seconds_text(r['median_abs_onset_ms'])}，再貼近伴奏拍點會更好"]


def _one_in(rate) -> int:
    return max(2, round(1 / max(rate, 1e-9)))


def _contour_advice(f, score):
    c = f["contour"]
    tips = []
    if c["note_coverage"] < 0.7:
        missed = round((1 - c["note_coverage"]) * 100)
        tips.append(f"約有 {missed}% 的音沒有唱到，記得跟著音準線把每一句唱完整")
    if c["interval_accuracy"] < 0.7:
        wrong = round((1 - c["interval_accuracy"]) * 100)
        tips.append(f"約 {wrong}% 的音和下一個音之間的高低變化沒跟上，"
                    "注意旋律是往上還是往下、跳多遠")
    if not tips:
        tips.append("旋律的高低起伏抓得很準" if score >= 80
                    else "旋律大致有跟上，轉音和跳音的地方可以再仔細一點")
    return tips


EXPRESSION_OK = 70


def _expression_advice(f, score):
    vib_score, dyn_score, _ = expression_parts(f)
    dyn = f["expression"]["dynamics_std"]
    tips = []
    if score >= EXPRESSION_OK:  # 分數夠高就不挑細節，避免連原唱都被建議
        return ["顫音和音量變化都很自然，很有感情"]
    if vib_score < 50:
        tips.append("長音的尾巴可以加一點顫音（讓聲音輕輕地上下波動），聽起來會更有感情")
    if dyn < DYN_LO_GOOD and dyn_score < 80:
        tips.append("整首音量太平，主歌可以唱輕一點、副歌再放開唱，會更有層次")
    elif dyn > DYN_HI_GOOD and dyn_score < 80:
        tips.append("音量忽大忽小，試著用穩定的氣息支撐，讓音量變化更平順")
    if not tips:
        tips.append("表現還不錯，可以在情緒高的段落再多一點起伏")
    return tips


_ADVICE_FUNCS = {"pitch": _pitch_advice, "rhythm": _rhythm_advice,
                 "contour": _contour_advice, "expression": _expression_advice}


def make_advice(f, scores):
    """依四個面向（音準／節奏／旋律走向／表現力）各給 1–2 條建議。

    回傳 {"general": [...], "pitch": [...], "rhythm": [...], "contour": [...], "expression": [...]}；
    general 放不屬於單一面向的提示（例如收音太少）。單位一律換成半音、秒等一般人看得懂的說法。
    """
    if f["contour"]["note_coverage"] < 0.25:
        return {"general": [LOW_COVERAGE_TIP], **{a: [] for a in ASPECTS}}
    return {"general": [], **{a: _ADVICE_FUNCS[a](f, scores[a]) for a in ASPECTS}}


def flatten_advice(advice):
    """舊版相容：攤平成「音準：…」形式的字串列表。"""
    tips = list(advice.get("general", []))
    for a in ASPECTS:
        tips += [f"{ASPECT_LABELS[a]}：{t}" for t in advice.get(a, [])]
    return tips


def make_tips(f, scores):
    """舊介面：回傳字串列表。"""
    return flatten_advice(make_advice(f, scores))


NO_NOTES_TIP = "唱的時間太短，還沒有可以評分的音符"


def score(features, strict=True):
    if features.get("no_notes"):
        advice = {"general": [NO_NOTES_TIP], **{a: [] for a in ASPECTS}}
        return {"overall": 0, "pitch": 0, "rhythm": 0, "contour": 0, "expression": 0,
                "tips": [NO_NOTES_TIP], "advice": advice}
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

    advice = make_advice(features, s)
    return {"overall": round(overall), **s, "tips": flatten_advice(advice), "advice": advice}