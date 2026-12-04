
"""W3 Vibrato: additional time-domain regularity validation.

Reads W3 v2 CSV and rechecks spectral vibrato candidates.
Preserves all old results and production scoring code.

Outputs:
  experiments/results/w3_vibrato_song2_v3.csv
  experiments/results/w3_vibrato_song6_v3.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import librosa
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scoring.pitch_utils import detect_pitch, hz_to_midi


def temporal_check(midi_segment, hop_sec):
    """Check 4-8 Hz cycles in a pitch segment.

    Returns diagnostic fields, not a production scoring value.
    """
    midi = np.asarray(midi_segment, dtype=float)

    def failed(reason, peaks=0, troughs=0,
               cycle_cv=np.nan, coverage=0.0):
        return {
            "temporal_pass": False,
            "temporal_reason": reason,
            "peak_count": peaks,
            "trough_count": troughs,
            "cycle_cv": cycle_cv,
            "coverage": coverage,
        }

    if len(midi) < 10 or hop_sec <= 0:
        return failed("Too short")

    voiced = np.isfinite(midi)

    if voiced.mean() < 0.80:
        return failed("Insufficient voiced pitch")

    if voiced.sum() < 4:
        return failed("Too few pitch values")

    # Reconstruct only short gaps; v2 has already rejected
    # windows with excessively long unvoiced intervals.
    x = np.arange(len(midi))
    pitch = np.interp(x, x[voiced], midi[voiced])
    cents = pitch * 100.0

    # Remove linear pitch drift.
    trend = np.polyval(np.polyfit(x, cents, 1), x)
    residual = cents - trend

    spread = float(
        np.percentile(residual, 90)
        - np.percentile(residual, 10)
    )

    # Use a minimum prominence to reduce tiny noise peaks.
    prominence = max(12.0, 0.18 * spread)

    # Minimum separation corresponds approximately to
    # the shortest allowed 8 Hz cycle.
    sample_rate = 1.0 / hop_sec
    min_distance = max(
        1, int(np.floor(sample_rate / 8.0))
    )

    peaks, _ = find_peaks(
        residual,
        prominence=prominence,
        distance=min_distance,
    )

    troughs, _ = find_peaks(
        -residual,
        prominence=prominence,
        distance=min_distance,
    )

    npk = len(peaks)
    ntr = len(troughs)

    if npk < 4 or ntr < 4:
        return failed(
            "Insufficient complete oscillations",
            npk, ntr,
        )

    peak_periods = np.diff(peaks) * hop_sec
    trough_periods = np.diff(troughs) * hop_sec

    peak_median = float(np.median(peak_periods))
    trough_median = float(np.median(trough_periods))

    min_period = 1.0 / 8.0
    max_period = 1.0 / 4.0

    if not (
        min_period <= peak_median <= max_period
        and min_period <= trough_median <= max_period
    ):
        return failed(
            "Cycle frequency outside 4-8 Hz",
            npk, ntr,
        )

    # CV = standard deviation / mean of cycle intervals.
    peak_cv = float(
        np.std(peak_periods) / np.mean(peak_periods)
    )
    trough_cv = float(
        np.std(trough_periods) / np.mean(trough_periods)
    )
    cycle_cv = max(peak_cv, trough_cv)

    duration_frames = max(1, len(midi) - 1)

    coverage = min(
        (peaks[-1] - peaks[0]) / duration_frames,
        (troughs[-1] - troughs[0]) / duration_frames,
    )

    if cycle_cv > 0.28:
        return failed(
            "Irregular oscillation periods",
            npk, ntr, cycle_cv, coverage,
        )

    if coverage < 0.55:
        return failed(
            "Oscillation not sustained",
            npk, ntr, cycle_cv, coverage,
        )

    return {
        "temporal_pass": True,
        "temporal_reason": "OK",
        "peak_count": npk,
        "trough_count": ntr,
        "cycle_cv": cycle_cv,
        "coverage": float(coverage),
    }


def synthetic_regression():
    """Check time-domain behavior against known synthetic signals."""
    rng = np.random.default_rng(42)
    hop = 0.05
    t = np.arange(0, 4.0, hop)

    cases = {
        "Flat": (np.full_like(t, 69.0), False),
        "5.5Hz vibrato": (
            69.0 + 0.35 * np.sin(2 * np.pi * 5.5 * t),
            True,
        ),
        "7Hz vibrato": (
            69.0 + 0.30 * np.sin(2 * np.pi * 7.0 * t),
            True,
        ),
        "Slow glide": (69.0 + 0.4 * t, False),
        "Random jitter": (
            69.0 + rng.normal(0, 0.35, len(t)),
            False,
        ),
    }

    print("\nSynthetic temporal regression:")

    failures = []

    for name, (signal, expected) in cases.items():
        result = temporal_check(signal, hop)
        actual = result["temporal_pass"]
        passed = actual == expected

        print(
            f"  {'PASS' if passed else 'FAIL'} "
            f"{name}: detected={actual}, "
            f"reason={result['temporal_reason']}"
        )

        if not passed:
            failures.append(name)

    if failures:
        raise RuntimeError(
            "Synthetic temporal checks failed: "
            + ", ".join(failures)
        )


def validate_song(song, audio_start, duration=60.0):
    csv_path = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_v2.csv"
    )
    audio_path = (
        ROOT / "data" / "songs" / song / "vocals.wav"
    )

    df = pd.read_csv(csv_path)

    print(f"\n[{song}] Loading audio...", flush=True)

    y, sr = librosa.load(
        audio_path,
        sr=22050,
        mono=True,
        offset=audio_start,
        duration=duration,
    )

    print(f"[{song}] Running pYIN...", flush=True)

    times, f0, voiced, rms = detect_pitch(
        y, sr, method="pyin"
    )
    times = np.asarray(times, dtype=float) + audio_start
    midi = np.asarray(hz_to_midi(f0), dtype=float)

    if len(times) < 2 or len(times) != len(midi):
        raise ValueError("Invalid pitch detector result")

    hop_sec = float(np.median(np.diff(times)))

    # Preserve original v2 spectral classification.
    df["spectral_candidate_v2"] = (
        df["is_vibrato"].fillna(0).astype(int)
    )

    df["temporal_pass"] = 0
    df["temporal_reason"] = "Not a spectral candidate"
    df["peak_count"] = 0
    df["trough_count"] = 0
    df["cycle_cv"] = np.nan
    df["coverage"] = 0.0

    # New classification; v2 remains in spectral_candidate_v2.
    df["is_vibrato"] = 0

    old_candidates = df.index[
        df["spectral_candidate_v2"] == 1
    ]

    for idx in old_candidates:
        row = df.loc[idx]

        start = float(row["start_sec"])
        end = float(row["end_sec"])

        # Match the v2 frames by window start and duration.
        center = int(np.argmin(np.abs(times - start)))
        window_frames = int(round((end - start) / hop_sec))
        segment = midi[
            center:center + window_frames
        ]

        result = temporal_check(segment, hop_sec)

        df.at[idx, "temporal_pass"] = int(
            result["temporal_pass"]
        )
        df.at[idx, "temporal_reason"] = (
            result["temporal_reason"]
        )
        df.at[idx, "peak_count"] = result["peak_count"]
        df.at[idx, "trough_count"] = result["trough_count"]
        df.at[idx, "cycle_cv"] = result["cycle_cv"]
        df.at[idx, "coverage"] = result["coverage"]

        df.at[idx, "is_vibrato"] = int(
            result["temporal_pass"]
        )

    output = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_v3.csv"
    )
    df.to_csv(output, index=False)

    print(
        f"[{song}] Original spectral candidates: "
        f"{len(old_candidates)}"
    )
    print(
        f"[{song}] After temporal validation: "
        f"{int(df['is_vibrato'].sum())}"
    )

    columns = [
        "start_sec",
        "end_sec",
        "dominant_hz",
        "periodicity",
        "peak_count",
        "trough_count",
        "cycle_cv",
        "coverage",
        "temporal_reason",
        "is_vibrato",
    ]

    print(
        df.loc[old_candidates, columns].to_string(
            index=False
        )
    )

    print(f"[{song}] Saved: {output}")


if __name__ == "__main__":
    synthetic_regression()
    validate_song("song6", audio_start=0.0)
    validate_song("song2", audio_start=33.0)
