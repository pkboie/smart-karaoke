from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
FEATURES = ROOT / "data/features"
OUTPUT = RESULTS
OUTPUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 150,
    "savefig.dpi": 300,
})

# ==================================================
# Part 1: E6 Feature Ablation
# ==================================================

tags = [
    ("Full model", ""),
    ("No Pitch", "_drop_pitch"),
    ("No Rhythm", "_drop_rhythm"),
    ("No Contour", "_drop_contour"),
    ("No Expression", "_drop_expression"),
]

tables = {}

for name, suffix in tags:
    path = RESULTS / f"e4_e4_v4_vib_overall{suffix}.csv"
    tables[name] = pd.read_csv(path).set_index("model")

full = tables["Full model"]
models = ["Ridge", "RandomForest"]

fig, ax = plt.subplots(figsize=(12, 6))

x = np.arange(len(tags))
width = 0.32

colors = {
    "Ridge": "#60A5FA",
    "RandomForest": "#1D4ED8",
}

for j, model in enumerate(models):

    rows = pd.DataFrame([
        tables[name].loc[model] for name, _ in tags
    ])

    rho = rows["per_song_rho"].to_numpy(float)
    low = rows["per_song_ci_low"].to_numpy(float)
    high = rows["per_song_ci_high"].to_numpy(float)

    if not np.all((low <= rho) & (rho <= high)):
        raise ValueError(f"Invalid confidence intervals: {model}")

    xpos = x + (j - 0.5) * width

    bars = ax.bar(
        xpos, rho, width,
        color=colors[model],
        label=model,
        yerr=[rho - low, high - rho],
        capsize=4,
        error_kw={"elinewidth": 1.2}
    )

    for bar, value, upper in zip(bars, rho, high):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            upper + 0.014,
            f"{value:.3f}",
            ha="center",
            fontsize=9
        )

# Pitch-only baseline

baseline = full.loc["Baseline (Pitch-only)"]

value = float(baseline["per_song_rho"])
low = float(baseline["per_song_ci_low"])
high = float(baseline["per_song_ci_high"])

ax.bar(
    5, value, 0.45,
    color="#94A3B8",
    yerr=[[value - low], [high - value]],
    capsize=4
)

ax.text(
    5, high + 0.014,
    f"{value:.3f}",
    ha="center",
    fontsize=9
)

# Constant mean baseline: Spearman is undefined

ax.text(
    6, 0.045, "N/A",
    ha="center",
    color="#64748B",
    fontweight="bold"
)

ax.set_xticks(np.arange(7))
ax.set_xticklabels(
    [name for name, _ in tags]
    + ["Pitch-only\nbaseline", "Mean\nbaseline"]
)

ax.axhline(0, color="#64748B", linewidth=0.8)
ax.set_ylim(-0.25, 1.0)
ax.set_ylabel("Mean per-song Spearman rho")
ax.set_title(
    "E6: Feature Group Ablation",
    loc="left",
    fontweight="bold",
    fontsize=19
)

ax.legend(frameon=False, loc="upper right")
ax.grid(axis="y", alpha=0.16)
ax.set_axisbelow(True)

fig.text(
    0.125, 0.025,
    "Error bars: 95% stratified bootstrap CI. "
    "Mean baseline has undefined within-song rho.",
    fontsize=9,
    color="#475569"
)

fig.tight_layout(rect=[0, 0.07, 1, 1])

fig.savefig(
    OUTPUT / "e6_feature_ablation_final.png",
    bbox_inches="tight"
)

fig.savefig(
    OUTPUT / "e6_feature_ablation_final.svg",
    bbox_inches="tight"
)

plt.close(fig)

print("\n=== E6 ABLATION ===")

for model in models:
    original = float(
        tables["Full model"].loc[model, "per_song_rho"]
    )
    removed = float(
        tables["No Expression"].loc[model, "per_song_rho"]
    )

    print(
        f"{model}: {original:.4f} -> {removed:.4f}, "
        f"drop = {original - removed:.4f}"
    )

# ==================================================
# Part 2: Reconstruct formal E4 analysis data
# ==================================================

keys = ["song", "singer_id"]

base_columns = [
    "pitch.median_abs_cents",
    "pitch.hit_rate_50c",
    "pitch.hit_rate_100c",
    "rhythm.median_abs_onset_ms",
    "rhythm.early_rate",
    "rhythm.late_rate",
    "contour.interval_accuracy",
    "contour.note_coverage",
    "expression.vibrato_cents",
    "expression.dynamics_std",
]

