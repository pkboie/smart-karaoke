
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

SONGS = {
    "song6": RESULTS / "inject_song6_w3_trace.csv",
    "song2": RESULTS / "inject_song2_w3_trace.csv",
}

datasets = {name: pd.read_csv(path) for name, path in SONGS.items()}


def plot_scores(condition, columns, filename, title, xlabel):
    fig, ax = plt.subplots(figsize=(9, 5))

    for song_name, df in datasets.items():
        subset = df[df["condition"] == condition].sort_values("size")

        baseline = df.loc[df["condition"] == "baseline"].iloc[0]

        for column in columns:
            values = pd.concat([
                pd.DataFrame({"size": [0], column: [baseline[column]]}),
                subset[["size", column]],
            ]).sort_values("size")

            ax.plot(
                values["size"],
                values[column],
                marker="o",
                label=f"{song_name} - {column.capitalize()}",
            )

    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Score")
    ax.set_ylim(0, 105)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    output = RESULTS / filename
    fig.savefig(output, dpi=180)
    plt.close(fig)
    print(f"Saved: {output}")


plot_scores(
    "shift_all",
    ["pitch", "rhythm"],
    "w3_pitch_shift.png",
    "W3: Pitch Shift vs. Pitch / Rhythm Scores",
    "Pitch shift (cents)",
)

plot_scores(
    "delay_all",
    ["rhythm"],
    "w3_global_delay.png",
    "W3: Global Delay vs. Rhythm Score",
    "Delay (ms)",
)

plot_scores(
    "scramble",
    ["pitch", "contour"],
    "w3_scramble.png",
    "W3: Scramble Ratio vs. Pitch / Contour Scores",
    "Scrambled segments (%)",
)
