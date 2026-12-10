"""對答案：整首唱高／唱低（移調）只能扣音準，不能扣走向。用法：python tests/check_shift_contour.py

整首移調不會改變相鄰音的音程，所以走向分數應該和沒移調時一樣；音準在 ±100 cent 以上應接近 0。
用 song6、song2 原唱前 60 秒（真實歌聲）。合成音高太乾淨，抓不到 DTW 對到鄰近音的問題
（tests/test_pitch_rhythm_independence.py 在修正前也會通過）。
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.inject_errors import SR, load_song, run_score, shift_all  # noqa: E402
from scoring.pitch_utils import detect_pitch, hz_to_midi  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


for name in ("song6", "song2"):
    song, y = load_song(name, 60)
    times, f0, _, rms = detect_pitch(y, SR, method="yin")
    midi = hz_to_midi(f0)
    base = run_score(song, times, midi, rms)
    for cents in (-200, -100, 100, 200):
        s = run_score(song, times, shift_all(midi, cents), rms)
        check(f"{name} 整首 {cents:+d} cent：走向 {s['contour']}（未移調 {base['contour']}）差距 ≤ 3",
              abs(s["contour"] - base["contour"]) <= 3)
        check(f"{name} 整首 {cents:+d} cent：音準 {s['pitch']} ≤ 10", s["pitch"] <= 10)
        check(f"{name} 整首 {cents:+d} cent：節奏 {s['rhythm']}（未移調 {base['rhythm']}）差距 ≤ 3",
              abs(s["rhythm"] - base["rhythm"]) <= 3)

print("\n全部通過" if not failed else f"\n{failed} 項失敗")
sys.exit(1 if failed else 0)
