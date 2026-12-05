"""歌詞逐字對齊（任意歌曲匯入，#6）。備案演算法：不用 AI（Task 1 spike：AI 對歌聲不準）。

estimate_offset：lrc 的時間常和音檔整體差幾秒（版本不同、前奏長度不同）。
  在 ±search_sec 內每 0.05 s 試一個偏移，看「每一行開頭」是不是剛好是人聲起唱：
    分數 = 行首之後 0.3 s 的有聲比例 − 行首之前 0.3 s 的有聲比例（起唱 = 前面安靜、後面有聲 → 接近 1）
  取所有行的平均，最高分的偏移就是答案；最高分本身當信心（0–1）。

align_lyrics：套上偏移後，每個音符歸到「起點落在哪一行時間範圍」的那一行，再把該行的字（sung_units）分給音符：
  - 字數 = 音符數：一字一音
  - 字 < 音符（拖長音、轉音）：第一個音符放第一個字；其他字放在「前面空隙最大」的音符上
    （換字通常要換氣或發子音 → 音符之間有小空隙；同一個字拖長，音符是連著的）
  - 字 > 音符：前面一字一音，多的字全部合併到最後一個音符（同 song6 現有的「問我」）
  - 該行沒有音符：字的時間在該行時間範圍內平均分配
  字比音符多、或該行沒有音符 → 列入 low_confidence_lines。
"""
from __future__ import annotations

import numpy as np

from offline.lrc import sung_units

ONSET_WIN_SEC = 0.3
STEP_SEC = 0.05
LINE_TOL_SEC = 0.3      # 音符可以比行首早一點點開始（lrc 時間是人工打的）
LAST_LINE_SEC = 8.0     # 最後一行沒有結束時間時，往後最多算幾秒
COVERAGE_PAD_SEC = 0.5  # 算歌詞覆蓋率時，每行前後放寬
MAX_SEC_PER_UNIT = 1.0  # 一行最長 = 字數 × 1 s + 2 s（lrc 下一行隔很久時，不讓這一行一路延伸）
LINE_EXTRA_SEC = 2.0


def offset_scores(lines, times, midi, search_sec: float = 15.0) -> tuple[np.ndarray, np.ndarray]:
    """每個候選偏移（每 STEP_SEC 一個）的起唱分數。沒有歌詞行或人聲全無聲 → 空陣列。"""
    times = np.asarray(times, dtype=float)
    voiced = np.isfinite(np.asarray(midi, dtype=float))
    offs = np.round(np.arange(-search_sec, search_sec + 1e-9, STEP_SEC), 3)
    if not lines or not voiced.any():
        return offs[:0], offs[:0]
    # 先把有聲比例做成累加表，每個視窗 O(1)
    cum = np.r_[0.0, np.cumsum(voiced)]
    hop = float(np.median(np.diff(times)))
    t0 = float(times[0])

    def frac(lo, hi):
        a = int(np.clip(np.ceil((lo - t0) / hop - 1e-9), 0, len(times)))
        b = int(np.clip(np.ceil((hi - t0) / hop - 1e-9), 0, len(times)))
        return (cum[b] - cum[a]) / max(1, b - a) if b > a else 0.0

    starts = [l["start"] for l in lines]
    scores = np.array([np.mean([frac(s + o, s + o + ONSET_WIN_SEC) - frac(s + o - ONSET_WIN_SEC, s + o) for s in starts])
                       for o in offs])
    return offs, scores


ANCHOR_SILENCE_SEC = 3.0   # 錨點：前面至少安靜這麼久（前奏）
ANCHOR_MIN_SEC = 0.5       # 錨點：開口後 ANCHOR_LOOK_SEC 內至少有這麼多有聲時間（短音效、喘氣不算）
ANCHOR_LOOK_SEC = 1.5
ANCHOR_BRIDGE_SEC = 0.15   # 算「連續唱」時，可以跨過的短暫無聲
ANCHOR_WIN_SEC = 0.4       # 有錨點時，只在錨點 ± 這麼多秒內找偏移（簡單愛一小節 2.5 s，±0.75 會碰到隔壁小節的峰值）


