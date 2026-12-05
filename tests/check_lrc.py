"""對答案：offline/lrc.py（lrc 歌詞解析）。用法：.venv/bin/python tests/check_lrc.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline.lrc import parse_lrc, sung_units  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


SAMPLE = (
    "[ti:月亮代表我的心]\n[offset:500]\n"
    "[00:12.43]你問我愛你有多深\n"
    "[00:18.00][01:30.00]我愛你有幾分\n\n"
    "[00:05.00]作詞：孫儀\n"
    "[00:24.5]（間奏）\n"
)
lines = parse_lrc(SAMPLE)
check("略過 ti 和作詞行", [l["text"] for l in lines] == ["你問我愛你有多深", "我愛你有幾分", "我愛你有幾分"])
check("offset 500 ms：時間減 0.5 s", abs(lines[0]["start"] - 11.93) < 1e-6)
check("多時間標籤展開", [round(l["start"], 2) for l in lines] == [11.93, 17.5, 89.5])
check("end = 下一個時間標籤；最後一行 None", lines[0]["end"] == lines[1]["start"] and lines[-1]["end"] is None)
check("（間奏）不算歌詞行", all("間奏" not in l["text"] for l in lines))
check("sung_units 去標點、英文一字", sung_units("愛你，Hello world！") == ["愛", "你", "Hello", "world"])

# 真實 lrc 會出現的情況（12/04 下載的兩個檔案）
real = parse_lrc(
    "[ar:香香]\n[00:10.25]選自專輯《哎呦哎呦對不起》\n[00:20.25]詞曲:慎芝\n[00:55.25]\n"
    "[00:30.59]月亮代表我的心\n[00:35.58]\n[00:37.16]人生幾何 能夠得到知己\n"
)
check("略過「選自專輯」「詞曲:」資訊行", [l["text"] for l in real] == ["月亮代表我的心", "人生幾何 能夠得到知己"])
check("空白時間標籤 = 上一句的結束", abs(real[0]["end"] - 35.58) < 1e-6)
check("依 start 排序", [l["start"] for l in real] == sorted(l["start"] for l in real))
check("空格不算要唱的單位", sung_units("人生幾何 能夠得到知己") == list("人生幾何能夠得到知己"))
check("mm:ss 沒有小數也能讀", abs(parse_lrc("[01:02]你")[0]["start"] - 62.0) < 1e-6)
check("三位小數（毫秒）也能讀", abs(parse_lrc("[00:01.250]你")[0]["start"] - 1.25) < 1e-6)

# 歌詞本身出現「歌手」「演唱」等字，不能被當成資訊行刪掉
kept = parse_lrc("[00:01.00]我是一個歌手\n[00:05.00]為你演唱這首歌\n[00:09.00]演唱：鄧麗君\n[00:10.00]作詞 孫儀\n")
check("歌詞裡的「歌手」「演唱」保留", [l["text"] for l in kept] == ["我是一個歌手", "為你演唱這首歌"])

# 「歌手 - 歌名」標題行（酷歌词等網站的 lrc 第一行）不是歌詞
title = parse_lrc("[00:00.00]周杰伦 - 简单爱\n[00:25.44]说不上为什么 我变得很主动\n")
check("「歌手 - 歌名」行略過", [l["text"] for l in title] == ["说不上为什么 我变得很主动"])

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
