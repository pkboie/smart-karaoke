# 匯入新歌：mp3 + lrc → 可以唱、可以評分的歌（#6）

> 最後更新：2026-12-12（第 5 節：人工校正、可疑音符清單、分離人聲不能用的歌）

給一首歌的**原曲 mp3** 和 **lrc 歌詞**，一行指令產生 `data/songs/<id>/`。產生的歌會自動出現在選歌頁，有音符、逐字跑字、評分，不需要人工對音符或對歌詞。

## 1. 第一次使用：建立 `.venv-import`（只做一次）

Demucs（分離人聲）和 OpenCC（簡轉繁）放在**另一個** Python 環境，不會動到主要的 `.venv`（裡面的 torch 版本是 E1 固定的）。

```bash
uv venv .venv-import --python 3.12
uv pip install --python .venv-import demucs librosa soundfile opencc-python-reimplemented
.venv-import/bin/python -m demucs --help   # 有輸出就成功
```

- 主要的 `.venv` 需要 `librosa`（`requirements.txt` 已經有）。
- 第一次跑 Demucs 會下載模型（約 80 MB）。
- 如果手上已經有分離好的人聲和伴奏 wav，就不需要 Demucs（見 2-2）。

## 2. 匯入

### 2-1 只有原曲 mp3（最常見）

```bash
.venv/bin/python offline/import_song.py 原曲.mp3 歌詞.lrc --id simple_love --title "簡單愛" --traditional
```

### 2-2 已經有分離好的人聲、伴奏

```bash
.venv/bin/python offline/import_song.py --vocals vocals.wav --accompaniment accompaniment.wav 歌詞.lrc \
    --id song6_full --title "月亮代表我的心（完整版）"
```

| 參數 | 意思 |
|---|---|
| `--id` | 資料夾名稱，只用英文、數字、底線（例：`simple_love`） |
| `--title` | 選歌頁顯示的歌名 |
| `--traditional` | lrc 是簡體字時加上，轉成繁體（台灣用字，OpenCC `s2tw`） |
| `--search-sec` | lrc 和音檔最多差幾秒（預設 30），通常不用改 |

時間：Demucs 約 2 分鐘，其他約 1 分鐘（4 分鐘的歌、筆電 CPU）。

## 3. 看結果：最後一行是「通過」或「未通過」

```
整首 tuning -37 cent
359 個音符；簡單 99.7%、困難 94.7%；歌詞偏移 -0.15 s（信心 1.00），歌詞覆蓋 99%，低信心行 []
前端偵測器（pitchy）：簡單 99.4%、困難 90.4%、未判定 6/359、和 pYIN 差 >100 cent 的音符 1（只回報…）
通過
```

| 這一行 | 意思 | 通過條件 |
|---|---|---|
| `tuning` | 整首錄音偏離標準音高（A4 = 440 Hz）幾 cent，評分時會自動扣掉 | 只回報 |
| `簡單 / 困難` | **原唱自我檢查**：拿原唱人聲照前端的規則判分 | 簡單 ≥ 98%、困難 ≥ 90%、八度錯 0 |
| `歌詞偏移、信心` | lrc 時間和音檔差多少；信心 0～1 | 信心 ≥ 0.5 |
| `歌詞覆蓋` | 原唱有在唱的時間裡，有歌詞的比例 | ≥ 85% |
| `低信心行` | 對不太準的歌詞行（行號） | 只回報，錄影前看一下 |
| `前端偵測器` | 改用前端的 pitchy 再判一次（等於瀏覽器重播，幾秒就跑完） | 只回報 |

詳細內容在 `data/songs/<id>/import_report.json`。

**未通過時最常見的原因**

- **歌詞覆蓋太低**：lrc 和音檔不是同一個版本，例如翻唱版的 lrc 少了一段。要換成原唱版本的 lrc。
- **偏移信心太低**：lrc 的時間整體差太多，或前奏有說話聲。可以試 `--search-sec 60`，或換一份 lrc。
- **自我檢查困難模式 < 90%**：原唱唱法很自由（大量滑音）。歌還是可以唱，只是困難模式比較嚴。

## 4. 產生的檔案

```
data/songs/<id>/
  song.json            音符（start、end、midi、lyric）、duration、tuning_cents、ref_expression（原唱顫音量，表現力和原唱比）
  lyrics_timing.json   每行歌詞、每個字的時間（跑字用）
  vocals.wav           原唱人聲
  accompaniment.wav    伴奏（演唱時播放）
  import_report.json   上面那些檢查的完整結果
  .gitignore           內容是 *：整個資料夾不會進 git
```

> ⚠ repo 是 public，**音檔和歌詞有版權，不能 commit**。`.gitignore` 已經擋掉 `*.mp3`、`*.lrc` 和匯入的資料夾。組員要唱同一首歌，請各自用自己的 mp3 和 lrc 匯入。
> 例外：demo 歌要讓每台 demo 電腦都拿得到，所以 3 首 demo 歌（`song6_full`、`weimong`、`national_flag_anthem`）都已拿掉資料夾的 `.gitignore` 放進 repo，`git pull` 就能唱。之前手動解壓過同一首歌的人，pull 前要先刪掉本機那個資料夾。`song6_full` 的 `vocals.wav`、`accompaniment.wav` 和 repo 裡已有的 `song6/` **完全相同**（md5 一樣，git 只存一份），所以拿掉資料夾的 `.gitignore` 直接 commit，不會多放新的音檔進 repo。

## 5. 人工校正：可疑音符清單（demo 歌用）

