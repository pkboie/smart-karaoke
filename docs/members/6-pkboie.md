# #6 pkboie：即時判分、音高準確度

> 最後更新：2026-12-12 晚（3 首 demo 歌都已進 repo：#62 月亮代表我的心、#64 國旗歌；W3 重跑 #63）

## 目前在做

- **3 首 demo 歌都在 repo 裡，`git pull` 就能唱**：

  | 歌 | 負責 | PR | 驗收 | 還沒做 |
  |---|---|---|---|---|
  | 月亮代表我的心（完整版，`song6_full`） | #6 | #62 | 原唱瀏覽器重播 簡單 99.4%、困難 91.1%；#6 實唱 | 另一位組員實唱；「已」跑字早約 0.4 s |
  | 崴孟三百天禮物（`weimong`） | #5 | #57 | #5 原唱檢查 簡單 100%、困難 99.4% | 真人交叉實唱 |
  | 中華民國國旗歌（`national_flag_anthem`） | #4 | #64（#6 代送） | #6 實唱；原唱無法驗收（官方檔人聲太小） | #4：最後一句音符晚約 0.5 s |

- **12/12：月亮代表我的心（`song6_full`）人工校正、原唱驗收完成**（PR #62，已 merge）：
  - 新工具 `offline/suspect_notes.py`：列出可疑音符、剪聆聽片段（用法見 [import_song.md](../import_song.md) 第 5 節）
  - 可疑的 10 個中 9 個是前一字的尾音 → 刪除；開頭「你」57／56／57 鋸齒 → 合併成 56；359 → 348 個音符；補 `ref_expression`
  - 瀏覽器原唱重播（整首 206 s）：**簡單 99.4%、困難 91.1%、未判定 0**（驗收標準 ≥ 98%、≥ 90%）；後端總分 97／89。自己戴耳機實唱一次，跑字和分數大致正常
  - `song6_full` 的音檔和 repo 裡的 `song6/` 完全相同，所以直接 commit，demo 電腦 pull 就有
- **12/12：國旗歌放進 repo（PR #64，已 merge）**：檔案是 #4 的 zip，#6 只加了 `ref_expression` = 最低門檻（不要求顫音），#6 實唱表現力 29 → 86。詳見「已完成」
- **12/12：W3 錯誤注入用最終評分程式重跑（PR #63，已 merge）**：問題 2 已修；新發現問題 4（節奏中位數斷崖）
- 已 merge：**#52**（新歌匯入、逐字跑字、tuning 補償、選歌頁）、**#53**（中途停止只評唱到的範圍 `stop_sec`）
- 分工：見下一節「分工（12/05 晚更新）」
- 說明文件：[import_song.md](../import_song.md)（怎麼用）、[any_song_changes.md](../any_song_changes.md)（改了什麼、對專案的影響）

## 分工（12/05 晚更新）

Demo 歌曲改成 3 首：**國旗歌、威夢 300 天、月亮代表我的心**。3 首都要人工校正過，整首品質完整，demo 時不能出錯。

### #4、#6：3 首 demo 歌的人工校正

| 日期 | 工作 | 誰 |
|---|---|---|
| 12/06～07 | 找素材：mp3 + 同版本的 lrc | #4、#6 |
| 12/07 | 匯入 3 首歌、做「可疑音符清單」和校正工具 | #6 |
| 12/08 | 分配 3 首歌，人工校正 | #4、#6 |
| 12/09 | 互相驗收：自己改的歌由另一個人用耳機和麥克風實唱 | #4、#6 |

- 素材要「獨唱、伴奏乾淨」的版本。國旗歌請避開合唱版（很多人一起唱，音高抓不準）
- lrc 要和 mp3 是同一個版本，不然歌詞時間會對不上，或少一段
- 可疑音符 = 有音符、但原唱幾乎沒聲音的地方（每首大約 10～30 個，多半是分離人聲裡殘留的伴奏或和聲）
- #4 原本的整合工作照舊：merge PR、12/10 功能凍結

### #1、#2、#6：繼續做優化和實驗

- **#1**：麥克風在現場噪音下的表現、pitchy clarity threshold、人工評分驗證的錄音
- **#2**：延遲校正和效能（E2）；投影片主編（12/08 收稿、12/11 初稿）
- **#6**：#50 修好後重跑錯誤注入、更新 W3 報告；人工評分驗證的分析

### #3、#5：E4 和評分

- **#5**：先修 #50 造成的回歸（12/07，見 [any_song_changes.md](../any_song_changes.md) 2-1）→ E4 定稿
- **#3**：E4 定稿（12/07）→ vibrato、expression 改進 → 和 #5 一起確認評分
- vibrato 的問題和 2 行修法見 [any_song_changes.md](../any_song_changes.md) 2-2，要在 E4 定稿前還是定稿後改，由 #3、#5 決定

### 規則

