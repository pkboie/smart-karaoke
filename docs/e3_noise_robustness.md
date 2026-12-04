# E3 — Noise Robustness Experiment

## 1. Objective

This experiment evaluates how accompaniment interference affects pitch detection accuracy in our Smart Karaoke system.

We compare four methods: YIN, pYIN, CREPE, and pitchy. Since our frontend uses pitchy for real-time pitch detection, we also want to understand how background music may affect its performance.

## 2. Experimental Setup

We selected 100 clips from the MIR-1K dataset using a fixed random seed (`seed=0`). All four methods were evaluated using the same clips.

For each clip, we mixed the vocal and accompaniment tracks at six SNR levels: clean, 20 dB, 10 dB, 5 dB, 0 dB, and −5 dB. Lower SNR means stronger accompaniment interference.

In total, we collected **2,400 results**:

100 clips × 4 methods × 6 SNR conditions.

We evaluated Raw Pitch Accuracy (RPA), Raw Chroma Accuracy (RCA), Voicing Recall, and Voicing False Alarm. Each reported result is the average across 100 clips.

## 3. Results

### 3.1 Raw Pitch Accuracy

| SNR | YIN | pYIN | CREPE | pitchy |
|---|---:|---:|---:|---:|
| Clean | 96.5% | 96.7% | 95.4% | 93.3% |
| 20 dB | 94.8% | 95.7% | 94.8% | 90.3% |
| 10 dB | 77.4% | 84.7% | 91.3% | 64.5% |
| 5 dB | 56.6% | 61.7% | 84.2% | 33.7% |
| 0 dB | 32.8% | 28.0% | 68.7% | 11.0% |
| −5 dB | 16.5% | 8.9% | 41.3% | 3.1% |

All four methods showed lower accuracy as accompaniment interference increased.

CREPE performed best under strong interference. At 0 dB, it maintained 68.7% RPA, while pitchy dropped to 11.0%.

### 3.2 Raw Chroma Accuracy

RCA was generally higher than RPA under noisy conditions.

For example, at 0 dB, YIN achieved 32.8% RPA but 59.2% RCA. This suggests that octave errors contributed to its lower raw pitch accuracy.

### 3.3 Voicing Detection

YIN maintained 100% Voicing Recall across all SNR conditions. However, its Voicing False Alarm was also very high, meaning it frequently detected pitches in unvoiced segments.

pitchy showed a different pattern. It had fewer false alarms, but its Voicing Recall dropped significantly under strong interference.

At 0 dB, pitchy's Voicing Recall was only 22.2%.

## 4. Discussion

The results suggest that CREPE is more robust to accompaniment interference under our experimental conditions.

For Smart Karaoke, the most important finding is that pitchy performs well with clean vocals but becomes less reliable when accompaniment is strong.

This may affect real-time pitch tracking and singing scores.

Using headphones during demonstrations may reduce accompaniment leakage into the microphone.

However, CREPE's higher accuracy does not automatically mean it is the best choice for our frontend. Real-time computational cost and integration complexity must also be considered.

## 5. Limitations

Our experiment used controlled mixtures of MIR-1K vocals and accompaniment tracks. These mixtures do not fully represent real microphone recordings, speaker leakage, or room reverberation.

We also tested 100 selected clips rather than the entire dataset.

Future experiments could include simulated speaker leakage with delay and reverberation, followed by a small number of real-device recordings.


## Speaker Leakage Simulation

We conducted an additional experiment to simulate accompaniment leakage from speakers into a microphone.

We selected 20 MIR-1K clips using a fixed random seed and tested three conditions at 10 dB SNR:

- **Baseline:** No delay or reverb
- **Delay Only:** 50 ms delay
- **Delay + Reverb:** 50 ms delay with simulated room reflections

We used pitchy to evaluate all three conditions.

| Metric | Baseline | Delay Only | Delay + Reverb |
|---|---:|---:|---:|
| RPA | 67.2% | 66.6% | 66.1% |
| RCA | 71.1% | 70.4% | 70.6% |
| Voicing Recall | 73.4% | 72.7% | 72.9% |
| Voicing False Alarm | 9.5% | 10.1% | 11.1% |

The average RPA decreased by only 0.6 percentage points with delay and 1.1 percentage points with delay and reverb.

This suggests that, under our tested conditions, adding a fixed delay and simple room reflections had a relatively small effect on pitch detection accuracy.

However, this experiment used only 20 clips and a simplified acoustic model. We did not perform statistical significance testing or real-device validation.

Overall, our experiments suggest that accompaniment interference level is an important factor in pitch detection robustness, while the additional delay and reverb effects were relatively small in this simulation.

**Experiment files:**
- `experiments/speaker_leakage.py`
- `experiments/evaluate_speaker_leakage.py`
- `experiments/results/speaker_leakage_20clips.csv`
- `experiments/results/speaker_leakage_rpa.png`


## 6. Conclusion

Pitch detection accuracy decreased as accompaniment interference increased.

CREPE showed the strongest robustness in our experiments, while pitchy experienced the largest accuracy drop under strong interference.

These findings highlight the importance of reducing accompaniment leakage in our Smart Karaoke system.

## 7. Experiment Files

- `experiments/results/e3_final_100.csv` — complete benchmark results
- `experiments/results/e3_figures/e3_rpa.png` — RPA comparison
- `experiments/results/e3_figures/e3_rca.png` — RCA comparison
- `experiments/results/e3_figures/e3_voicing_recall.png` — Voicing Recall comparison
- `experiments/plot_e3.py` — figure generation script