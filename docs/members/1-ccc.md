# #1：收音、VAD、Noise Robustness

> 最後更新：2026-12-03

## 目前在做

- branch：`mic/e3-benchmark`
- 內容：W1、W2 的 MIR-1K Loader、Adaptive VAD、AudioWorklet 與 SNR 混音功能已完成，相關 PR 已提交。W3 已完成 E3 Noise Robustness 的四種演算法比較、正式數據整理及圖表製作，目前正在整理實驗報告與 PR。
- 後續工作：依照新版 W3 計畫，評估是否補充喇叭外漏模擬（delay、reverb）及少量實際錄音驗證。

## 本週目標（對照 PROJECT_PLAN.md）

- [x] 下載 MIR-1K，確認人聲及伴奏聲道
- [x] 完成 MIR-1K 音訊與 PitchLabel 讀取
- [x] 熟悉 `startMic()`、`RMS_MIN` 與現有 VAD
- [x] 改善 VAD，依據環境噪音自動調整 RMS threshold
- [x] 使用 AudioWorklet 改善收音流程
- [x] 完成 E3 SNR 混音腳本
- [x] 提交 W1、W2 相關 PR
- [x] 使用 MIR-1K Benchmark 比較 YIN、pYIN、CREPE、pitchy
- [x] 完成 100 段 MIR-1K × 6 種 SNR 的正式實驗
- [x] 合併 E3 實驗 CSV，共 2,400 筆結果
- [x] 產生 RPA、RCA、Voicing Recall 三張比較圖
- [x] 確認四種演算法使用相同音訊，且無重複資料
- [ ] 完成 W3 E3 實驗文件及 PR
- [ ] 評估喇叭外漏模擬及實際錄音驗證
- 2026-12-03：
  - 完成 Speaker Leakage 模擬，支援 Delay、Reverb 與指定 SNR 混音。
  - 使用 20 段 MIR-1K，比較 Baseline、50 ms Delay、Delay + Reverb 三種條件。
  - 完成 60 次 pitchy 音高偵測，輸出 CSV 與 RPA 比較圖。
  - 三種條件的平均 RPA 分別為 67.2%、66.6%、66.1%。
  - 在目前的 10 dB SNR 設定下，Delay 與 Reverb 對準確率的額外影響較小。
  - 完成模擬測試，但尚未進行真實喇叭與麥克風錄音驗證。
  
## 已完成

- 2026-11-23：
  - 完成 `mir1k_loader.py`，可以讀取 MIR-1K 的人聲、伴奏與人工音高標註。
  - 確認 MIR-1K 左聲道為伴奏、右聲道為人聲。
  - 改善 VAD：開始演唱前測量 1 秒環境噪音，自動設定 RMS threshold。
  - 測試安靜環境及電風扇噪音，確認 threshold 會隨環境變化。
  - 新增 AudioWorklet，將音訊收集與畫面更新分開。
  - 實際測試網頁收音、即時音高線與後端評分，確認正常。
  - 完成 E3 SNR 混音，可產生 Clean、20、10、5、0、−5 dB 六種條件的音訊。

- 2026-11-24：
  - 完成 W1、W2 相關功能整理與 PR。
  - 確認 MIR-1K Loader、AudioWorklet 及 Noise Robustness 混音腳本可正常執行。

- 2026-12-03：
  - 使用組內共用的 `experiments/pitch_benchmark.py` 進行 E3 Noise Robustness 實驗。
  - 確認 YIN、pYIN、CREPE、pitchy 四種演算法都能正常執行。
  - 固定 `seed=0`，選取相同的 100 段 MIR-1K 音訊。
  - 測試 Clean、20、10、5、0、−5 dB 六種 SNR 條件。
  - 完成 100 × 4 × 6，共 2,400 筆測試結果。
  - 合併結果為 `experiments/results/e3_final_100.csv`。
  - 新增 `experiments/plot_e3.py`，產生 RPA、RCA、Voicing Recall 三張圖表。
  - 檢查 CSV，確認四種方法各有 100 段音訊、使用相同樣本，且沒有重複紀錄。
  - 完成 E3 初步結果分析，整理不同演算法在伴奏干擾下的準確率變化。

## 卡住／需要別人