- 一首歌只有一個人改。別人發現問題就告訴負責的人，避免兩個版本互相覆蓋
- 驗收標準：原唱重播 easy ≥ 98%、hard ≥ 90%；真人唱一次，跑字正確、分數合理
- 12/09 之後評分程式不再改，讓驗收結果是最終版本；12/10 功能凍結

## 本週目標（對照 PROJECT_PLAN.md）

- [x] 讀 `frontend/main.js` 的 `sample()`、`experiments/pitch_benchmark.py`
- [x] 下載並解壓 MIR-1K、Acapella 到 `data/datasets/`
- [x] 在 MIR-1K 上跑通 benchmark，產出 10 段的初步數字
- [x] 修改 A：`pitch_benchmark.py --dataset mir1k`
- [x] 開 PR 合併修改 A（PR #6，11/23）
- [x] pitchy Node 腳本，E1 有 3 種方法（YIN、pYIN、pitchy）
- [x] MIR-1K 100 段 + 各 SNR 的完整數字
- [x] E1 的圖
- [x] CREPE-tiny 加入 E1
- [x] 逐音符判分改進（M2 檢查點 11/29，PR #20）
- [x] E1 範圍確認：只用 MIR-1K（demo 歌不適合當標準答案，原因見下方）
- [x] W3 錯誤注入提案、整合組員回饋進 PROJECT_PLAN 第 9 節
- [x] `experiments/inject_errors.py`（PR #35，12/02，比預定晚 1 天）
- [x] 前後端一致性 + 前端判斷窗修正（PR #36）
- [x] 難度門檻分析（PR #37）；過程中發現並修正 `detect_pitch()` 時間漂移（PR #38，song6 song.json 曲尾晚 466 ms）
- [x] E1 定稿、報告補「範圍調整」（PR #46，12/04）
- [x] W3 三項結果報告段落；錯誤注入用最新 master 重跑（PR #47，12/04）
- [x] 任意歌曲匯入：`offline/import_song.py`（12/04–12/05）
- [x] 評分修正：tuning 補償、rhythm 不受 pitch 影響、vibrato 折八度、中途停止只評唱到的範圍
- [x] 12/06 會議：決定 merge 方式和分工
- [x] PR 1（匯入 + 跑字 + tuning）：#52（12/05 merge）
- [x] PR 2（中途停止 `stop_sec`）：#53（12/06 merge）。vibrato 沒有送，交給 #3、#5 決定
- [x] 3 首 demo 歌分工確定：月亮代表我的心 #6、威夢 #5（PR #57，12/10）、國旗歌 #4
- [x] 12/12：可疑音符清單工具 `offline/suspect_notes.py`（比預定 12/07 晚）
- [x] 12/12：月亮代表我的心（`song6_full`）人工校正 + 瀏覽器原唱重播驗收（簡單 99.4%、困難 91.1%）
- [x] 12/12：國旗歌交叉實唱（表現力 29 → 加 `ref_expression` 後 86）、放進 repo（PR #64）；原唱重播檢查做不到（官方檔人聲太小）
- [ ] 月亮代表我的心：請另一位組員實唱驗收；「已經打動我的心」的「已」跑字早約 0.4 s（67 s、141 s）
- [x] 12/12：用最新 master（`8979724`，含 #56、#59）重跑錯誤注入，加入 demo 歌整首；更新 W3 報告。問題 2（音高錯誤扣到節奏）確認已修好；新發現問題 4（節奏中位數斷崖）
- [ ] 人工評分驗證的分析（錄音由 #1 提供）
- [ ] 實驗投影片（英文，圖 + 一句結論）交給 #2（原定 12/08，已過期）
- [ ] 12/15：Q&A 題庫 2 題
- [ ] 12/14、12/16：彩排

## 已完成

- 2026-11-19：資料集解壓（MIR-1K 1000 段、Acapella 6 首）；建 `.venv`、產生 demo 歌、`tests/simulate_singing.py` 通過
- 2026-11-19：新增 `docs/git_workflow.md`、`docs/members/`
- 2026-11-23：**修改 A 完成**（見下方「給大家的使用說明」）
  - `pitch_benchmark.py` 新增 `--dataset mir1k`：讀 MIR-1K 右聲道（人聲），以 `PitchLabel/*.pv` 人工標註當答案，解決原本「pYIN 自己考自己」的循環論證
  - 實作 E1 指標 `compare_to_reference()`：`rpa`、`rca`、`voicing_recall`、`voicing_fa`、`mean_abs_cents`
  - 結果輸出 CSV（`experiments/results/pitch_benchmark.csv`），每段 × 方法 × SNR 一列
  - 新增 `tests/check_pitch_metrics.py`：用手算的小資料檢查五個指標，全部通過
- 2026-11-23：**pitchy 加入 E1**
  - `experiments/pitchy_f0.mjs`：Node 跑 `frontend/vendor/pitchy.js`，判斷條件和 `main.js` 完全一致（2048 樣本、clarity > 0.85、RMS > 0.01、60–1100 Hz）
  - `pitch_benchmark.py --methods pitchy`：先重新取樣到 48 kHz（瀏覽器麥克風的取樣率，2048 樣本 ≈ 43 ms，與 demo 一致）
  - MIR-1K 100 段 × 3 方法 × 6 種 SNR：`experiments/results/e1_mir1k_100_snr.csv`
