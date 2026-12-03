
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from pitch_benchmark import (
    iter_mir1k,
    detect_pitchy,
    sample_at,
    compare_to_reference,
)

from speaker_leakage import mix_speaker_leakage


# 實驗設定
LIMIT = 20
SEED = 0
SNR_DB = 10

OUTPUT_DIR = Path("experiments/results")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CONDITIONS = [
    ("baseline", 0, False),
    ("delay_only", 50, False),
    ("delay_reverb", 50, True),
]

# 讀取 MIR-1K
clips = list(iter_mir1k(LIMIT, SEED))

results = []

total = len(clips) * len(CONDITIONS)
completed = 0

# 進行批次測試
for clip_name, vocals, accompaniment, sr, times_ref, ref_midi in clips:

    for condition, delay_ms, use_reverb in CONDITIONS:

        mixed = mix_speaker_leakage(
            vocals,
            accompaniment,
            sr,
            snr_db=SNR_DB,
            delay_ms=delay_ms,
            use_reverb=use_reverb,
        )

        f0_hz = detect_pitchy(mixed, sr)
        est_midi = sample_at(times_ref, f0_hz)

        metrics = compare_to_reference(ref_midi, est_midi)

        results.append({
            "clip": clip_name,
            "condition": condition,
            "snr_db": SNR_DB,
            "delay_ms": delay_ms,
            "reverb": use_reverb,
            **metrics,
        })

        completed += 1
        print(
            f"[{completed}/{total}] "
            f"{clip_name} | {condition} | "
            f"RPA={metrics['rpa']:.3f}",
            flush=True,
        )

# 儲存逐段結果
df = pd.DataFrame(results)

csv_path = OUTPUT_DIR / "speaker_leakage_20clips.csv"
df.to_csv(csv_path, index=False)

# 計算平均
summary = (
    df.groupby("condition")[
        ["rpa", "rca", "voicing_recall", "voicing_fa"]
    ]
    .mean()
    .reindex([c[0] for c in CONDITIONS])
)

print("\n=== Speaker Leakage Results ===")
print(summary.round(3))
print(f"\nSaved: {csv_path}")

# 產生 RPA 圖表
fig, ax = plt.subplots(figsize=(8, 5))

ax.bar(
    ["Baseline", "Delay Only", "Delay + Reverb"],
    summary["rpa"].to_numpy() * 100,
)

ax.set_title("Speaker Leakage: Pitchy RPA")
ax.set_ylabel("Raw Pitch Accuracy (%)")
ax.set_ylim(0, 100)
ax.grid(axis="y", alpha=0.3)

fig.tight_layout()

figure_path = OUTPUT_DIR / "speaker_leakage_rpa.png"

fig.savefig(figure_path, dpi=300)
plt.close(fig)

print(f"Saved: {figure_path}")
