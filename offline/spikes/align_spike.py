"""Spike（12/05）：AI 能不能把歌詞「逐字」對準原唱的時間點？

在 .venv-import 執行（需要 stable-ts）：
    .venv-import/bin/python offline/spikes/align_spike.py [--model small] [--seconds 60]

做法：
  1. 取 song6 人聲前 N 秒、lyrics.lrc 在這段時間內的歌詞文字
  2. stable-ts 的 align()：已知文字 → 每個字的開始時間（強制對齊，不是辨識）
  3. 對照答案：song.json 裡 #5 人工對過的 lyric（每個字取所在音符的 start；
     一個音符掛兩個字時只用第一個字）
  4. 用 difflib 把兩邊的字配對，算時間差的中位數與最大值
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SONG = ROOT / "data" / "songs" / "song6"


def lrc_text(seconds: float) -> list[str]:
    lines = []
    for raw in (SONG / "lyrics.lrc").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", raw)
        if m and m.group(3).strip() and int(m.group(1)) * 60 + float(m.group(2)) < seconds:
            lines.append(m.group(3).strip())
    return lines


def reference(seconds: float) -> list[tuple[str, float]]:
    notes = json.loads((SONG / "song.json").read_text(encoding="utf-8"))["notes"]
    ref = []
    for n in notes:
        lyr = (n.get("lyric") or "").strip()
        if lyr and n["start"] < seconds:
            ref.append((lyr[0], n["start"]))            # 第一個字 = 音符起點
            ref.extend((c, None) for c in lyr[1:])      # 同一音符的後面幾個字：沒有可靠時間
    return ref


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="small")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--dump", type=Path, default=None, help="把 AI 每個字的時間存成 JSON")
    args = ap.parse_args()

    import librosa
    import stable_whisper

    y, _ = librosa.load(SONG / "vocals.wav", sr=16000, mono=True, duration=args.seconds)
    text = "".join(lrc_text(args.seconds))
    t0 = time.time()
    model = stable_whisper.load_model(args.model, device="cpu")
    result = model.align(y, text, language="zh")
    elapsed = time.time() - t0
    ai = [(ch, w.start) for w in result.all_words() for ch in w.word.strip() if ch.strip()]

    if args.dump:
        args.dump.write_text(json.dumps([{"char": c, "start": t} for c, t in ai], ensure_ascii=False))
    ref = reference(args.seconds)
    sm = difflib.SequenceMatcher(a=[c for c, _ in ai], b=[c for c, _ in ref], autojunk=False)
    diffs = []
    for a0, b0, size in sm.get_matching_blocks():
        for k in range(size):
            if ref[b0 + k][1] is not None:
                diffs.append(ai[a0 + k][1] - ref[b0 + k][1])
    d = np.abs(np.array(diffs))
    print(json.dumps({
        "model": args.model, "seconds": args.seconds, "align_sec": round(elapsed, 1),
        "ai_chars": len(ai), "ref_chars": len(ref), "matched_with_time": len(diffs),
        "median_abs_sec": round(float(np.median(d)), 3), "p90_abs_sec": round(float(np.percentile(d, 90)), 3),
        "max_abs_sec": round(float(d.max()), 3), "signed_median_sec": round(float(np.median(diffs)), 3),
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
