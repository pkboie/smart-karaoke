# Learned Scoring Model vs. Rule-Based Scoring: Why the Demo Uses Rules

> Prepared by #3, 2026-12-17. Sources: the final E4 results in `experiments/results/` and the reproduction scripts listed at the end.

## Summary

- We trained machine-learning scoring models (E4) to predict human judges' scores. The best model (Random Forest, 14 features) reaches a **mean per-song Spearman ρ of 0.68** with the judges, far above the pitch-only baseline (0.10).
- However, the model relies almost entirely on **vibrato**. It learned "does this sound like a trained singer", and **cannot tell a pitch error from a timing error**. In our demo setting it scores the original singer only 28–58, and one model even scores a late performance higher than a correct one.
- The cause is the training data, not the model: Acapella contains **unaccompanied (a cappella) singing**, which our pipeline cannot align with the reference melody, so the measured pitch and rhythm features are wrong.
- The demo therefore uses **rule-based scoring**: scores drop sensibly for each error type, the original singer scores high, and every score can be explained and turned into feedback.

---

## 1. Model architecture

### Training pipeline

```mermaid
flowchart TD
    A["Acapella dataset<br/>6 songs × 22 singers = 132 a cappella recordings"] --> B["Pitch detection<br/>one pitch every 10 ms"]
    R["Original vocals (Teresa Teng)<br/>as the reference melody"] --> C
    B --> C["DTW alignment<br/>with whole-song key and start-time compensation"]
    B --> V["4 features from 4–8 Hz vibrato<br/>no alignment needed"]
    C --> D["Per-note errors"]
    D --> E["10 features<br/>pitch 3 · rhythm 3 · contour 2 · expression 2"]
    E --> F["14 features"]
    V --> F
    F --> M["Ridge / Random Forest"]
    L["Human judges' scores, 0–10"] --> M
    M --> O["Leave-one-song-out CV<br/>mean per-song Spearman ρ"]
```

| Item | Details |
|---|---|
| Data | Acapella (Hugging Face), 132 recordings, each with human scores on 9 aspects (0–10) |
| Targets | Overall, pitch, rhythm, expression (expression = (vibrato + dynamics) / 2); one model per target |
| Features | Pitch 3 (median error, hit rate within ±50 / ±100 cents), rhythm 3 (median onset error, early rate, late rate), contour 2 (interval accuracy, coverage), expression 2 (vibrato depth, loudness variation), plus 4 vibrato features in the 4–8 Hz band (band energy, band RMS, periodicity, detection ratio) |
| Models | Ridge regression (standardized features, α = 1); Random Forest (300 trees, at least 3 samples per leaf) |
| Baselines | Predict the mean; Ridge on a single pitch feature (mimics a typical karaoke machine that only checks pitch) |
| Validation | Leave-one-song-out cross-validation (each fold holds out one whole song); 95% CIs from a stratified bootstrap (singers resampled within each song) |
| Code | Training and evaluation: [`scoring/train.py`](../scoring/train.py); features: [`scoring/features.py`](../scoring/features.py); training data: `data/features/all_e4_v4_vibrato.csv` |

### Data split (training / validation / test)

132 recordings = 6 songs × 22 singers (22 per song). We use **leave-one-song-out cross-validation** with 6 folds:

| Per fold | Count | Notes |
|---|---|---|
| Training | 110 (5 songs × 22 singers) | Fits the model |
| Test | 22 (the held-out song × 22 singers) | A song the model has never seen; used to compute ρ |
| Validation | None | No separate validation set: hyperparameters are fixed (Ridge α = 1; RF 300 trees, at least 3 samples per leaf), with no tuning |

- Each song is the test set exactly once; the 132 out-of-fold predictions from all 6 folds are pooled to compute the metrics.
- We hold out whole songs instead of splitting randomly because **every singer sings all 6 songs**: a random split would put the same person in both training and test and inflate the results. Leave-one-song-out measures generalization to **unseen songs**. Note that the same 22 singers still appear in both training and test (on different songs), so this **does not** show generalization to unseen singers.
- After the 6 folds, the final model is retrained once on all 132 recordings (used only for deployment).
- Limitation: the "best model" is chosen between Ridge and Random Forest on the same test results, with no independent validation set, so 0.68 is slightly optimistic.