- 2026-11-25：**E1 圖**
  - `experiments/plot_e1.py` → `experiments/results/e1_snr.png`；`summarize()` 算每個 (方法, SNR) 的平均與 95% CI（NaN 不算進 n）
  - `tests/check_plot_summary.py`：手算小資料檢查 `summarize()`，通過
- 2026-11-27：**CREPE-tiny 加入 E1**
  - 100 段 × 6 種 SNR：`experiments/results/e1_mir1k_100_snr_crepe.csv`（和 `e1_mir1k_100_snr.csv` 同一批段，`plot_e1.py` 預設兩個一起讀）
  - `plot_e1.py` 新增 `paired_diff()`：同一段 a − b 的平均、95% CI、各自較好的段數；`tests/check_paired_diff.py` 手算檢查，通過
- 2026-11-27：**逐音符判分改進**（`frontend/note-judge.js`）
  - 音符開頭 min(80 ms, 音符長度 ÷ 2) 不算（唱新音時的滑音不是唱錯）→ 12/02 改成前後各放寬 50 ms（PR #36）
  - 音符唱完後，每格先折八度再取**中位數**，|中位數| < 容許值 = 命中；唱到的格數 < 30% → 未判定（和後端 `per_note` 的 coverage 一致）
  - 即時命中率改成「已判定的音符中命中幾個」，和結果頁同單位
  - `tests/check_note_judge.mjs`：18 個手算案例，通過
- 2026-11-28：**E1 範圍調整：只用 MIR-1K**（見下方「E1 範圍調整」）
- 2026-11-28：**W3 錯誤注入提案**：song6 前 60 秒原型找到 3 個評分問題（真歌拖拍不扣分、音高錯誤扣到節奏、原唱表現力 22）；#1、#3、#4、#5 回饋已整合進 PROJECT_PLAN 第 9 節

- 2026-12-02：**錯誤注入工具**（PR #35）：`experiments/inject_errors.py`、`tests/check_inject.py`；結果見下方「W3 結果」
- 2026-12-02：**前後端一致性**（PR #36）：`experiments/frontend_replay.mjs`（headless Chrome 虛擬麥克風）、`experiments/frontend_consistency.py`；前端判斷窗改成前後各放寬 50 ms（拿掉跳開頭 80 ms）
- 2026-12-02：**難度門檻分析**（PR #37）：`experiments/difficulty_threshold.py` → `experiments/results/difficulty_threshold.png`
- 2026-12-02：**修正 `detect_pitch()` 時間漂移**（PR #38）：22050 Hz 時 hop = round(220.5) = 220 樣本（9.977 ms），以前時間寫成 `arange(n) * 0.01` → 每秒多 2.27 ms。`offline/make_song.py` 用 22050 Hz 產生 song6 的 song.json → 音符在 60 s 晚 136 ms、曲尾（205 s）晚 466 ms。改成 `arange(n) * hop / sr`，song6 所有音符時間 × 220/220.5（歌詞不動）；`tests/check_pitch_times.py`（舊寫法 22050 Hz 失敗）。song2 檢查過沒有漂移；MIR-1K 16 kHz（hop 剛好 160）→ E1 不受影響
- 2026-12-04：**E1 報告段落**（PR #46）：`report/e1_pitch_accuracy.qmd`／`.html`（Quarto，直接用瀏覽器開 html）；含範圍調整、限制（E1 和 E3 用不同的 100 段）
- 2026-12-04：**W3 報告段落**（PR #47）：`report/w3_scoring_validation.qmd`／`.html`、`report/make_inject_tables.py`（從 CSV 產生上色的注入結果表）。錯誤注入用 master `338363a`（含 #42）重跑：song6 60 s、song2 105 s × trace／音訊層級 → `experiments/results/inject_song{6,2}_{trace,audio}.csv`；trace 層級和 #5 的 `*_w3_trace.csv` 完全相同

- 2026-12-04～05：**任意歌曲匯入**（分支 `feature/any-song`，21 個 commits，測試 16/16 通過）
  - `offline/import_song.py`：mp3 + lrc → `data/songs/<id>/`。Demucs、OpenCC 裝在另一個環境 `.venv-import`，主要的 `.venv` 不動
  - 原唱自我檢查（`self_check`）：拿原唱照前端規則判分，自動修正音符；另外用 pitchy 重判（`frontend_check`，只回報）
  - 歌詞逐字對齊：AI forced alignment（stable-ts）不準 → 用「lrc 偏移 + 原唱 onset」
  - 結果：月亮代表我的心（完整版）原唱 easy 99.7%、hard 94.7%；簡單愛（只有 MV mp3 + 簡體 lrc）99.6%、97.2%
  - 評分修正：tuning 補償（song6 錄音低 37 cent → 演唱畫面和結果頁 hard 差 11 → 0.8 點）；中途停止只評唱到的範圍。vibrato 折八度（expression 變化 0）沒有送，交給 #3、#5。rhythm 我也做了一版，但 #5 的 PR #50 先 merge 了，不送