def first_voice_anchor(lines, times, midi) -> float | None:
    """前奏安靜後「第一次持續開口」的時間 − lrc 第一行時間；找不到回傳 None。

    為什麼需要：節奏很規律的歌（簡單愛），整首歌詞往前／後移一個小節，「行首剛好有人開口」的程度幾乎一樣，
    只看分數會選錯小節。前奏結束後第一次開口一定是第一句，是最可靠的證據。
    """
    if not lines:
        return None
    times = np.asarray(times, dtype=float)
    voiced = np.isfinite(np.asarray(midi, dtype=float))
    idx = np.flatnonzero(voiced)
    if len(idx) == 0:
        return None
    # 有聲格連成段（中間無聲 ≤ ANCHOR_BRIDGE_SEC 視為連續）
    runs, st = [], idx[0]
    for a, b in zip(idx[:-1], idx[1:]):
        if times[b] - times[a] > ANCHOR_BRIDGE_SEC:
            runs.append((times[st], times[a])); st = b
    runs.append((times[st], times[idx[-1]]))
    hop = float(np.median(np.diff(times)))
    prev_end = float(times[0]) - ANCHOR_SILENCE_SEC
    for a, b in runs:
        sung = voiced[(times >= a) & (times < a + ANCHOR_LOOK_SEC)].sum() * hop
        if a - prev_end >= ANCHOR_SILENCE_SEC and sung >= ANCHOR_MIN_SEC:
            return float(a) - lines[0]["start"]
        prev_end = b
    return None


def estimate_offset(lines, times, midi, search_sec: float = 15.0) -> tuple[float, float]:
    """回傳 (偏移秒數, 信心 0–1)；套用方式：lrc 時間 + 偏移 = 音檔時間。

    有錨點（first_voice_anchor）時只在錨點 ± ANCHOR_WIN_SEC 內找；錨點附近分數 > 0 → 信心至少 0.6
    （錨點是和分數無關的另一個證據）。
    """
    offs, scores = offset_scores(lines, times, midi, search_sec)
    if len(offs) == 0:
        return 0.0, 0.0
    anchor = first_voice_anchor(lines, times, midi)
    window = np.ones(len(offs), dtype=bool)
    if anchor is not None and abs(anchor) <= search_sec:
        window = np.abs(offs - anchor) <= ANCHOR_WIN_SEC
    best = scores[window].max()
    # 分數一樣時選 |偏移| 小的
    i = min(np.flatnonzero(window & (scores >= best - 1e-9)), key=lambda k: abs(offs[k]))
    # 信心 = 最高分比「一般偏移」突出多少（z 分數）：z ≤ 2 → 0，z ≥ 5 → 1
    # 不能直接用最高分：真歌常常一句接一句沒換氣，行首前面不安靜，最高分本來就低（song6 只有 0.29）
    spread = scores.std()
    if best <= 0:
        conf = 0.0
    elif spread < 1e-9:
        conf = 1.0
    else:
        conf = float(np.clip(((best - np.median(scores)) / spread - 2.0) / 3.0, 0.0, 1.0))
    if anchor is not None and not window.all() and best > 0:
        conf = max(conf, 0.6)
    return float(offs[i]), conf


ONSET_NEAR_SEC = 0.08   # 音符起點離人聲起音點這麼近 → 這個音符是新的字
ONSET_SNAP_SEC = 0.15   # 字的開始時間：這個範圍內有起音點就對齊過去（滑音切出的音符常比起音早一點）


def _snap(t: float, onsets: np.ndarray | None, lo: float, hi: float) -> float:
    """t 附近 ONSET_SNAP_SEC 內最近的起音點（必須在 (lo, hi) 之間，保持字的順序）；沒有就回傳 t。"""
    if onsets is None or len(onsets) == 0:
        return t
    near = onsets[(np.abs(onsets - t) <= ONSET_SNAP_SEC) & (onsets > lo) & (onsets < hi)]
    return float(near[np.argmin(np.abs(near - t))]) if len(near) else t


