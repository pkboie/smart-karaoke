# #3 ed：評分模型與建議

> 最後更新：2026-12-12

## 目前在做

- PR #55（E4 定稿、顫音、漏唱扣分、每首歌平均 ρ）已 merge。
- 分支 `fix/shift-invariant-alignment` 送 PR（請 #5 review `features.py`、#6 review `import_song.py`）：
  1. 整首唱高／唱低時走向不再被連帶扣分（#56 後的回歸）
  2. 表現力「和原唱比」：`song.json` 新增選填欄位 `ref_expression`
- 接下來：組員盲測排序（`experiments/blind_ranking.py`）、Q&A 準備。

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
- [x] E4 指標修正（每首歌平均 ρ、分層 bootstrap）並重跑 16 組；分數合理性驗證（原唱、Acapella 人評、錯誤注入）（12/07）
- [ ] 整理 E4 英文投影片（圖 + 一句結論）交給 #2（12/08）
- [x] #56 merge 後最終版本回歸驗證；修正整首移調時走向被扣分；表現力改成和原唱比（12/10）
- [ ] 組員盲測排序（#4 真人示意 6 段 + 音檔，2–3 位評分者）
- [x] 演唱建議改成依四個面向分別給、單位改成半音／秒（12/12，`fix/per-aspect-tips`）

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
- 2026-12-07：
  - **`scoring/train.py` 評估方法修正**：
    - 主指標改為**每首歌平均 Spearman ρ**：合併 ρ 會混入歌與歌之間的平均分差異（`Baseline (Mean)` 理論上應為 0，合併 ρ 卻是 `−0.12`），改列為參考。
    - Bootstrap 改為**分層重抽**（每首歌各自重抽歌手），同時輸出每首平均 ρ、合併 ρ、MAE 的 95% CI；原本逐筆重抽會把同一首歌的資料當獨立樣本，6 首歌時低估不確定性。
    - 最佳模型改依每首平均 ρ 挑選，並提醒報告需列出全部模型（同一組 LOSO 挑出的最佳值偏樂觀）；長條圖改畫每首平均 ρ。
    - 以新指標重跑 E4 全部 16 組（見筆記第 6 節）；散佈圖不變（最佳模型與預測相同）。
  - **`scoring/scorer.py` 評分修正（需 #5 確認）**：
    - **A1 漏唱扣分**：由直接乘 `note_coverage` 改為 `min(1, cov / 0.85)`。原寫法讓唱完整的人（原唱 cov 0.93–0.97）每面向平白少 3–7 分，且 cov 被重複計算 4 次、讓音準分數混入「有沒有唱到」；新寫法 85% 以上不扣，極低覆蓋（4/53 顆）仍接近 0。
    - **A2 單音建議**：只挑覆蓋率 ≥ 0.3、誤差 50–400 cent 的音。原本常報出 539／568／573 cent（接近折疊上限 ±600，多為對齊或偵測錯誤），例如自唱 trace 中位誤差 −4 cent 卻提示「偏高 539 cent」。
    - **A4 模型路徑**：模型快取（依 mtime 重載）、缺欄位或非有限值時退回規則式、模型預測也套漏唱扣分（Demo `models/` 為空，不影響現場）。
  - **分數合理性驗證**：
    - **原唱上限**（各首 `vocals.wav` 用 pitchy 全曲評分，易／難）：`song6_full` `96 / 88`、`song2` `91 / 85`、`song2_full` `91 / 84`、`simple_love` `85 / 82`。困難模式原唱音準僅 `69–81`，因 pitchy 偵測原唱本身中位誤差即有 25–40 cent。舊版 `song6` 只有 `42 / 31`（節奏誤差 600 ms），即 PR #50 回歸，Demo 請用 `song6_full`。
    - **規則式 vs. Acapella 人評**（132 筆，每首平均 ρ）：表現力 **`+0.64`**（6 首皆正，0.52–0.76；舊 `vibrato_cents` 規則為 `−0.38`）。音準 `−0.10`、節奏 `−0.05` 無法驗證：v4 特徵本身對齊有問題（規則分數中位：節奏 0、音準 16），屬特徵限制。
    - **錯誤注入重跑**（`experiments/results/inject_{song6,song2}_{trace,audio}_1207.csv`）：整首移調只扣音準且隨幅度單調（song6 `82 → 66 → 39 → 0`），節奏、表現力維持；整首延遲只扣節奏（`83 → 56 → 14 → 0`）。本次 scorer 修改對各條件影響僅 `+0~2` 分、無任何扣分。限制：song2 打亂 50% 時表現力 `100 → 40`（音高亂跳被當成不規律顫音）。
    - 回歸測試：`simulate_singing.py`（`95 / 55 / 73 / 14`，不變）、`test_pitch_rhythm_independence.py`、`check_tuning.py`、`check_inject.py`、`check_partial_score.py`、`test_w3_vibrato_integration.py`、`train.py --demo` 全部通過。
  - 新增 **`experiments/blind_ranking.py`**：組員盲測工具（音檔匿名打亂 → 評分者填 1–10 分 → 系統 vs. 評分者、評分者彼此的 Spearman ρ），用於驗證 demo 情境。