- 2026-12-05：PR #52 merge（匯入 + 跑字 + tuning）
- 2026-12-06：PR #53 merge（中途停止 `stop_sec`）。發現 #50 在完整版歌曲上的回歸（#5 已在 PR #56 修好）
  - 詳細：[any_song_changes.md](../any_song_changes.md)、[成果摘要](../superpowers/specs/2026-12-05-any-song-results.md)
- 2026-12-12：**月亮代表我的心（完整版）人工校正**
  - `offline/suspect_notes.py`：每個音符算人聲音量（和全曲中位數比）、pitchy 判不到、pitchy／pYIN 差 > 100 cent → HIGH／MEDIUM／LOW，剪出聆聽片段，在 CSV 填 keep／delete
  - 聽 + 量：HIGH／MEDIUM 10 個中 9 個在音符範圍內只有 −36～−47 dB（正常唱 −15～−25 dB），是前一個字的尾音或換氣空檔 → 刪除；147「一」是滑音（pitchy 在滑音段誤判）→ 保留。被刪音符上的歌詞字搬到正確的音符
  - 開頭「你」：原唱 56.47 剛好在兩個半音中間，被切成 57／56／57；同一句其他 3 次都是 56.0 → 合併成一個 56（原唱這一個音在困難模式會 miss，但參考音符跟旋律走）
  - 修改前後（原唱重判）：pitchy 判不到 6 → 0；簡單 99.4% → 99.4%、困難 90.4% → 90.2%（刪掉的本來就是未判定，不影響命中率）
  - 瀏覽器原唱重播（350 音符版，整首）：簡單 99.4%、困難 91.1%、未判定 0、前後端一致 0.974（簡單）。困難的 31 個 miss 多為 50～80 cent，是原唱本身的表現（滑音、句尾），不改
- 2026-12-12：**W3 錯誤注入重跑**（PR #63）：master `8979724`（含 #56、#59）重跑 song6 60 s、song2 105 s，新增 demo 歌整首 `song6_full`
  - 問題 2 已修：trace 整首 +200 cent 節奏扣分 −83～−100 → 0；音訊 ±100 cent −14～−58 → 0～−3
  - 新發現問題 4：節奏用起音誤差中位數，拖拍音符 < 50% 不扣分（見「卡住／需要別人」）
- 2026-12-12：**國旗歌檢查、放進 repo**（PR #64）
  - #4 的 zip：99 個音符（每個都有歌詞字，照樂譜排）、10 句歌詞、伴奏 59 s。官方檔樂器大聲、人聲小 → 分離出的 `vocals.wav` 大多 −40～−75 dB，pitchy 99 個音符判不到 86 個 → **原唱自我檢查、可疑音符、瀏覽器原唱重播都不能用**，只能靠真人實唱
  - 音高：#6 實唱誤差中位數 −1 cent、86% 在 ±100 cent 內 → 音符音高大致正確
  - 時間：音符和伴奏 chroma 整體最吻合位移 ≈ 0；但**最後一句「青天白日滿地紅」（49.6 s）音符晚約 0.5 s**（chroma −0.5 s、實唱起音 −650 ms，兩個獨立證據一致），37.9 s、43.3 s 兩句可能晚約 0.2 s → 給 #4
  - 表現力：沒有 `ref_expression` 時用固定顫音門檻 0.45（依抒情歌校正），進行曲唱得穩反而低分（#6 實唱 29）。加上 `scorer.py` 的最低門檻（0.10、2.0 cent）→ 86。不能從 `vocals.wav` 量（量到樂器的抖動 0.249）
  - 延遲：#6 用無線耳機、延遲補償 0 → 節奏 56；重算補償 150 ms 時最高 76（再多又下降）→ 無線耳機要先做延遲校正

## W3 結果（2026-12-02，song6 前 60 秒、117 個音符；**已用修正時間後的 song6**）

> 完整版（含 song2、音訊層級、上色表格）見 `report/w3_scoring_validation.html`

### 錯誤注入（`inject_errors.py`，數字是和 baseline 相比的差）

