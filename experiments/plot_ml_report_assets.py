from pathlib import Path
import numpy as np
import pandas as pd
import librosa
from scipy.signal import detrend
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/results"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.dpi": 300,
})

BLUE = "#2563EB"
GRAY = "#94A3B8"
DARK = "#0F172A"
GREEN = "#059669"

# ==========================================
# 1. Offline Pipeline diagram
# ==========================================

fig, ax = plt.subplots(figsize=(14, 5))
ax.set_xlim(0, 15)
ax.set_ylim(0, 6)
ax.axis("off")

def node(x, y, title, subtitle, color):
    ax.text(
        x, y,
        title + "\n" + subtitle,
        ha="center",
        va="center",
        fontsize=11,
        color=DARK,
        bbox=dict(
            boxstyle="round,pad=0.85",
            facecolor=color,
            edgecolor="#CBD5E1"
        )
    )

def arrow(x1, y1, x2, y2):
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops=dict(
            arrowstyle="-|>",
            color="#64748B",
            lw=1.6
        )
    )

node(1.2, 3.4, "Original Audio", "MP3 / WAV", "#F1F5F9")
node(4.1, 3.4, "Demucs (htdemucs)", "Pretrained DL model", "#DBEAFE")
node(7.3, 4.6, "Vocals", "pYIN pitch extraction", "#F1F5F9")
node(7.3, 2.1, "Accompaniment", "Karaoke playback", "#F1F5F9")
node(10.3, 4.6, "Reference Notes", "Pitch + timing", "#F1F5F9")
node(13.4, 4.6, "Quality Check", "Original replay", "#DCFCE7")
node(13.4, 2.1, "Karaoke Demo", "Notes + audio + lyrics", "#F1F5F9")

arrow(2.35, 3.4, 2.85, 3.4)
arrow(5.55, 3.6, 6.1, 4.35)
arrow(5.55, 3.2, 6.1, 2.35)
arrow(8.6, 4.6, 9.15, 4.6)
arrow(11.5, 4.6, 12.25, 4.6)
arrow(8.65, 2.1, 12.1, 2.1)
arrow(13.4, 4.0, 13.4, 2.7)

ax.text(
    0.1, 5.75,
    "Offline Song Preparation Pipeline",
    fontsize=21,
    fontweight="bold",
    color=DARK
)

ax.text(
    7.5, 0.6,
    "Weimong: 319 notes | Easy 100.0% | Hard 99.4% | "
    "Lyric coverage 100%",
    ha="center",
    fontsize=14,
    color=GREEN,
    fontweight="bold"
)

ax.text(
    7.5, 0.12,
    "End-to-end import quality check, "
    "not an isolated Demucs separation accuracy metric.",
    ha="center",
    fontsize=9,
    color="#64748B"
)

for ext in ["png", "svg"]:
    fig.savefig(
        OUT / f"e6_offline_ml_pipeline.{ext}",
        bbox_inches="tight"
    )

plt.close(fig)

print("Generated offline ML pipeline diagram.")

# ==========================================
# 2. Select a real vocal vibrato candidate
# ==========================================

audio_path = ROOT / "data/songs/song6/vocals.wav"

if not audio_path.exists():
    raise FileNotFoundError(audio_path)

print("Analyzing original singer pitch...")

y, sr = librosa.load(
    audio_path,
    sr=16000,
    mono=True,
    duration=90
)

hop = 160
frame_length = 1024
frame_rate = sr / hop

f0, voiced, probabilities = librosa.pyin(
    y,
    sr=sr,
    fmin=librosa.note_to_hz("C2"),
    fmax=librosa.note_to_hz("C6"),
    frame_length=frame_length,
    hop_length=hop
)

times = librosa.frames_to_time(
    np.arange(len(f0)),
    sr=sr,
    hop_length=hop
)

cents = np.full_like(f0, np.nan, dtype=float)
valid = np.isfinite(f0) & (f0 > 0)
cents[valid] = 1200 * np.log2(f0[valid] / 440.0)

window = int(1.5 * frame_rate)
step = int(0.1 * frame_rate)

best = None

