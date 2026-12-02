"""對答案：experiments/inject_errors.py 的注入函式。用法：.venv/bin/python tests/check_inject.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.inject_errors import detune_notes  # noqa: E402

# 10 格、每格 0.1 秒；第 5 格無聲。4 個音符，第 0.9 s 那格不屬於任何音符
times = np.arange(10) * 0.1                      # 0.0 0.1 ... 0.9
midi = np.array([60, 60, 62, 62, 64, np.nan, 64, 65, 65, 67], dtype=float)
notes = [{"start": 0.0, "end": 0.2, "midi": 60}, {"start": 0.2, "end": 0.4, "midi": 62},
         {"start": 0.4, "end": 0.7, "midi": 64}, {"start": 0.7, "end": 0.9, "midi": 65}]
orig = midi.copy()


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    return ok


ok = True
out = detune_notes(times, midi, notes, frac=0.5, cents=100, rng=np.random.default_rng(0))
diff = out - orig
ok &= check("回傳長度不變", len(out) == len(midi))
ok &= check("沒有改到傳進來的 midi", np.array_equal(midi, orig, equal_nan=True))
ok &= check("無聲格仍是 NaN", np.isnan(out[5]))
ok &= check("每格只會 +1.0 或不變", np.all(np.isin(np.round(diff[~np.isnan(diff)], 6), [0.0, 1.0])))
ok &= check("第 0.9 s（不屬於任何音符）不變", out[9] == orig[9])
shifted = [i for i, n in enumerate(notes)
           if np.nanmax(diff[(times >= n["start"] - 1e-9) & (times < n["end"] - 1e-9)]) > 0]
ok &= check(f"4 個音符 × 0.5 = 剛好 2 個被唱偏（實際 {shifted}）", len(shifted) == 2)
whole = all(np.allclose(diff[(times >= notes[i]["start"] - 1e-9) & (times < notes[i]["end"] - 1e-9)
                             & ~np.isnan(orig)], 1.0) for i in shifted)
ok &= check("被挑到的音符，裡面每一格都有升", whole)
again = detune_notes(times, midi, notes, 0.5, 100, np.random.default_rng(0))
ok &= check("同一個 seed 結果一樣", np.array_equal(out, again, equal_nan=True))
low = detune_notes(times, midi, notes, 0.5, -50, np.random.default_rng(0))
ok &= check("cents = -50 → 降 0.5 半音", np.allclose(np.nanmin(low - orig), -0.5))

from experiments.inject_errors import delay_after, scramble_segments  # noqa: E402

t2 = delay_after(times, split_sec=0.5, ms=200)
ok &= check("delay_after：0.5 s 前不動", np.allclose(t2[:5], times[:5]))
ok &= check("delay_after：0.5 s 後 +0.2 s", np.allclose(t2[5:], times[5:] + 0.2))
ok &= check("delay_after：沒有改到 times", np.allclose(times, np.arange(10) * 0.1))

m3 = scramble_segments(midi, frac=0.5, rng=np.random.default_rng(1), seg_frames=3)  # 4 段（3,3,3,1 格）
d3 = m3 - orig
segs = [d3[s:s + 3] for s in range(0, 10, 3)]
changed = [i for i, d in enumerate(segs) if np.nanmax(np.abs(d)) > 0]
ok &= check(f"scramble：4 段 × 0.5 = 2 段被改（實際 {changed}）", len(changed) == 2)
ok &= check("scramble：同一段加的是同一個整數、不為 0",
            all(len(set(np.round(d[~np.isnan(d)], 6))) == 1 and abs(np.nanmax(d)) >= 1 for d in (segs[i] for i in changed)))
ok &= check("scramble：沒有改到 midi", np.array_equal(midi, orig, equal_nan=True))

print("全部通過" if ok else "有錯，再看看")
