# #5：離線處理與特徵工程（Offline Pipeline & Feature Engineering）

> 最後更新：2026-12-10
> 負責人：powerlun

## 最新進度（2026-12-10）

> 本節為 12/05 之後的新增工作紀錄。下方原有實驗、數據及待辦保留為歷史紀錄；如有狀態或演算法描述不一致，以本節為準。

### 1. PR #50 整首歌曲 DTW 評分回歸修正（PR #56，已合併）

- PR #50 原先讓參考曲線與使用者曲線各自扣除中位數，試圖避免整體移調干擾 Rhythm；但真實演唱的音符長度、換氣、漏音及八度誤判可能使兩條曲線的中位數本來就不同，造成完整歌曲 DTW 錯誤配對。
- #6 回報 song6 原唱完整歌曲的總分曾由 84 降至 29（Pitch 71 → 9、Rhythm 100 → 0）；短片段測試未能充分捕捉此回歸。
- 本次修正改以同時間有聲影格估計音高偏移，並進行八度折算；在偏移達 25 cents 時另外建立 Rhythm 的 DTW 對齊路徑，Pitch 保留原本的路徑，避免節奏修正干擾音準特徵。
- 固定伴奏 Demo 仍保留唱錯 Key 與真正演唱延遲的扣分設計。
- Branch：`fix/dtw-full-song-regression`；Commit：`a5ac904`；Merge commit：`a911907`。PR #56 已合併至 `master`，已由本機 `git log origin/master` 確認。
- 相關測試：`tests/test_pitch_rhythm_independence.py`、`tests/check_partial_score.py`。合併後的最終整首歌曲回歸數據仍待確認；舊版 84／86／67 僅為歷史參考，不列為新版本實測結果。

### 2. E4 Final、Vibrato 與中途停止評分

- PR #49 已交付六首歌共 132 筆獨立原唱參考 E4 v4 Features。
- PR #53 已合併：透過 `stop_sec` 限制評分範圍，未演唱的後續音符標記為 `skipped`；不傳入 `stop_sec` 的離線流程維持原有介面。
- PR #55（#3）已合併：E4 Final、4–8 Hz Vibrato、Coverage Penalty 及逐首歌曲 Spearman correlation 評估整合。
- 由於 #55 早於 #56 合併，最終 E4 特徵、模型與修正後評分版本是否一致，仍需與 #3 確認，不直接覆蓋既有實驗成果。
- E4 v4 不使用測試標籤挑選參考歌手，但仍包含 transductive alignment；不宣稱已完成嚴格 inductive leak-free LOSO。

### 3. 正式 Demo：《崴孟三百天禮物》

- 依後續分工，#5 負責此首完整 Demo 歌曲。
- 歌曲 ID：`weimong`；資料位置：`data/songs/weimong/`。
- 使用既有 Demucs `htdemucs` 環境分離人聲及伴奏，沿用 #6 在 PR #52 提供的 `offline/import_song.py` 進行 pYIN 音高提取、音符生成、LRC 歌詞對齊及原唱自我檢查。
- 完成 319 個參考音符、逐字歌詞時間軸與前端 Pitchy 重判；不需新增依賴套件或修改評分演算法。

#### 自動品質驗證（2026-12-10）

| 指標 | 結果 | 驗收標準 |
|---|---:|---:|
| Reference Notes | 319 | — |
| Original Easy | 100.0% | ≥ 98% |
| Original Hard | 99.4% | ≥ 90% |
| Pitchy Easy | 99.7% | ≥ 98%（Demo 目標） |
| Pitchy Hard | 98.1% | ≥ 90%（Demo 目標） |
| Octave Errors | 0 | 0 |
| Tuning | +2 cents | — |
| Lyric Offset | -0.05 s | — |
| Offset Confidence | 0.60 | ≥ 0.50 |
| Lyric Coverage | 100% | ≥ 85% |

- 自動匯入結果：PASS，`import_report.json` 中 `passed=true`、`reasons=[]`。
- 自動校正共 3 輪，記錄 13 次音高調整或短音符合併。
- Pitchy 未判定 2 個音符；有 1 個偵測器差異音符（index 102，70.52 秒），另有 1 行低信心歌詞（index 15）。上述皆為診斷資訊，不直接等同參考音符錯誤。

#### 可疑音符分析與初步人工檢查

以 `vocals.wav` 中每個參考音符區間的 RMS 音量相對於全曲音符音量中位數進行篩選。RMS 中位數為 -23.62 dBFS。

| 可疑程度 | 相對 RMS 門檻 | 音符數量 |
|---|---|---:|
| HIGH | ≤ -20 dB | 0 |
| MEDIUM | > -20 至 ≤ -15 dB | 2 |
| LOW | > -15 至 ≤ -10 dB | 14 |
| NORMAL | > -10 dB | 303 |
| Total | — | 319 |

- 產生 `note_volume_analysis.csv`、`suspect_notes.csv`，以及 `suspect_review/` 中 32 個聆聽片段（16 段原曲、16 段分離人聲），保留於本機。
- 優先檢查低音量候選、70.52 秒偵測器差異與網頁音符／歌詞顯示，初步檢查未發現明確需要修改的異常。
- 因無法可靠地靠聽辨判斷每個短音符是否為假音符，且低音量不等於無人聲，保留全部 319 個音符，未進行缺乏證據的刪除或修改。
- RMS 僅為啟發式篩選，不能完全排除殘留伴奏，也不是獨立人工 Pitch Ground Truth。真人完整演唱與組員交叉驗收仍待確認。

#### GitHub 交付

歌曲資料已推送至 `feature/weimong-demo`，包含：

- `data/songs/weimong/song.json`
- `data/songs/weimong/lyrics_timing.json`
- `data/songs/weimong/vocals.wav`
- `data/songs/weimong/accompaniment.wav`
- `data/songs/weimong/import_report.json`

原始 MP3、LRC、診斷 CSV 及聆聽暫存片段未提交。歌曲 PR 合併後，組員更新 `master` 並重啟 backend 即可測試，無須重新執行 Demucs 或匯入。合併狀態及乾淨環境實測尚待確認；公開 repo 音檔及歌詞素材授權仍須依組內規範確認。

### 4. 最新工作狀態與待辦

- [x] W1–W2 Offline Pipeline、Feature Engineering。
- [x] W3 全域時間補償修正（PR #43）。
- [x] 4–8 Hz Vibrato 實驗（PR #45）。
- [x] E4 v4 獨立原唱 Features（PR #49，132 筆）。
- [x] 整首歌曲 DTW 回歸修正（PR #56，已合併）。
- [x] 確認 PR #53、#55 已整合。
- [x] Weimong 完整歌曲匯入、自動品質驗證、音量篩選及初步人工檢查。
- [x] Weimong 歌曲資料 Push。
- [ ] 確認 Weimong PR 合併及最新 master 歌曲載入。
- [ ] 真人完整演唱與組員交叉驗收。
- [ ] 與 #3 確認最終評分及 E4 特徵／模型一致性。
- [ ] 群組交接及期末報告整理。