| 條件 | 音準 | 節奏 | 走向 | 判讀 |
| --- | --- | --- | --- | --- |
| 整段 ±25 / ±50 / ±100 cent | −5～−13 / −23～−40 / −64～−71 | 0～−17 | 0～−15 | ✓ 主要扣音準 |
| 整段 +200 cent | −66 | −100 | −32 | ✗ 問題 2 |
| 局部唱偏 25% ±100 | −14 | 0 | −7～−8 | ✓ |
| 整段延遲 100 / 200 / 350 / 500 ms | 0 | −17 / −44 / −86 / −100 | 0 | ✓（12/04 重跑；#42 關掉整首時間補償前是 −17 / 0 / 0 / 0） |
| 後半段拖拍 100 / 200 / 350 ms | −1 | −17 / −44 / −86 | 0 | ✓ |
| 亂唱 20% / 50% | −12 / −57 | 0 | −11 / −40 | ✓ |
| 音訊層級 ±100 cent（pitchy） | −55～−66 | −44～−58 | −16～−17 | trace 層級節奏只有 −3～−17 → 問題 2 主要在「變調 → 重新偵測」 |

### 前後端一致性（同一音檔在 headless Chrome 重播）

- 人聲和伴奏在同一個 AudioContext、同一個 `when` 開始播；瀏覽器 trace 和離線 pitchy 在 0 ms 位移時 99.6% 的格子差 < 20 cent → 時間對齊
- 改之前：原唱只有 53% 判命中（後端 91%），主因是「跳開頭 80 ms」在短音符（中位數 0.2 s）上把格子跳光；自動修正 song.json 邊界只 +0.03～0.05，不值得做
- 修改後（注入的錯誤有標準答案；「時間修正後」= 也修正 song6 時間漂移）：

| 條件 | 應該是 | 前端改前 | 判斷窗修改後 | 時間修正後 | 後端 |
| --- | --- | --- | --- | --- | --- |
| 原唱、簡單 ±100 | 命中 | 0.53 | 0.87 | **0.94** | 0.91 |
| 原唱、困難 ±50 | 命中 | 0.29 | 0.69 | **0.88** | 0.73 |
| +50 cent、簡單 | 命中 | 0.41 | 0.76 | **0.84** | 0.86 |
| +100 cent、困難 | 沒命中 | 0.51 | 0.82 | **0.85** | 0.69 |

- 上表「後端」= `abs_cent_error` < 門檻（音準分數裡的 hit_rate 用這個）。**結果頁的逐音符清單**用的是有號的 `cent_error`，原唱困難模式是 87%（演唱畫面 94%）
- 整首 song6（205 s）瀏覽器重播、困難模式，演唱畫面／結果頁命中率（前、中、後三段）：修正前 66／34／**18%** vs. 86／71／78%；修正後 **93／87／87%** vs. 85／74／79%
- 演唱畫面和結果頁還差 7～13 點：主要是後端 DTW 在短音符上對錯格子（例：37.2 s 的音符 onset −1350 ms、誤差 474 cent；一個參考音符被對到 3～5 倍的格子）。修正前就存在，不是這次造成的 → 給 #5 參考（和問題 2 同一塊）

### 難度門檻（`difficulty_threshold.py`）

命中率 = **已判定的音符中，命中幾 %**（和演唱畫面的「即時命中率」同定義）。前端即時：

| 整段偏移（cent） | 0 | ±25 | ±50 | ±75 | ±100 | ±150 |
| --- | --- | --- | --- | --- | --- | --- |
| 簡單 ±100 | **100** | 99～100 | 90～94 | 68～73 | 41～63 | 5～7 |
| 困難 ±50 | **94** | 68～74 | 37～59 | 29～35 | 7～8 | 0 |

- 時間漂移修正前，原唱在困難模式只有 74%、簡單 94%；修正後 94%、100% → 之前偏低是 song.json 時間錯了，不是門檻太嚴
- MIR-1K 1000 段：伴奏照 A440（偏離中位數 2 cent）；業餘歌手每個音符相對伴奏偏離中位數 **20 cent**，39% > 25 cent、15% > 40 cent（只看得到 ±50 內，唱錯半音的會被當成 50 以內 → 實際只會更大）
- **結論：維持現行門檻**。簡單 ±100 ≈「有沒有唱在對的半音」：偏 ±50 內 90% 以上、偏一個半音約一半。困難 ±50 ≈「唱在對的半音而且夠準」：原唱 94%、偏 25 cent 約 70%，正好落在業餘歌手的典型偏差上，有鑑別力
- 限制：只有 song6 一段、headless 取樣率 44.1 kHz、不含設備延遲與麥克風收音

## E1 範圍調整（2026-11-28）

PROJECT_PLAN 的 E1 原本是「MIR-1K 100 段 + 2 首手動修正的 demo 歌」，**改成只用 MIR-1K**。

- demo 歌的參考音符是 pYIN 自動產生、人工只檢查明顯錯誤（對 demo 畫面足夠）。要當 E1 的標準答案，需要逐音符校正音高與起訖時間，以目前人力做不到
- 直接拿來評估會偏向 pYIN（循環論證）。實測 song6 前 60 秒 117 個音符，逐音符正確率（每音符取中位數、±50 cent）：

  | 方法 | 逐格 rpa | 逐音符 |
  | --- | --- | --- |
  | YIN | 0.748 | 0.991 |
  | pYIN | 0.783 | **1.000** |
  | pitchy | 0.456 | 0.663 |

  pYIN 拿到 100% 是因為答案就是它產生的。另外部分音符的結束時間比實際演唱晚（例：14.15 s「愛」，15.0 s 後歌手已唱下一個音），跳過音符開頭後三種方法都變差，表示音符邊界也不適合當答案
