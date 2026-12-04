
"""W3: Real-audio 4-8 Hz vibrato experiment (v2).

Uses shorter overlapping windows and reports rejection reasons.
Does not modify production scoring.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scoring.pitch_utils import detect_pitch, hz_to_midi
from vibrato_analysis import analyze_vibrato


def analyze_song(
    song: str,
    start: float,
    seconds: float,
    window_sec: float = 1.0,
    step_sec: float = 0.25,
):
    import librosa

    path = ROOT / "data" / "songs" / song / "vocals.wav"

    if not path.is_file():
        raise FileNotFoundError(path)

    print(f"\n[{song}] Loading {path.name}", flush=True)

    y, sr = librosa.load(
        path,
        sr=22050,
        mono=True,
        offset=start,
        duration=seconds,
    )

    if len(y) == 0:
        raise ValueError("Selected audio is empty")

    print(
        f"[{song}] Audio: {len(y) / sr:.2f}s, sr={sr}",
        flush=True,
    )
    print(f"[{song}] Running pYIN...", flush=True)

    times, f0, voiced, rms = detect_pitch(
        y, sr, method="pyin"
    )
    midi = np.asarray(hz_to_midi(f0), dtype=float)
    times = np.asarray(times, dtype=float)

    if len(times) < 2 or len(times) != len(midi):
        raise ValueError("Unexpected pitch detector output")

    hop_sec = float(np.median(np.diff(times)))

    if not np.isfinite(hop_sec) or hop_sec <= 0:
        raise ValueError("Invalid pitch frame time interval")

    window_frames = max(
        1, int(np.ceil(window_sec / hop_sec))
    )
    step_frames = max(
        1, int(round(step_sec / hop_sec))
    )

    print(
        f"[{song}] Frames={len(midi)}, "
        f"hop={hop_sec:.6f}s, "
        f"window={window_frames} frames",
        flush=True,
    )

    if len(midi) < window_frames:
        raise ValueError("Audio is shorter than one window")

    rows = []

    for a in range(
        0, len(midi) - window_frames + 1, step_frames
    ):
        b = a + window_frames
        segment = midi[a:b]

        finite_mask = np.isfinite(segment)
        finite = segment[finite_mask]

        voiced_ratio = float(np.mean(finite_mask))

        if len(finite) >= 3:
            q10, q90 = np.percentile(finite, [10, 90])
            pitch_range = float(q90 - q10)
        else:
            pitch_range = float("nan")

        # Pre-filter: relatively stable pitch region.
        stable_pitch = (
            np.isfinite(pitch_range)
            and pitch_range <= 1.5
        )

        # Evaluate the vibrato analyzer even when the
        # region is rejected by pitch stability.
        result = analyze_vibrato(
            segment,
            hop_sec=hop_sec,
            min_duration_sec=window_frames * hop_sec,
            min_voiced_ratio=0.80,
        )

        accepted = bool(
            result.valid and stable_pitch
        )

        if not result.valid:
            reason = result.reason
        elif not stable_pitch:
            reason = "Pitch not sufficiently stable"
        else:
            reason = "OK"

        rows.append({
            "song": song,
            "start_sec": round(
                start + float(times[a]), 3
            ),
            "end_sec": round(
                start + float(times[b - 1]) + hop_sec, 3
            ),
            "voiced_ratio": round(voiced_ratio, 4),
            "pitch_p10_p90_semitones": (
                round(pitch_range, 4)
                if np.isfinite(pitch_range)
                else ""
            ),
            "valid": int(accepted),
            "reason": reason,
            "band_energy": (
                round(result.band_energy, 6)
                if accepted else ""
            ),
            "band_rms_cents": (
                round(result.band_rms_cents, 4)
                if accepted else ""
            ),
            "dominant_hz": (
                round(result.dominant_hz, 4)
                if accepted else ""
            ),
            "periodicity": (
                round(result.periodicity, 6)
                if accepted else ""
            ),
            "is_vibrato": (
                int(result.is_vibrato)
                if accepted else ""
            ),
        })

    output = (
        ROOT / "experiments" / "results"
        / f"w3_vibrato_{song}_v2.csv"
    )
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open(
        "w", newline="", encoding="utf-8"
    ) as fp:
        writer = csv.DictWriter(
            fp, fieldnames=list(rows[0])
        )
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(r["reason"] for r in rows)

    print(f"\n[{song}] Total windows: {len(rows)}")
    print(f"[{song}] Rejection breakdown:")

    for reason, count in counts.most_common():
        print(f"  {reason}: {count}")

    valid = [r for r in rows if r["valid"]]
    candidates = [
        r for r in valid if r["is_vibrato"] == 1
    ]

    print(f"[{song}] Accepted windows: {len(valid)}")
    print(
        f"[{song}] Vibrato candidates: "
        f"{len(candidates)}"
    )

    if valid:
        print(
            f"[{song}] Median band energy: "
            f"{np.median([r['band_energy'] for r in valid]):.3f}"
        )
        print(
            f"[{song}] Median band RMS: "
            f"{np.median([r['band_rms_cents'] for r in valid]):.2f} cents"
        )
        print(
            f"[{song}] Median periodicity: "
            f"{np.median([r['periodicity'] for r in valid]):.3f}"
        )
    else:
        print(
            f"[{song}] No accepted windows. "
            "This does not imply absence of vibrato."
        )

    print(f"[{song}] Saved: {output}")
    return output


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--song",
        required=True,
        choices=["song2", "song6"],
    )
    parser.add_argument(
        "--start", type=float, default=0.0
    )
    parser.add_argument(
        "--seconds", type=float, default=60.0
    )
    parser.add_argument(
        "--window", type=float, default=1.0
    )
    parser.add_argument(
        "--step", type=float, default=0.25
    )

    args = parser.parse_args()

    if args.start < 0 or args.seconds <= 0:
        parser.error("Invalid audio time range")

    if args.window <= 0 or args.step <= 0:
        parser.error("Window and step must be positive")

    analyze_song(
        args.song,
        args.start,
        args.seconds,
        window_sec=args.window,
        step_sec=args.step,
    )


if __name__ == "__main__":
    main()
