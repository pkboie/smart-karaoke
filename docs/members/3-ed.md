# #3 ed：評分模型與建議

> 最後更新：2026-12-05

## 目前在做

- 本地進度基於 `master`（`aac4852`，含 PR #53），待推新分支供 #5／#6／#4 review。
- 內容：已完成 **4–8 Hz 顫音評分整合**、**八度折疊修復**、**按結束前漏唱音符扣分與極低覆蓋率提示**，並完成 **E4 定稿（v4 獨立原唱參考 + 4–8 Hz 顫音特徵）**四目標 LOSO 與消融實驗；接下來整理 12/08 英文投影片交給 #2。

## 本週目標（對照 PROJECT_PLAN.md）

- [x] 下載 Acapella 資料集，整理 132 筆 × 9 面向分數成 `data/datasets/acapella/labels.csv`
- [x] 聽出 `song1`–`song6` 的真實歌名並回報群組（供 #5 找原曲與全組選 Demo 歌）
- [x] 繪製分數分布圖並整理資料檢視筆記
- [x] 跑通 `python scoring/train.py --demo` 熟悉現有訓練管線
- [x] 改寫 `scoring/train.py`（支援 `--target`、`--drop-group`、雙指標 Spearman $\rho$、Bootstrap 95% CI 與自動輸出結果圖表）
- [x] 改寫 `scoring/scorer.py`（支援自動偵測並載入 `overall`、`pitch`、`rhythm`、`expression` 模型，無模型時自動退回規則式）
- [x] 合併 132 筆 features 與 labels，跑初步四目標 LOSO
- [x] 修正訓練欄位篩選，排除評分標籤造成的特徵洩漏
- [x] 以修正後流程重跑 Overall 四組 feature ablation
- [x] 無模型的規則式降級通過 `tests/simulate_singing.py`
- [x] 合併 `features_v2.csv` 與 `labels.csv`（`data/features/all_v2.csv`），完成 v1 vs. v2 比較並定位 Singer 0 低分偏差
- [x] 合併 `features_v3_experimental.csv` 與 `labels.csv`（`data/features/all_v3_experimental.csv`），驗證高分代理參考下的特徵方向與模型行為
- [x] 依真人高分群與原唱分布重調 `scorer.py` 表現力規則門檻（問題 3）
- [x] 依 #6 `inject_errors.py` 與 #5 `apply_global_offset=False` 結果驗證並調整 `make_tips()`（12/05 前完成）
- [x] 整合 #5 4–8 Hz 顫音特徵與 #6 `fold_cents` 修正、完成漏唱扣分與低覆蓋率建議保護（12/05）
- [x] 以無標籤洩漏參考特徵（`features_e4_leakfree.csv`）＋ 4–8 Hz 顫音完成 E4 定稿實驗（12/07 目標提前完成）
- [ ] 整理 E4 英文投影片（圖 + 一句結論）交給 #2（12/08）

## 已完成