- 2026-12-10：
  - **#56 merge 後最終版本驗證**（`master` `4814a1b`）：既有 6 支測試全部通過；原唱（pitchy、整首，易／難）舊版 `song6` 由 `42 / 31` 恢復為 `92 / 85`（#56 修好 #50 回歸）、`song6_full` `96 / 89`、`song2_full` `94 / 88`、`simple_love` `85 / 81`、`weimong` `90 / 88`；12/07 回報的 song2 原唱音準 `68` 已恢復為 `75`。
  - **修正：整首移調時走向被連帶扣分（`scoring/features.py`）**：
    - 問題：#56 後只有節奏用「修正整首偏移」的 DTW 路徑，音準／走向仍用原始音高對齊；整首唱高／唱低時 DTW 會對到音高碰巧相近的鄰近音。錯誤注入 song6 整首 +200 cent：走向 `96 → 65`（音程不變，不該扣）、音準 `0 → 17`（應接近 0）。
    - 修法：偵測到整首偏移 ≥ 25 cent（#56 的同時間配對估計）時，三個面向都用修正偏移後的路徑；誤差仍用原始音高計算，音準照樣全額扣分。偏移 < 25 cent 時路徑和原本完全相同。
    - 結果：song6 +100／+200 cent 走向 `87 / 65 → 96 / 96`、音準 `19 / 17 → 3 / 0`；延遲類注入完全不變；6 首原唱分數不變；32 筆實錄 trace 有 8 筆變動，幅度 ±5 以內。
    - 新增 `tests/check_shift_contour.py`（真實原唱 song6、song2 整首 ±100／±200 cent：走向差距 ≤ 3、音準 ≤ 10、節奏差距 ≤ 3）。master 上 13 項失敗、修正後全部通過；合成音高的 `test_pitch_rhythm_independence.py` 太乾淨，修正前也會通過。
  - **表現力改成「和原唱比」**：
    - 問題：顫音規則用固定門檻（越多越好），不太需要顫音的歌連原唱也拿低分（weimong `47`、simple_love `60`），現場每個人都會被提示「加一點顫音」。
    - 新增 `offline/ref_expression.py`：用 pitchy、瀏覽器取樣間隔（1024 樣本／48 kHz）量原唱的 `vibrato_band_energy`、`vibrato_band_rms_cents`，寫入 `song.json` 的選填欄位 `ref_expression`；`offline/import_song.py` 匯入新歌時自動寫入。
    - `scorer.vibrato_targets()`：滿分門檻 = `min(固定門檻, 原唱的量)`（下限 0.10／2 cent），0 分門檻同比例縮小。song2（0.82）、song6（0.48）原唱顫音多，門檻和固定門檻相同；沒有 `ref_expression` 的歌維持固定門檻（Acapella 人評驗證 `+0.64` 不受影響）。
    - 原唱表現力：weimong `47 → 98`、simple_love `60 → 97`；song6、song2 維持 `100`。仍有鑑別力：把原唱顫音抹平（0.3 s 中位數濾波）或每個音唱成完全平直，表現力掉到 `40–43`（song6 抹平 `78`）。
    - 實錄 trace：demo 歌（合成、無顫音）的表現力 `25–49 → 51–89`，其他歌不變。
  - **回覆 #5：E4 和最終版本是否一致**：E4 特徵在 #49 產生（早於 #50）。#56 把音準／走向路徑改回 #50 之前的寫法，所以音準、走向特徵一致；不一致的是節奏（整首偏移 ≥ 25 cent 時另做對齊）和 `vibrato_cents`（E4 為未折八度的舊算法）。Demo 不放模型，不影響現場分數；建議不重跑 E4，報告註明「E4 特徵來自 #49 版本」。