主要開發工作已完成，12/10 功能凍結後不主動新增評分功能。以下 12/05 及之前的內容保留原始實驗紀錄。

---

## 目前狀態（2026-12-05）

- **主要開發與修正已完成**：W1–W2 離線特徵工程、W3 固定延遲補償修正、4–8 Hz Vibrato 實驗、E4 v4 獨立原唱參考、W3 Pitch/Rhythm 跨面向扣分修正。
- **已合併成果**：W3 全域時間補償修正（PR #43）、Vibrato 實驗（PR #45）、E4 v4（PR #49）；Pitch/Rhythm 修正 PR 已於 12/05 合併（依本人 GitHub 操作回報，PR 編號未記錄）。
- **E4 交付**：`data/features/features_e4_leakfree.csv`，六首歌曲 × 每首 22 位歌手，共 **132 筆**；`(song, singer_id)` 唯一、沒有 NaN／Inf；使用獨立原唱人聲作為參考，不以 `labels.csv` 選取參考歌手。
- **E4 評估限制**：v4 對齊流程曾使用測試音訊（singer 0）輔助決定對齊，屬 **transductive alignment**；雖沒有利用測試標籤，不可宣稱已完成嚴格 inductive leak-free LOSO。正式 LOSO 指標仍須 #3 以合適切分及前處理規範驗證。
- **W3 修正驗收**：song2／song6 在 Trace 的整體 +200 cents 測試中，`d_rhythm = 0`；Audio 於 −100～+100 cents 的整體變調測試中，兩首歌 `d_rhythm = 0`。真正延遲 350 ms，Trace Rhythm 仍由 song6 的 100 降至 14、song2 的 97 降至 14。
- **接下來**：完成文件／群組交接；協調 #3 的 E4 正式評估、#3／#6 的 Expression 不對稱議題。Audio +200 cents 與跨裝置實際 Demo 尚未完整驗證，不把它們列為已通過。

## 本週目標（對照 PROJECT_PLAN.md）

### W1–W2 已完成項目

- [x] 完成 DTW 對齊與移調估計的初步實作。
- [x] 支援直接從 Arrow 資料集讀取音訊。
- [x] 完成六首歌曲、132 筆特徵提取。
- [x] 確認 Features 與 Labels 可以使用 `(song, singer_id)` 合併。
- [x] 完成第一版 `features.csv` 並整合至 master。
- [x] 完成第一首正式 Demo song6 的基本處理與前端測試。
- [x] 透過 PR #12 提交正式 song6 Demo 資料及歌詞對齊工具。
- [x] 改善全域時間對齊、移調估計與音符切分。
- [x] 產生新版 `features_v2.csv`，共 132 筆資料。
- [x] 完成新版 Features 的基本資料品質檢查。
- [x] 將 Acapella song6 參考旋律與正式 Karaoke Demo 分離。
- [x] 與 #3 完成 v1／v2 及探索性 v3 的初步模型比較（v3 不可用於無洩漏 E4 成績）。
- [x] 六首歌 Singer 0 與高分 Singer 參考對照診斷。
- [x] 產生 `features_v3_experimental.csv`（132 筆，實驗用途）。
- [x] 模擬測試確認固定伴奏 Demo 關閉 Key Shift 後，偏高半音恢復扣分。
- [x] 將 Demo／離線 Key Shift 分流修正合併至 `master`（PR #31／#32）。
- [x] 完成第二首正式 Demo song2 的初步版本，音檔及 JSON 已合併至 `master`（仍可持續改善參考資料）。

### W3 新工作安排：錯誤注入與系統驗證

依照 W3 新提案，主要實驗方法從大量自錄改為控制式錯誤注入，少量真人錄音保留給 Demo 示意。

#5 的主要工作改為：

- [x] 確認 #6 的 `experiments/inject_errors.py` 已合併至 `master`。
- [x] 新增 `apply_global_offset=False`，讓固定伴奏 Demo 不再自動補償整段演唱延遲。
- [x] 在 Acapella 離線特徵提取路徑保留 `apply_global_offset=True`。
- [x] 完成 song6 前 60 秒的 trace 層級錯誤注入。
- [x] 完成 song2 前 105 秒的 trace 層級錯誤注入。
- [x] 驗證兩首歌曲整段延遲 100／200／350／500 ms 時 Rhythm 分數下降。
- [x] 驗證 Pitch Shift、局部音高偏移、後半段延遲與 Scramble 等注入條件。
- [x] 完成基本回歸測試與語法檢查。
- [x] 將 `apply_global_offset` 修正合併至 `master`（PR #43）；本文件於 12/05 更新，尚待另外提交。
- [x] 將 song2／song6 最新 Trace 與 Audio 注入結果保存為 CSV（本機 `experiments/results/w3_rhythm_fix_*.csv`；是否入版控另行確認）。
- [ ] 製作「錯誤大小 → 各面向分數」曲線圖。
- [x] 修正大幅整體 Pitch Shift 導致 Rhythm 扣分的問題；新增 `tests/test_pitch_rhythm_independence.py`，完成 Trace／Audio 回歸測試並合併。
- [x] 完成 song2／song6 Audio 整體移調 ±100 cents 範圍，以及 Trace +200 cents／延遲測試；Audio +200 cents 尚未測試。
- [ ] 檢查 #6 PR #38 的 `song6/song.json`、`scoring/pitch_utils.py` 時間修正與離線處理的相容性。
- [x] 完成 4–8 Hz Vibrato 頻帶特徵探索與實驗（PR #45）；是否作為最終 Expression 模型特徵由 #3 決定。
- [x] 以獨立原唱、非標籤挑選方式產生 E4 v4 Features（PR #49，132 筆）。
- [ ] 完成嚴格 inductive LOSO 檢查／評估（v4 仍含 transductive alignment；需與 #3 協作）。

### W3 工作分工變更

| 項目 | 原本 W3 | 新版 W3 |
|---|---|---|
| 主要驗證資料 | 真人自錄五種演唱條件 | song2、song6 錯誤注入 |
| 測試方式 | 比較不同唱法的評分 | 注入已知錯誤大小並觀察分數 |
| 共用工具 | 依賴自錄與 trace | #6 提供 `inject_errors.py` |
| #5 核心工作 | 驗證錯誤是否扣在對應面向 | 執行注入、分析曲線並修正 `features.py` |
| 主要技術問題 | 特徵與評分是否合理 | 全域時間補償、Pitch/Rhythm 干擾 |
| 交付內容 | 自錄測試結果 | CSV、曲線圖、修正 PR |
| 正式 E4 | 無標籤洩漏 Features | 維持獨立工作線，不因注入實驗取消 |

