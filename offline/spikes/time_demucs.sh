#!/usr/bin/env bash
# Spike（12/05）：量 Demucs 在這台筆電處理一首歌要多久。
# 用 song6 的人聲 + 伴奏相加，當作「原曲」。輸出放在 $1（預設 /tmp/demucs_spike）。
set -euo pipefail
OUT=${1:-/tmp/demucs_spike}
mkdir -p "$OUT"
.venv/bin/python - "$OUT" <<'PY'
import sys, librosa, numpy as np, soundfile as sf
# song6 的人聲是 22050 Hz 單聲道、伴奏是 44100 Hz 雙聲道 → 人聲重新取樣到 44100、複製成雙聲道再相加
a, sr = sf.read("data/songs/song6/accompaniment.wav", always_2d=True)
v, _ = librosa.load("data/songs/song6/vocals.wav", sr=sr, mono=True)
n = min(len(v), len(a)); sf.write(f"{sys.argv[1]}/song6_mix.wav", a[:n] + v[:n, None], sr)
PY
time .venv-import/bin/python -m demucs --two-stems=vocals -o "$OUT" "$OUT/song6_mix.wav"
