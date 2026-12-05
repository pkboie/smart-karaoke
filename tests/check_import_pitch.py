"""對答案：offline/import_pitch.py（原唱音高、切音符）。用法：.venv/bin/python tests/check_import_pitch.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline.import_pitch import make_notes, vocal_pitch  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


def synth(segments, sr=22050):
    """[(midi 或 None, 秒數), ...] → 正弦波（基頻 + 2、3 次泛音），None = 靜音。"""
    parts = []
    for midi, sec in segments:
        t = np.arange(int(sec * sr)) / sr
        if midi is None:
            parts.append(np.zeros_like(t))
            continue
        f = 440.0 * 2 ** ((midi - 69) / 12)
        parts.append(0.3 * np.sin(2 * np.pi * f * t) + 0.1 * np.sin(4 * np.pi * f * t) + 0.05 * np.sin(6 * np.pi * f * t))
    return np.concatenate(parts).astype(np.float32), sr


def spike_octave(midi, times, at):
    out = midi.copy()
    out[int(np.argmin(np.abs(times - at)))] += 12
    return out


y, sr = synth([(60, 0.5), (None, 0.1), (62, 0.5), (None, 0.1), (64, 0.5)])
times, midi = vocal_pitch(y, sr)
check("時間格子每 10 ms", np.allclose(np.diff(times), 0.01))
check("音高和時間一樣長", len(times) == len(midi))
notes = make_notes(times, midi)
check("三個音符", [n["midi"] for n in notes] == [60, 62, 64])
check("邊界誤差 < 50 ms", len(notes) == 3 and all(abs(n["start"] - s) < 0.05 for n, s in zip(notes, [0.0, 0.6, 1.2])))
check("單格八度跳動不產生新音符", len(make_notes(times, spike_octave(midi, times, 0.25))) == 3)
check("輸出欄位", all(set(n) == {"start", "end", "midi", "lyric"} and isinstance(n["midi"], int) for n in notes))
check("依時間排序、不重疊", all(a["end"] <= b["start"] for a, b in zip(notes, notes[1:])))

# 伴奏漏進人聲音軌：很小聲（-40 dB）但有音高 → 不能當成在唱
loud, sr2 = synth([(60, 1.0)])
quiet, _ = synth([(67, 1.0)])
yq = np.concatenate([loud, 0.01 * quiet])
tq, mq = vocal_pitch(yq, sr2)
check("小聲的漏音當作無聲", np.isfinite(mq[(tq > 1.1) & (tq < 1.9)]).mean() < 0.05)
check("大聲的人聲保留", np.isfinite(mq[(tq > 0.1) & (tq < 0.9)]).mean() > 0.9)

# 唱在兩個半音中間（59.3～59.9 來回抖）：不能切成一堆碎片再丟掉，要變成一個完整的音符
tj = np.round(np.arange(0, 1.0, 0.01), 2)
mj = np.repeat([59.35, 59.65] * 5, 10).astype(float)        # 59.35／59.65 每 0.1 s 換一邊（真實資料是慢慢飄）
nj = make_notes(tj, mj)
covered = sum(n["end"] - n["start"] for n in nj)
check("半音交界抖動 → 有聲時間 ≥ 95% 有音符", covered >= 0.95)
check("半音交界抖動 → 不超過 2 個音符", len(nj) <= 2)
# 短的滑音（0.08 s）夾在兩個長音中間：併進旁邊的音符，不留空洞
mg = np.r_[np.full(40, 62.0), np.linspace(62.5, 59.5, 8), np.full(40, 59.0)]
tg = np.round(np.arange(len(mg)) * 0.01, 2)
ng = make_notes(tg, mg)
check("短滑音不留空洞", abs(sum(n["end"] - n["start"] for n in ng) - len(mg) * 0.01) < 0.03)
check("短滑音不變成獨立音符", [n["midi"] for n in ng] == [62, 59])

# 唱得稍微偏低的換音（59.0 → 59.65，各 0.4 s）：是兩個音，不能黏成一個
ms = np.r_[np.full(40, 59.0), np.full(40, 59.65)]
ns_ = make_notes(np.round(np.arange(len(ms)) * 0.01, 2), ms)
check("偏低的半音換音仍切成兩個音", [n["midi"] for n in ns_] == [59, 60])

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
