
"""W3 experimental 4-8 Hz vibrato analysis (#5).

This module is experimental and does not change the production
feature extraction or rule-based scoring behavior.

Requires: numpy
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np


@dataclass
class VibratoResult:
    valid: bool
    reason: str
    band_energy: float
    band_rms_cents: float
    dominant_hz: float
    periodicity: float
    is_vibrato: bool


def analyze_vibrato(
    midi_curve,
    hop_sec=0.05,
    min_duration_sec=2.0,
    min_voiced_ratio=0.85,
):
    """Analyze periodic pitch modulation in the 4-8 Hz band.

    Input:
        midi_curve: uniformly sampled MIDI pitches, NaN for unvoiced
        hop_sec: seconds between frames (0.05 means 20 Hz)

    Output:
        A VibratoResult containing frequency-band measurements.

    Notes:
        - Slow pitch trends are removed by linear detrending.
        - Very short or heavily unvoiced segments are rejected.
        - This is a candidate feature, not a validated singing score.
    """
    midi = np.asarray(midi_curve, dtype=float)

    def invalid(reason):
        return VibratoResult(
            valid=False,
            reason=reason,
            band_energy=0.0,
            band_rms_cents=0.0,
            dominant_hz=0.0,
            periodicity=0.0,
            is_vibrato=False,
        )

    if midi.ndim != 1 or hop_sec <= 0:
        return invalid("Invalid input")

    if len(midi) * hop_sec < min_duration_sec:
        return invalid("Segment too short")

    sample_rate = 1.0 / hop_sec

    if sample_rate <= 16.0:
        return invalid("Sampling rate too low for 8 Hz analysis")

    voiced = np.isfinite(midi)
    voiced_ratio = float(np.mean(voiced))

    if voiced_ratio < min_voiced_ratio:
        return invalid("Insufficient voiced frames")

    if voiced.sum() < 3:
        return invalid("Too few valid pitch values")

    # Reject long gaps rather than reconstructing missing singing.
    missing = ~voiced
    if missing.any():
        padded = np.r_[False, missing, False].astype(int)
        transitions = np.diff(padded)
        starts = np.flatnonzero(transitions == 1)
        ends = np.flatnonzero(transitions == -1)
        max_gap = int(np.max(ends - starts))
        if max_gap * hop_sec > 0.15 + 1e-9:
            return invalid("Unvoiced gap too long")

    # Interpolate only short missing stretches.
    x = np.arange(len(midi), dtype=float)
    pitch = np.interp(x, x[voiced], midi[voiced])

    # Convert semitone MIDI pitch to cents.
    cents = pitch * 100.0

    # Linear detrending removes static pitch and slow glides.
    trend = np.polyval(np.polyfit(x, cents, 1), x)
    residual = cents - trend

    # Hann window reduces spectral leakage.
    window = np.hanning(len(residual))
    windowed = residual * window

    spectrum = np.fft.rfft(windowed)
    freqs = np.fft.rfftfreq(len(residual), d=hop_sec)
    power = np.abs(spectrum) ** 2

    band = (freqs >= 4.0) & (freqs <= 8.0)
    non_dc = (freqs > 0.0) & (freqs <= 8.0)

    band_power = float(power[band].sum())
    total_power = float(power[non_dc].sum())

    if total_power <= 1e-12 or band_power <= 1e-12:
        return VibratoResult(
            True, "OK", 0.0, 0.0, 0.0, 0.0, False
        )

    # Fraction of non-DC spectral power lying in 4-8 Hz.
    band_energy = band_power / total_power

    # Recover an RMS-like amplitude estimate in cents.
    # Hann-window correction uses the mean square of the window.
    window_power = float(np.sum(window ** 2))
    band_rms_cents = float(
        np.sqrt(2.0 * band_power / (len(residual) * window_power))
    )

    band_freqs = freqs[band]
    band_powers = power[band]
    peak_index = int(np.argmax(band_powers))
    dominant_hz = float(band_freqs[peak_index])

    # A stable vibrato should concentrate power near a frequency.
    peak_region = np.abs(band_freqs - dominant_hz) <= 0.5
    periodicity = float(
        band_powers[peak_region].sum() / band_power
    )

    # Exploratory thresholds, NOT production scoring thresholds.
    is_vibrato = (
        band_energy >= 0.50
        and periodicity >= 0.60
        and band_rms_cents >= 10.0
    )

    return VibratoResult(
        valid=True,
        reason="OK",
        band_energy=float(band_energy),
        band_rms_cents=band_rms_cents,
        dominant_hz=dominant_hz,
        periodicity=periodicity,
        is_vibrato=bool(is_vibrato),
    )


def run_synthetic_demo():
    """Compare sustained singing patterns with known properties."""
    rng = np.random.default_rng(42)

    hop = 0.05
    duration = 4.0
    t = np.arange(0.0, duration, hop)

    base_midi = 69.0

    scenarios = {
        "Flat pitch": np.full_like(t, base_midi),
        "Regular 5.5 Hz vibrato": (
            base_midi + 0.35 * np.sin(2 * np.pi * 5.5 * t)
        ),
        "Slow pitch glide": base_midi + 0.4 * t,
        "Random pitch jitter": (
            base_midi + rng.normal(0.0, 0.35, size=len(t))
        ),
        "Regular 7 Hz vibrato": (
            base_midi + 0.30 * np.sin(2 * np.pi * 7.0 * t)
        ),
    }

    print("\nW3 - Experimental 4-8 Hz Vibrato Analysis")
    print(f"Sampling rate: {1.0 / hop:.1f} Hz")
    print(f"Duration: {duration:.1f} seconds\n")

    print(
        f"{'Scenario':<27}"
        f"{'Band Energy':>13}"
        f"{'RMS (c)':>11}"
        f"{'Peak Hz':>10}"
        f"{'Periodicity':>14}"
        f"{'Detected':>11}"
    )

    print("-" * 86)

    results = {}

    for name, midi in scenarios.items():
        result = analyze_vibrato(midi, hop_sec=hop)
        results[name] = result

        print(
            f"{name:<27}"
            f"{result.band_energy:>13.3f}"
            f"{result.band_rms_cents:>11.1f}"
            f"{result.dominant_hz:>10.2f}"
            f"{result.periodicity:>14.3f}"
            f"{str(result.is_vibrato):>11}"
        )

    print("\nBasic regression checks:")

    checks = {
        "Flat pitch is not vibrato":
            not results["Flat pitch"].is_vibrato,
        "5.5 Hz regular vibrato detected":
            results["Regular 5.5 Hz vibrato"].is_vibrato,
        "Slow glide is not vibrato":
            not results["Slow pitch glide"].is_vibrato,
        "7 Hz regular vibrato detected":
            results["Regular 7 Hz vibrato"].is_vibrato,
        "Random jitter not classified as stable vibrato":
            not results["Random pitch jitter"].is_vibrato,
    }

    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} - {name}")

    if not all(checks.values()):
        raise SystemExit(
            "One or more synthetic checks failed; "
            "review the exploratory detection thresholds."
        )

    print("\nAll synthetic checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run synthetic vibrato examples",
    )
    args = parser.parse_args()

    run_synthetic_demo()
