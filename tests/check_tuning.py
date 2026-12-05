"""對答案：tuning 補償（整首錄音偏離標準音高）。用法：.venv/bin/python tests/check_tuning.py

song6 的伴奏整首低 37 cent：跟著伴奏唱得剛好的人，不能被判成偏低 37 cent。
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from offline.import_song import estimate_tuning_cents  # noqa: E402
from scoring.features import extract_features  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


# 1. 從伴奏量 tuning：三個和弦音整體低 37 cent
sr = 22050
t = np.arange(int(4 * sr)) / sr
y = sum(0.2 * np.sin(2 * np.pi * 440 * 2 ** ((m - 69 - 0.37) / 12) * t) for m in (60, 64, 67, 72))
est = estimate_tuning_cents(y.astype(np.float32), sr)
check(f"伴奏低 37 cent → 量到 −37 ± 5（量到 {est}）", isinstance(est, int) and abs(est + 37) <= 5)
check("標準音高 → 0 ± 5", abs(estimate_tuning_cents(
    sum(0.2 * np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * t) for m in (60, 64, 67)).astype(np.float32), sr)) <= 5)
check("靜音 → 0", estimate_tuning_cents(np.zeros(sr, dtype=np.float32), sr) == 0)

# 2. 評分扣掉 tuning：使用者跟著低 37 cent 的伴奏唱得剛好
notes = [{"start": 0.0, "end": 1.0, "midi": 60, "lyric": ""}, {"start": 1.0, "end": 2.0, "midi": 62, "lyric": ""}]
frames = [{"t": round(k * 0.01, 2), "midi": (60 if k < 100 else 62) - 0.37, "voiced": True, "rms": 0.1} for k in range(200)]
plain = extract_features({"notes": notes, "duration": 2.5}, frames)
tuned = extract_features({"notes": notes, "duration": 2.5, "tuning_cents": -37}, frames)
check("沒補償：判成偏低約 37 cent", abs(plain["pitch"]["median_abs_cents"] - 37) < 3)
check("有補償：誤差約 0", tuned["pitch"]["median_abs_cents"] < 3)
check("有補償：困難模式全命中", tuned["pitch"]["hit_rate_50c"] == 1.0)
check("stop_sec 路徑也補償、而且只扣一次", abs(extract_features({"notes": notes, "duration": 2.5, "tuning_cents": -37}, frames, stop_sec=2.0)["pitch"]["median_abs_cents"]) < 3)
check("沒有 tuning_cents 欄位的舊歌行為不變", extract_features({"notes": notes, "duration": 2.5, "tuning_cents": 0}, frames)["pitch"] == plain["pitch"])

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