匯入「通過」只代表原唱照前端規則能唱中，**不代表沒有假音符**。最常見的假音符是：歌手唱完一個字後聲音慢慢變小，pYIN 還抓得到微弱的音高，被切成一個 0.1～0.3 秒的獨立音符。真人唱的時候不會把尾音拖這麼輕，演唱畫面就會出現「明明有唱卻未判定」的灰色音符。

```bash
.venv/bin/python offline/suspect_notes.py song6_full
```

每個音符算三種證據，排出要聽的順序：

| 等級 | 條件 | 意思 |
|---|---|---|
| HIGH | 人聲音量比全曲中位數低 ≥ 20 dB，或低 ≥ 15 dB **而且** pitchy 判不到 | 兩種證據都說「沒人在唱」 |
| MEDIUM | pitchy 判不到，或 pitchy 和 pYIN 差 > 100 cent，或低 ≥ 15 dB | 只有一種證據（也可能是唱得輕、滑音） |
| LOW | 低 ≥ 10 dB | 偏小聲但偵測器都抓得到，多半是真的 |

輸出在 `data/replay/review/<id>/`（已在 `.gitignore`，不會進 git）：

- `suspects.csv`：每個音符一列，可疑的排前面。用 Excel 開，聽完在 `decision` 欄填 `keep`／`delete`／`fix`，`comment` 寫理由。重跑腳本會保留已經填好的欄位
- `clips/<index>_<秒>_vocals.wav`：分離人聲；`_mix.wav`：人聲 + 伴奏。**音符在片段裡的位置看 `clip_note_sec` 欄**（片段前面多剪了 1 秒，音符從第 1.00 秒開始）

**聽的時候要注意**：片段裡最大聲的通常是隔壁的字，耳朵會被吸走。建議用 Audacity 只選 `clip_note_sec` 那一段播放；分不出來時，量音符範圍內的音量（−40 dB 左右 ≈ 只剩尾音或空檔，正常唱是 −15～−25 dB）。

另一種要人看的問題：**原唱剛好唱在兩個半音中間**（例如 56.5），四捨五入會切成 57／56／57 鋸齒狀的小音符。用同一句歌詞的其他次數對照（song6_full 的「你問我」唱了 4 次，其他 3 次都是 56.0）決定正確的音，合併成一個音符。

### 分離出來的人聲不能用時（例：國旗歌）

有些素材是樂器很大聲、人聲很小（國旗歌的官方檔），Demucs 分離出來的 `vocals.wav` 大多只有 −40～−75 dB。先量一下：用前端規則判原唱，如果大部分音符都「判不到」，就代表人聲檔不能當原唱用（國旗歌 99 個音符判不到 86 個）。這時：

- 原唱自我檢查、`suspect_notes.py`、瀏覽器原唱重播**都不能用**，驗收只能靠**真人實唱**
- 音符時間可以用伴奏的 chroma 檢查：把音符的音高類別和伴奏的 chroma 比對，前後挪動找最吻合的位移，逐句看（國旗歌最後一句找出晚約 0.5 s）
- `ref_expression` 不能用 `offline/ref_expression.py` 從 `vocals.wav` 量（會量到樂器的抖動）。不需要顫音的歌（例如進行曲）可以直接寫最低門檻：

  ```json
  "ref_expression": {"vibrato_band_energy": 0.1, "vibrato_band_rms_cents": 2.0, "hop_sec": 0.0213}
  ```

  數值是 `scoring/scorer.py` 的 `VIB_ENERGY_FLOOR`、`VIB_RMS_FLOOR`，意思是「這首歌不要求顫音」（國旗歌實唱表現力 29 → 86）

song6_full 的校正紀錄（12/12）：HIGH + MEDIUM 10 個中 9 個是前一字的尾音 → 刪除，1 個是滑音 → 保留；開頭鋸齒合併；359 → 348 個音符。瀏覽器原唱重播 easy 99.4%、hard 91.1%、未判定 0。

## 6. 唱唱看

重開 backend（`uvicorn backend.app:app --port 8000`），選歌頁就會出現新歌。

## 7. 流程（給想改程式的人）

```mermaid
flowchart LR
  A[原曲 mp3] -->|Demucs| B[人聲 vocals.wav]
  A -->|Demucs| C[伴奏 accompaniment.wav]
  C -->|librosa.estimate_tuning| T[tuning_cents]
  B -->|pYIN 16 kHz + 音量門檻| P[原唱 pitch 曲線]
  T --> P
  P -->|make_notes| N[音符]
  N -->|self_check：照前端規則判分、自動修正| N2[修正後的音符]
  L[lrc] -->|parse_lrc| LL[歌詞行]
  LL -->|estimate_offset：前奏後第一次開口當錨點| O[偏移]
  O --> AL[align_lyrics：字放在有起音點的音符上]
  N2 --> AL
  AL --> S[song.json + lyrics_timing.json]
```

| 檔案 | 做什麼 |
|---|---|
| `offline/import_song.py` | 指令本身，串起整個流程、判斷通過與否 |
| `offline/import_pitch.py` | 原唱 pitch（pYIN、音量門檻、八度清理）和切音符 `make_notes` |
| `offline/self_check.py` | 原唱自我檢查與自動修正（刪除、裁切、八度、音高、短滑音合併），以及 pitchy 重判 `frontend_check` |
| `offline/suspect_notes.py` | 人工校正前的可疑音符清單和聆聽片段（第 5 節） |
| `offline/lrc.py` | lrc 解析（時間標籤、資訊行、標題行） |
| `offline/lyric_align.py` | 歌詞偏移估計與逐字對齊 |

測試：`tests/check_lrc.py`、`check_import_pitch.py`、`check_self_check.py`、`check_lyric_align.py`、`check_import_song.py`、`check_tuning.py`。