- 2026-11-21：跑通 `scoring/train.py --demo` 確認原始訓練流程（Ridge LOSO 驗證 Spearman $\rho = 0.923$、$\text{MAE} = 0.374$）。
- 2026-11-21：合併 Hugging Face Acapella 6 個 split（共 132 筆）輸出 `data/datasets/acapella/labels.csv`，並匯出試聽檔辨識出 6 首歌名。
- 2026-11-21：產出四大目標（`overall_performance`、`pitch`、`rhythm`、`expression`）的統計摘要與分布圖（`score_distributions.png`、`score_by_song_boxplot.png`）。
- 2026-11-21：完成 `scoring/train.py` 升級（W2 修改 D）並以 `--demo` 模式測通多目標訓練、特徵消融與 `experiments/results/` 圖表輸出。
- 2026-11-21：完成 `scoring/scorer.py` 升級（W3 修改 E），後端現已支援依 `models/<target>.joblib` 切換各面向模型給分。
- 2026-11-24：將 `data/features/features.csv` 與 `labels.csv` 以 `song`、`singer_id` 一對一合併，共 132 筆；修正 `train.py` 僅選取 `pitch.*`、`rhythm.*`、`contour.*`、`expression.*` 欄位，排除標籤洩漏。v1 Overall Ridge LOSO Spearman $\rho=0.372$、MAE $=1.686$。
- 2026-11-28：
  - 為 `scoring/train.py` 新增 `--prefix` 與 `--no-save-model` 選項（預設行為不變），保留 v1 實驗檔案並以 `v2_` 前綴輸出新版結果至 `experiments/results/e4_v2_*.csv` 與對應圖表。
  - 完成 `features_v2.csv` 與 `labels.csv` 合併（`data/features/all_v2.csv`）及 v1 vs. v2 對照，定位出 `singer_id = 0`（`overall_performance` 平均僅 `2.125`）造成特徵與評分方向反轉、v2 模型在 `tests/simulate_singing.py` 給分倒置（正常唱 `31` < 亂唱 `81`）。
  - 合併 #5 探索版高分代理參考 `features_v3_experimental.csv` 與 `labels.csv` 為 `data/features/all_v3_experimental.csv`，以 `--prefix v3_exp_` 完成四目標 LOSO、Ablation、去參考歌手（$n=126$）與單變量相關性驗證（見下方筆記「v1 vs. v2 vs. v3（探索版）比較」）。
  - **關鍵改善**：v3 特徵與人評的相關方向全部轉為合理方向，Pitch-only baseline 由 v1 `0.039`／v2 `0.120` 提升至 **`0.243`**（去參考歌手後仍由 v2 `-0.004` 升為 **`+0.129`**）；在 `tests/simulate_singing.py` 中，v3 模型分數排序不再倒置（正常唱 `93` > 拖拍 350ms `75` > 亂唱 `60`）。
  - **尚存問題**：(1) `v3_README.txt` 已明載此版以測試曲標籤選高分歌手當參考，有標籤洩漏、不可作為最終無偏 E4 成績；(2) `bd68932` 修改 `scoring/features.py` 套用 `key_shift` 補償後，整首「偏高半音」會被自動移調校正而不扣音準分（v3 模型：`93` 分；規則式 fallback 同樣由原本 `55` 變成 `95`、`亂唱` `18`）；(3) `expression.vibrato_cents` 與人評仍呈負相關（$-0.216$）。
- 2026-12-01：
  - 量測發現原表現力規則（`vibrato_cents` 以 25 為滿分、> 65 歸零；`dynamics_std` 以 0.35 為滿分）不符真人歌聲分布：`song6` 原唱前 60 秒 `vibrato_cents = 91.45`、`dynamics_std = 0.627`，舊規則僅給 `22` 分；Acapella 高分群（$\ge 9$）中位數為 `vibrato_cents = 79.5`、`dynamics_std = 0.730`。
  - 在 `scoring/scorer.py` 新增 `band()` 區間計分，`rule_scores()` 改以 `vibrato_cents` `[20, 110]`（兩側遞減至 `0` / `230`）與 `dynamics_std` `[0.50, 0.95]`（兩側遞減至 `0.10` / `1.45`）給分。
  - 驗證結果：`song6` 前 60 秒原唱表現力從 `22` 提升至 `100`（總分 `82 → 93`，不再誤觸發「沒有感情」建議）；`song2` 維持 `50`（因該段無 $\ge 0.6\text{ s}$ 長音、`vibrato_cents = 0`）；`tests/simulate_singing.py` 通過（正常唱 `90` > 拖拍 350ms `66` > 偏高半音 `48` > 亂唱 `15`）。
- 2026-12-04：
  - 合併 #5 `apply_global_offset=False`（PR #42）與 #6 `inject_errors.py`（PR #43）後，在 `song6`（60 s）與 `song2`（105 s）實測所有注入條件下的 `make_tips()`：確認固定延遲與後半段拖拍（200／350／500 ms）均能穩定觸發「常常拖拍，進拍可以再早一點」。
  - 調整 `scoring/scorer.py` 的 `make_tips()`：(1) 新增整體系統性音高偏移檢查（有效音符 $\ge 4$ 且中位數 $|\text{cent\_error}| \ge 35$ 時優先提示整體偏高／偏低）；(2) 當同時有節奏／漏唱／表現力問題時為非音準建議保留名額，避免單音 outlier 佔滿 `max_tips=3`。
  - 調整後驗證：`tests/simulate_singing.py` 通過（正常唱 `93` → 穩定、偏高半音 `50` → 整體偏高約 101 cent、拖拍 350ms `72` → 常常拖拍、亂唱 `15` → 單音偏高 500 cent）；`song6` `shift_all ±50/+100` 均能正確給出整體偏高／偏低建議。
  - 就 #6 詢問的 `hit_rate`（`abs_cent_error`，原唱困難 76%）與結果頁清單（有號中位數 `cent_error`，87%）一致化議題，評估後建議維持現狀：清單須保留正負號且接近即時判定（94%），而 `abs_cent_error` 保留音內穩定度懲罰且不影響既有離線特徵。