def _pick_char_notes(group: list[dict], k: int, onsets: np.ndarray | None = None) -> list[int]:
    """字 < 音符時：回傳要放字的音符位置（在 group 內的 index，含 0）。

    優先順序：起點附近有人聲起音點 → 前面空隙大 → 接近平均分配的位置。
    """
    m = len(group)
    gaps = [group[i]["start"] - group[i - 1]["end"] for i in range(1, m)]
    ideal = [j * m / k for j in range(1, k)]          # 平均分配時的位置，用來決定平手

    def has_onset(i):
        return onsets is not None and len(onsets) > 0 and \
            float(np.min(np.abs(onsets - group[i]["start"]))) <= ONSET_NEAR_SEC

    def key(i):
        return (not has_onset(i), -round(gaps[i - 1], 2), min(abs(i - p) for p in ideal) if ideal else 0, i)

    chosen = sorted(range(1, m), key=key)[: k - 1]
    return [0] + sorted(chosen)


SPLIT_EDGE_SEC = 0.08   # 長音符裡的起音點，離音符頭尾至少這麼遠才拿來切


def _split_segments(group: list[dict], k: int, onsets: np.ndarray | None) -> tuple[list[tuple[int, float]], bool]:
    """字 (k) 比音符多時，把音符切成 k 段 → [(音符 index, 段的開始時間)]，依時間排序。

    1. 每個音符先是一段
    2. 還不夠 → 用音符裡面的人聲起音點切（每次切「目前最長的那段」，在那段裡選最靠中間的起音點）
    3. 起音點用完還不夠 → 把最長的段從中間切開（平手切後面的，句尾常是拖長的音）
    回傳的 bool = 有沒有用到第 3 步（猜的 → 低信心行）。
    """
    segs = [[j, n["start"], n["end"]] for j, n in enumerate(group)]
    cands = []
    if onsets is not None:
        for j, n in enumerate(group):
            cands += [(j, float(o)) for o in onsets
                      if n["start"] + SPLIT_EDGE_SEC < o < n["end"] - SPLIT_EDGE_SEC]
    guessed = False
    while len(segs) < k:
        usable = [(seg, o) for seg in segs for (j, o) in cands if j == seg[0] and seg[1] < o < seg[2]]
        if usable:
            longest = max(seg[2] - seg[1] for seg, _ in usable)
            seg, o = min(((seg, o) for seg, o in usable if seg[2] - seg[1] >= longest - 1e-9),
                         key=lambda p: abs(p[1] - (p[0][1] + p[0][2]) / 2))
            cands.remove((seg[0], o))
        else:
            guessed = True
            longest = max(seg[2] - seg[1] for seg in segs)
            seg = [x for x in segs if x[2] - x[1] >= longest - 1e-9][-1]
            o = (seg[1] + seg[2]) / 2
        segs.insert(segs.index(seg) + 1, [seg[0], o, seg[2]])
        seg[2] = o
    return [(j, t) for j, t, _ in segs], guessed


