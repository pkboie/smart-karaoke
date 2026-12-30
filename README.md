# Smart Karaoke System（ML 期末專案 Group 5）

選歌後可跟著參考音高與同步歌詞演唱，唱完可查看音準、節奏、旋律走向、表現力和逐音符結果。期末 Demo 採用規則式評分，音源分離用於離線歌曲準備。

[Firebase 公開試唱與評分](https://smart-karaoke-demo-xu5g8ys.web.app/try)

## 快速開始

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --port 8000
```

在 repo 根目錄用 Python 3.10 以上的虛擬環境執行。開啟 [本機試唱](http://localhost:8000)，允許麥克風、戴耳機，再選《小星星》開始唱。Git 已收錄這首示範曲所需的檔案。要重現規則式 Demo，使用沒有實驗用 `.joblib` 檔案的環境。

## 資料取得

| 用途 | 資料與位置 |
| --- | --- |
| 啟動與評分回歸 | Git 內的 `data/songs/demo/`，包含《小星星》的參考音符、伴奏與測試用人聲。 |
| 《國旗歌》試唱 | Git 內的 `data/songs/national_flag_anthem/`，可直接使用已匯入的 `song.json`、`accompaniment.wav` 和 `lyrics_timing.json`。要重新匯入時，使用同一版本且有權存取的分離音軌及原始 LRC，再核對音符時間。 [歌曲匯入說明](docs/import_song.md) |
| Firebase 六首曲目 | 《簡單愛》與《我只在乎你（完整版）》的對應資料夾是部署端本機素材，需由組內有存取權限的成員提供。完整重建也需取得 Firebase 建置程式及其前端改動。《小星星》的本機驗證可直接用 Git 版本執行。 |
| MIR-1K 與 Acapella | 資料位置與來源紀錄見 [Git 協作指南](docs/git_workflow.md) 和 [專案計畫](docs/PROJECT_PLAN.md)。MIR-1K 載入位置為 `data/datasets/mir1k/MIR-1K/`，包含 `Wavfile/` 和 `PitchLabel/`。Acapella 的人評標籤及部分輸出在 Git，完整錄音或 Arrow 檔需向組內取得。 |

## 重現系統整合驗證

依快速開始安裝依賴，並準備 Node.js 22 以上。在 repo 根目錄執行以下指令。

```bash
python tests/simulate_singing.py
python tests/check_system_integration.py
python tests/check_lrc.py
node tests/check_note_judge.mjs
node tests/check_lyrics.mjs
node tests/check_combo.mjs
```

在 Python 3.14.4、Node.js 24.14.1 的驗證環境，`simulate_singing.py` 以 Git 版本 `5ff114b` 的示範曲得到正常唱 **97**、偏高半音 **57**、拖拍 350 ms **76**、亂唱 **20**。偏高案例的音準分為 **0**，拖拍案例的節奏分為 **14**。

`check_system_integration.py` 使用參考音符建立固定音高歷程，在暫存資料夾驗證三筆並行評分各自存檔、標籤正規化、5.5 秒中途停止，以及 `make_song.py` 的 LRC 偏移處理。本次固定輸入的總分為 **84、55、84**，提早停止案例略過 **22** 個音符。可從選歌頁手動檢查難度切換、整句歌詞、唱後分數及再唱一次。

其他實驗的輸出在 [experiments/results/](experiments/results/)。錯誤注入與前後端判分對照的指令見 [評分驗證報告](report/w3_scoring_validation.qmd)，音高偵測比較見 [E1 報告](report/e1_pitch_accuracy.qmd)。

## 重現實驗

下表對應期末報告的各節。E1–E3 需要 MIR-1K（放在 `data/datasets/mir1k/MIR-1K/`）；E4／E6 只用 Git 內的特徵與人評標籤（`data/features/`、`data/datasets/acapella/labels.csv`），不需要錄音。輸出都寫到 `experiments/results/`。

| 報告章節 | 指令 | 主要輸出 |
| --- | --- | --- |
| 2.2 E1 音高偵測 | `python experiments/pitch_benchmark.py --limit 100 --seed 0 --methods yin pyin pitchy --snr-db clean 20 10 5 0 -5 --out experiments/results/e1_mir1k_100_snr.csv`，CREPE 另以 `--methods crepe` 輸出 `e1_mir1k_100_snr_crepe.csv`；`python experiments/plot_e1.py` | `e1_mir1k_100_snr*.csv`、`e1_snr.png`，細節見 [E1 報告](report/e1_pitch_accuracy.qmd) |
| 2.4 E3 伴奏干擾 | 設定與結果見 [E3 說明](docs/e3_noise_robustness.md)；`python experiments/plot_e3.py`；外漏模擬 `python experiments/evaluate_speaker_leakage.py` | `e3_final_100.csv`、`e3_figures/`、`speaker_leakage_20clips.csv` |
| 2.5 E2 效能 | `python experiments/pitch_benchmark.py --dataset mir1k --limit 100 --methods yin pyin pitchy`（跑三輪；記憶體另加 `--profile-memory`）；瀏覽器端以 `http://localhost:8000/?e2=1` 開啟演唱頁，唱完自動下載逐格 CSV | `e2_time_run1–3.csv`、`e2_memory.csv`、`e2_browser_run1–3.csv` |
| 5.1–5.3 錯誤注入、前後端一致性、難度門檻 | `python experiments/inject_errors.py --song song6_full --seconds 206 --level trace`（音訊層級改 `--level audio`）；`python experiments/frontend_consistency.py`；`python experiments/difficulty_threshold.py`，完整指令見 [評分驗證報告](report/w3_scoring_validation.qmd) | `inject_*.csv`、`difficulty_threshold.png` |
| 6.2 E4 人評對照（表 13） | `python scoring/train.py data/features/all_e4_v4_vibrato.csv --target overall --prefix e4_v4_vib_ --no-save-model`；10 特徵版改用 `data/features/all_e4_leakfree.csv`，前綴 `e4_v4_` | `e4_e4_v4_vib_overall.csv`、`e4_e4_v4_overall.csv` |
| 6.2 規則式人評基準（表 13） | `python experiments/e4_rule_baseline.py` | `e4_rule_baseline.csv` |
| 6.2 固定錯誤輸入（表 14） | `python experiments/compare_model_vs_rules.py`（需要本機的原唱 `vocals.wav`；`--from-csv` 只重畫圖） | `model_vs_rules.csv`、`model_vs_rules.png`，說明見 [模型與規則式比較](docs/model_vs_rules.md) |
| 6.3 E6 特徵消融 | 同 E4 指令加 `--drop-group pitch`（依序換成 `rhythm`、`contour`、`expression`）；`python experiments/plot_e6_feature_analysis.py`、`python experiments/plot_e4_final.py` | `e4_e4_v4_vib_overall_drop_*.csv`、`e6_*.png`、`e4_final_overall_rho.png` |

E4／E6 的模型只用於離線比較，加上 `--no-save-model` 不會寫入 `models/`，Demo 維持規則式評分。

## 資料夾結構

```
frontend/      網頁：選歌、伴奏、捲動音準線、即時音高、結果頁
  main.js        ← 主要邏輯（#4 畫面、#6 判分、#1 收音、#2 延遲）
  vendor/        pitchy 音高偵測（已打包，demo 不需要網路）
backend/app.py FastAPI：提供網頁、歌曲檔、/api/songs、/api/score
offline/       離線處理
  make_song.py       原曲 → Demucs → 音高偵測 → 切音符 → song.json（#5）
  make_demo_song.py  產生示範歌曲
scoring/       評分
  pitch_utils.py     Hz/MIDI 換算、音高偵測、切音符
  features.py        DTW 對齊 + 四類特徵（#5）
  scorer.py          特徵 → 分數 + 建議（#3）
  extract_dataset.py 資料集錄音 → features.csv（#5 → #3）
  train.py           訓練評分模型、leave-one-song-out、和 baseline 比較（#3）
experiments/   實驗腳本與 results/ 中的 CSV、圖表
tests/         評分回歸、系統整合與前端測試
report/        實驗報告與重現方式
examples/      四種 JSON 的範例
data/          Git 收錄選定 Demo 素材與實驗衍生資料
  songs/<id>/    song.json、伴奏、歌詞時間和選用的人聲檔
  traces/        每次演唱自動存檔（之後可當實驗資料）
models/        訓練好的模型（overall.joblib 存在時，後端自動用它算總分）
```

## 資料格式

| 檔案 | 內容 | 範例 |
| --- | --- | --- |
| `song.json` | 歌曲資訊與參考音符 | `examples/song.json` |
| `trace.json` | 一次演唱的音高紀錄（前端 → 後端）| `examples/trace.json` |
| `features.json` | 四類特徵 | `examples/features.json` |
| `score.json` | 評分結果 | `examples/score.json` |

音高一律用 **MIDI 編號**（60 = 中央 C，+1 = 升半音），時間一律用**秒**。

## 匯入自己的歌曲

```bash
python -m pip install demucs
python offline/make_song.py 原曲.mp3 --id my_song --title "歌名" --bpm 76
```

檢查 `data/songs/my_song/song.json` 裡自動產生的音符。遇到同音高連唱被合併時，手動修正音符與歌詞。伴奏檔到位後重新整理選歌頁。

已有分離人聲、伴奏和同版本的 LRC 時，可用 `--lrc` 匯入。以下用新 ID 保留既有的《國旗歌》資料。

```bash
python offline/make_song.py vocals.wav --no-demucs --accompaniment accompaniment.wav --id anthem_check --title "中華民國國旗歌" --lrc "國旗歌.lrc"
```

## 已知限制

- 自動切音符與歌詞同步需要按錄音版本人工校正。
- 伴奏外漏可能影響有聲判斷。合成測試確認了評分流程，實唱效果會隨收音設備與環境而異。

## Git 協作

完整流程見 [Git 協作指南](docs/git_workflow.md)。分工與實作紀錄見 [組員紀錄](docs/members/)。

- `master` 保持可以跑；每個人在自己的 branch 開發，用 Pull Request 合併
- 改到共用的資料格式（JSON 欄位）前，先在群組說
- 提交資料前先確認使用權限，只納入團隊決定收錄的測試素材或實驗輸出。
- 每個人的進度寫在 `docs/members/<編號>-<名字>.md`（格式見 `docs/members/_template.md`）