- 2026-12-05：
  - **Review PR #53（`scoring/scorer.py`）**：確認 `no_notes` 判斷（回傳全 0 分與 `NO_NOTES_TIP`、不進 `rule_scores()` 也不載入模型）無誤。
  - **表現力特徵與八度修正（整合 #5 `vibrato.py` + #6 `fold_cents`）**：
    - `scoring/vibrato.py`：為 `extract_vibrato_features()` 新增 `resample=False` 與 `_resample_uniform()`，修正瀏覽器實測 trace 因時間間隔微幅抖動或重複時間戳拋出 `ValueError`（實測 15 筆中 7 筆原本會失敗）的問題；預設 `resample=False` 維持既有測試相容。
    - `scoring/features.py`：將 `vibrato_cents` 改為 `np.std(fold_cents(seg - np.median(seg)))` 消除八度誤判爆衝（`song2` 原唱 `1206.7 → ~30–50`）；並呼叫 `extract_vibrato_features(frames, resample=True)` 輸出 `vibrato_band_energy`、`vibrato_band_rms_cents`、`vibrato_periodicity`、`vibrato_detected_ratio` 至 `expression`；`_extract_until()` 同步依 `stop_sec` 過濾 `sub_frames`。
    - `scoring/scorer.py`：`rule_scores()` 表現力改以 4–8 Hz 顫音（`0.7 * lin(vibrato_band_energy, 0.45, 0.12) + 0.3 * lin(vibrato_band_rms_cents, 20.0, 4.0)`，佔 60%）搭配音量動態（`band(dynamics_std, 0.10, 0.45, 0.95, 1.45)`，佔 40%）；對 Acapella（$n=132$）人類 `expression` 的 Spearman $\rho$ 由 **$-0.192$** 提升至 **`+0.654`**，原唱（`song6_full` / `song2`）表現力達 `100`（音訊 ±100 cent 移調穩定維持 `100 / 100 / 100`），而既有實唱／測試 trace 表現力落在 `10–55`（如原本誤拿 `97` 的 `song6` 實唱降至 `40`），不再高於原唱。
  - **漏唱扣分與低覆蓋率建議保護（`scoring/scorer.py`）**：
    - `rule_scores()` 依 `cov = note_coverage` 縮放 `pitch`、`rhythm`、`expression`，使按結束前漏唱的音符皆視為未唱到（錯誤），解決極低覆蓋率（如手機外放僅收到 4/53 顆音符、`cov = 0.075`）卻拿 `rhythm = 100` 的漏洞（修正後 `o=4, p=1, r=8, c=6, e=3`；全靜音為全 0）。
    - `make_tips()` 新增 `note_coverage < 0.25` 保護，優先回傳「有效收音太少，大部分音符沒有唱到，請檢查麥克風並靠近收音」，避免拿零星雜訊誤報搶拍或偏高。
  - **回歸驗證通過**：`tests/simulate_singing.py`（正常 `95` > 拖拍 350ms `73` > 偏高半音 `55` > 亂唱 `14`）、`tests/test_pitch_rhythm_independence.py`、`experiments/test_w3_vibrato_integration.py`、`tests/check_tuning.py`、`tests/check_inject.py`、`experiments/inject_errors.py`（`song6` 60s baseline `91`、`shift_all` 不誤扣表現力／節奏）、`scoring/train.py --demo`。
  - **E4 定稿實驗完成（見下方筆記第 6 節）**：
    - 合併 #5 獨立原唱參考特徵 `all_e4_leakfree.csv` 與 `features_vibrato_experimental.csv`（4–8 Hz 顫音特徵）為 `data/features/all_e4_v4_vibrato.csv`（132 筆 × 27 欄，無標籤洩漏）；同步更新 `scoring/train.py` 的 `make_demo_data()` 涵蓋新欄位。
    - 以 `--no-save-model` 跑完 `e4_v4_`（10 特徵）與 `e4_v4_vib_`（14 特徵）共 16 組四目標與特徵消融 LOSO 實驗並輸出 CSV 與圖表至 `experiments/results/`。