- MIR-1K 本身是業餘歌手演唱中文流行歌、人工逐格標註，和本系統的使用情境相近
- 已用 MIR-1K 20 段確認 pitchy 的時間對齊正確（前後挪動 ±20 ms 吻合率都下降，0 ms 最高 0.955），E1 的 pitchy 數字有效

## E1 結果（MIR-1K 隨機 100 段，seed 0）

### 純人聲

| 方法 | rpa（95% CI）| rca | voicing_recall | voicing_fa | mean_abs_cents |
| --- | --- | --- | --- | --- | --- |
| YIN | 0.965 ± 0.006 | 0.971 | 1.000 | 0.578 | 12.2 |
| pYIN | 0.967 ± 0.005 | 0.968 | 0.994 | 0.314 | 11.7 |
| pitchy | 0.937 ± 0.011 | 0.942 | 0.943 | **0.036** | **7.7** |
| CREPE-tiny | 0.951 ± 0.006 | 0.951 | 0.960 | 0.077 | 13.2 |

- YIN vs. pYIN：兩個 CI 重疊，但兩者跑的是**同樣 100 段**，應該用**配對比較**（同一段相減再算 CI；兩者逐段相關 0.92，段落難度的晃動會抵消）：
  pYIN − YIN = **+0.0025 ± 0.0023**（95% CI 不含 0；39 段較好、26 段較差、35 段平手）→ pYIN **統計上略好，但只差 0.25 個百分點，實務上可忽略**
- pitchy 明顯較低
- CREPE-tiny vs. pYIN（配對）：crepe − pYIN = **−0.016 ± 0.004**（10 段較好、83 段較差）→ 顯著但差距小；損失來自有聲判斷較保守（recall 0.960 vs. 0.994），說有聲時 99% 正確（rpa ÷ recall 0.991）
- CREPE 的 `mean_abs_cents` 偏高有一部分是 torchcrepe 自己加的：輸出音高每格 20 cent，會加 ±20 cent 的隨機 dither（`torchcrepe/convert.py`，沒有 seed → 每次跑 cent 數字略有不同）
- pitchy 的損失幾乎全是**漏聽**（rpa ≈ recall），聽到時誤差最小、誤報率比 pYIN 低近 10 倍 → 支持前端選用 pitchy
- **YIN 的 recall = 1.000 不代表它好**：我們 `detect_pitch()` 裡 YIN 的有聲判斷是「音量 > 最大音量 2%」（`scoring/pitch_utils.py:42`），幾乎全判有聲。報告要註明
- pitchy 的耗時（約 23 ms／秒）含重新取樣與啟動 Node，**不是演算法速度**，不要拿來和 YIN／pYIN 比

### 混入伴奏（rpa / voicing_fa）

![E1：rpa 與 voicing_fa 隨 SNR 的變化](../../experiments/results/e1_snr.png)

（`python experiments/plot_e1.py` 重畫；陰影 = 95% CI）

| SNR (dB) | YIN | pYIN | pitchy | CREPE-tiny |
| --- | --- | --- | --- | --- |
| clean | 0.965 / 0.578 | 0.967 / 0.314 | 0.937 / 0.036 | 0.951 / 0.077 |
| 20 | 0.948 / 0.954 | 0.958 / 0.411 | 0.908 / 0.050 | 0.945 / 0.211 |
| 10 | 0.769 / 0.995 | 0.851 / 0.465 | 0.650 / **0.100** | **0.913** / 0.236 |
| 5 | 0.540 / 0.997 | 0.596 / 0.508 | 0.335 / 0.121 | **0.851** / 0.249 |
| 0 | 0.304 / 0.999 | 0.257 / 0.574 | 0.111 / 0.139 | **0.699** / 0.276 |
| −5 | 0.152 / 1.000 | 0.093 / 0.602 | 0.034 / 0.151 | **0.417** / 0.311 |

