"""對答案：中途停止只評唱到的範圍（extract_features 的 stop_sec）。用法：.venv/bin/python tests/check_partial_score.py

用 song6 原唱人聲當「使用者」：原唱唱到一半就停，分數不該因為後面沒唱而大掉。
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.inject_errors import SR, load_song, to_frames  # noqa: E402
from experiments.pitch_benchmark import detect_pitchy  # noqa: E402
from scoring.features import extract_features  # noqa: E402
from scoring.pitch_utils import HOP_SEC, hz_to_midi  # noqa: E402
from scoring.scorer import score  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


import librosa  # noqa: E402

song, y = load_song("song6", 205)
f0 = detect_pitchy(y, SR)
times = np.arange(len(f0)) * HOP_SEC
rms = np.resize(librosa.feature.rms(y=y, frame_length=2048, hop_length=int(SR * HOP_SEC))[0], len(f0))
frames = to_frames(times, hz_to_midi(f0), rms)


def frames_before(sec):
    return [f for f in frames if f["t"] < sec]


full = score(extract_features(song, frames))
part = score(extract_features(song, frames_before(30), stop_sec=30))
old_part = score(extract_features(song, frames_before(30)))
print(f"  唱完 {full['overall']}　前 30 s（stop_sec）{part['overall']}　前 30 s（舊行為）{old_part['overall']}")
check("前 30 s 停止 vs. 唱完：總分差 ≤ 5", abs(full["overall"] - part["overall"]) <= 5)
check("走向不因沒唱後面而掉", part["contour"] >= full["contour"] - 5)
check("不給 stop_sec 時行為不變", score(extract_features(song, frames))["overall"] == full["overall"])
tiny = score(extract_features(song, frames_before(1.0), stop_sec=1.0))
check("唱 1 秒就停：不丟例外、0 分、有提示", tiny["overall"] == 0 and "太短" in tiny["tips"][0])

f30 = extract_features(song, frames_before(30), stop_sec=30)
check("per_note 仍回傳全部音符", len(f30["per_note"]) == len(song["notes"]))
check("沒評的音符標 skipped", all(p.get("skipped") for p in f30["per_note"] if song["notes"][p["index"]]["end"] > 30)
      and not any(p.get("skipped") for p in f30["per_note"] if song["notes"][p["index"]]["end"] <= 30))
check("per_note 的 index 對應原本音符", [p["index"] for p in f30["per_note"]] == list(range(len(song["notes"]))))

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