- #6：E3 已使用組內共用的 MIR-1K Benchmark 完成測試，目前沒有 Benchmark 功能上的阻礙。後續若需調整演算法或評估方式，再與 #6 討論。
- #2：目前 AudioWorklet 仍使用 `audio.currentTime` 記錄音高時間，音訊與伴奏的時間同步仍需要進一步確認。
- 組內討論：需確認新版 W3 的喇叭外漏模擬是否列為必要實驗，以及少量實際錄音的驗證方式。

## 筆記

### 1. MIR-1K

- 資料集路徑：`data/datasets/mir1k/MIR-1K/`
- 左聲道：伴奏；右聲道：人聲
- 取樣率：16 kHz
- `PitchLabel/*.pv`：人工 MIDI 音高標註，0 代表無聲，每 20 ms 一筆
- 讀取工具：`experiments/mir1k_loader.py`

### 2. Adaptive VAD

原本固定使用 `RMS_MIN = 0.01`。現在會在演唱前測量 1 秒環境噪音，根據背景 RMS 自動調整門檻。

電風扇測試確認門檻會提高，但尚未正式測量 VAD 的準確率。

### 3. AudioWorklet

- 新增 `frontend/mic-processor.js`
- 修改 `frontend/main.js`
- 以 AudioWorklet 收集音訊，pitchy 仍負責音高偵測
- 保留原本的 trace JSON 格式與即時判分功能

### 4. E3 SNR Mixing

執行方式：

```bash
python experiments/noise_robustness.py
```

產生 Clean、20、10、5、0、−5 dB 六種音訊，輸出到 `data/experiments/noise_robustness/`。

已完成混音與基本 SNR 驗證，並在 W3 使用共用 Benchmark 完成正式音高準確率比較。

### 5. E3 Noise Robustness Benchmark

- Benchmark：`experiments/pitch_benchmark.py`
- 資料集：MIR-1K
- 測試音訊：100 段，`seed=0`
- 演算法：YIN、pYIN、CREPE、pitchy
- SNR：Clean、20、10、5、0、−5 dB
- 評估指標：RPA、RCA、Voicing Recall、Voicing False Alarm
- 正式結果：`experiments/results/e3_final_100.csv`

本次共產生 2,400 筆測試結果，各組指標使用 100 段音訊的平均值。

**Raw Pitch Accuracy（RPA）比較：**

| SNR | YIN | pYIN | CREPE | pitchy |
|---|---:|---:|---:|---:|
| Clean | 96.5% | 96.7% | 95.4% | 93.3% |
| 20 dB | 94.8% | 95.7% | 94.8% | 90.3% |
| 10 dB | 77.4% | 84.7% | 91.3% | 64.5% |
| 5 dB | 56.6% | 61.7% | 84.2% | 33.7% |
| 0 dB | 32.8% | 28.0% | 68.7% | 11.0% |
| −5 dB | 16.5% | 8.9% | 41.3% | 3.1% |

**主要觀察：**

- 四種演算法在 SNR 降低時，RPA 都明顯下降。
- CREPE 在強伴奏干擾下表現最好，0 dB 時仍有 68.7% RPA。
- pYIN 在 10 dB、5 dB 時優於 YIN，但在 0 dB、−5 dB 時 RPA 較低。
- pitchy 在 Clean 時有 93.3% RPA，但 0 dB 時降到 11.0%。
- YIN 的 Voicing Recall 雖然維持 100%，但 Voicing False Alarm 很高，不能只根據 Recall 判斷效果。
- pitchy 在 0 dB 時的 Voicing Recall 只有 22.2%，顯示強干擾下容易漏掉真正的歌聲。

本次使用人工混合的人聲與伴奏，尚未模擬真實麥克風錄音中的延遲、喇叭外漏與房間回音，因此結果不能直接代表真實 Demo 環境。

### 6. E3 圖表與成果檔案

繪圖程式：

```bash
python experiments/plot_e3.py
```

產生以下三張圖：

- `experiments/results/e3_figures/e3_rpa.png`
- `experiments/results/e3_figures/e3_rca.png`
- `experiments/results/e3_figures/e3_voicing_recall.png`

正式 CSV：

- `experiments/results/e3_final_100.csv`

完整實驗分析另整理於 `docs/e3_noise_robustness.md`。