四種方法壞掉的方式不同：
- **YIN**：把伴奏當人聲（10 dB 時 fa 0.995），八度錯誤大增
- **pYIN**：rpa 最穩，但誤報升到一半。10 dB 配對比較 pYIN − YIN = **+0.083 ± 0.014**（93 段較好、7 段較差）→ 有伴奏時明顯比 YIN 穩
- **0 dB 以下 YIN 的 rpa 反超 pYIN 是假象**：YIN 每格都判有聲（recall 1.000），不會因漏判失分；看「聽到的格子答對幾成」（rpa ÷ recall），0 dB 時 YIN 0.30、pYIN 0.37、pitchy 0.49
- **pitchy**：伴奏讓 clarity 掉到門檻 0.85 以下 → 整格丟掉，**漏聽而不亂猜**（10 dB 時聽到的格子仍有 9 成正確）
- → 「一定要戴耳機」的量化依據：伴奏漏到 10 dB，pitchy 漏掉約 28% 的演唱
- **CREPE-tiny**：有伴奏時 rpa 最穩。10 dB 配對比較 crepe − pYIN = **+0.062 ± 0.019**（79 段較好、17 段較差）；0 dB 時 rpa ÷ recall = 0.95（pYIN 0.37）。代價是 fa：20 dB 就從 0.077 跳到 0.211 —— 人聲停下來（換氣）時只剩伴奏，CREPE 會抓到**伴奏樂器的音高**（`titon_5_04` 誤判格中 81% 與單獨伴奏的音高相差 < 50 cent）
- CREPE 用的是 torchcrepe 預設的 **Viterbi 解碼（看整段）**，和 pYIN 一樣**不能即時**；速度中位數 77 ms／秒音訊（CPU）。在本專題定位為離線的上限參考，前端仍用 pitchy
- `mean_abs_cents` 在 ≤ 5 dB 時接近隨機（約 200 cent），只看到 10 dB 即可

## 給大家的使用說明

### 指標定義（報告可直接引用）

| 指標 | 計算方式 | 意義 |
| --- | --- | --- |
| `rpa` Raw Pitch Accuracy | 標註有聲的 frame 中，誤差 < 50 cent 的比例（偵測成無聲算錯，同 MIREX） | 音高正確率 |
| `rca` Raw Chroma Accuracy | 同上，但忽略八度 | `rca − rpa` = 八度錯誤的比例 |
| `voicing_recall` | 標註有聲的 frame 中，偵測也判有聲的比例 | 有唱的地方聽到幾成 |
| `voicing_fa` | 標註無聲的 frame 中，偵測卻判有聲的比例 | 誤報（例如把伴奏當人聲） |
| `mean_abs_cents` | 兩邊都有聲的 frame，折八度後的平均 \|cent 誤差\| | 聽對時有多準 |

### 指令

```bash
python experiments/pitch_benchmark.py --limit 10                       # MIR-1K 隨機 10 段
python experiments/pitch_benchmark.py --limit 100 --methods yin pyin crepe   # crepe 需另外安裝，見下方
python experiments/pitch_benchmark.py --snr-db clean 20 10 5 0 -5      # 混入伴奏
python experiments/pitch_benchmark.py --dataset song --song <id>       # 自家歌（song.json 必須手動修正過）
python tests/check_pitch_metrics.py                                    # 檢查指標
node tests/check_note_judge.mjs                                        # 檢查逐音符判分
python experiments/plot_e1.py                                          # 重畫 E1 圖 + 印出 crepe − pYIN 配對比較
```

**CREPE 的安裝（只裝 CPU 版）**：torchcrepe 會 import torchaudio，而 PyPI 上的 torchaudio 是 CUDA 版（沒有 NVIDIA GPU 會出現 `libcudart.so` 錯誤）。CPU 版 torchaudio 支援 Python 3.14 的最新版是 2.11，torch 要同版本：

```bash
uv pip install --python .venv torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install --python .venv torchcrepe
```

參數：`--limit 0` = 全部 1000 段；`--seed` 換抽樣；`--out` 改輸出路徑。

### MIR-1K 的格式（自己讀資料時要注意）

- 16 kHz 雙聲道，**右聲道 = 人聲、左聲道 = 伴奏**
- `PitchLabel/*.pv`：每行一個 MIDI 值（可為小數），0 = 無聲
- **每 20 ms 一筆、第一筆在 20 ms**（鏡像 readme 寫 10 ms 是錯的）。已驗證：前後偏移 20 ms 吻合率都會下降

## 卡住／需要別人

