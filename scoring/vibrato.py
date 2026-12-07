
"""W3 experimental 4-8 Hz vibrato feature extraction.

Designed for high-resolution pitch frames (~10 ms hop).

Public API:
    analyze_window(midi, hop_sec)
    extract_vibrato_features(frames, window_sec=1.0, step_sec=0.25)

This module does not modify production ML or Demo scoring.
Thresholds are exploratory and require further validation.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks, medfilt


# ------------------------------------------------------------
# Experimental thresholds
# ------------------------------------------------------------

VIBRATO_MIN_HZ = 4.0
VIBRATO_MAX_HZ = 8.0

MIN_VOICED_RATIO = 0.80
MAX_UNVOICED_GAP_SEC = 0.15
MAX_PITCH_RANGE_SEMITONES = 1.5

MIN_BAND_ENERGY = 0.50
MIN_PERIODICITY = 0.60
MIN_BAND_RMS_CENTS = 10.0

MIN_PEAKS = 4
MIN_TROUGHS = 4
MAX_CYCLE_CV = 0.28
MIN_CYCLE_COVERAGE = 0.55

# Reject implausibly abrupt frame-to-frame pitch jumps.
# Threshold is normalized to a 10 ms sampling interval.
MAX_JUMP_CENTS_PER_10MS = 65.0

# Require oscillation in both halves of the window.
MIN_HALF_PEAKS = 2
MIN_HALF_TROUGHS = 2


def _longest_unvoiced_gap(voiced, hop_sec):
    """Return longest consecutive unvoiced interval in seconds."""
    missing = ~voiced

    if not missing.any():
        return 0.0

    padded = np.r_[False, missing, False].astype(int)
    changes = np.diff(padded)

    starts = np.flatnonzero(changes == 1)
    ends = np.flatnonzero(changes == -1)

    return float(np.max(ends - starts) * hop_sec)


def _result(
    *,
    band_energy=0.0,
    band_rms_cents=0.0,
    dominant_hz=0.0,
    periodicity=0.0,
    cycle_cv=0.0,
    temporal_pass=False,
    is_vibrato=False,
    reason="Rejected",
    max_jump_cents_per_10ms=0.0,
    peak_count=0,
    trough_count=0,
    coverage=0.0,
):
    """Create consistent diagnostic output."""
    return {
        "band_energy": float(band_energy),
        "band_rms_cents": float(band_rms_cents),
        "dominant_hz": float(dominant_hz),
        "periodicity": float(periodicity),
        "cycle_cv": float(cycle_cv),
        "temporal_pass": bool(temporal_pass),
        "is_vibrato": bool(is_vibrato),
        "reason": str(reason),
        "max_jump_cents_per_10ms": float(
            max_jump_cents_per_10ms
        ),
        "peak_count": int(peak_count),
        "trough_count": int(trough_count),
        "coverage": float(coverage),
    }


def analyze_window(midi, hop_sec):
    """Analyze a single pitch window.

    Parameters
    ----------
    midi:
        Uniformly sampled MIDI pitch curve.
        NaN represents an unvoiced frame.
    hop_sec:
        Actual frame spacing in seconds.

    Returns
    -------
    dict | None
        None means the window is unsuitable for analysis.
        Otherwise returns spectral, temporal, and
        discontinuity diagnostics.
    """
    midi = np.asarray(midi, dtype=float)

    if (
        midi.ndim != 1
        or len(midi) < 40
        or not np.isfinite(hop_sec)
        or hop_sec <= 0
    ):
        return None

    sample_rate = 1.0 / hop_sec

    if sample_rate <= 2.0 * VIBRATO_MAX_HZ:
        return None

    voiced = np.isfinite(midi)

    if voiced.mean() < MIN_VOICED_RATIO:
        return None

    if voiced.sum() < 4:
        return None

    if (
        _longest_unvoiced_gap(voiced, hop_sec)
        > MAX_UNVOICED_GAP_SEC + 1e-9
    ):
        return None

    # --------------------------------------------------------
    # Step 1: Check abrupt pitch discontinuities
    # --------------------------------------------------------

    # Only compare genuinely adjacent voiced frames.
    # Do not classify interpolated values as observed jumps.
    adjacent_voiced = voiced[1:] & voiced[:-1]

    if adjacent_voiced.any():
        differences_cents = (
            np.abs(np.diff(midi)[adjacent_voiced]) * 100.0
        )

        normalized_jumps = (
            differences_cents * 0.01 / hop_sec
        )

        max_jump = float(np.max(normalized_jumps))
    else:
        return None

    jump_failed = (
        max_jump > MAX_JUMP_CENTS_PER_10MS
    )

    # --------------------------------------------------------
    # Step 2: Interpolate only short unvoiced gaps
    # --------------------------------------------------------

    x = np.arange(len(midi), dtype=float)

    pitch = np.interp(
        x,
        x[voiced],
        midi[voiced],
    )

    q10, q90 = np.percentile(pitch, [10, 90])

    if q90 - q10 > MAX_PITCH_RANGE_SEMITONES:
        return None

    cents = pitch * 100.0

    # Remove linear drift / slow glides.
    trend = np.polyval(
        np.polyfit(x, cents, 1),
        x,
    )

    residual = cents - trend

    # --------------------------------------------------------
    # Step 3: Frequency-domain analysis
    # --------------------------------------------------------

    window = np.hanning(len(residual))

    spectrum = np.fft.rfft(
        residual * window
    )

    power = np.abs(spectrum) ** 2

    freqs = np.fft.rfftfreq(
        len(residual),
        d=hop_sec,
    )

    band = (
        (freqs >= VIBRATO_MIN_HZ)
        & (freqs <= VIBRATO_MAX_HZ)
    )

    total_band = (
        (freqs > 0)
        & (freqs <= VIBRATO_MAX_HZ)
    )

    band_power = float(power[band].sum())
    total_power = float(power[total_band].sum())

    if band_power <= 1e-12 or total_power <= 1e-12:
        return _result(
            reason="Insufficient vibrato-band energy",
            max_jump_cents_per_10ms=max_jump,
        )

    band_energy = band_power / total_power

    window_power = float(
        np.sum(window ** 2)
    )

    band_rms_cents = float(
        np.sqrt(
            2.0 * band_power
            / (len(residual) * window_power)
        )
    )

    band_freqs = freqs[band]
    band_values = power[band]

    dominant_index = int(
        np.argmax(band_values)
    )

    dominant_hz = float(
        band_freqs[dominant_index]
    )

    # Short-window FFT leakage correction.
    frequency_resolution = sample_rate / len(residual)

    tolerance = max(
        0.5,
        frequency_resolution,
    )

    near_peak = (
        np.abs(band_freqs - dominant_hz)
        <= tolerance + 1e-9
    )

    periodicity = float(
        band_values[near_peak].sum() / band_power
    )

    spectral_pass = bool(
        band_energy >= MIN_BAND_ENERGY
        and periodicity >= MIN_PERIODICITY
        and band_rms_cents >= MIN_BAND_RMS_CENTS
    )

    # --------------------------------------------------------
    # Step 4: Time-domain regularity
    # --------------------------------------------------------

    # Light smoothing helps suppress isolated pitch spikes.
    # At low frame rates, avoid smoothing away the vibrato.
    if sample_rate >= 50:
        smooth = medfilt(
            residual,
            kernel_size=3,
        )
    else:
        smooth = residual.copy()

    spread = float(
        np.percentile(smooth, 90)
        - np.percentile(smooth, 10)
    )

    prominence = max(
        12.0,
        0.18 * spread,
    )

    minimum_distance = max(
        1,
        int(np.floor(sample_rate / VIBRATO_MAX_HZ)),
    )

    peaks, _ = find_peaks(
        smooth,
        prominence=prominence,
        distance=minimum_distance,
    )

    troughs, _ = find_peaks(
        -smooth,
        prominence=prominence,
        distance=minimum_distance,
    )

    peak_count = len(peaks)
    trough_count = len(troughs)

    cycle_cv = 0.0
    coverage = 0.0
    temporal_pass = False
    temporal_reason = "Insufficient complete oscillations"

    if (
        peak_count >= MIN_PEAKS
        and trough_count >= MIN_TROUGHS
    ):
        peak_periods = np.diff(peaks) * hop_sec
        trough_periods = np.diff(troughs) * hop_sec

        peak_median = float(
            np.median(peak_periods)
        )

        trough_median = float(
            np.median(trough_periods)
        )

        min_period = 1.0 / VIBRATO_MAX_HZ
        max_period = 1.0 / VIBRATO_MIN_HZ

        frequency_ok = (
            min_period <= peak_median <= max_period
            and min_period <= trough_median <= max_period
        )

        peak_cv = float(
            np.std(peak_periods)
            / np.mean(peak_periods)
        )

        trough_cv = float(
            np.std(trough_periods)
            / np.mean(trough_periods)
        )

        cycle_cv = max(
            peak_cv,
            trough_cv,
        )

        coverage = float(
            min(
                (peaks[-1] - peaks[0]) / (len(midi) - 1),
                (troughs[-1] - troughs[0]) / (len(midi) - 1),
            )
        )

        # ----------------------------------------------------
        # Step 5: Sustained oscillation check
        # ----------------------------------------------------

        midpoint = len(midi) // 2

        first_peak_count = int(
            np.sum(peaks < midpoint)
        )
        second_peak_count = int(
            np.sum(peaks >= midpoint)
        )

        first_trough_count = int(
            np.sum(troughs < midpoint)
        )
        second_trough_count = int(
            np.sum(troughs >= midpoint)
        )

        sustained = (
            first_peak_count >= MIN_HALF_PEAKS
            and second_peak_count >= MIN_HALF_PEAKS
            and first_trough_count >= MIN_HALF_TROUGHS
            and second_trough_count >= MIN_HALF_TROUGHS
        )

        if not frequency_ok:
            temporal_reason = "Cycle frequency outside 4-8 Hz"

        elif cycle_cv > MAX_CYCLE_CV:
            temporal_reason = "Irregular oscillation periods"

        elif coverage < MIN_CYCLE_COVERAGE:
            temporal_reason = "Oscillation not sustained"

        elif not sustained:
            temporal_reason = "Oscillation concentrated in part of window"

        else:
            temporal_pass = True
            temporal_reason = "OK"

    # --------------------------------------------------------
    # Step 6: Final decision
    # --------------------------------------------------------

    if jump_failed:
        reason = "Abrupt pitch discontinuity"

    elif not spectral_pass:
        reason = "Spectral criteria not met"

    elif not temporal_pass:
        reason = temporal_reason

    else:
        reason = "OK"

    is_vibrato = bool(
        spectral_pass
        and temporal_pass
        and not jump_failed
    )

    return _result(
        band_energy=band_energy,
        band_rms_cents=band_rms_cents,
        dominant_hz=dominant_hz,
        periodicity=periodicity,
        cycle_cv=cycle_cv,
        temporal_pass=temporal_pass,
        is_vibrato=is_vibrato,
        reason=reason,
        max_jump_cents_per_10ms=max_jump,
        peak_count=peak_count,
        trough_count=trough_count,
        coverage=coverage,
    )


def _resample_uniform(valid_frames):
    """Project sorted frames with jittered or duplicate timestamps onto a uniform grid."""
    times = np.asarray([float(f["t"]) for f in valid_frames], dtype=float)
    pos_diffs = np.diff(times)
    pos_diffs = pos_diffs[pos_diffs > 1e-6]
    if len(pos_diffs) == 0:
        return None, 0.0
    hop_sec = float(np.median(pos_diffs))
    if hop_sec <= 0 or 1.0 / hop_sec <= 16.0:
        return None, hop_sec

    t0 = float(times[0])
    t1 = float(times[-1])
    n = int(round((t1 - t0) / hop_sec)) + 1
    midi_sum = np.zeros(n, dtype=float)
    midi_cnt = np.zeros(n, dtype=int)
    for frame in valid_frames:
        value = frame.get("midi")
        if not frame.get("voiced") or value is None:
            continue
        numeric = float(value)
        if not np.isfinite(numeric):
            continue
        idx = int(round((float(frame["t"]) - t0) / hop_sec))
        if 0 <= idx < n:
            midi_sum[idx] += numeric
            midi_cnt[idx] += 1

    midi = np.where(midi_cnt > 0, midi_sum / np.maximum(midi_cnt, 1), np.nan)
    return midi, hop_sec


def extract_vibrato_features(
    frames,
    window_sec=1.0,
    step_sec=0.25,
    resample=False,
):
    """Summarize candidate vibrato across original pitch frames.

    Frames require:
        t: timestamp in seconds
        midi: MIDI pitch or None
        voiced: boolean

    When resample=True, non-uniform or duplicate frame timestamps (common in
    live browser AudioWorklet traces) are projected onto a uniform median-hop
    grid instead of raising ValueError.
    """

    empty = {
        "vibrato_band_energy": 0.0,
        "vibrato_band_rms_cents": 0.0,
        "vibrato_periodicity": 0.0,
        "vibrato_detected_ratio": 0.0,
        "vibrato_valid_windows": 0,
    }

    if (
        not np.isfinite(window_sec)
        or not np.isfinite(step_sec)
        or window_sec <= 0
        or step_sec <= 0
    ):
        raise ValueError("Window and step must be positive")

    valid_frames = [
        frame
        for frame in frames
        if frame.get("t") is not None
    ]

    if len(valid_frames) < 2:
        return dict(empty)

    valid_frames = sorted(
        valid_frames,
        key=lambda frame: float(frame["t"]),
    )

    times = np.asarray(
        [float(frame["t"]) for frame in valid_frames],
        dtype=float,
    )

    if not np.all(np.isfinite(times)):
        raise ValueError("Frame times must be finite")

    intervals = np.diff(times)
    needs_resample = bool(np.any(intervals <= 0))
    if not needs_resample:
        hop_sec = float(np.median(intervals))
        if hop_sec <= 0 or 1.0 / hop_sec <= 16.0:
            return dict(empty)
        needs_resample = not np.allclose(
            intervals,
            hop_sec,
            rtol=0.10,
            atol=0.001,
        )

    if needs_resample:
        if not resample:
            if np.any(intervals <= 0):
                raise ValueError(
                    "Frame timestamps must be unique and increasing"
                )
            raise ValueError(
                "Vibrato requires approximately uniform frame times"
            )
        midi, hop_sec = _resample_uniform(valid_frames)
        if midi is None:
            return dict(empty)
    else:
        pitches = []
        for frame in valid_frames:
            value = frame.get("midi")
            if not frame.get("voiced") or value is None:
                pitches.append(np.nan)
                continue
            numeric = float(value)
            pitches.append(
                numeric if np.isfinite(numeric) else np.nan
            )
        midi = np.asarray(pitches, dtype=float)

    length = max(
        1,
        int(np.ceil(window_sec / hop_sec)),
    )

    step = max(
        1,
        int(round(step_sec / hop_sec)),
    )

    windows = []

    for start in range(
        0,
        len(midi) - length + 1,
        step,
    ):
        result = analyze_window(
            midi[start:start + length],
            hop_sec,
        )

        if result is not None:
            windows.append(result)

    if not windows:
        return dict(empty)

    return {
        "vibrato_band_energy": float(
            np.median([
                result["band_energy"]
                for result in windows
            ])
        ),
        "vibrato_band_rms_cents": float(
            np.median([
                result["band_rms_cents"]
                for result in windows
            ])
        ),
        "vibrato_periodicity": float(
            np.median([
                result["periodicity"]
                for result in windows
            ])
        ),
        "vibrato_detected_ratio": float(
            np.mean([
                result["is_vibrato"]
                for result in windows
            ])
        ),
        "vibrato_valid_windows": len(windows),
    }
