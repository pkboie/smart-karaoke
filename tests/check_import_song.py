"""對答案：offline/import_song.py（匯入指令，合成音檔跑完整流程）。用法：.venv/bin/python tests/check_import_song.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


def synth(segments, sr=22050):
    parts = []
    for midi, sec in segments:
        t = np.arange(int(sec * sr)) / sr
        if midi is None:
            parts.append(np.zeros_like(t))
            continue
        f = 440.0 * 2 ** ((midi - 69) / 12)
        parts.append(0.3 * np.sin(2 * np.pi * f * t) + 0.1 * np.sin(4 * np.pi * f * t))
    return np.concatenate(parts).astype(np.float32)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    sr = 22050
    # 前奏 2 s 靜音，再唱四個音（各 0.5 s、中間空 0.1 s）
    y = synth([(None, 2.0), (60, 0.5), (None, 0.1), (62, 0.5), (None, 0.1), (64, 0.5), (None, 0.1), (65, 0.5), (None, 1.0)])
    sf.write(tmp / "v.wav", y, sr)
    sf.write(tmp / "a.wav", np.zeros((len(y) * 2, 2), dtype=np.float32), 44100)   # 伴奏 44100 Hz：樣本數 ×2 才同長
    (tmp / "x.lrc").write_text("[ti:測試]\n[00:01.00]月亮代表\n[00:05.00]\n", encoding="utf-8")   # lrc 比歌早 1 s

    r = subprocess.run(
        [sys.executable, str(ROOT / "offline" / "import_song.py"), "--vocals", str(tmp / "v.wav"),
         "--accompaniment", str(tmp / "a.wav"), str(tmp / "x.lrc"), "--id", "t1", "--title", "測試",
         "--songs-dir", str(tmp / "songs")],
        capture_output=True, text=True)
    out = tmp / "songs" / "t1"
    check("指令成功結束", r.returncode == 0)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    check("最後一行是 通過 / 未通過", last == "通過" or last.startswith("未通過："))
    check("輸出檔案齊全", all((out / f).exists() for f in ["song.json", "lyrics_timing.json", "accompaniment.wav", "vocals.wav", "import_report.json", ".gitignore"]))
    check("資料夾自我忽略", (out / ".gitignore").exists() and (out / ".gitignore").read_text().strip() == "*")
    if (out / "song.json").exists():
        song = json.loads((out / "song.json").read_text(encoding="utf-8"))
        timing = json.loads((out / "lyrics_timing.json").read_text(encoding="utf-8"))
        report = json.loads((out / "import_report.json").read_text(encoding="utf-8"))
        check("舊欄位格式不變", set(song["notes"][0]) >= {"start", "end", "midi", "lyric"})
        check("song.json 欄位", song["title"] == "測試" and song["accompaniment"] == "accompaniment.wav" and song["duration"] > 4)
        check("報告有 passed", "passed" in report)
        check("song.json 有 tuning_cents（整數）", isinstance(song.get("tuning_cents"), int))
        fc = report.get("frontend_check", {})
        check("報告有 frontend_check（前端偵測器重判）", {"easy_hit_rate", "hard_hit_rate", "unjudged", "detector_disagree"} <= set(fc))
        check("合成音：前端偵測器也全中", fc.get("easy_hit_rate") == 1.0 and fc.get("unjudged") == 0)
        check("合成資料應該通過", report["passed"] and last == "通過")
        check("音符 = 四個音", [n["midi"] for n in song["notes"]] == [60, 62, 64, 65])
        check("歌詞對到音符", [n["lyric"] for n in song["notes"]] == ["月", "亮", "代", "表"])
        check("lyrics_timing 有 chars", timing["title"] == "測試" and len(timing["lines"][0]["chars"]) == 4)
        check("偏移估出約 +1 s", abs(report["lyrics"]["offset_sec"] - 1.0) < 0.1)
    else:
        print(r.stdout[-2000:], r.stderr[-2000:])

# 簡轉繁（用 .venv-import 的 OpenCC s2tw；沒有這個環境就跳過）
if (ROOT / ".venv-import" / "bin" / "python").exists():
    sys.path.insert(0, str(ROOT))
    from offline.import_song import to_traditional  # noqa: E402
    check("簡轉繁（台灣用字）", to_traditional("[00:01.00]说不上为什么 看着头发\n") == "[00:01.00]說不上為什麼 看著頭髮\n")
else:
    print("SKIP 簡轉繁（沒有 .venv-import）")

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