## 卡住／需要別人

- **需要 #5 協助**：
  - 實測 PR #50（`_relative_pitch_for_dtw`）在原版 `data/songs/song6/song.json`（205 s）搭配 `pitchy` 時總分仍會掉至 `29`（`pitch=9, rhythm=0`），而 `song6_full` 可達 `95`（簡單）／`87`（困難），需由 #5 修復 PR #50 回歸並跑 `tests/check_partial_score.py`。
  - E4 v4（`features_e4_leakfree.csv`）因使用單一線性伸縮對齊，導致 `pitch`/`contour` 特徵在 5/6 首歌與人評負相關、且依 `e4_provenance.json` 仍屬 `transductive alignment`；若報告須報嚴格 inductive LOSO 需註明限制或再優化非線性對齊。
- **需要 #2／#4 知會**：
  - 本人實測自唱 trace（`song6_full_20261205T093918`）音準中位數誤差僅 `-4 cent`、`cov = 93.9%`，但 `onset_ms` 全面系統性晚 `+300 ms`（`latency` 填 `0` 時節奏為 `26–28` 分），請確認設備／藍牙延遲校正流程，並維持 Demo `models/` 空白（改進後規則式已可穩定區分原唱與自唱）。
- **需要 #6 知會**：
  - PR #53 `scoring/scorer.py` review 通過；`fold_cents` 與 4–8 Hz 顫音已直接整合進 `scoring/features.py`／`scorer.py`，可再以 `tests/check_expression_stability.py` 交叉驗證並更新 W3 報告表格。

## 筆記

### 1. v1 vs. v2 vs. v3（探索版，有參考選擇洩漏）模型比較（沿用 10 個特徵）

| 目標 | 版本 | Pitch-only $\rho$ | Ridge $\rho$ (95% CI) | Ridge MAE | RF $\rho$ (95% CI) | RF MAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `overall` | v1 | 0.039 | 0.372 [0.20, 0.53] | 1.686 | 0.283 [0.11, 0.46] | 1.735 |
| `overall` | v2 | 0.120 | **0.437** [0.28, 0.58] | **1.576** | **0.470** [0.31, 0.62] | **1.540** |
| `overall` | v3 (exp) | **0.243** | 0.318 [0.13, 0.48] | 1.593 | 0.442 [0.28, 0.59] | 1.561 |
| `pitch` | v1 | 0.062 | 0.362 [0.18, 0.52] | 1.646 | 0.315 [0.14, 0.48] | 1.684 |
| `pitch` | v2 | 0.089 | **0.398** [0.24, 0.55] | 1.689 | 0.430 [0.27, 0.58] | 1.660 |
| `pitch` | v3 (exp) | **0.173** | 0.369 [0.18, 0.52] | **1.635** | **0.478** [0.32, 0.62] | **1.629** |
| `rhythm` | v1 | 0.028 | 0.321 [0.13, 0.48] | 1.706 | 0.259 [0.09, 0.43] | 1.745 |
| `rhythm` | v2 | 0.070 | **0.410** [0.24, 0.56] | 1.689 | 0.442 [0.28, 0.59] | 1.609 |
| `rhythm` | v3 (exp) | **0.203** | 0.331 [0.15, 0.48] | **1.611** | **0.449** [0.29, 0.59] | **1.554** |
| `expression` | v1 | -0.045 | **0.399** [0.23, 0.55] | 1.807 | 0.310 [0.13, 0.47] | 1.819 |
| `expression` | v2 | 0.023 | 0.357 [0.20, 0.51] | 1.850 | **0.404** [0.24, 0.56] | **1.679** |
| `expression` | v3 (exp) | **0.164** | 0.375 [0.20, 0.52] | **1.607** | 0.359 [0.18, 0.51] | 1.710 |