## 已完成

> **閱讀提醒（2026-12-05）**：以下 11/22～12/04 的實驗紀錄保留當時觀察與待辦，以供追溯；其中「+200 cents 造成 Rhythm 扣分」、「Vibrato 尚未研究」、「E4 尚無獨立參考」等陳述描述的是**修正前的歷史狀態**。最新結果以本文件首頁及 12/05 新增紀錄為準。

### 2026-11-22：Feature Extraction

- 改善 `scoring/features.py` 的 DTW 對齊，加入整體移調估計。
- 修改 `scoring/extract_dataset.py`，支援直接讀取 Hugging Face Arrow 音訊。
- 新增 `offline/build_arrow_references.py`，建立測試用代理參考旋律。
- 成功處理 `song1`～`song6`，每首 22 位歌手，共 132 筆錄音。
- 產生 10 個數值特徵，涵蓋：
  - Pitch：音高誤差與音高命中率。
  - Rhythm：起音時間誤差、提前與延後比例。
  - Contour：旋律音程準確率、音符覆蓋率。
  - Expression：顫音幅度、音量變化。
- 使用 `(song, singer_id)` 合併 Features 與 Labels。
- 132 筆資料全部配對成功，無缺失值。
- 完成 Git Commits：`473fb36`、`29cd54a`。

### 2026-11-23：Official Song Demo

- 選定 song6《月亮代表我的心》作為第一首正式 Demo。
- 使用 Demucs 分離人聲與伴奏。
- 使用 pYIN 偵測原唱音高，產生參考音符與 `song.json`。
- 使用 Faster-Whisper 嘗試自動辨識中文歌詞與時間戳記。
- 新增 `offline/align_lyrics.py`，根據歌詞時間表分配歌詞至參考音符。
- 前 35 秒已完成五段歌詞的初步時間對齊。
- 已於 localhost 測試歌曲選單、伴奏播放、音高線及歌詞顯示。
- 正式 song6 的相關資料已透過 PR #12 合併至 master（`0fb03a1`）。
- 已使用乾淨 Git Worktree 確認必要檔案存在。

### 2026-11-27：W2 Feature Engineering Improvements

#### 1. 問題分析

針對第一版 Features 進行品質檢查，發現：

- 使用 Singer 0 作為代理參考旋律，會產生自我參考偏差。
- 同一首歌曲的不同歌手，錄音長度與起唱時間可能差異很大。
- 原本的全域時間對齊搜尋範圍不足。
- 初版移調估計容易出現搜尋邊界值，例如 `key_shift = -6`。
- 自動音高切分可能受到靜音、短暫音高跳動與 pYIN 誤判影響。

#### 2. 演算法改善

修改 `scoring/features.py`：

- 改善全域時間偏移估計，支援較大幅度的起唱時間差異。
- 結合 voiced activity 與音高相似度尋找候選對齊位置。
- 使用 DTW 比較參考旋律與演唱音高。
- 調整移調估計方式，降低不同移調候選使用不同配對路徑造成的干擾。
- 保留原本的 10 個 ML 特徵。
- 額外輸出 `offset_sec` 與 `key_shift` 作為診斷資訊。

修改 `scoring/pitch_utils.py`：

- 改善 `segment_notes()` 的音高平滑。
- 避免將無聲影格的 `NaN` 當成 MIDI 0 參與平滑。
- 保留既有音高偵測與音符切分介面。

#### 3. Acapella song6 參考旋律

因為 `data/songs/song6/song.json` 已用於正式 Karaoke Demo，因此另外建立：

`data/songs/acapella_song6/song.json`

- 使用 Acapella song6 的 Singer 0 音訊建立代理參考。
- 音訊長度約 76.743 秒。
- 偵測並切分出 154 個參考音符。
- 不覆蓋正式 Demo 的歌曲資訊、歌詞與伴奏。

#### 4. 新版 Features

產生：

`data/features/features_v2.csv`

資料規格：

- 六首歌曲：`song1`～`song6`。
- 每首 22 位歌手，共 132 筆。
- 使用 `(song, singer_id)` 作為合併主鍵。
- 保留原本的 10 個數值特徵。
- 增加 `offset_sec` 與 `key_shift` 診斷欄位。
- 無重複主鍵、NaN 或 Inf。
- 保留原本的 `features.csv` 作為 baseline。

#### 5. 新舊 Features 比較

六首歌曲共 132 筆資料的平均結果：

| 指標 | 舊版 | 新版 |
|---|---:|---:|
| Pitch Median Absolute Error | 234.4 cents | 219.5 cents |
| Pitch Hit Rate (±100 cents) | 31.4% | 37.6% |
| Rhythm Median Absolute Onset Error | 709.1 ms | 393.6 ms |
| Note Coverage | 93.0% | 94.1% |

整體而言，新版在多項特徵統計上有所改善，尤其是節奏起音誤差。

但這些是演算法輸出的數值變化，**尚不能證明真實評分準確率提高**，仍需 #3 使用一致的模型訓練及評估方式進行比較。

新版的移調估計偏保守，132 筆資料中有 127 筆 `key_shift = 0`，因此目前不將該欄位視為已驗證的可靠移調標籤。

### 2026-11-28：Reference Singer 診斷、Features v3 與 Demo Key Shift 修復

#### 1. Singer 0 參考偏差診斷

- 使用 `offline/compare_reference_singers.py` 比較六首歌的 Singer 0 與各首**最高分 Singer**；每首比較時排除兩名參考者，因此每首對照 20 位歌手。
- 新參考：song1=7、song2=7、song3=15、song4=20、song5=7、song6=15。
- 六首 Spearman ρ 的**逐首算術平均**如下（不是合併樣本的 ρ）：

| 特徵 | Singer 0 | 高分 Singer | 預期方向 |
|---|---:|---:|---|
| `pitch.median_abs_cents` | -0.094 | -0.010 | 負 |
| `pitch.hit_rate_100c` | +0.020 | +0.022 | 正 |
| `contour.interval_accuracy` | -0.237 | +0.394 | 正 |
| `contour.note_coverage` | -0.303 | +0.461 | 正 |
| `rhythm.median_abs_onset_ms` | +0.160 | -0.357 | 負 |

- Contour／Rhythm 的相關方向在六首歌都變得合理，但 Pitch 未明顯改善；此對照屬**探索性診斷**，不是正式模型評估。

#### 2. Features v3（已產生並供 #3 實驗）