- 2026-12-12：
  - **演唱建議分面向、單位白話化**（`fix/per-aspect-tips`）：
    - `make_tips()` 改由 `make_advice()` 依音準／節奏／旋律走向／表現力各給 1–2 條建議，表現好的面向給肯定句；`score()` 新增 `advice` 欄位（`general` + 四個面向），`tips` 保留為「音準：…」字串列表供舊程式使用。
    - 單位：cent → 半音（100 cent = 1 個半音，附「鋼琴相鄰兩鍵」說明），毫秒 → 秒，比例 → 「每 N 個音有 1 個」。
    - 整首偏移時不再重複列出單音；表現力 ≥ 70 分只給肯定，避免原唱也被建議。分數計算不變（`simulate_singing.py` 正常 97、偏高 57、拖拍 76、亂唱 20，與改動前相同）。
    - 結果頁分面向顯示建議；逐音符結果、命中統計、選難度改用半音顯示。

## 卡住／需要別人

- **需要 #5 協助**：
  - ~~PR #50 回歸（song6 原唱整首掉到 29）~~：12/10 確認 #56 已修好（`92 / 85`）。
  - E4 v4（`features_e4_leakfree.csv`）因使用單一線性伸縮對齊，導致 `pitch`/`contour` 特徵在 5/6 首歌與人評負相關、且依 `e4_provenance.json` 仍屬 `transductive alignment`；若報告須報嚴格 inductive LOSO 需註明限制或再優化非線性對齊。
- **需要 #2／#4 知會**：
  - 本人實測自唱 trace（`song6_full_20261205T093918`）音準中位數誤差僅 `-4 cent`、`cov = 93.9%`，但 `onset_ms` 全面系統性晚 `+300 ms`（`latency` 填 `0` 時節奏為 `26–28` 分），請確認設備／藍牙延遲校正流程，並維持 Demo `models/` 空白（改進後規則式已可穩定區分原唱與自唱）。
- **需要 #5 review**：`fix/shift-invariant-alignment` 改了 `scoring/features.py` 的對齊路徑（偏移 ≥ 25 cent 時三個面向都用修正後路徑）。12/07 的 A1／A2 已隨 #55 merge；song2 原唱音準 `68` 的問題 #56 後已恢復為 `75`。
- **需要所有人知道（demo 筆電）**：`song6_full`、`simple_love`、`song2_full` 是各自用 `import_song.py` 匯入、不在 git 裡，pull 之後要跑一次 `python offline/ref_expression.py` 才會有 `ref_expression`（沒跑也能用，只是表現力維持固定門檻）。之後用 `import_song.py` 匯入的新歌會自動寫入。
- **需要 #4 配合**：真人示意 6 段的 trace + 音檔，用於組員盲測排序。
- **需要 #6 知會**：W3 錯誤注入已用最新 `master` + 本分支重跑，另存 `*_1207.csv`（未覆蓋原檔），投影片若用新數字請以 `plot_w3_injection.py` 重畫。
- **需要 #6 知會（PR #53）**：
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

