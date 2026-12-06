# 任意歌曲匯入改了什麼、為什麼、對專案有什麼影響（#6）

> 最後更新：2026-12-06。已經 merge 到 master：
> - **#52**：新歌匯入、逐字跑字、tuning 補償、選歌頁。**不影響既有歌曲的分數**
> - **#53**：中途停止只評唱到的範圍（`stop_sec`）。只影響中途停止的情況
>
> **沒有送的**：
> - vibrato 折八度（2-2）：會改變 E4 用到的特徵，交給 #3、#5 決定什麼時候改
> - rhythm（2-1）：#5 的 PR #50 先 merge 了。但 #50 在**完整版歌曲上有回歸**（見 2-1 開頭），由 #5 修正

## 0. 一句話

原本每首歌都要人工處理，現在給 **mp3 + lrc** 一行指令就能產生可以唱的歌。過程中也找到 3 個會讓分數不公平的評分問題：

- 錄音本身不是標準音高（song6 低 37 cent）→ PR 1 的 tuning 補償
- expression 在整首偏移時亂跳 → vibrato 折八度（未送，交給 #3、#5）
- 唱偏時 rhythm 也被扣分（W3 的問題 2）→ #5 的 PR #50（60 s 版正常，完整版有回歸，待 #5 修正）

## 1. 改動總覽

| 類別 | 改了什麼 | 檔案 | 原本負責 | 影響既有分數？ |
|---|---|---|---|---|
| 新歌匯入 | mp3 + lrc → `data/songs/<id>/`（說明見 [import_song.md](import_song.md)） | `offline/import_song.py`、`import_pitch.py`、`self_check.py`、`lrc.py`、`lyric_align.py`（全部是新檔案） | #5 的領域 | 否，只是多出新歌 |
| 逐字跑字 | 唱過的字變成黃色 | `frontend/main.js`、`lyrics.js`、`poster.css` | #4 | 否 |
| 選歌頁 | 只列出有伴奏檔、真的能唱的歌（song1～5 不再出現） | `backend/app.py` | #4 | 否 |
| **tuning 補償**（#52） | 錄音整首偏離標準音高時，判分前先扣掉 | `scoring/features.py`、`frontend/note-judge.js`、`main.js` | #5、#4 | 只有 `song.json` 有 `tuning_cents` 的歌（目前只有匯入的新歌） |
| 中途停止（#53） | 按「結束」時只評唱到的音符，沒唱的不算 0 分 | `backend/app.py`、`scoring/features.py`、`scorer.py`、`frontend/main.js` | #5、#3 | 只有中途停止時 |
| vibrato 修正（**未送**） | 算 vibrato 前先折八度 | `scoring/features.py` | #5、#3 | 會（見第 3 節），由 #3、#5 決定 |
| ~~rhythm 修正~~ | 改用 #5 的 PR #50，我的版本不送；#50 的完整版回歸由 #5 修 | — | — | — |

## 2. 三個評分修正：怎麼做、為什麼

### 2-1 rhythm：先扣掉整體 pitch 偏移，再做一次 DTW（**不送，改用 #5 的 #50**）

> #5 的 PR #50（12/05 merge）用另一種做法修同一個問題：做 DTW 前，參考和使用者的曲線**各自扣掉自己整條曲線的中位數**。
> 在 song6 前 60 s 的錯誤注入上，+200 cent、−100 cent 都不扣 rhythm，延遲 200 ms 仍然扣，所以我的版本沒送。
>
> **12/06 發現：#50 在完整版歌曲上有回歸。**
> - 原唱唱 song6 完整版 205 s：84 → **29** 分（pitch 71 → 9、rhythm 100 → 0）。60 s 版只有 76 → 74。
> - `data/traces/` 的 25 筆真實 trace 有 17 筆分數改變，大多下降（最多 −19），rhythm 常常變 0。
> - 原因：整首歌時，參考和使用者的「整條中位數」差 1.66 半音，但同一時間的音高其實只差 −11 cent。各扣各的中位數反而製造出 1.66 半音的偏移，DTW 因此對到隔壁音符。#50 的測試用合成資料，兩邊中位數剛好相同，所以沒抓到。
> - 修法（給 #5）：偏移改用下面第 1 步「同一時間成對比較」的方式估；或直接用下面的做法（完整版仍是 84 分）。
> - 修好後 `tests/check_partial_score.py` 應該接近：唱完 84、前 30 s（`stop_sec`）86、前 30 s（舊行為）67。
>
> 下面是我的做法，保留給 #5 修正和報告參考。

**原本怎麼算 rhythm**

後端用 DTW 把「參考音符曲線」和「使用者 pitch 曲線」對齊：

- 每 50 ms 一格，只在前後 1.5 s 的範圍裡找。
- 每格的 cost 是兩邊的音高差（折八度後換算成半音，最多算 2）。
- 對齊之後，每個音符對到的第一個使用者格子，減掉音符的開始時間，就是 `onset_ms`。
- rhythm 分數由 `onset_ms` 的中位數決定（40 ms 滿分、400 ms 0 分）。