- **去參考歌手對照（$n=126$）**：v3 排除 6 筆參考歌手後，`overall` Ridge $\rho = 0.212$、RF $\rho = 0.328$；`pitch` RF $\rho = 0.405$（`0.22`–`0.56`）；`rhythm` RF $\rho = 0.372$。雖然絕對 $\rho$ 因移除「偏離低分 Singer 0」的反轉假象而比 v2 低，但單變量方向全面轉正：
  - `pitch.median_abs_cents`：v2 `+0.098` → v3 `-0.247`（去參考 `-0.136`）
  - `pitch.hit_rate_50c`：v2 `-0.107` → v3 `+0.273`（去參考 `+0.165`）
  - `rhythm.median_abs_onset_ms`：v2 `+0.346` → v3 `-0.350`（去參考 `-0.253`）
  - `contour.interval_accuracy`：v2 `-0.435` → v3 `+0.425`（去參考 `+0.340`）
  - `contour.note_coverage`：v2 `-0.442` → v3 `+0.407`（去參考 `+0.320`）
- **v3 Overall Ablation（Ridge / RF pooled $\rho$）**：完整 `0.318 / 0.442`｜去 `pitch` `0.327 / 0.418`｜去 `rhythm` `0.359 / 0.426`｜去 `contour` `0.312 / 0.434`｜去 `expression` `0.346 / 0.385`（在 RF 上四組移除皆下降，且移除 `expression` 掉最多：`0.442 → 0.385`）。
- **行為驗證（`tests/simulate_singing.py`）**：
  - v1 模型：正常 `11`、偏高 `12`、拖拍 `31`、亂唱 `13`
  - v2 模型：正常 `31`、偏高 `33`、拖拍 `39`、亂唱 `81`
  - **v3 探索模型**：正常 `93`、偏高 `93`、拖拍 `75`、亂唱 `60`

### 2. Acapella `song1`–`song6` 對應歌名（給 #5 與選歌參考）
- `song1`：但願人長久
- `song2`：我只在乎你
- `song3`：甜蜜蜜
- `song4`：如果沒有你
- `song5`：至少還有你
- `song6`：月亮代表我的心

(他們真的很愛鄧麗君欸)

### 3. 資料集讀取與合併方式（給 #5 參考）
- **資料結構**：Acapella 為同一批 22 位歌手（`singer_id` 0–21）各唱完 6 首歌，共 132 筆；合併特徵表時以 `["song", "singer_id"]` 作為主鍵進行 merge 即可。
- **套件踩坑**：Hugging Face 下載的資料夾為各自獨立的 `.arrow` 快取檔，需用 `Dataset.from_file()` 讀取；此外新版 `datasets` 讀取時會觸發 `torchcodec` 與 `Pillow` 解碼錯誤，處理前需先移除 `Image` 欄位並設定 `Audio(decode=False)`。

### 4. 標籤分布觀察（給 #5 特徵設計與 E4 實驗參考）
- **雙峰極端分布**：所有評分面向皆呈兩群分離——一般演唱者集中在 `1.0–6.0` 分，`6.5–8.5` 分幾乎空白，專業參考歌手集中在 `9.5–10.0` 分（每首歌約 3–4 筆）。
- **表現力給分最嚴格**：`pitch`（平均 $5.25$）與 `rhythm`（平均 $5.12$）的一般群組多集中在 4–6 分；`expression`（定義為 `(vibrato + dynamic) / 2`）平均僅 $4.04$，一般群組多落在 2–4 分。
- **跨歌分布一致**：`song1` 到 `song6` 的中位數與四分位距（IQR）相當穩定，沒有單一歌曲給分特別鬆或特別嚴的偏差，適合進行 Leave-One-Song-Out（LOSO）交叉驗證。

