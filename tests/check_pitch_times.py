"""檢查 detect_pitch() 的時間軸沒有漂移。用法：.venv/bin/python tests/check_pitch_times.py

22050 Hz 時 hop = round(220.5) = 220 個樣本（9.977 ms），以前把每格當成 10 ms，每秒多算 2.27 ms。
做法：40 秒靜音後接一段 440 Hz，偵測到的第一個有聲格應該在 40 秒附近（±50 ms）。
舊的寫法在 22050 Hz 會得到 40.07 秒（再往後唱越久差越多）。
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scoring.pitch_utils import detect_pitch  # noqa: E402

ok = True
for sr in (16000, 22050, 44100):
    onset = 40.0
    t = np.arange(int(sr * 2)) / sr
    y = np.concatenate([np.zeros(int(sr * onset)), 0.5 * np.sin(2 * np.pi * 440 * t)]).astype(np.float32)
    times, f0, voiced, _ = detect_pitch(y, sr, method="yin")
    first = times[np.flatnonzero(voiced)[0]]
    good = abs(first - onset) < 0.05   # 視窗長度會讓第一格提早幾十 ms（16 kHz 視窗 64 ms）
    ok &= good
    print(f"{'PASS' if good else 'FAIL'} {sr} Hz：第一個有聲格 {first:.3f} s（應該約 {onset} s）")
print("全部通過" if ok else "有錯")
sys.exit(0 if ok else 1)