### Deployment design (kept, but disabled in the demo)

```mermaid
flowchart LR
    T["Browser recording<br/>pitch + loudness"] --> X["extract_features()"]
    X --> Q{"Is there a model file<br/>for this target in models/?"}
    Q -- yes --> P["Model prediction × 10 → 0–100"]
    Q -- no --> S["Rule-based score (used in demo)"]
    P --> K["× missed-notes penalty"]
    S --> K
    K --> U["Overall, four aspect scores, per-aspect feedback"]
```

`scoring/scorer.py` checks for a model file for each target separately. In the demo, `models/` is empty, so every score is rule-based. Contour has no matching human label in Acapella, so it is always rule-based.

---

## 2. Model results (E4)

![E4 final comparison](../experiments/results/e4_final_overall_rho.png)

Overall score, mean per-song Spearman ρ [95% CI]:

| | Pitch only (baseline) | Ridge | Random Forest |
|---|---|---|---|
| 10 features | 0.10 [−0.09, 0.28] | 0.26 [0.06, 0.43] | 0.32 [0.11, 0.48] |
| 14 features (+ 4–8 Hz vibrato, final) | same | 0.53 [0.35, 0.65] | **0.68 [0.53, 0.77]** |

- "Mean per-song" means ρ is computed within each song and then averaged over the 6 songs, so that differences in average score between songs do not inflate the correlation.
- Ablation: removing the expression features drops Random Forest back to 0.28, so **vibrato is the main signal**.
- Random Forest feature importance: expression features account for about 73% in total, with "4–8 Hz vibrato band energy" alone at 38%; pitch and rhythm features together account for under 17%.

---

## 3. Model vs. rules in the demo setting

![Model vs rules](../experiments/results/model_vs_rules_en.png)

Four simulated performances built from the same original vocals (overall score, 0–100):

| The Moon Represents My Heart | Rule-based | Ridge | Random Forest |
|---|---|---|---|
| Normal (original singer) | **89** | 28 | 58 |
| Whole song +1 semitone | 60 | 6 | 59 |
| Whole song 0.35 s late | 67 | 46 | 61 |
| Random notes | 23 | 25 | 41 |

- **Rule-based**: normal scores highest, sharp and late each lose points, random notes score lowest.
- **Random Forest**: normal, sharp and late get almost the same score (58, 59, 61); only random notes score clearly lower.
- **Ridge**: scores the original singer only 28, and scores the late performance (46) higher than the normal one.
- Both models score the original singer only 28–58. Twinkle Twinkle (the synthetic demo song) shows the same pattern.

---

## 4. Problems with the training data

### Scores and recordings are not swapped

- The scores in our training file match the original dataset exactly for all 132 recordings; in the original dataset, each recording and its scores are stored in the same row.
- The same 4 singers (IDs 7, 13, 15, 20) score ≥ 9 on every song, and the lowest scorers are also the same people on every song.
- The vibrato strength measured from the audio agrees with the judges' vibrato scores (within-song ρ = +0.64).

### The measured pitch and rhythm are wrong

| Median | Typical singers (110) | Trained singers (human score ≥ 9, 22) |
|---|---|---|
| Pitch error | 86 cents | **229 cents** |
| Onset error | 0.5 s | **0.7 s** |
| Correct interval direction between adjacent notes | 44% | **27%** |
| 4–8 Hz vibrato strength | 0.26 | 0.47 |

The trained singers show larger measured pitch and timing errors than typical singers, which cannot be right. In the training data, measured pitch error is almost unrelated to the judges' pitch scores (within-song ρ = +0.11, and in the wrong direction).

### Cause: a cappella recordings do not align with the reference

- To compare note by note, each recording must first be **aligned** with the reference melody. Our method assumes the singer **follows the accompaniment**, at the same tempo as the original.
- Acapella is **unaccompanied**: nothing constrains the singers, so each one's tempo and tempo changes differ, and trained singers phrase especially freely.
- The whole-song **start-time offset** and **key shift** are both compensated (every trained singer was estimated at a key shift of 0, with a median start offset of 0.6 s), but **tempo changes within the song** cannot be fixed by a single offset, so notes are often compared with the wrong reference note.
- "Correct interval direction between adjacent notes" is unaffected by key, yet trained singers reach only 27%, which shows the problem is **timing misalignment**, not a different key.
- The reference melody itself is approximate: Teresa Teng's original recording, with excerpts cut by hand and stretched uniformly to fit.