- 產出：`data/features/features_v3_experimental.csv`，共六首 × 22 位 = **132 筆不重複 `(song, singer_id)`**。
- 產生器：`offline/build_features_v3_experimental.py`；參考選擇紀錄：`data/features/reference_experiments/v3_reference_selection.csv`；限制說明：`data/features/reference_experiments/v3_README.txt`。
- 使用最高分 Singer 當代理參考，修正逐影格八度折算與每音符的整體移調處理。
- **關鍵限制（請 #3 注意）：** 最高分 Singer 是藉由本首歌 `labels.csv` 選出的，正式 LOSO 的測試歌曲標籤因而參與特徵建構，存在 **Label Leakage**。即使排除六筆參考歌手自身資料，仍不能宣稱無洩漏。**v3 只能作為診斷性／探索性 E4 實驗，不得作為最終無洩漏 LOSO 成績。**
- #3 回報 v3 模型在模擬情境有正常唱 93 ＞ 拖拍 75 ＞ 亂唱 60 的改善；但這不代表模型已通過正式評估，且 `expression.vibrato_cents` 與人工評分仍呈負相關（約 -0.216），待改善顫音特徵定義。

#### 3. 修復 PR #28 對 Demo 的 Key Shift 副作用

- 問題：原本為 Acapella 特徵加入 `usr_aligned` 的補償後，共用 `extract_features()` 讓**固定伴奏** Demo 的「整首偏高半音」也被補償掉，模擬分數一度變成 95（與正常唱相同），而前端即時判斷並未使用相同補償。
- 修法：`scoring/features.py` 新增 `apply_key_shift=False`（預設關閉）；離線路徑 `scoring/extract_dataset.py` 和 `offline/build_features_v3_experimental.py` 明確使用 `apply_key_shift=True`。Demo 的 `backend/app.py` 維持預設 `False`。
- **本機已實測** `python tests/simulate_singing.py`：

| 情境 | 總分 | 音準分 |
|---|---:|---:|
| 正常唱 | 95 | 100 |
| 偏高半音 | 51 | 0 |
| 拖拍 350ms | 71 | 100 |
| 亂唱 | 18 | 4 |

- 因此 Demo 規則式評分的半音偏移懲罰在**本機模擬測試**已恢復；後續 PR #31／#32 已將分流修正合併至 `master`。
- **未因這次分流修復重生 v3 CSV**：v3 原先就有啟用 Key Shift，修改是把兩種呼叫場景明確分離。

#### 4. 正式 Demo 交付現況

- `data/songs/song6/`：《月亮代表我的心》，前 60 秒歌詞／音高已有展示候選。
- `data/songs/song2/`：《我只在乎你》，約 105 秒歌詞／音高候選；`song.json`、`lyrics_timing.json`、`vocals.wav`、`accompaniment.wav` 已合併到 `master`。
- 兩首仍以自動 pYIN 產生的參考音高為主，不能直接視為獨立人工標註 Ground Truth。
- 最新 E1 計畫已改為 MIR-1K，因此兩首 Demo 歌曲不再承擔原先 E1 人工 Pitch Ground Truth 的交付需求。

### 2026-12-04：W3 Global Time Offset 修正與錯誤注入驗證

#### 1. 問題背景

W3 新提案改用錯誤注入驗證不同演唱錯誤對評分面向的影響。

#6 在 song6 的原型測試中發現：

- `delay_all 100 ms`：Rhythm 83。
- `delay_all 200 ms`：Rhythm 100。
- `delay_all 350 ms`：Rhythm 100。
- `delay_all 500 ms`：Rhythm 100。

整段演唱明顯延遲，但 Rhythm 仍可能是滿分。

推測原因為 `scoring/features.py` 的 `estimate_time_offset()` 把固定延遲視為整體錄音起點不同，並自動補償。

對 Acapella 離線資料而言，起唱時間可能不同，保留全域對齊有其用途；但固定伴奏 Karaoke Demo 不應無條件補掉演唱者的整體拖拍。

因此決定比照 `apply_key_shift` 的方式，將 Demo 與 Offline 的時間補償行為分離。

#### 2. 程式修改

本次只修改三個檔案：

**`scoring/features.py`**

在 `extract_features()` 新增：

```python
def extract_features(
    song,
    frames,
    offset_ms=0.0,
    apply_key_shift=False,
    apply_global_offset=False,
):
```

將原本無條件執行的：

```python
offset_sec = estimate_time_offset(ref, usr_full)
```

改為：

```python
offset_sec = (
    estimate_time_offset(ref, usr_full)
    if apply_global_offset else 0.0
)
```

**`scoring/extract_dataset.py`**

兩個離線提取位置明確傳入：

```python
apply_key_shift=True,
apply_global_offset=True,
```

**`offline/build_features_v3_experimental.py`**

同樣在離線呼叫中加入：

```python
apply_global_offset=True
```

不同場景設定如下：

| 場景 | `apply_key_shift` | `apply_global_offset` |
|---|---|---|
| Karaoke Demo | `False` | `False` |
| Acapella Offline | `True` | `True` |

其他呼叫位置維持原本預設行為，不修改 `backend/app.py`、DTW 成本、Key Shift 演算法或四類特徵公式。

設備延遲仍由原本的 `offset_ms` 處理，不與演唱者的整體時間偏移混為一談。

本次沒有重新產生 v3 CSV，也沒有改動已存在的特徵資料檔案。

#### 3. 基本回歸測試

已在 Windows 11 PowerShell、專案 Python 虛擬環境執行：

```powershell
.venv\Scripts\python.exe -m py_compile scoring/features.py scoring/extract_dataset.py offline/build_features_v3_experimental.py

.venv\Scripts\python.exe tests/simulate_singing.py

.venv\Scripts\python.exe tests/check_inject.py

git diff --check
```

結果：

- Python Compile：PASS。
- `tests/check_inject.py`：全部 PASS。
- `git diff --check`：PASS。
- `tests/simulate_singing.py`：正常完成。

小星星回歸測試結果：

| 條件 | Overall | Pitch | Rhythm | Contour | Expression |
|---|---:|---:|---:|---:|---:|
| 正常唱 | 93 | 100 | 100 | 100 | 54 |
| 偏高半音 | 50 | 0 | 83 | 100 | 63 |
| 拖拍 350 ms | 72 | 100 | 14 | 100 | 54 |
| 亂唱 | 15 | 4 | 0 | 49 | 23 |

正常唱仍為最高分，偏高半音主要扣 Pitch，拖拍主要扣 Rhythm。

與 11/28 的結果相比，部分總分及 Expression 數值不同，因為期間 `master` 已包含 #3 的規則式評分門檻調整；不能將所有數值差異歸因於本次 `apply_global_offset` 修正。

Git Diff 顯示：

```text
offline/build_features_v3_experimental.py |  9 ++++++++-
scoring/extract_dataset.py                |  7 ++++++-
scoring/features.py                       | 13 +++++++++++--
3 files changed, 25 insertions(+), 4 deletions(-)
```

本次修改維持在預期範圍內。

#### 4. song6 錯誤注入實驗

執行：

```powershell
.venv\Scripts\python.exe experiments/inject_errors.py --song song6 --seconds 60
```