vibrato_columns = [
    "vibrato_band_energy",
    "vibrato_band_rms_cents",
    "vibrato_periodicity",
    "vibrato_detected_ratio",
]

feature_columns = base_columns + vibrato_columns

base = pd.read_csv(
    FEATURES / "features_e4_leakfree.csv"
)

vibrato = pd.read_csv(
    FEATURES / "features_vibrato_experimental.csv"
)

labels = pd.read_csv(
    ROOT / "data/datasets/acapella/labels.csv"
)

for name, table in [
    ("E4", base),
    ("Vibrato", vibrato),
    ("Labels", labels)
]:
    table["song"] = table["song"].astype(str).str.strip()
    table["singer_id"] = pd.to_numeric(
        table["singer_id"], errors="raise"
    )

    if table[keys].isna().any().any():
        raise ValueError(f"Missing merge keys in {name}")

    if table.duplicated(keys).any():
        raise ValueError(f"Duplicate merge keys in {name}")

    if len(table) != 132:
        raise ValueError(
            f"Expected 132 rows in {name}, got {len(table)}"
        )

# Preserve formal E4 features.
# Import ONLY the four reference-independent vibrato features.

data = base[keys + base_columns].merge(
    vibrato[keys + vibrato_columns],
    on=keys,
    how="inner",
    validate="one_to_one"
)

data = data.merge(
    labels,
    on=keys,
    how="inner",
    validate="one_to_one"
)

if len(data) != 132:
    raise ValueError(f"Unexpected merged row count: {len(data)}")

if sorted(data.groupby("song").size().tolist()) != [22] * 6:
    raise ValueError("Expected six songs with 22 singers each")

if "overall" in data.columns:
    overall_col = "overall"
elif "overall_performance" in data.columns:
    overall_col = "overall_performance"
else:
    raise ValueError(
        f"Cannot find overall label: {data.columns.tolist()}"
    )

data[feature_columns + [overall_col]] = (
    data[feature_columns + [overall_col]]
    .apply(pd.to_numeric, errors="raise")
)

if not np.isfinite(
    data[feature_columns + [overall_col]].to_numpy(float)
).all():
    raise ValueError("NaN or Inf detected in analysis data")

print("\n=== DATA VALIDATION ===")
print("Rows:", len(data))
print("Features:", len(feature_columns))
print("Overall label:", overall_col)
print(data.groupby("song").size().to_string())

data.to_csv(
    OUTPUT / "e6_formal_analysis_data.csv",
    index=False
)

# ==================================================
# Part 3: Single-feature correlation
# ==================================================

# Expected directions are hypotheses, not ground truth.
# Old vibrato and dynamics do not have a strictly
# monotonic expected relationship with singing quality.

metadata = [
    ("pitch.median_abs_cents", "Pitch median error", "Pitch", "-"),
    ("pitch.hit_rate_50c", "Pitch hit rate (50c)", "Pitch", "+"),
    ("pitch.hit_rate_100c", "Pitch hit rate (100c)", "Pitch", "+"),
    ("rhythm.median_abs_onset_ms", "Onset median error", "Rhythm", "-"),
    ("rhythm.early_rate", "Early onset rate", "Rhythm", "-"),
    ("rhythm.late_rate", "Late onset rate", "Rhythm", "-"),
    ("contour.interval_accuracy", "Interval accuracy", "Contour", "+"),
    ("contour.note_coverage", "Note coverage", "Contour", "+"),
    ("expression.vibrato_cents", "Legacy vibrato cents", "Expression", "?"),
    ("expression.dynamics_std", "Dynamics std", "Expression", "?"),
    ("vibrato_band_energy", "4-8 Hz band energy", "Expression", "+"),
    ("vibrato_band_rms_cents", "4-8 Hz band RMS", "Expression", "+"),
    ("vibrato_periodicity", "Vibrato periodicity", "Expression", "+"),
    ("vibrato_detected_ratio", "Vibrato detected ratio", "Expression", "+"),
]

def spearman(x, y):
    x = pd.Series(x).reset_index(drop=True)
    y = pd.Series(y).reset_index(drop=True)

    if x.nunique() < 2 or y.nunique() < 2:
        return np.nan

    return x.rank().corr(y.rank())

records = []