> 12/07 起主指標為**每首歌平均 Spearman ρ**（95% CI 為分層 bootstrap：每首歌各自重抽歌手）；合併 ρ 僅供參考。Baseline (Mean) 每首歌內預測相同，ρ 無定義。

| 目標 | 版本 | Pitch-only ρ | Ridge 每首 ρ (95% CI) | Ridge 合併 ρ | Ridge MAE | RF 每首 ρ (95% CI) | RF 合併 ρ | RF MAE |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `overall` | v4（10 特徵） | 0.103 | 0.259 [0.06, 0.43] | 0.263 | 1.993 | 0.321 [0.11, 0.48] | 0.284 | 1.682 |
| `overall` | **v4 + 4–8 Hz vib（14 特徵）** | 0.103 | **0.531** [0.35, 0.65] | 0.516 | **1.765** | **0.678** [0.53, 0.77] | 0.697 | **1.233** |
| `pitch` | v4（10 特徵） | 0.071 | 0.150 [-0.06, 0.32] | 0.205 | 2.067 | 0.275 [0.07, 0.46] | 0.286 | 1.693 |
| `pitch` | **v4 + 4–8 Hz vib（14 特徵）** | 0.071 | **0.574** [0.39, 0.69] | 0.554 | **1.750** | **0.750** [0.61, 0.83] | 0.726 | **1.157** |
| `rhythm` | v4（10 特徵） | 0.086 | 0.255 [0.05, 0.42] | 0.235 | 2.051 | 0.329 [0.13, 0.49] | 0.323 | 1.628 |
| `rhythm` | **v4 + 4–8 Hz vib（14 特徵）** | 0.086 | **0.586** [0.40, 0.70] | 0.537 | **1.730** | **0.762** [0.62, 0.84] | 0.748 | **1.169** |
| `expression` | v4（10 特徵） | 0.166 | 0.290 [0.10, 0.46] | 0.272 | 2.140 | 0.312 [0.11, 0.48] | 0.306 | 1.713 |
| `expression` | **v4 + 4–8 Hz vib（14 特徵）** | 0.166 | **0.575** [0.41, 0.68] | 0.530 | **1.874** | **0.712** [0.57, 0.80] | 0.664 | **1.343** |

- **v4 + 4–8 Hz vib Overall 特徵消融（Ridge / RF 每首平均 ρ）**：
  - 完整 14 特徵：`0.531 / 0.678`
  - 移除 `pitch`：`0.515 / 0.682`
  - 移除 `rhythm`：`0.563 / 0.682`
  - 移除 `contour`：`0.508 / 0.692`
  - **移除 `expression`**：**`0.170 / 0.280`**（降回與 10 特徵 v4 相同水準；說明 4–8 Hz 顫音特徵貢獻最大，同時也反映 v4 線性伸縮參考對齊下 `pitch`/`rhythm`/`contour` 雜訊仍高）。
- **解讀限制（報告須註明）**：Acapella 9 個人評面向彼此高度相關（Spearman 0.77–0.94，月暈效應），4–8 Hz 顫音特徵對 `pitch`、`rhythm` 目標也有 ρ ≈ 0.68 的相關，反映的是**整體唱功**而非單一面向。投影片可寫「加入 4–8 Hz 顫音特徵使 overall 每首平均 ρ 由 0.32 提升至 0.68」，但不宣稱模型能分別評估各面向；最佳模型是用同一組 LOSO 挑出，數字偏樂觀，Ridge 與 RF 應並列。
- **為何 Demo 維持規則式（不放 `models/*.joblib`）**：以 v4（10 特徵）訓練的模型在 `tests/simulate_singing.py` 仍呈分數倒置（Ridge 正常 `21.3` < 亂唱 `54.4`、RF 正常 `39.2` < 亂唱 `69.9`）；且 Acapella 樣本僅 132 筆、多數為 1–6 分一般演唱者，模型預測容易壓低原唱分數，故 Demo 維持空 `models/` 並以校正後的規則式計分。