資料：

- 歌曲：song6《月亮代表我的心》。
- 範圍：前 60 秒。
- 參考音符：117 個。
- 注入層級：Trace。
- Baseline：Overall 92、Pitch 83、Rhythm 100、Contour 97、Expression 94。

**固定延遲測試**

| Delay | Overall | Pitch | Rhythm | Contour | Expression |
|---|---:|---:|---:|---:|---:|
| 0 ms | 92 | 83 | 100 | 97 | 94 |
| 100 ms | 87 | 83 | 83 | 97 | 94 |
| 200 ms | 81 | 83 | 56 | 97 | 94 |
| 350 ms | 70 | 83 | 14 | 97 | 94 |
| 500 ms | 67 | 83 | 0 | 97 | 94 |

修正後，固定延遲由 100 增加到 500 ms 時，Rhythm 從 83 逐步下降至 0。

Pitch、Contour、Expression 在這組測試中保持不變，符合「時間錯誤主要影響 Rhythm」的預期。

**Pitch Shift 測試**

| Shift | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| -100 cents | 12 | 83 | 82 |
| -50 cents | 43 | 100 | 97 |
| -25 cents | 70 | 100 | 97 |
| +25 cents | 78 | 100 | 96 |
| +50 cents | 60 | 100 | 97 |
| +100 cents | 19 | 97 | 87 |
| +200 cents | 17 | 0 | 65 |

觀察：

- ±25／50 cents 主要造成 Pitch 下降，Rhythm 保持 100。
- +100 cents 時 Rhythm 僅下降 3 分。
- +200 cents 時 Rhythm 降為 0，仍有極端音高錯誤連帶影響節奏的問題。
- -100 cents 時 Rhythm 下降 17 分，顯示不同方向的移調仍有不對稱現象。

**局部音高偏移**

| Condition | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| Baseline | 83 | 100 | 97 |
| 25% notes -100 cents | 69 | 100 | 90 |
| 25% notes +100 cents | 69 | 100 | 89 |

局部唱偏時 Pitch／Contour 下降，Rhythm 維持 100，沒有出現嚴重節奏錯配。

**後半段延遲**

| Delay | Rhythm |
|---|---:|
| 100 ms | 83 |
| 200 ms | 56 |
| 350 ms | 14 |

**部分段落亂唱**

| Scramble | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| 20% | 71 | 100 | 86 |
| 50% | 26 | 100 | 57 |

亂唱比例增加時，Pitch 與 Contour 均明顯下降。

#### 5. song2 錯誤注入實驗

執行：

```powershell
.venv\Scripts\python.exe experiments/inject_errors.py --song song2 --seconds 105
```

資料：

- 歌曲：song2《我只在乎你》。
- 範圍：前 105 秒。
- 參考音符：202 個。
- 注入層級：Trace。
- Baseline：Overall 83、Pitch 81、Rhythm 97、Contour 93、Expression 50。

**固定延遲測試**

| Delay | Overall | Pitch | Rhythm | Contour | Expression |
|---|---:|---:|---:|---:|---:|
| 0 ms | 83 | 81 | 97 | 93 | 50 |
| 100 ms | 79 | 81 | 83 | 93 | 50 |
| 200 ms | 72 | 81 | 56 | 93 | 50 |
| 350 ms | 62 | 81 | 14 | 93 | 50 |
| 500 ms | 58 | 81 | 0 | 93 | 50 |

song2 也呈現隨固定延遲增加，Rhythm 分數持續下降的結果。

Pitch、Contour、Expression 在這組測試中沒有改變。

**Pitch Shift 測試**

| Shift | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| -100 cents | 11 | 83 | 82 |
| -50 cents | 46 | 97 | 93 |
| -25 cents | 67 | 100 | 93 |
| +25 cents | 75 | 97 | 91 |
| +50 cents | 59 | 97 | 90 |
| +100 cents | 22 | 97 | 85 |
| +200 cents | 6 | 14 | 62 |

觀察：

- ±25／50 cents 主要影響 Pitch，Rhythm 變化很小。
- +100 cents 時 Rhythm 維持 97。
- +200 cents 時 Rhythm 從 97 降到 14，仍存在 Pitch/Rhythm 互相干擾。

**局部音高偏移**

| Condition | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| Baseline | 81 | 97 | 93 |
| 25% notes -100 cents | 72 | 97 | 90 |
| 25% notes +100 cents | 67 | 97 | 88 |

**後半段延遲**

| Delay | Rhythm |
|---|---:|
| 100 ms | 97 |
| 200 ms | 69 |
| 350 ms | 28 |

song2 在後半段延遲 100 ms 時未出現明顯扣分，但 200／350 ms 時開始下降。

**部分段落亂唱**

| Scramble | Pitch | Rhythm | Contour |
|---|---:|---:|---:|
| 20% | 65 | 97 | 76 |
| 50% | 19 | 97 | 62 |

亂唱比例增加時，Pitch 與 Contour 下降，Rhythm 維持原分數。

#### 6. song2／song6 固定延遲比較

| Fixed Delay | song6 Rhythm | song2 Rhythm |
|---|---:|---:|
| 0 ms | 100 | 97 |
| 100 ms | 83 | 83 |
| 200 ms | 56 | 56 |
| 350 ms | 14 | 14 |
| 500 ms | 0 | 0 |

兩首真歌均觀察到：

- 整段固定延遲會造成 Rhythm 分數下降。
- 延遲增加時，Rhythm 分數呈下降趨勢。
- Pitch、Contour、Expression 未因固定延遲而改變。
- 目前結果支持 `apply_global_offset=False` 能解決 W3 問題 1 在這兩個樣本上的表現。

這些數據是固定原唱 trace 的控制式注入結果，**不是大量真人演唱的統計結論**。

此外，目前僅完成 trace 層級的兩首歌曲驗證，尚未完成全部 Audio Level 測試。

#### 7. 目前尚未解決的問題

**問題 2：極端 Pitch Shift 連帶影響 Rhythm**

| Condition | song6 Rhythm Change | song2 Rhythm Change |
|---|---:|---:|
| +50 cents | 0 | 0 |
| +100 cents | -3 | 0 |
| +200 cents | -100 | -83 |
| 25% notes +100 cents | 0 | 0 |

目前可以確認：

- 一般音高偏移與局部唱偏，大多主要影響 Pitch。
- 整段 +200 cents 仍可能導致 Rhythm 大幅下降。
- 此問題可能涉及 DTW 音高成本、音符配對與音訊層級變調後的 Pitch Detection。
- #6 先前的音訊層級實驗也觀察到，變調後重新偵測可能放大 Rhythm 誤差。

後續建議：

1. 分別比較 Trace Level 與 Audio Level。
2. 使用 song2／song6 觀察同一注入條件下的差異。
3. 檢查極端音高偏移時 DTW 的配對路徑。
4. 在有足夠證據前，不直接修改共用 DTW 核心演算法。