for start in range(0, len(cents) - window + 1, step):

    segment = cents[start:start + window]
    mask = np.isfinite(segment)

    if mask.mean() < 0.95:
        continue

    sample_idx = np.arange(window)

    filled = np.interp(
        sample_idx,
        sample_idx[mask],
        segment[mask]
    )

    if np.ptp(filled) > 250:
        continue

    residual = detrend(filled)

    spectrum = np.abs(
        np.fft.rfft(residual * np.hanning(window), n=1024)
    ) ** 2

    freq = np.fft.rfftfreq(
        1024,
        d=1 / frame_rate
    )

    band = (freq >= 4) & (freq <= 8)
    relevant = (freq >= 1) & (freq <= 15)

    band_ratio = (
        spectrum[band].sum()
        / max(spectrum[relevant].sum(), 1e-12)
    )

    if not np.any(band):
        continue

    peak = freq[band][np.argmax(spectrum[band])]

    overall_peak = freq[relevant][
        np.argmax(spectrum[relevant])
    ]

    if not 4 <= overall_peak <= 8:
        continue

    rms = float(np.sqrt(np.mean(residual ** 2)))

    if rms < 3 or rms > 100:
        continue

    quality = float(band_ratio * rms)

    if best is None or quality > best["quality"]:
        best = {
            "start": start,
            "pitch": filled - np.median(filled),
            "peak": float(peak),
            "rms": rms,
            "quality": quality
        }

if best is None:
    raise RuntimeError(
        "No suitable vibrato candidate in first 90 seconds."
    )

start = best["start"]
relative_time = np.arange(window) / frame_rate
start_sec = times[start]

print(
    f"Vibrato candidate: song6 at {start_sec:.2f}s, "
    f"spectral peak {best['peak']:.2f} Hz"
)

# ==========================================
# 3. Combine waveform and ML correlations
# ==========================================

corr = pd.read_csv(
    OUT / "e6_feature_correlations.csv"
).set_index("feature")

names = [
    "expression.vibrato_cents",
    "vibrato_band_energy",
    "vibrato_band_rms_cents",
    "vibrato_periodicity",
    "vibrato_detected_ratio"
]

short_names = [
    "Legacy vibrato",
    "4-8 Hz energy",
    "4-8 Hz RMS",
    "Periodicity",
    "Detected ratio"
]

values = corr.loc[names, "per_song_rho"].to_numpy()

fig, (ax1, ax2) = plt.subplots(
    1, 2,
    figsize=(13, 5.5),
    gridspec_kw={"width_ratios": [1.1, 1]}
)

ax1.plot(
    relative_time,
    best["pitch"],
    color=BLUE,
    linewidth=2
)

ax1.axhline(
    0,
    color=GRAY,
    linestyle="--",
    linewidth=1
)

ax1.set_xlabel("Time within selected excerpt (s)")
ax1.set_ylabel("Pitch relative to median (cents)")
ax1.set_title(
    "Original vocal pitch",
    loc="left",
    fontweight="bold"
)

ax1.grid(alpha=0.18)

ax1.text(
    0.03, 0.96,
    f"Song6: {start_sec:.2f} s\n"
    f"Estimated spectral peak: {best['peak']:.2f} Hz",
    transform=ax1.transAxes,
    va="top",
    fontsize=10,
    bbox=dict(
        facecolor="white",
        edgecolor="#CBD5E1",
        alpha=0.9
    )
)

xx = np.arange(len(values))

bars = ax2.barh(
    xx,
    values,
    color=[GRAY] + [BLUE] * 4,
    height=0.65
)

ax2.set_yticks(xx)
ax2.set_yticklabels(short_names)
ax2.invert_yaxis()
ax2.set_xlim(-0.25, 0.85)
ax2.axvline(0, color=GRAY, linewidth=1)

for i, v in enumerate(values):
    ax2.text(
        v + (0.015 if v >= 0 else -0.015),
        i,
        f"{v:+.3f}",
        va="center",
        ha="left" if v >= 0 else "right"
    )

ax2.set_xlabel("Mean per-song Spearman rho")
ax2.set_title(
    "Correlation with human overall rating",
    loc="left",
    fontweight="bold"
)

ax2.grid(axis="x", alpha=0.18)
ax2.set_axisbelow(True)

fig.suptitle(
    "Domain Knowledge: 4-8 Hz Vibrato Features",
    fontsize=19,
    fontweight="bold"
)

fig.text(
    0.5, 0.02,
    "Left: automatically selected real-audio candidate, "
    "not a manually annotated vibrato ground truth. "
    "Right: formal E4 analysis, n=132.",
    ha="center",
    color="#64748B",
    fontsize=9
)

fig.tight_layout(rect=[0, 0.07, 1, 0.91])

for ext in ["png", "svg"]:
    fig.savefig(
        OUT / f"e6_vibrato_design.{ext}",
        bbox_inches="tight"
    )

plt.close(fig)

print("Generated vibrato design diagram.")
print("DONE")
