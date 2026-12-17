# Voicing detector：規則 vs. 學習模型（#6）

問題：每一格（20 ms）有沒有人在唱？現在前端用規則（pitchy clarity > 0.85 且 RMS > 門檻，
`frontend/main.js` 的 `processAudioFrame`），後端 YIN 用「RMS > 整段最大值 2%」。
這裡改成從 MIR-1K 的標註學出來，並看它對 E1 的音高正確率有什麼影響。

> **baseline 和 demo 不完全一樣**：實驗裡的「current rule」用**固定** RMS 門檻 0.01（= `RMS_MIN`）。
> demo 實際上是**自適應**門檻：開始前錄 1 秒背景噪音，門檻 = 噪音 RMS × 3，夾在 [0.01, 0.05]
> （`calibrateNoise`）。MIR-1K 沒有「唱之前的安靜片段」可以校正，所以實驗只能用下限 0.01；
> 有伴奏時 demo 的門檻會比 0.01 高，所以「規則在噪音下很差」這個結論對 demo 來說是**偏悲觀**的。
> 「Rule, RMS threshold tuned」那一列（在 validation 歌手上選固定 RMS 門檻）比較接近 demo 校正後的效果。

- 資料：MIR-1K 1000 段、19 位歌手；標籤 = `.pv > 0`
- 混音：clean、20、10、5、0 dB（右聲道人聲 + 左聲道伴奏，同 E1／E3）
- 切分：5-fold GroupKFold **依歌手**；門檻在訓練歌手中再留 20% 歌手當 validation 選
- CI：重抽歌手 bootstrap（2000 次）

## 執行順序（筆電 CPU 約 1 小時，大部分在 evaluate.py）

```bash
P=.venv/bin/python
$P experiments/voicing/features.py all data/voicing/feats_all.npz 16        # 20 s
$P experiments/voicing/compare_training.py data/voicing/feats_all.npz \
   experiments/results/voicing/compare_training.csv                         # 8 min：clean-only vs. 混音訓練
$P experiments/voicing/evaluate.py data/voicing/feats_all.npz full          # 門檻、CI、importance（離線特徵）
$P experiments/voicing/evaluate.py data/voicing/feats_all.npz causal        # 同上，不用整段特徵（仍有 40 ms lookahead）
$P experiments/voicing/pitchy_frames.py all 12                              # 6 min：不套門檻的 pitchy（需要 node）
$P experiments/voicing/e1_link.py                                           # 接回 E1：RPA / OA
$P experiments/voicing/plot.py                                              # 三張圖
$P experiments/voicing/plot.py --slides                                     # 簡報版（無圖內標題、字放大）
```

`data/voicing/`（中間產物，約 170 MB）不進 git。

## 結果檔（`experiments/results/voicing/`）

| 檔案 | 內容 |
| --- | --- |
| `compare_training.csv` | 3 模型 × 2 種訓練資料 × 5 fold × 5 SNR，門檻 0.5 |
| `thr_summary_{full,causal}.csv` | 各方法 × SNR 的 balanced accuracy／recall／false alarm（歌手平均 + 95% CI）、AUC |
| `thresholds_{full,causal}.csv` | 每個 fold 在 validation 上選出的門檻 |
| `importance_{full,causal}.csv` | permutation importance（AUC 下降），clean 與 10 dB |
| `e1_link_summary.csv` | 同一份 pitchy 音高 × 4 種有聲判斷的 RPA／OA（+ 95% CI） |
| `voicing_snr.png`、`voicing_importance.png`、`voicing_e1_rpa.png` | 報告用圖（含標題、註腳） |
| `*_slide.png` | 簡報用圖（`--slides`）：標題和註腳放在投影片上，圖內只留資料 |

## 限制

- 伴奏是 MIR-1K 左右聲道人工混音，不是真的喇叭外放
- 最重要的特徵是絕對音量 `rms_db`，會受麥克風增益影響 → 部署前要用前端的背景噪音校正正規化
- 只在 Python 驗證，還沒移植到瀏覽器（LogReg 只有 45 個權重，最容易移植）
- `full` 版的 `rms_rel_db` 需要整段最大音量，只適合離線
- `causal` 版只是「不用整段特徵」，**不是嚴格的即時**：模型輸入包含前後各 2 格（`CTX = [-2, -1, 1, 2]`），
  也就是要等到後面 40 ms 的音訊才能判斷這一格 → 放進前端會多 40 ms 延遲（判分本身另外已等 2 格）。
  要嚴格因果可以改成 `CTX = [-2, -1]` 重跑
- 沒放進 demo 的原因：demo 用耳機，乾淨音訊下 RPA 只從 0.928 → 0.939；移植要在 JS 重寫特徵
  （取樣率、視窗都和 Python 不同）和 GradBoost 推論；`rms_db` 受麥克風增益影響；離 demo 只剩一週
