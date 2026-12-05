"""對答案：offline/lyric_align.py（lrc 偏移估計 + 逐字對到音符）。用法：.venv/bin/python tests/check_lyric_align.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline.lrc import parse_lrc  # noqa: E402
from offline.lyric_align import align_lyrics, estimate_offset  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


def N(start, end, midi):
    return {"start": start, "end": end, "midi": midi, "lyric": ""}


# 人聲：四個音符 10.0、10.5、11.0、11.5 s 起唱，各 0.4 s，中間空 0.1 s；其他時間無聲
times = np.round(np.arange(0, 20, 0.01), 2)
midi = np.full(len(times), np.nan)
notes = []
for k, (s, m) in enumerate([(10.0, 65), (10.5, 67), (11.0, 69), (11.5, 70)]):
    midi[(times >= s) & (times < s + 0.4)] = m
    notes.append(N(s, s + 0.4, m))

# lrc 寫 [00:02.00]：整體早 8 s
off, conf = estimate_offset(parse_lrc("[00:02.00]月亮代表"), times, midi)
check("估出 +8 s 偏移", abs(off - 8.0) < 0.1 and conf > 0.5)
notes2, lines2, rep = align_lyrics(parse_lrc("[00:02.00]月亮，代表"), notes, times, midi)
check("每個音符一個字", [n["lyric"] for n in notes2] == ["月", "亮", "代", "表"])
check("chars 時間 = 音符起點", [round(c["start"], 2) for c in lines2[0]["chars"]] == [10.0, 10.5, 11.0, 11.5])
check("標點不佔時間", len(lines2[0]["chars"]) == 4)
check("報告帶偏移與信心", abs(rep["offset_sec"] - 8.0) < 0.1 and rep["offset_confidence"] > 0.5)
check("不改到輸入的 notes", notes[0]["lyric"] == "")

# 5 個字只有 4 個音符：最後兩個字合併到最後一個音符
notes3, lines3, rep3 = align_lyrics(parse_lrc("[00:02.00]月亮代表我"), notes, times, midi)
check("字比音符多時合併", notes3[-1]["lyric"] == "表我")
check("合併的字平分音符時間", [round(c["start"], 2) for c in lines3[0]["chars"][-2:]] == [11.5, 11.7])
check("字比音符多 → 列為低信心行", rep3["low_confidence_lines"] == [0])

# 2 個字 4 個音符（拖長音）：第二個字放在空隙最大的音符邊界
notes_m = [N(10.0, 10.5, 65), N(10.5, 11.0, 67), N(11.3, 11.6, 69), N(11.6, 11.9, 70)]
notes4, _, _ = align_lyrics(parse_lrc("[00:10.00]月亮"), notes_m, times, midi)
check("拖長音：字放在換氣後的音符", [n["lyric"] for n in notes4] == ["月", "", "亮", ""])

# 偏移搜不到（人聲全無聲）→ 信心低、報告警告，不丟例外
off2, conf2 = estimate_offset(parse_lrc("[00:02.00]月亮"), times, np.full_like(midi, np.nan))
check("無聲時信心 < 0.5", conf2 < 0.5)

# 一行歌詞時間內完全沒有音符 → 字的時間平均分配在該行，列為低信心行
# （兩行的偏移有兩種同樣好的解釋，所以直接指定 offset）
_, lines5, rep5 = align_lyrics(parse_lrc("[00:02.00]月亮代表\n[00:05.00]我的心\n[00:07.00]"), notes, times, midi, offset=8.0)
check("指定 offset 時照用", rep5["offset_sec"] == 8.0)
check("沒有音符的行仍有 chars", len(lines5[1]["chars"]) == 3)
check("沒有音符的行列為低信心", 1 in rep5["low_confidence_lines"])

# 歌詞覆蓋率：原唱有聲的時間，落在某一行歌詞範圍內的比例（lrc 少一整段 → 很低）
_, _, rep6 = align_lyrics(parse_lrc("[00:02.00]月亮代表\n[00:04.00]"), notes, times, midi, offset=8.0)
check("lrc 完整 → 覆蓋率 1", rep6["lyric_coverage"] > 0.99)
_, _, rep7 = align_lyrics(parse_lrc("[00:02.00]月\n[00:02.40]"), notes, times, midi, offset=8.0)
check("lrc 只蓋到前面 → 覆蓋率低", rep7["lyric_coverage"] < 0.6)

# 一行歌詞後面隔很久才有下一行（lrc 少一段）：那一行不能一路延伸，把沒歌詞的段落算成有覆蓋
midi8 = midi.copy()
midi8[(times >= 16) & (times < 18)] = 60          # 16–18 s 有人在唱，但 lrc 沒有這段的歌詞
_, lines8, rep8 = align_lyrics(parse_lrc("[00:02.00]月亮代表\n[00:30.00]我"), notes, times, midi8, offset=8.0)
check("長空白不算覆蓋", rep8["lyric_coverage"] < 0.6)
check("行的結束不超過 字數×1 s + 2 s", lines8[0]["end"] <= 10.0 + 4 * 1.0 + 2.0 + 1e-6)

# 連續唱（音符之間沒有空隙）：字放在有人聲起音點的音符上
notes_c = [N(10.0, 10.5, 65), N(10.5, 11.0, 66), N(11.0, 11.9, 67)]
notes9, _, _ = align_lyrics(parse_lrc("[00:10.00]月亮"), notes_c, times, midi, offset=0.0, onsets=np.array([10.0, 11.02]))
check("起音點決定換字的音符", [n["lyric"] for n in notes9] == ["月", "", "亮"])

# 字的開始時間對齊到附近（≤ 0.15 s）的起音點；太遠的起音點不理
_, lines10, _ = align_lyrics(parse_lrc("[00:10.00]月亮代"), notes_c, times, midi, offset=0.0, onsets=np.array([10.12, 11.5]))
check("字的時間對齊起音點", [round(c["start"], 2) for c in lines10[0]["chars"]] == [10.12, 10.5, 11.0])
check("對齊後前一個字的結束 = 下一個字開始", round(lines10[0]["chars"][0]["end"], 2) == 10.5)

# 字比音符多（同音高連唱被合併成一個長音符）：用長音符裡面的起音點把它切開，一字一段
notes_l = [N(10.0, 10.5, 65), N(10.5, 12.3, 67)]   # 長音符不等分：平均切 ≠ 照起音點切
notes11, lines11, rep11 = align_lyrics(parse_lrc("[00:10.00]月亮代表"), notes_l, times, midi, offset=0.0,
                                       onsets=np.array([10.0, 10.5, 11.0, 11.4]))
check("長音符用起音點切開：每字有自己的時間", [round(c["start"], 2) for c in lines11[0]["chars"]] == [10.0, 10.5, 11.0, 11.4])
check("長音符上的字合併成它的 lyric", [n["lyric"] for n in notes11] == ["月", "亮代表"])
check("起音點夠用 → 不是低信心行", rep11["low_confidence_lines"] == [])
# 起音點不夠：剩下的字把最長的一段平均切開，不是全部擠在最後
_, lines12, rep12 = align_lyrics(parse_lrc("[00:10.00]月亮代表"), notes_l, times, midi, offset=0.0,
                                 onsets=np.array([10.0, 10.5, 11.0]))
check("起音點不夠時平均切最長段", [round(c["start"], 2) for c in lines12[0]["chars"]] == [10.0, 10.5, 11.0, 11.65])
check("起音點不夠 → 低信心行", rep12["low_confidence_lines"] == [0])

# 錨點：前奏安靜後第一次持續開口 = lrc 第一行。歌是連著唱的（後面幾行行首前面都有聲音，分數低），
# 前奏裡又有短短的音效剛好對得上 lrc 的節拍（−15 s 時分數滿分）→ 只看分數會選錯，錨點要選對
ta = np.round(np.arange(0, 40, 0.01), 2)
ma = np.full(len(ta), np.nan)
for k in range(4):
    ma[(ta >= 5.0 + 2.5 * k) & (ta < 5.3 + 2.5 * k)] = 70        # 前奏音效：0.3 s，太短不能當錨點
ma[(ta >= 20.5) & (ta < 30.5)] = 64                              # 從 20.5 s 開始一路連著唱
lines_a = parse_lrc("[00:20.00]一二三\n[00:22.50]四五六\n[00:25.00]七八九\n[00:27.50]十一二\n")
off_a, conf_a = estimate_offset(lines_a, ta, ma, search_sec=30)
check("錨點：選前奏後第一次開口（+0.5），不是前奏音效（−15）", abs(off_a - 0.5) <= 0.15)
check("錨點對上時信心 ≥ 0.5", conf_a >= 0.5)

# 錨點：第一個字很短、後面短暫停頓（0.34 s 唱、停 0.19 s、再唱）也要算持續開口
mb = np.full(len(ta), np.nan)
mb[(ta >= 20.5) & (ta < 20.84)] = 64
mb[(ta >= 21.03) & (ta < 22.4)] = 65
mb[(ta >= 22.9) & (ta < 30.5)] = 64
from offline.lyric_align import first_voice_anchor  # noqa: E402
anc = first_voice_anchor(lines_a, ta, mb)
check("錨點：第一個字短、後面有停頓也找得到", anc is not None and abs(anc - 0.5) < 0.02)

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
