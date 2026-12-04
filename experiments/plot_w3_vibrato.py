
"""Plot W3 real-audio vibrato candidates.

Reads previously generated v2 CSV files, runs pitch detection,
and plots detrended pitch curves for candidate windows.

Does not modify production scoring.
"""

from pathlib import Path
import sys

import librosa
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scoring.pitch_utils import detect_pitch, hz_to_midi


def plot_candidates(song, audio_start, duration=60.0):
    csv_path = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_v2.csv"
    )

    audio_path = (
        ROOT / "data" / "songs" / song / "vocals.wav"
    )

    df = pd.read_csv(csv_path)
    candidates = df[df["is_vibrato"] == 1].copy()

    if candidates.empty:
        print(f"[{song}] No vibrato candidates")
        return

    print(f"[{song}] Loading audio...", flush=True)

    y, sr = librosa.load(
        audio_path,
        sr=22050,
        mono=True,
        offset=audio_start,
        duration=duration,
    )

    print(f"[{song}] Detecting pitch...", flush=True)

    times, f0, voiced, rms = detect_pitch(
        y, sr, method="pyin"
    )

    times = np.asarray(times, dtype=float) + audio_start
    midi = np.asarray(hz_to_midi(f0), dtype=float)

    count = len(candidates)
    cols = 2
    rows = int(np.ceil(count / cols))

    fig, axes = plt.subplots(
        rows, cols,
        figsize=(12, 3.5 * rows),
        squeeze=False,
    )

    axes = axes.ravel()

    for i, (_, item) in enumerate(candidates.iterrows()):
        ax = axes[i]

        start = float(item["start_sec"])
        end = float(item["end_sec"])

        mask = (times >= start) & (times <= end)
        t = times[mask]
        p = midi[mask]

        finite = np.isfinite(p)

        if finite.sum() < 3:
            ax.set_title("Insufficient pitch values")
            continue

        # Convert MIDI pitch to cents, centered on median.
        cents = (p - np.nanmedian(p)) * 100.0

        # Remove slow linear pitch drift.
        trend = np.polyval(
            np.polyfit(t[finite], cents[finite], 1),
            t,
        )
        residual = cents - trend

        ax.plot(
            t,
            residual,
            linewidth=1.3,
            label="Detrended pitch",
        )

        ax.axhline(
            0,
            color="gray",
            linestyle="--",
            linewidth=0.8,
        )

        ax.set_title(
            f"{start:.2f}-{end:.2f}s | "
            f"{item['dominant_hz']:.2f} Hz | "
            f"periodicity {item['periodicity']:.2f}"
        )

        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Pitch deviation (cents)")
        ax.grid(alpha=0.3)

    for j in range(count, len(axes)):
        axes[j].axis("off")

    fig.suptitle(
        f"W3 Vibrato Candidates - {song}",
        fontsize=15,
    )

    fig.tight_layout()

    output = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_candidates.png"
    )

    fig.savefig(output, dpi=160, bbox_inches="tight")
    plt.close(fig)

    print(f"[{song}] Saved: {output}")


if __name__ == "__main__":
    plot_candidates("song6", audio_start=0.0)
    plot_candidates("song2", audio_start=33.0)
