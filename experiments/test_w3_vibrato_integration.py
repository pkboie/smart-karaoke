
"""Regression tests for the reusable vibrato module."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scoring.vibrato import (
    analyze_window,
    extract_vibrato_features,
)


def make_frames(midi, hop=0.01):
    return [
        {
            "t": float(i * hop),
            "midi": float(value),
            "voiced": True,
        }
        for i, value in enumerate(midi)
    ]


def main():
    rng = np.random.default_rng(42)
    t = np.arange(0.0, 4.0, 0.01)

    cases = {
        "Flat": (
            np.full_like(t, 69.0),
            False,
        ),
        "Regular 5.5Hz": (
            69.0 + 0.35 * np.sin(2 * np.pi * 5.5 * t),
            True,
        ),
        "Regular 7Hz": (
            69.0 + 0.30 * np.sin(2 * np.pi * 7.0 * t),
            True,
        ),
        "Slow glide": (
            69.0 + 0.4 * t,
            False,
        ),
        "Random jitter": (
            69.0 + rng.normal(0, 0.35, len(t)),
            False,
        ),
    }

    for name, (signal, expected) in cases.items():
        result = analyze_window(signal, hop_sec=0.01)
        assert result is not None

        actual = result["is_vibrato"]
        print(f"{name}: {actual}")

        assert actual == expected, (
            f"{name}: expected {expected}, got {actual}"
        )

    summary = extract_vibrato_features(
        make_frames(cases["Regular 5.5Hz"][0])
    )

    assert summary["vibrato_valid_windows"] > 0
    assert summary["vibrato_detected_ratio"] > 0

    print("All W3 vibrato integration tests passed.")


if __name__ == "__main__":
    main()