本次 PR 不包含問題 2 的修正。

#### 8. 本次 W3 修正的限制

- `apply_global_offset=False` 已在兩首歌曲的 trace 注入中呈現預期效果。
- 仍需要在真正的固定伴奏 Demo、設備延遲校正及其他錄音條件下驗證。
- DTW 仍可能吸收部分局部時間誤差。
- 不能將兩首歌曲的結果直接推論至所有歌曲與所有裝置。
- `offset_ms` 設備延遲參數仍保留原有行為，這次沒有修改延遲校正演算法。
- 尚未新增 4–8 Hz Vibrato 特徵。
- 尚未完成正式 E4 無標籤洩漏參考旋律。

### 2026-12-05：E4 v4、Vibrato 與 Pitch/Rhythm 修正收尾

#### 1. E4 v4：獨立原唱參考特徵（PR #49，已合併）

- 正式輸出：`data/features/features_e4_leakfree.csv`。
- 主流程：`offline/build_features_e4_leakfree.py`、`offline/build_features_e4_piecewise.py`；使用六首歌分別取得的原唱人聲參考、pYIN 音高／音符資訊，並進行分段對齊與特徵提取。
- 資料品質：`song1`～`song6`，每首 22 位歌手，共 132 筆；14 欄、`(song, singer_id)` 無重複、數值無 NaN／Inf；可依主鍵和 #3 的 `labels.csv` 串接。
- 參考來源不再從測試歌手的人工評分標籤選出，改善探索性 v3 的直接 **label leakage** 問題。
- **仍有評估限制**：分段對齊曾利用測試音訊（singer 0）輔助調整，JSON provenance 已記錄 `strict_inductive_loso: false`、`test_audio_used_for_alignment: true`。因此 v4 **不是嚴格 inductive 無測試資料參與的 LOSO**；正式成績與是否需要重跑，由 #3 協調確認，不得以檔名中的 `leakfree` 取代方法學說明。
- 未因 12/05 W3 DTW 修正而重跑這份 132 筆 Features；若需重跑，應獨立確認版本與數據可比性。

#### 2. 4–8 Hz Vibrato 實驗（PR #45，已合併）

- 完成 `scoring/vibrato.py` 與相關探索性測試、實驗 CSV。
- 嘗試以 4–8 Hz 音高震盪訊號改善純 `vibrato_cents` 指標，降低將一般不穩定音高抖動誤判為顫音的風險。
- 目前列為**研究與候選特徵**，不聲稱 #3 已採用或已驗證提升 Expression 的正式準確率。

#### 3. W3 Pitch/Rhythm 跨面向扣分修正（2026-12-05，已合併）

**原問題：** 修正前 song6／song2 Trace 整體 +200 cents，Rhythm 曾分別下降 100／83 分，與「音準錯誤應主要扣 Pitch」的預期不符。

**修正方式：**

- `scoring/features.py`：DTW 時間對齊使用**減去整段有效音高之中位數的相對音高曲線**，降低整首固定升降 Key 對時間配對路徑的影響。
- Pitch 誤差仍以原始音高計算；不改動既有 signed cent error、`abs_cent_error` 或 #3 規則式評分器。
- `tests/test_pitch_rhythm_independence.py`：新增獨立性與真正拖拍回歸測試。
- Commit：`729508f`（`fix: decouple rhythm DTW alignment from global pitch shifts`）；由修正分支建立 PR，已依本人回報合併至 `master`。

**合成回歸測試：**

| 條件 | Rhythm (ms) | Rhythm Score | Pitch Score |
|---|---:|---:|---:|
| Baseline | 0 | 100 | 100 |
| +100 cents | 0 | 100 | 0 |
| +200 cents | 0 | 100 | 0 |
| −100 cents | 0 | 100 | 0 |
| 延遲 350 ms | 350 | 14 | 100 |

**實際歌曲 Trace（前 60 秒）**

| 條件 | song6 Rhythm | song2 Rhythm |
|---|---:|---:|
| Baseline | 100 | 97 |
| 整體 −100 cents | 100 | 97 |
| 整體 +100 cents | 100 | 97 |
| 整體 +200 cents | 100 | 97 |
| 延遲 100 ms | 83 | 83 |
| 延遲 200 ms | 56 | 56 |
| 延遲 350 ms | 14 | 14 |
| 延遲 500 ms | 0 | 0 |

- song6 使用 117 個音符、song2 使用 91 個音符。
- `+200 cents` 對兩首 Rhythm 的影響皆為 **0 分**，Pitch 仍明顯下降。
- 局部 `detune_25pct`、`scramble` 仍可能引起少量 Rhythm 差異；本次沒有宣稱所有局部音準錯誤都完全與 Rhythm 獨立。

**實際歌曲 Audio（前 60 秒、變調後重新偵測）**

| 條件 | song6 Rhythm | song2 Rhythm | 兩首 `d_rhythm` |
|---|---:|---:|---:|
| Baseline | 97 | 97 | 0 |
| 整體 −100 cents | 97 | 97 | 0 |
| 整體 −50 cents | 97 | 97 | 0 |
| 整體 +50 cents | 97 | 97 | 0 |
| 整體 +100 cents | 97 | 97 | 0 |

- Audio 層級也包含重新偵測誤差；本次已測整體 −100、−50、−25、+25、+50、+100 cents，兩首的 Rhythm 均維持 97。
- **Audio +200 cents 未測試**；Audio 注入工具本次預設只產生至 +100 cents，不能宣稱 +200 Audio 已通過。
- 測試輸出保留於本機：`experiments/results/w3_rhythm_fix_song6.csv`、`w3_rhythm_fix_song2.csv`、`w3_rhythm_fix_song6_audio.csv`、`w3_rhythm_fix_song2_audio.csv`；本文件更新不表示這四份 CSV 已進版控。

#### 4. 尚待跨組驗收

- **#3**：接收 E4 v4 CSV 並完成符合實驗規範的正式 LOSO 評估；確認 transductive 對齊是否允許，必要時重新設計嚴格 inductive 流程。
- **#3／#6**：評估 Expression 對 ±100 cents 移調的不對稱、音訊變調後表現力的異常；不屬本次 Pitch/Rhythm PR 修正範圍。
- **#4／#6**：在真正固定伴奏 Demo 與不同設備下驗證延遲校正和評分行為。
- **#5**：完成本文件提交、群組交接、必要的報告圖表與投影片；視需求補做 Audio +200 cents。

## 歷史協作紀錄（截至 2026-12-04；已由 12/05 進度更新取代）

### #2：延遲敏感度實驗

- #2 已完成 E2 的主要效能量測。
- #2 表示願意使用 `inject_errors.py` 分析延遲補償誤差對評分的影響。
- 目前 #5 已完成 `apply_global_offset` 本機修正與 song2／song6 測試。
- **待修正 PR 合併至 master 後，通知 #2 可以開始延遲敏感度實驗。**