### 5. 訓練與後端推論管線說明（給 #4 整合與 Demo 備案參考）
- **多目標訓練指令**：`python scoring/train.py data/features/all_e4_v4_vibrato.csv --target <overall|pitch|rhythm|expression> --prefix e4_v4_vib_` 會自動對應欄位並輸出 `models/<target>.joblib`（加上 `--no-save-model` 則僅產出評估數據與散佈圖至 `experiments/results/`）。
- **後端自動降級機制**：`scorer.py` 會個別檢查 `models/overall.joblib`、`pitch.joblib`、`rhythm.joblib`、`expression.joblib` 是否存在；存在的面向用模型預測，不存在的面向（包含無標籤的 `contour`）自動維持規則式給分，Demo 時若需退回純規則式只需清空 `models/` 即可。

### 6. E4 定稿比較：獨立原唱參考（v4）vs. 加入 4–8 Hz 顫音（132 筆 LOSO）

- **資料來源與限制**：採用 #5 無人工標籤洩漏的獨立原唱參考 `features_e4_leakfree.csv`（v4，10 特徵）與再併入 4 個參考無關 4–8 Hz 顫音特徵的 `all_e4_v4_vibrato.csv`（v4 + vib，14 特徵）；依 `e4_provenance.json` 註記，v4 區段對齊曾使用 held-out singer 0 音訊輔助粗對齊，屬 **transductive alignment**，報告須誠實揭露非嚴格 inductive LOSO。

| 目標 | 版本 | Pitch-only $\rho$ | Ridge $\rho$ (95% CI) | Ridge MAE | RF $\rho$ (95% CI) | RF MAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `overall` | v4（10 特徵） | 0.174 | 0.263 [0.09, 0.42] | 1.993 | 0.284 [0.09, 0.45] | 1.682 |
| `overall` | **v4 + 4–8 Hz vib（14 特徵）** | 0.174 | **0.516** [0.38, 0.64] | **1.765** | **0.696** [0.57, 0.79] | **1.233** |
| `pitch` | v4（10 特徵） | 0.098 | 0.205 [0.04, 0.36] | 2.067 | 0.286 [0.09, 0.46] | 1.693 |
| `pitch` | **v4 + 4–8 Hz vib（14 特徵）** | 0.098 | **0.554** [0.43, 0.67] | **1.750** | **0.726** [0.61, 0.81] | **1.157** |
| `rhythm` | v4（10 特徵） | 0.159 | 0.236 [0.07, 0.40] | 2.051 | 0.323 [0.13, 0.48] | 1.628 |
| `rhythm` | **v4 + 4–8 Hz vib（14 特徵）** | 0.159 | **0.537** [0.41, 0.66] | **1.730** | **0.748** [0.64, 0.83] | **1.169** |
| `expression` | v4（10 特徵） | 0.155 | 0.272 [0.11, 0.43] | 2.140 | 0.306 [0.13, 0.48] | 1.713 |
| `expression` | **v4 + 4–8 Hz vib（14 特徵）** | 0.155 | **0.530** [0.39, 0.66] | **1.874** | **0.664** [0.54, 0.77] | **1.343** |

- **v4 + 4–8 Hz vib Overall 特徵消融（Ridge / RF pooled $\rho$）**：
  - 完整 14 特徵：`0.516 / 0.696`
  - 移除 `pitch`：`0.524 / 0.693`
  - 移除 `rhythm`：`0.538 / 0.702`
  - 移除 `contour`：`0.541 / 0.698`
  - **移除 `expression`**：**`0.160 / 0.259`**（Ridge 降 `0.356`、RF 降 `0.437`，且 95% CI 與完整組完全不重疊；說明 4–8 Hz 顫音特徵對跨歌曲泛化貢獻最大，同時也反映 v4 線性伸縮參考對齊下 `pitch`/`rhythm`/`contour` 雜訊仍高）。
- **為何 Demo 維持規則式（不放 `models/*.joblib`）**：以 v4（10 特徵）訓練的模型在 `tests/simulate_singing.py` 仍呈分數倒置（Ridge 正常 `21.3` < 亂唱 `54.4`、RF 正常 `39.2` < 亂唱 `69.9`）；且 Acapella 樣本僅 132 筆、多數為 1–6 分一般演唱者，模型預測容易壓低原唱分數，故 Demo 維持空 `models/` 並以校正後的規則式計分。