for feature, label, group, expected in metadata:

    song_rhos = {
        str(song): spearman(part[feature], part[overall_col])
        for song, part in data.groupby("song")
    }

    valid = [
        value for value in song_rhos.values()
        if np.isfinite(value)
    ]

    mean_rho = np.mean(valid) if valid else np.nan

    pooled_rho = spearman(
        data[feature],
        data[overall_col]
    )

    if expected == "?" or not np.isfinite(mean_rho):
        agreement = "not specified"
    elif mean_rho == 0:
        agreement = "zero"
    else:
        agreement = (
            "agree"
            if (mean_rho > 0) == (expected == "+")
            else "opposite"
        )

    records.append({
        "feature": feature,
        "label": label,
        "group": group,
        "expected_direction": expected,
        "per_song_rho": mean_rho,
        "pooled_rho": pooled_rho,
        "valid_songs": len(valid),
        "direction_agreement": agreement,
        **{
            f"rho_{song}": value
            for song, value in song_rhos.items()
        }
    })

corr = pd.DataFrame(records)

corr.to_csv(
    OUTPUT / "e6_feature_correlations.csv",
    index=False
)

print("\n=== SINGLE-FEATURE CORRELATIONS ===")

print(
    corr[[
        "feature",
        "expected_direction",
        "per_song_rho",
        "pooled_rho",
        "valid_songs",
        "direction_agreement"
    ]].round(4).to_string(index=False)
)

# ==================================================
# Part 4: Correlation visualization
# ==================================================

fig, ax = plt.subplots(figsize=(11, 8))

y = np.arange(len(corr))
values = corr["per_song_rho"].to_numpy(float)

for i, row in corr.iterrows():

    value = row["per_song_rho"]

    if not np.isfinite(value):
        ax.text(0.02, i, "N/A", va="center")
        continue

    color = "#2563EB" if value >= 0 else "#EA580C"

    bar = ax.barh(
        i, value, height=0.65,
        color=color
    )

    if row["direction_agreement"] == "opposite":
        bar[0].set_hatch("///")
        bar[0].set_edgecolor("#334155")

    if row["valid_songs"] < 6:
        note = f" ({row['valid_songs']}/6)"
    else:
        note = ""

    ax.text(
        value + (0.018 if value >= 0 else -0.018),
        i,
        f"{value:+.3f}{note}",
        va="center",
        ha="left" if value >= 0 else "right",
        fontsize=10
    )

labels_plot = [
    f"{r.label}  [exp. {r.expected_direction}]"
    for r in corr.itertuples()
]

ax.set_yticks(y)
ax.set_yticklabels(labels_plot)
ax.invert_yaxis()

ax.axvline(0, color="#475569", linewidth=1)

for separator in [2.5, 5.5, 7.5, 9.5]:
    ax.axhline(
        separator,
        color="#CBD5E1",
        linewidth=0.8,
        linestyle="--"
    )

ax.set_xlim(-1.18, 1.18)

ax.set_xlabel(
    "Mean per-song Spearman rho with human overall rating"
)

ax.set_title(
    "E4 v4 + Vibrato: Single-feature Correlation",
    loc="left",
    fontweight="bold",
    fontsize=18
)

ax.legend(
    handles=[
        Patch(facecolor="#2563EB", label="Positive correlation"),
        Patch(facecolor="#EA580C", label="Negative correlation"),
        Patch(
            facecolor="white",
            edgecolor="#334155",
            hatch="///",
            label="Opposite to expected direction"
        )
    ],
    loc="lower center",
    bbox_to_anchor=(0.5, -0.17),
    ncol=3,
    frameon=False,
    fontsize=9
)

ax.grid(axis="x", alpha=0.15)
ax.set_axisbelow(True)

fig.text(
    0.5, 0.015,
    "132 recordings, six songs. Exp. = hypothesized direction; "
    "? = non-monotonic or unspecified.",
    ha="center",
    fontsize=9,
    color="#475569"
)

fig.tight_layout(rect=[0, 0.08, 1, 1])

fig.savefig(
    OUTPUT / "e6_feature_correlations.png",
    bbox_inches="tight"
)

fig.savefig(
    OUTPUT / "e6_feature_correlations.svg",
    bbox_inches="tight"
)

plt.close(fig)

# ==================================================
# Results
# ==================================================

print("\n=== GENERATED FILES ===")

for name in [
    "e6_feature_ablation_final.png",
    "e6_feature_ablation_final.svg",
    "e6_formal_analysis_data.csv",
    "e6_feature_correlations.csv",
    "e6_feature_correlations.png",
    "e6_feature_correlations.svg",
]:
    print(OUTPUT / name)

print("\nDONE")