**問題（W3 的問題 2）**

使用者整首唱高 200 cent（一個全音）、但時間完全正確時：

- 對在**正確時間**的格子，每格 cost 都是 2（上限）。
- 對到**隔壁、剛好高一個全音的音符**，cost 是 0。

DTW 只找總 cost 最小的路徑，所以會把時間扭曲，故意去對隔壁的音符。`onset_ms` 因此跟著亂掉，W3 錯誤注入的結果是**時間完全沒錯，rhythm 卻被扣 83～100 分**。音訊層級（真的把聲音變調再用 pitchy 偵測）±100 cent 時也被扣 14～58 分。

**現在怎麼做**（`scoring/features.py`，`RHYTHM_SHIFT_MIN = 0.25`）

1. 估「整首偏了多少」：兩邊都有聲的格子，在**同一時間**比較使用者和參考的音高差，先 `fold_cents`（折到 ±600 cent，忽略八度），再取中位數。
   - 用中位數：唱錯幾個音不會影響估計。
   - 先折八度：男生用低八度唱女生的歌時，算出來是 0，不是 1200。
2. 偏移的絕對值 < 25 cent（正常演唱）：直接沿用原本的 DTW 路徑，**分數和以前完全一樣**。
3. 偏移 ≥ 25 cent：把使用者音高扣掉這個偏移，**另外跑一次 DTW**。這條路徑只拿來算 `onset_ms`（和 2-2 的 vibrato）。
4. pitch 分數仍然用原本的路徑和原本的音高，**唱偏照樣扣 pitch 分**。

**為什麼不直接開 `apply_key_shift`？** `apply_key_shift` 會把整首移調後再評，連 pitch 都一起原諒（#3 的紀錄：「偏高半音」規則式從 55 變成 95）。這裡只在**量時間**時扣掉偏移，pitch 該扣的還是扣。

**結果**（song6 原唱錯誤注入。改前 = W3 報告，前 60 s；改後 = 整首 205 s，`experiments/results/inject_song6_full_*.csv`）

| 注入的錯誤 | rhythm 扣分：改前 | 改後 | 應該 |
|---|---|---|---|
| 整首 +200 cent（trace） | −100 | **0** | 不扣 |
| 整首 ±100 cent（音訊、pitchy 重新偵測） | −44～−58 | **−3** | 不扣 |
| 整首延遲 200 ms | −44 | **−44** | 要扣（仍抓得到真的拖拍） |
| 整首延遲 500 ms | −100 | **−100** | 要扣 |
| +200 cent 時的 **pitch** | −66 | **−72** | 要扣（沒有被一起修掉） |

**限制**

- 只處理「整首一致的偏移」。只有某一段唱偏的話，沒有補償。
- 「只有後半段拖拍」100～350 ms 在整首 song6 上完全沒扣（被 DTW 吸收），這是原本就有的問題，這次沒有處理。

### 2-2 vibrato：先折八度再算 std（**未送**，交給 #3、#5）

**原本怎麼算**

expression 的 `vibrato_cents` 是長音（≥ 0.6 s）裡 pitch 的晃動幅度：`std(這段音高 − 中位數) × 100`，各音符的結果再平均。

**問題**

pitchy 偶爾會把幾格判成高或低八度。一格跳八度，就是離中位數 1200 cent，std 會被撐得很大。整首變調時，跳八度的位置不一樣，所以 vibrato 特徵會亂跳：song6 音訊層級在 0、−100、+100 cent 時分別是 **131、107、46**。理論上整首移調不該改變顫音大小。

**現在怎麼做**

- `std(fold_cents(這段音高 − 中位數))`：先把每格離中位數的差折回 ±600 cent，八度跳動就變成接近 0，不會撐大 std。
- 在 master 上只要改 `scoring/features.py` 算 vibrato 的那一行：`vib.append(float(np.std(fold_cents(seg - np.median(seg)))))`（`fold_cents` 已經 import）。

**結果**：0、−100、+100 cent 變成 **51、35、35**，expression 分數的變化是 **0**（`tests/check_expression_stability.py`）。最新 master 上仍然是 **127、32、35**。因為會改變 E4 用到的 `vibrato_cents`，要在 E4 定稿前或後改，由 #3、#5 決定；測試檔 `tests/check_expression_stability.py` 需要的話由 #6 提供。

**限制（還沒解決）**：`vibrato_cents` 量的是「音高晃多少」，不是真正的顫音（每秒 4～8 次的規律擺動）。不熟歌、音高飄來飄去也會被當成顫音：#6 不熟簡單愛時唱出 52 cent，和周董一樣，expression 反而拿 100 分。#3 也量到 `vibrato_cents` 和人評呈負相關（−0.216）。這是下一步要做的（見會議說明）。

### 2-3 tuning 補償（#52）

**問題**：song6 的錄音整首比標準音高低 **37 cent**（`librosa.estimate_tuning` 量伴奏）。音符是標準音高上的整數 MIDI，所以跟著伴奏唱得剛剛好，也會被判低 37 cent。hard mode 只容許 ±50 cent，等於只剩 13 cent 的空間。

