
"""Plot newly detected vibrato candidates for manual inspection."""

from pathlib import Path
import sys

import librosa
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scoring.pitch_utils import detect_pitch, hz_to_midi
from scoring.vibrato import analyze_window


# Selected new candidates for manual inspection.
TARGETS = {
    "song6": {
        "audio_start": 0.0,
        "starts": [20.45, 26.44],
    },
    "song2": {
        "audio_start": 33.0,
        "starts": [48.71, 76.90],
    },
}


def plot_song(song, config):
    audio_start = config["audio_start"]

    y, sr = librosa.load(
        ROOT / "data" / "songs" / song / "vocals.wav",
        sr=22050,
        mono=True,
        offset=audio_start,
        duration=60.0,
    )

    print(f"[{song}] Detecting pitch...", flush=True)

    times, f0, voiced, rms = detect_pitch(
        y, sr, method="pyin"
    )

    times = np.asarray(times, dtype=float) + audio_start
    midi = np.asarray(hz_to_midi(f0), dtype=float)

    hop = float(np.median(np.diff(times)))
    length = int(np.ceil(1.0 / hop))

    fig, axes = plt.subplots(
        len(config["starts"]),
        1,
        figsize=(11, 3.5 * len(config["starts"])),
        squeeze=False,
    )

    for ax, target in zip(axes.ravel(), config["starts"]):
        start_idx = int(np.argmin(np.abs(times - target)))
        end_idx = start_idx + length

        segment = midi[start_idx:end_idx]
        t = times[start_idx:end_idx]

        if len(segment) < length:
            continue

        result = analyze_window(segment, hop)

        valid = np.isfinite(segment)

        if valid.sum() < 3:
            continue

        cents = (segment - np.nanmedian(segment)) * 100.0

        trend = np.polyval(
            np.polyfit(t[valid], cents[valid], 1),
            t,
        )

        residual = cents - trend

        ax.plot(t, residual, linewidth=1.4)
        ax.axhline(0, linestyle="--", linewidth=0.8)

        ax.set_title(
            f"{song} {t[0]:.2f}-{t[-1]:.2f}s | "
            f"Detected={result['is_vibrato'] if result else False}"
        )
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Pitch deviation (cents)")
        ax.grid(alpha=0.3)

    fig.tight_layout()

    output = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_new_candidates.png"
    )

    fig.savefig(output, dpi=160)
    plt.close(fig)

    print(f"[{song}] Saved: {output}")


if __name__ == "__main__":
    for song, config in TARGETS.items():
        plot_song(song, config)
