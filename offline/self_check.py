"""原唱自我校正迴圈（任意歌曲匯入，#6）。

道理：原唱本人唱的一定是對的。用「原唱的音高」照前端的規則判分，被判錯的音符 = 答案有問題 → 自動修正。

judge_all：照抄 frontend/note-judge.js 的 judgeNote（判斷窗前後各放寬 50 ms、先折八度再取中位數、
           覆蓋率 < 0.3 → 未判定）。應有格數 = 音符長度 ÷ HOP_SEC（輸入資料的 hop，0.01 s）。

self_check 的修正規則（每輪對每個音符依序檢查）：
  1. removed：音符範圍內原唱幾乎沒聲音（有聲範圍 < 0.1 s）→ 刪掉（多半是伴奏殘留造成的假音符）
  2. trim：音符比原唱有聲的範圍長／短超過 0.1 s → 邊界改成原唱有聲的範圍
  3. octave：沒折八度的中位數和目標差 12 的倍數 → 搬到正確八度
     （前端判分不管八度，所以八度錯誤不會被判錯，要另外抓）
  4. pitch：原唱的中位數離目標 > 50 cent → 改成中位數四捨五入
  5. merged：短於 0.2 s、照前端規則（判斷窗前後放寬 50 ms）原唱也唱不中的音符 → 併進音高較近的鄰居
     （多半是滑音過渡：放寬的判斷窗混進隔壁音符的格子，中位數被拉走；它本來就不該是獨立的音符）
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scoring.pitch_utils import HOP_SEC, fold_cents  # noqa: E402

WINDOW_PAD_SEC = 0.05   # 同 frontend/note-judge.js
MIN_COVERAGE = 0.3      # 同 frontend/note-judge.js
MIN_NOTE_SEC = 0.1
MERGE_MAX_SEC = 0.2
MERGE_GAP_SEC = 0.05
EASY, HARD = 100, 50
PASS_EASY, PASS_HARD = 0.98, 0.90


def judge_all(notes, times, midi, tolerance: int) -> list[dict | None]:
    """每個音符 → {"centError", "hit"} 或 None（未判定）。"""
    times = np.asarray(times, dtype=float)
    midi = np.asarray(midi, dtype=float)
    voiced = np.isfinite(midi)
    out = []
    for n in notes:
        sel = voiced & (times >= n["start"] - WINDOW_PAD_SEC) & (times < n["end"] + WINDOW_PAD_SEC)
        m = midi[sel]
        expected = (n["end"] - n["start"]) / HOP_SEC
        if len(m) == 0 or len(m) < MIN_COVERAGE * expected:
            out.append(None)
            continue
        cents = float(np.median(fold_cents(m - n["midi"])))
        out.append({"centError": cents, "hit": abs(cents) < tolerance})
    return out


def _sung(n, times, midi):
    sel = np.isfinite(midi) & (times >= n["start"] - 1e-9) & (times < n["end"] - 1e-9)
    return times[sel], midi[sel]


def _is_octave_error(raw_median: float, target: int) -> bool:
    diff = round(raw_median) - target
    return diff != 0 and diff % 12 == 0


def _repair_once(notes, times, midi, fixed, index_of):
    out = []
    for n in notes:
        idx = index_of[id(n)]
        t, m = _sung(n, times, midi)
        if len(t) == 0 or (t[-1] + HOP_SEC - t[0]) < MIN_NOTE_SEC:
            fixed.append({"index": idx, "reason": "removed", "before": dict(n), "after": None})
            continue
        new = dict(n)
        lo, hi = round(float(t[0]), 3), round(float(t[-1] + HOP_SEC), 3)
        if abs(lo - n["start"]) > MIN_NOTE_SEC or abs(hi - n["end"]) > MIN_NOTE_SEC:
            new["start"], new["end"] = lo, hi
            fixed.append({"index": idx, "reason": "trim", "before": dict(n), "after": dict(new)})
        raw = float(np.median(m))
        if _is_octave_error(raw, new["midi"]):
            reason = "octave"
        elif abs(float(np.median(fold_cents(m - new["midi"])))) > HARD:
            reason = "pitch"
        else:
            reason = None
        if reason:
            before = dict(new)
            new["midi"] = int(round(raw))
            fixed.append({"index": idx, "reason": reason, "before": before, "after": dict(new)})
        index_of[id(new)] = idx
        out.append(new)
    return out


def _merge_short_misses(notes, times, midi, fixed, index_of):
    """規則 5：短音符原唱也唱不中 → 併進音高較近的鄰居（鄰居的邊界延伸過來，不留空洞）。"""
    res = judge_all(notes, times, midi, HARD)
    out = [dict(n) for n in notes]
    for n, new in zip(notes, out):
        index_of[id(new)] = index_of[id(n)]
    drop = set()
    for i, (n, r) in enumerate(zip(out, res)):
        if r is None or r["hit"] or n["end"] - n["start"] >= MERGE_MAX_SEC or len(out) < 2:
            continue
        _, m = _sung(n, times, midi)
        frag = float(np.median(m)) if len(m) else float(n["midi"])
        # 只併進「相連」的鄰居（中間空隙 ≤ MERGE_GAP_SEC），否則延伸邊界會蓋到沒唱的地方
        nbrs = [j for j in (i - 1, i + 1) if 0 <= j < len(out) and j not in drop
                and (n["start"] - out[j]["end"] if j < i else out[j]["start"] - n["end"]) <= MERGE_GAP_SEC]
        if not nbrs:
            continue
        j = min(nbrs, key=lambda j: abs(out[j]["midi"] - frag))
        before = dict(out[j])
        if j < i:
            out[j]["end"] = n["end"]
        else:
            out[j]["start"] = n["start"]
        drop.add(i)
        fixed.append({"index": index_of[id(n)], "reason": "merged", "before": dict(n), "after": dict(out[j]),
                      "into": index_of[id(out[j])], "neighbour_before": before})
    return [n for i, n in enumerate(out) if i not in drop]


def _hit_rate(notes, times, midi, tolerance):
    res = judge_all(notes, times, midi, tolerance)
    return sum(1 for r in res if r and r["hit"]) / max(1, len(res))


def self_check(notes, times, midi, max_rounds: int = 3) -> tuple[list[dict], dict]:
    """回傳 (修正後的 notes, 報告)。不會改到輸入的 notes。"""
    times = np.asarray(times, dtype=float)
    midi = np.asarray(midi, dtype=float)
    current = [dict(n) for n in notes]
    index_of = {id(n): i for i, n in enumerate(current)}
    fixed: list[dict] = []
    rounds = 0
    for rounds in range(1, max_rounds + 1):
        before = len(fixed)
        current = _repair_once(current, times, midi, fixed, index_of)
        current = _merge_short_misses(current, times, midi, fixed, index_of)
        if len(fixed) == before:
            break
    octave_errors = 0
    for n in current:
        _, m = _sung(n, times, midi)
        if len(m) and _is_octave_error(float(np.median(m)), n["midi"]):
            octave_errors += 1
    easy = _hit_rate(current, times, midi, EASY)
    hard = _hit_rate(current, times, midi, HARD)
    report = {
        "rounds": rounds,
        "fixed": fixed,
        "easy_hit_rate": easy,
        "hard_hit_rate": hard,
        "octave_errors": octave_errors,
        "passed": easy >= PASS_EASY and hard >= PASS_HARD and octave_errors == 0,
    }
    return current, report


DISAGREE_CENTS = 100


def frontend_check(notes, times_front, midi_front, times_ref, midi_ref) -> dict:
    """用前端的偵測器（pitchy）結果照前端規則判一次 → 等同瀏覽器重播的命中率（幾秒就跑完，不用開瀏覽器）。

    只回報、不改音符：分離出來的人聲比真人麥克風髒，pitchy 在上面判不到（unjudged）或誤判的音符，
    真人唱時不一定判不到（12/05 簡單愛：原唱判不到的音符，真人判不到的比例 23%，其他音符 24%，沒有差別）。
    detector_disagree：pitchy 和參考偵測器（pYIN）在同一個音符差超過 100 cent → 列出來給人看。
    """
    front = {tol: judge_all(notes, times_front, midi_front, tol) for tol in (EASY, HARD)}
    ref = judge_all(notes, times_ref, midi_ref, EASY)
    judged = [r for r in front[EASY] if r is not None]
    disagree = [{"index": i, "start": n["start"], "pitchy_cents": round(a["centError"]), "ref_cents": round(b["centError"])}
                for i, (n, a, b) in enumerate(zip(notes, front[EASY], ref))
                if a and b and abs(a["centError"] - b["centError"]) > DISAGREE_CENTS]

    def rate(res):
        j = [r for r in res if r is not None]
        return sum(r["hit"] for r in j) / max(1, len(j))

    return {"notes": len(notes), "unjudged": len(notes) - len(judged),
            "easy_hit_rate": rate(front[EASY]), "hard_hit_rate": rate(front[HARD]),
            "detector_disagree": disagree}