> Tempo changes within the song are the explanation that best fits the data, but we have not confirmed it by listening to each recording.

### So the model can only rely on vibrato

The pitch and rhythm features are noise. The only reliable signal that needs no alignment is vibrato: trained singers use more of it than typical singers. The model therefore learned "more vibrato = better singer", which ranks singers roughly correctly (ρ 0.68) but ignores pitch and rhythm. In the demo, singing sharp or late does not change the vibrato, so the model's score barely moves.

Two further data limitations:

- **Halo effect**: a singer's scores on different aspects are highly correlated (ρ 0.77–0.94), so the model learns overall singing ability and cannot score aspects separately.
- **Small, polarized dataset**: the 132 recordings come from only 22 people; typical singers score 1–6 and trained singers 9.5–10, with almost nothing in between, so predictions are pulled toward the middle and even the original singer cannot score high.

---

## 5. Why we chose rule-based scoring

| | Rule-based | Model |
|---|---|---|
| Error injection: whole-song key shift of 0 / 25 / 50 / 100 cents | Pitch score 82 → 66 → 39 → 0; rhythm, contour and expression unchanged | Cannot detect the shift (Random Forest 58 vs. 59) |
| Error injection: whole-song delay of 0 / 0.1 / 0.2 / 0.35 / 0.5 s | Rhythm score 100 → 83 → 56 → 14 → 0; pitch, contour and expression unchanged | Cannot detect the delay; Ridge scores the late performance higher than the normal one |
| Original singers' scores (easy mode) | 85–96 | 28–58 |
| Agreement with human judges | Expression rule: mean per-song ρ = +0.64 (positive on all 6 songs) | Overall ρ 0.68, but it reflects overall ability only |
| Explainable, gives feedback | Every score maps to an explainable feature, enabling per-aspect feedback | Cannot explain why points were lost |

Error-injection numbers come from `experiments/results/inject_song6_trace_1207.csv` (pitch track of the song6 original, key shifted downward). The model column comes from the simulations in Section 3. Original singers' scores are whole-song scores of each song's original vocals (verified on 12/10).

**Conclusion**: machine learning confirmed that 4–8 Hz vibrato is the feature that best reflects human judgments, and our rule-based expression score uses the same vibrato features. But because the training data (a cappella) differs from the use case (singing along to an accompaniment), the model cannot learn pitch or rhythm judgments, so the demo uses verifiable, explainable rule-based scoring.

---

## 6. Limitations and future work

**Limitations (to state in the report)**

- The coarse alignment of the reference melody used audio from the held-out singer, so this is not strict leave-one-song-out validation.
- The best model was picked on the same validation run, so 0.68 is slightly optimistic; we therefore report Ridge and Random Forest side by side.
- The rule-based pitch and rhythm scores have not been validated against human judges: on Acapella their correlations are −0.10 and −0.05, because the same misaligned features cannot serve for validation.

**Future work**

1. **Train models only on features that need no alignment**: vibrato, within-note pitch stability, loudness variation, breathing, etc., to score expression and overall ability.
2. **Improve a cappella alignment**: use an alignment method that handles tempo changes within a song, then retrain.
3. **Collect data from our own system**: people singing along to the accompaniment and rated by judges, so training data matches the use case.
4. **Hybrid design**: rules for aspects with a right answer (pitch, rhythm); models for subjective aspects (expression).

---

## Reproduction

```bash
# Final E4 results (does not overwrite models/)
python scoring/train.py data/features/all_e4_v4_vibrato.csv --target overall --prefix e4_v4_vib_ --no-save-model
# E4 comparison chart
python experiments/plot_e4_final.py
# Model vs. rules (needs local data/songs/song6_full and demo vocals.wav); writes the Chinese and English charts
python experiments/compare_model_vs_rules.py
```