**怎麼做**

1. import 時從伴奏量 tuning，寫進 `song.json` 的 `tuning_cents`（新欄位，例如 `-37`）。
2. 前端判分和畫音高線前，從偵測到的 midi 扣掉 `tuning_cents / 100`。送到後端的 frames 保留原始值。
3. 後端 `extract_features` 一開始就扣掉同樣的量。
4. 沒有這個欄位的歌（demo、song6、song2）當作 0，行為不變。

**結果**（song6 完整版，原唱在瀏覽器重播、hard mode）：演唱畫面 90.7%、結果頁 91.5%，**兩邊只差 0.8 點**（以前差 11 點，W3 報告寫的「結果頁比演唱畫面嚴格 7～13 點」主要就是這個原因）。

## 3. 對專案的影響

### 3-1 現有的分數會不會變？

- **#52：不會**。tuning 補償只作用在 `song.json` 有 `tuning_cents` 的歌，現有的 demo、song6、song2 都沒有這個欄位。其餘都是新檔案、新功能。
- **#53：只有中途停止時會**。前端多送 `stop_sec`，後端只評 `end <= stop_sec` 的音符；沒評到的音符在 `per_note` 裡標 `"skipped": true`；一個都沒有時回傳 0 分和提示。沒帶 `stop_sec` 時（E4、錯誤注入、離線工具都沒帶）行為完全不變。
- **vibrato 折八度（未送）：會**，只影響 expression。

### 3-2 誰會受影響

| 誰 | 影響 | 建議 |
|---|---|---|
| **#3、#5（E4）** | #52、#53 不影響（E4 的特徵程式沒帶 `stop_sec`）。vibrato 折八度會改 `vibrato_cents` | vibrato 在 E4 定稿前改（E4 重跑）或定稿後改（報告註明），由 #3、#5 決定 |
| **#5（rhythm）** | #50 在完整版歌曲上的回歸（見 2-1） | 修正後跑 `tests/check_partial_score.py` 確認 |
| **#6 自己（W3 報告）** | `report/w3_scoring_validation.qmd` 寫著「問題 2 還沒解決」、「song6 expression 不穩」 | 等 #5 修好 #50 後，用最新 master 重跑錯誤注入再更新 |
| **#4（前端、demo）** | `main.js` 多了跑字、`stop_sec`、tuning；選歌頁不再出現 song1～5；中途停止時沒唱到的音符在結果頁顯示成「未判定」 | `per_note` 的 `"skipped": true` 要不要另外顯示由 #4 決定 |
| **#5（song6 資料）** | 原本的 `song6/song.json` 沒有 `tuning_cents`，hard mode 仍然偏嚴 | 是否在 song6 加上 `"tuning_cents": -37` 由 #5 決定 |
| **#1（錄音）** | 新歌只要自己準備 mp3 + lrc 就能錄 | 錄音時可以多選幾首 |
| **#2（投影片）** | 多了「任意歌曲」可以展示 | 我提供 1～2 張 |

### 3-3 不會受影響的

- 前端判分規則（`judgeNote`、±50 ms 判斷窗、clarity 0.85）沒改。
- `rule_scores` 的門檻和權重沒改。
- E1（MIR-1K）、E2、E3 不經過 `extract_features`，不受影響。
- 主要的 `.venv` 沒有新增或升級套件。Demucs、OpenCC 都裝在 `.venv-import`。
- 沒有任何音檔或歌詞進 git。

## 4. 合併方式

| PR | 內容 | Reviewer | 時間 |
|---|---|---|---|
| **#52：新歌匯入 + 跑字 + tuning** | `offline/` 新檔案、前端跑字與 tuning、選歌頁、tests、這份文件和 `import_song.md` | #5、#4 | 12/05 merge |
| **#53：中途停止** | `scoring/features.py`、`scorer.py`、`backend/app.py`、`frontend/main.js`、`tests/check_partial_score.py` | #3、#5 | 12/06 merge |
| vibrato 折八度 | `scoring/features.py` 一行 | #3、#5 | 由 #3、#5 決定，功能凍結 12/10 前 |

## 5. 驗證

- #52 的測試：`tests/check_lrc.py`、`check_import_pitch.py`、`check_self_check.py`、`check_lyric_align.py`、`check_import_song.py`、`check_tuning.py`、`check_lyrics.mjs`、`check_note_judge.mjs`，以及原本的 `tests/` 全部通過（數量見 PR 說明）
- #53 的測試：`tests/check_partial_score.py`、`check_tuning.py`（`stop_sec` 路徑也補償 tuning，而且只扣一次）
- 成果數字：[docs/superpowers/specs/2026-12-05-any-song-results.md](superpowers/specs/2026-12-05-any-song-results.md)
- 設計：[docs/superpowers/specs/2026-12-04-any-song-design.md](superpowers/specs/2026-12-04-any-song-design.md)