### #3：規則式評分、Vibrato 與正式 E4

- #3 已調整 Expression 的現行 `vibrato_cents` 規則式門檻，處理先前原唱表現力僅 22 分的問題。
- 新版測試中 song6 Baseline Expression 為 94，song2 為 50；不同歌曲仍有差異，不宜僅憑單首判定整體 Expression 已完全校準。
- #3 等待 #5 研究 4–8 Hz Vibrato 特徵後，再評估是否重新調整尺度與規則門檻。
- 現有 v3 僅能用於探索性分析；正式 E4 仍需要獨立於測試歌曲 Labels 的參考旋律。

### #4／Demo 整合

- 固定伴奏 Demo 的 Key Shift 補償已關閉。
- W3 新增的全域時間補償修正尚待合併。
- PR 合併後應在實際 Demo 中確認固定延遲可被正確評分，且設備延遲校正不受影響。
- 正式展示仍需保留少量真人示意，不能只依賴程式注入結果。

### #6：錯誤注入與 Pitch Timing

- #6 已交付 `experiments/inject_errors.py`，#5 已使用該工具完成兩首歌曲 trace 層級注入。
- PR #38 修正 `detect_pitch()` 的時間計算方式，並調整 song6 的音符時間。
- 後續如果重新產生離線 Acapella 資料，`build_arrow_references.py` 與 `extract_dataset.py` 應使用一致的 `detect_pitch()` 版本；只重跑其中一個，可能造成參考與特徵時間基準不一致。
- song6 修正後即時畫面與結果頁仍有部分分數差距，需留意短音符與 DTW 配對問題。
- #6 提到 `abs_cent_error` 與有號中位數在顫音情境下可能產生不同命中率；此問題與 #3／#5 的後續 Pitch／Expression 設計有關。

### #5：接下來工作

- 提交並合併全域時間補償修正 PR。
- 保存正式注入結果 CSV、繪製曲線圖。
- 釐清 +200 cents 時 Rhythm 異常下降的原因。
- 研究 4–8 Hz 顫音頻帶能量。
- 完成不依賴人工標籤的參考方案及正式 Features。
- 將新結果與限制持續更新於本文件。

## 筆記

### 1. Feature Extraction Pipeline

主要流程：

`Arrow Audio → pYIN → MIDI Pitch → Global Time Alignment → DTW → Feature Extraction → CSV`

相關檔案：

- `scoring/features.py`
- `scoring/pitch_utils.py`
- `scoring/extract_dataset.py`
- `offline/build_arrow_references.py`

W3 後應區分兩種路徑：

**Offline Acapella**

`Arrow Audio → pYIN → Global Offset Correction → Key Shift Correction → DTW → Features CSV`

設定：

```python
apply_key_shift=True
apply_global_offset=True
```

**Fixed-key Karaoke Demo**

`Live Trace → Device Latency Correction → DTW → Rule-based Scores`

設定：

```python
apply_key_shift=False
apply_global_offset=False
```

兩者共用 Feature Extraction 核心，但採用不同的全域補償設定。

### 2. 特徵資料格式

第一版：

`data/features/features.csv`

第二版：

`data/features/features_v2.csv`

第三版（探索性）：

`data/features/features_v3_experimental.csv`

第二版包含：

- 132 筆資料。
- 2 個識別欄位：`song`、`singer_id`。
- 10 個 ML 數值特徵。
- 2 個診斷欄位：`offset_sec`、`key_shift`。

與 #3 的 `labels.csv` 合併：

```python
merged = features.merge(
    labels,
    on=["song", "singer_id"],
    validate="one_to_one"
)
```

訓練時建議先沿用原本 10 個特徵，暫時不要直接把 `offset_sec`、`key_shift` 加入訓練，以便公平比較新舊版本。

Expression 訓練目標：

`expression = (vibrato + dynamic) / 2`

### 3. 正式歌曲處理

正式 Demo：

`data/songs/song6/`

處理流程：

`Original Audio → Demucs → Vocals / Accompaniment → pYIN → song.json`

歌詞處理：

`Lyrics + Timing → align_lyrics.py → song.json`

執行：

```bash
python offline/align_lyrics.py
```

目前正式 song6 約 205 秒，前 60 秒已加入初步對齊歌詞；完整版仍可持續改善自動參考音高與歌詞時間。

2026-12-02，#6 於 PR #38 修正 song6 音符時間漂移：

- `detect_pitch()` 使用實際 hop 時間，不再將約 9.977 ms 當作 10 ms。
- song6 `song.json` 音符時間已按比例修正。
- song2 不需要相同修正。
- 此修正與即時畫面音符時間判斷有關，後續離線資料重跑時也需維持一致版本。

### 4. Acapella 與正式 Demo 的區別

- `data/songs/song6/song.json`：正式 Karaoke Demo。
- `data/songs/acapella_song6/song.json`：ML 資料集專用代理參考。

兩者來源及用途不同，不能混用。

W3 增加的分流原則：

| 行為 | Offline Acapella | Karaoke Demo |
|---|---|---|
| Global Key Shift Correction | 啟用 | 關閉 |
| Global Time Offset Correction | 啟用 | 關閉 |
| Device Latency Calibration | 不適用於離線資料 | 透過 `offset_ms` 處理 |
| DTW Alignment | 保留 | 保留 |
| Pitch／Rhythm／Contour／Expression | 保留 | 保留 |

### 5. W3 錯誤注入工具

使用 #6 提供的：

`experiments/inject_errors.py`

song6：

```powershell
.venv\Scripts\python.exe experiments/inject_errors.py --song song6 --seconds 60
```

song2：

```powershell
.venv\Scripts\python.exe experiments/inject_errors.py --song song2 --seconds 105
```

實驗類型：

- `shift_all`：整段 Pitch Shift。
- `detune_25pct`：25% 音符局部唱偏。
- `delay_all`：整段固定時間偏移。
- `delay_2nd_half`：後半段固定時間偏移。
- `scramble`：部分段落亂唱。

兩首歌均已完成 Trace 測試；2026-12-05 另完成 Audio 整體移調測試，詳見上方 12/05 紀錄。

已使用 `--out` 將 12/05 Trace／Audio 測試另存 CSV；是否提交版本庫及曲線圖整理仍待確認。

### 6. 已知限制與後續方向

