"""匯入用的原唱音高與切音符（任意歌曲匯入，#6）。

vocal_pitch：原唱人聲 → 每 10 ms 一格的 MIDI（小數，無聲 = NaN）
  - 先重新取樣到 16 kHz：hop = 160 樣本剛好 10 ms。
    22050 Hz 時 hop 只能是 220 樣本 = 9.977 ms（PR #38 的時間漂移），格子會和 pitchy 的 10 ms 對不齊。
  - 偵測器用 pYIN（E1：乾淨人聲 rpa 最高）。
  - 八度清理：每一格搬到「附近 0.3 秒有聲格的中位數」± 6 半音內。
    偵測器偶爾把一小段判成高／低八度，這一步把它拉回來；真的換八度唱（大跳）會跟著中位數慢慢移過去。
  - 音量門檻：比整首「大聲處」（第 90 百分位）小 GATE_DB 以上的格子 → 無聲。
    分離出來的人聲常殘留很小聲的伴奏（song2：唱歌約 −20 dB、殘留約 −54 dB），
    偵測器只看有沒有音高，會把殘留當成在唱 → 前奏、間奏長出假音符。

make_notes：補短空白 → 中位數平滑 → 遲滯量化 → 短片段併進鄰居（見 make_notes 說明）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scoring.pitch_utils import HOP_SEC, detect_pitch, hz_to_midi  # noqa: E402

PITCH_SR = 16000
OCTAVE_WINDOW_SEC = 0.3
GATE_DB = 25.0


def _octave_cleanup(midi: np.ndarray) -> np.ndarray:
    out = midi.copy()
    half = int(round(OCTAVE_WINDOW_SEC / HOP_SEC / 2))
    for i in np.flatnonzero(np.isfinite(midi)):
        near = midi[max(0, i - half): i + half + 1]
        ref = np.nanmedian(near)
        out[i] = ref + ((midi[i] - ref + 6) % 12) - 6
    return out


def vocal_pitch(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """原唱人聲 → (times 秒, midi 小數；無聲 = NaN)，每 HOP_SEC（0.01 s）一格。"""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    if y.ndim > 1:
        y = y.mean(axis=0) if y.shape[0] < y.shape[1] else y.mean(axis=1)
    if sr != PITCH_SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=PITCH_SR)
    times, f0, voiced, rms = detect_pitch(y, PITCH_SR, method="pyin")
    db = 20 * np.log10(np.asarray(rms, dtype=float) + 1e-9)
    loud_enough = db >= np.percentile(db, 90) - GATE_DB
    midi = np.where(voiced & loud_enough & np.isfinite(f0), hz_to_midi(np.where(np.isfinite(f0), f0, 1.0)), np.nan)
    return np.asarray(times, dtype=float), _octave_cleanup(np.asarray(midi, dtype=float))


SWITCH_SEMITONES = 0.5   # 離目前的半音超過這麼多就換音（= 四捨五入）。半音交界的來回跳由「短片段併進鄰居」處理；
                         # 更黏（例如 0.7）會把唱得稍微偏低的真換音（59.0 → 59.65）黏成一個音
MIN_NOTE_SEC = 0.12      # 比這短的片段併進隔壁音符（不是丟掉）
FILL_GAP_SEC = 0.20      # 同一個音中間短暫無聲（子音、偵測漏掉）≤ 這麼長就補起來
SMOOTH_FRAMES = 11


def _runs(mask):
    """布林陣列 → [(start, end)) 連續為 True 的區段。"""
    d = np.diff(np.r_[False, mask, False].astype(np.int8))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def make_notes(times: np.ndarray, midi: np.ndarray) -> list[dict]:
    """(times, midi) → [{"start", "end", "midi": int, "lyric": ""}]，依時間排序、不重疊。

    和 scoring.pitch_utils.segment_notes_v2 的差別（快歌、轉音多時差很多）：
      - 唱在 59.5 附近 59／60 來回跳切出的碎片，會被併回去，不會變成一堆被丟掉的碎片
      - 太短的片段併進音高比較近的隔壁音符，不是丟掉 → 原唱有在唱的地方不會變成沒有音符
    """
    from scoring.pitch_utils import _median_within_voiced_runs

    times = np.asarray(times, dtype=float)
    m = np.asarray(midi, dtype=float).copy()
    # 1. 同一個音中間的短暫無聲補起來（前後音高差 ≤ 1 半音）
    valid = np.flatnonzero(np.isfinite(m))
    for a, b in zip(valid[:-1], valid[1:]):
        if 1 < b - a and times[b] - times[a] - HOP_SEC <= FILL_GAP_SEC and abs(m[b] - m[a]) <= 1.0:
            m[a + 1:b] = np.linspace(m[a], m[b], b - a + 1)[1:-1]
    sm = _median_within_voiced_runs(m, SMOOTH_FRAMES)

    notes = []
    for a, b in _runs(np.isfinite(sm)):
        # 2. 遲滯量化
        q = np.empty(b - a, dtype=int)
        cur = int(round(sm[a]))
        for k in range(a, b):
            if abs(sm[k] - cur) > SWITCH_SEMITONES:
                cur = int(round(sm[k]))
            q[k - a] = cur
        segs = [[a + s, a + e, int(q[s])] for s, e in
                [(s, e) for s, e in _runs_by_value(q)]]
        # 3. 短片段併進音高比較近的鄰居
        min_frames = int(round(MIN_NOTE_SEC / HOP_SEC))
        while len(segs) > 1:
            short = [i for i, g in enumerate(segs) if g[1] - g[0] < min_frames]
            if not short:
                break
            i = min(short, key=lambda i: segs[i][1] - segs[i][0])
            frag = np.median(sm[segs[i][0]:segs[i][1]])
            nbrs = [j for j in (i - 1, i + 1) if 0 <= j < len(segs)]
            j = min(nbrs, key=lambda j: abs(segs[j][2] - frag))
            lo, hi = min(segs[i][0], segs[j][0]), max(segs[i][1], segs[j][1])
            segs[min(i, j)] = [lo, hi, segs[j][2]]
            del segs[max(i, j)]
            # 併完如果和隔壁同音，也合起來
            k = 0
            while k + 1 < len(segs):
                if segs[k][2] == segs[k + 1][2]:
                    segs[k] = [segs[k][0], segs[k + 1][1], segs[k][2]]
                    del segs[k + 1]
                else:
                    k += 1
        for s0, e0, mm in segs:
            if e0 - s0 < min_frames:          # 整段有聲都太短（雜訊）才丟
                continue
            notes.append({"start": round(float(times[s0]), 3), "end": round(float(times[e0 - 1] + HOP_SEC), 3),
                          "midi": int(mm), "lyric": ""})
    return notes


def _runs_by_value(q):
    """整數陣列 → [(start, end))，每段值相同。"""
    cuts = np.flatnonzero(np.diff(q)) + 1
    edges = np.r_[0, cuts, len(q)]
    return list(zip(edges[:-1], edges[1:]))