- **#3、#5（問題 4，不急、凍結後不改）**：節奏分數只看 `median_abs_onset_ms`（中位數），拖拍的音符**不到一半就完全不扣分**。demo 歌整首後半段拖 350 ms（45% 的音符）→ 節奏 100；從 80 s 開始拖（56%）→ 14，是一個斷崖。`features.py` 已經算了 `late_rate`，可以考慮之後用 75 百分位或加入 `late_rate`。詳見 W3 報告「新發現」一節
- **#4（國旗歌）**：最後一句「青天白日滿地紅」（49.6 s 起）音符比伴奏晚約 0.5 s，37.9 s、43.3 s 兩句可能晚約 0.2 s；逐句數字在 PR #64 說明。修的時候請保留 `ref_expression`
- **#3**：國旗歌的 `ref_expression` 用了 `scorer.py` 的最低門檻（`VIB_ENERGY_FLOOR`、`VIB_RMS_FLOOR`），請確認這樣用 OK
- **#1**：E1 和 E3 用的是**不同的 100 段**（只有 43 段重疊），趨勢一致（例：pYIN 5 dB E1 0.596、E3 0.617）；報告和投影片引用時請註明是哪一份
- **#4**：真人示意 6 段請同時存音檔，可以用 `experiments/frontend_consistency.py` 的流程重播。PR #38（已 merge）修正 song6 song.json 時間漂移（曲尾原本晚 466 ms）後，原唱困難模式 94%，UI 不用另外加說明
- ~~**#5（優先）**：PR #50 在**完整版歌曲**上有回歸~~ → **已由 PR #56 修好（12/10）**。以下為當時紀錄：原唱唱 song6 完整版 205 s：84 → **29** 分（pitch 71 → 9、rhythm 100 → 0）；60 s 版只有 76 → 74，所以 60 s 的測試沒抓到。`data/traces/` 的 25 筆真實 trace 有 17 筆分數改變，大多下降（最多 −19）
  - 原因：`_relative_pitch_for_dtw` 各自扣掉「整條曲線」的中位數。整首歌時參考和使用者的中位數差 1.66 半音，但同一時間的音高其實只差 −11 cent，DTW 因此對到隔壁音符。#50 的測試用合成資料，兩邊中位數剛好相同，所以沒抓到
  - 建議修法：改用「同一時間成對比較」的音高差（`fold_cents` 的中位數）當偏移；或偏移 ≥ 25 cent 時才另外跑一次 DTW、只用在 onset（我的版本，完整版 84 分）
  - 修好後請跑 `tests/check_partial_score.py`，應該接近：唱完 84、前 30 s（`stop_sec`）86、前 30 s（舊行為）67。目前 29／31 也會 PASS，是因為兩個一起壞掉
  - 後半段拖拍不扣仍未解決
- ~~**#3、#5**：vibrato 折八度沒有送~~ → #55、#59 改成 4～8 Hz vibrato + 和原唱比，W3 重跑確認整首偏移時表現力穩定（已解決）。以下為當時紀錄：vibrato 折八度沒有送（2 行：`np.std(fold_cents(seg - np.median(seg)))`，0／−100／+100 cent 從 127／32／35 變 51／35／35）。會改變 E4 用到的 `vibrato_cents`，要在 E4 定稿前或後改由你們決定。測試 `tests/check_expression_stability.py` 要的話我再提供
- ~~**#3、#5**：expression 的 `vibrato_cents` 量的是音高晃動~~（#55、#59 已改）：expression 的 `vibrato_cents` 量的是音高晃動，不是規律顫音；#6 不熟歌時 52 cent（和原唱一樣），expression 100。建議改成和原唱比、或 4～8 Hz vibrato
- **#5**：原本的 `song6/song.json` 要不要加 `"tuning_cents": -37`（錄音整首低 37 cent，hard mode 才公平）
- ~~**#3、#5**：song6 表現力在整首偏移時不穩~~（12/12 W3 重跑已穩定）：song6 表現力在整首偏移時不穩 → 原因是 pitchy 跳八度被當成大顫音，修法見上面的 vibrato 折八度
- **#4**：#53 之後，中途停止時沒唱到的音符在 `per_note` 裡是 `"skipped": true`，結果頁目前會顯示成「未判定」，要不要另外處理（例如不顯示）請你決定
- **#5**：E1 不需要 demo 歌了，不用為了 E1 修音高 👍
- **#5**：PR #38（已 merge）改了你的 `data/songs/song6/song.json`（音符時間 × 220/220.5，歌詞沒動）和 `scoring/pitch_utils.py` 的 `detect_pitch()` 時間計算，請幫忙看。之後用 `offline/make_song.py` 重新產生的歌就不會再漂移
- **#5**：結果頁和演唱畫面困難模式差 7～13 點 → 主要原因是 song6 錄音低 37 cent 剛好卡在門檻邊緣；tuning 補償後完整版只差 0.8 點
- **#3、#5**：音準分數的 hit_rate 用 `abs_cent_error` = median(|每格誤差|)，顫音會撐大（原唱困難 76%，結果頁清單用有號中位數是 87%）；要不要統一由你們決定
- **#5**：離線 Acapella：`build_arrow_references.py` 和 `extract_dataset.py` 都在 22050 Hz 呼叫 `detect_pitch()`，PR #38 後要**兩個一起重跑或都不重跑**（只重跑一個會差 0.23%）；現有 CSV 不受影響

## 接下來

- 國旗歌：#4 修好最後一句後，再實唱一次確認（記得先做延遲校正）
- 威夢：真人交叉實唱
- 月亮代表我的心：請一位組員戴耳機實唱驗收
- 人工評分驗證的分析
- 實驗投影片交給 #2（原定 12/08，已過期；E1 雜訊曲線 + 一句結論；W3 要不要放一張和 #2 討論）
- #4 真人示意音檔交來後：用 `frontend_replay.mjs` 重播，檢查真人歌聲的演唱畫面 vs. 結果頁
- 12/15：準備 Q&A 2 題（素材：兩份報告的「限制」）
- 可選：CLARITY_MIN 0.85 → 0.7 用 100 段重跑，結果再和 #1、#4 討論