- 代理參考旋律可能造成 Singer 0 的自我參考偏差。
- 不同歌手可能演唱不同長度的片段，部分時間對齊結果仍可能不可靠。
- 目前移調估計偏保守，尚未確認能穩定辨識真正的升降 Key。
- 實驗性 v3 使用評分標籤挑選高分參考歌手，已明確標示 Label Leakage，**不得作為正式無洩漏 E4 結果**。
- #3 已完成探索性 v3 比較；接下來應以無標籤洩漏的參考來源重做正式 E4 評估。
- 新版 E1 使用 MIR-1K，不再要求 song2、song6 的獨立人工 Pitch Ground Truth 作為 E1 交付。
- `apply_global_offset=False` 已在 song2、song6 的控制式錯誤注入中驗證有效，但尚需完成 PR 合併與實際 Demo 驗收。
- 固定延遲與後半段拖拍的測試結果不完全相同，不應將兩者視為同一種演唱錯誤。
- 大幅 Pitch Shift 仍可能造成 Rhythm 異常下降，需要分開分析 DTW 與 Pitch Detection 的影響。
- `expression.vibrato_cents` 仍可能將不穩定音高抖動當成顫音；後續考慮 4–8 Hz 頻帶能量與穩定有聲區間限制。
- 持續改善正式 Demo 的參考音高、歌詞時間對齊與跨裝置判分一致性。

---

## 最新待辦（2026-12-05）

1. [ ] 將更新後的 `docs/members/5-powerlun.md` 提交 PR，確保同組能看到 E4／W3 最新狀態。
2. [ ] 向 #3 交付 E4 v4 資料位置、132 筆／主鍵規格及 **transductive alignment** 限制，確認正式 LOSO 評估方式。
3. [ ] 與 #3／#6 確認 Expression 移調不對稱是否列為下一個獨立修正項目。
4. [ ] 視報告需要，確認四份 W3 最新 Trace／Audio CSV 是否須提交至 `experiments/results/`，並補齊對應曲線圖。
5. [ ] 視需求補做 Audio +200 cents 與實際固定伴奏／跨裝置驗證。
6. [ ] 整理 #5 的期末報告素材：Offline Pipeline、獨立原唱 Features、W3 時間／Pitch-Rhythm 修正與驗證限制。

---

## 2026-12-17：ML Feature Analysis 與 E6 Ablation

### 1. E6 Feature Ablation

使用 #3 已完成的 E4 v4 + Vibrato 消融實驗 CSV，
整合 Ridge 與 Random Forest 的結果，並繪製 95% CI 誤差線。

評估指標：Mean per-song Spearman rho。

| Feature Group | Ridge | Random Forest |
|---|---:|---:|
| Full Model | 0.5315 | 0.6781 |
| No Pitch | 0.515 | 0.682 |
| No Rhythm | 0.563 | 0.682 |
| No Contour | 0.508 | 0.692 |
| No Expression | 0.1696 | 0.2803 |
| Pitch-only Baseline | 0.1034 | 0.1034 |

Mean Baseline 的逐首 Spearman rho 無定義，因此標示 N/A。

移除 Expression 後，Random Forest 的 rho 下降 0.3978，
顯示 Expression 是目前模型貢獻最大的特徵組。

其他特徵組移除後的差異較小，
尚不能證明移除這些特徵能改善泛化能力。

### 2. Single-feature Correlation Analysis

重新合併正式 E4 v4 的 10 個基礎特徵、
4 個參考無關的 Vibrato 特徵與人工評分資料。

- 6 首歌曲，每首 22 位歌手，共 132 筆。
- 以 (song, singer_id) 作為唯一主鍵。
- 共 14 個 ML 特徵。
- 以每首平均 Spearman rho 為主要指標。
- Pooled rho 作為輔助指標。

| Feature | Overall Spearman rho |
|---|---:|
| Pitch median error | +0.130 |
| Pitch hit rate (50c) | -0.072 |
| Pitch hit rate (100c) | -0.103 |
| Onset median error | +0.121 |
| Early onset rate | +0.110 |
| Late onset rate | -0.055 |
| Interval accuracy | -0.196 |
| Note coverage | -0.148 |
| Legacy vibrato cents | +0.203 |
| Dynamics std | +0.034 |
| 4-8 Hz band energy | +0.643 |
| 4-8 Hz band RMS | +0.454 |
| Vibrato periodicity | +0.374 |
| Vibrato detected ratio | +0.484 |

八個具有明確預期方向的基礎特徵中，
七個呈現與假設相反的平均相關方向。
此結果提示參考旋律與時間對齊可能存在偏差。

四個新增 Vibrato 特徵皆與人工 Overall 評分呈正相關，
其中 4-8 Hz band energy 的相關性最高。

相關性不代表因果關係，也不代表各評分面向皆能獨立預測。

### 3. Domain-informed Vibrato Feature Engineering

使用實際 song6 原唱音訊，
從 53.60 秒附近選出估計頻譜峰值為 4.10 Hz 的音高振盪片段，
展示 4-8 Hz 振盪特徵設計。

該片段為自動選出的候選片段，
並非人工標註的 Vibrato Ground Truth。

加入四個顫音特徵後，
Overall Random Forest 每首平均 Spearman rho
由約 0.321 提升至 0.678。

### 4. Pretrained Deep Learning Pipeline

整理 Offline Pipeline，標示 Demucs htdemucs
為預訓練深度學習人聲分離模型。

Weimong 歌曲匯入驗收：

- 319 個參考音符。
- Easy hit rate：100%。
- Hard hit rate：99.4%。
- Lyric coverage：100%。

以上為歌曲匯入流程的自我檢查數據，
不是 Demucs 人聲分離模型本身的準確率。

### 5. Feature Version 與 Data Leakage

- v1：使用 Singer 0 作為代理參考，存在自我參考偏差。
- v2：改善時間與移調對齊，但參考品質仍有限。
- v3：依人工評分選擇高分參考歌手，存在 Label Leakage。
- v4：改用獨立原唱參考，排除直接標籤選擇洩漏。
- v4 + Vibrato：加入四個參考無關的顫音特徵。

v4 仍使用部分測試音訊輔助對齊，
因此屬於 Transductive Alignment，
不得宣稱是嚴格 Inductive LOSO。

目前 E4 為離線 ML 實驗，
最終 Demo 維持規則式評分。

### 6. 新增交付檔案

分析程式：

- experiments/plot_e6_feature_analysis.py
- experiments/plot_ml_report_assets.py

分析結果：

- experiments/results/e6_feature_ablation_final.png
- experiments/results/e6_feature_ablation_final.svg
- experiments/results/e6_feature_correlations.png
- experiments/results/e6_feature_correlations.svg
- experiments/results/e6_feature_correlations.csv
- experiments/results/e6_vibrato_design.png
- experiments/results/e6_vibrato_design.svg
- experiments/results/e6_offline_ml_pipeline.png
- experiments/results/e6_offline_ml_pipeline.svg

本次完成 E6 消融結果分析、EDA、特徵相關性分析、
顫音特徵設計視覺化與深度學習 Pipeline 說明。

未重新訓練原有 E4 模型，
未修改評分演算法或正式 Demo 功能。