def align_lyrics(lines, notes, times, midi, ai_chars: list[dict] | None = None,
                 offset: float | None = None, onsets=None) -> tuple[list[dict], list[dict], dict]:
    """回傳 (帶 lyric 的 notes, lyrics_timing 的 lines（含 chars）, 報告)。不改到輸入。

    ai_chars：保留給 AI 對齊；Task 1 結論是備案，傳入會丟 NotImplementedError。
    offset：指定偏移（不估計）；None = 用 estimate_offset。
    onsets：人聲起音點（秒）；有的話，字優先放在有起音點的音符上。
    """
    onsets = None if onsets is None else np.asarray(onsets, dtype=float)
    if ai_chars is not None:
        raise NotImplementedError("AI 對齊未採用（見 docs/superpowers/specs/2026-12-05-spike-results.md）")
    if offset is None:
        offset, conf = estimate_offset(lines, times, midi)
    else:
        conf = 1.0
    out_notes = [{**n, "lyric": ""} for n in sorted(notes, key=lambda n: n["start"])]

    # 每一行的時間範圍（已套偏移）
    spans = []
    for i, l in enumerate(lines):
        lo = l["start"] + offset
        nxt = lines[i + 1]["start"] + offset if i + 1 < len(lines) else None
        hi = l["end"] + offset if l.get("end") is not None else (nxt if nxt is not None else lo + LAST_LINE_SEC)
        if nxt is not None:
            hi = min(hi, nxt)
        hi = min(hi, lo + MAX_SEC_PER_UNIT * len(sung_units(l["text"])) + LINE_EXTRA_SEC)
        spans.append((lo, hi, nxt))

    # 音符歸行：起點落在 [行首 − 容許, 下一行首 − 容許) 且不晚於本行結束
    groups: list[list[int]] = [[] for _ in lines]
    for j, n in enumerate(out_notes):
        for i, (lo, hi, nxt) in enumerate(spans):
            upper = (nxt - LINE_TOL_SEC) if nxt is not None else hi
            if lo - LINE_TOL_SEC <= n["start"] < min(upper, hi + LINE_TOL_SEC):
                groups[i].append(j)
                break

    out_lines, low = [], []
    for i, l in enumerate(lines):
        units = sung_units(l["text"])
        lo, hi, _ = spans[i]
        idx = groups[i]
        chars = []
        if not units:
            pass
        elif not idx:
            low.append(i)
            step = (hi - lo) / len(units)
            chars = [{"text": u, "start": round(lo + k * step, 3), "end": round(lo + (k + 1) * step, 3)}
                     for k, u in enumerate(units)]
        else:
            group = [out_notes[j] for j in idx]
            k, m = len(units), len(group)
            if k > m:
                # 字比音符多：同音高連唱的幾個字被切成一個長音符 → 把長音符切成段，一字一段
                segs, guessed = _split_segments(group, k, onsets)
                if guessed:
                    low.append(i)
            else:
                segs = [(s, group[s]["start"]) for s in _pick_char_notes(group, k, onsets)]
            # 每個字 = 一段（音符 index, 開始時間）；同一個音符上的字合併成它的 lyric
            per_note: dict[int, list[str]] = {}
            for u, (s, _) in zip(units, segs):
                per_note.setdefault(s, []).append(u)
            for s, us in per_note.items():
                group[s]["lyric"] = "".join(us)
            starts = [(u, t) for u, (_, t) in zip(units, segs)]
            # 字的結束 = 下一個字開始；最後一個字 = 這行最後一個音符結束
            line_end = group[-1]["end"]
            for q in range(len(starts)):
                prev = starts[q - 1][1] if q > 0 else -np.inf
                nxt_t = starts[q + 1][1] if q + 1 < len(starts) else line_end
                starts[q] = (starts[q][0], _snap(starts[q][1], onsets, prev, nxt_t))
            for q, (u, st) in enumerate(starts):
                en = starts[q + 1][1] if q + 1 < len(starts) else line_end
                chars.append({"text": u, "start": round(st, 3), "end": round(en, 3)})
        start = min([lo] + [c["start"] for c in chars])
        end = max([hi if l.get("end") is not None else lo] + [c["end"] for c in chars])
        out_lines.append({"start": round(start, 3), "end": round(end, 3), "text": l["text"], "chars": chars})

    # 歌詞覆蓋率：原唱有聲的格子，有多少落在某一行歌詞的時間範圍內（lrc 版本不對、少一段 → 很低）
    times_a = np.asarray(times, dtype=float)
    voiced = np.isfinite(np.asarray(midi, dtype=float))
    inside = np.zeros(len(times_a), dtype=bool)
    for lo, hi, _ in spans:
        inside |= (times_a >= lo - COVERAGE_PAD_SEC) & (times_a < hi + COVERAGE_PAD_SEC)
    coverage = float((voiced & inside).sum() / voiced.sum()) if voiced.any() else 0.0

    report = {"offset_sec": offset, "offset_confidence": conf, "low_confidence_lines": low,
              "lyric_coverage": round(coverage, 4)}
    return out_notes, out_lines, report
