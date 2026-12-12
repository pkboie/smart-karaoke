"""把一首歌轉成卡拉 OK 用的 song.json（負責人：#5）。

流程：原曲 → Demucs 分離人聲/伴奏 → 人聲音高偵測 → 切音符 → song.json

用法：
    python offline/make_song.py 原曲.mp3 --id song1 --title "歌名" --bpm 76
    python offline/make_song.py vocals.wav --id demo --no-demucs   # 已經是乾淨人聲時

輸出：data/songs/<id>/ 底下的 song.json、accompaniment.wav、vocals.wav
指定 --lrc 時一併輸出逐句歌詞 lyrics_timing.json。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.pitch_utils import detect_pitch, hz_to_midi, segment_notes  # noqa: E402


LRC_TIMESTAMP = re.compile(r"\[(\d+):([0-5]\d)(?:[.:](\d{1,3}))?\]")
LRC_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]$", re.IGNORECASE | re.MULTILINE)


def read_lrc(path: Path) -> list[tuple[float, str]]:
    source = path.read_bytes()
    encoding = "utf-16" if source.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        text = source.decode(encoding)
    except UnicodeDecodeError:
        text = source.decode("cp950")

    rows = [line.strip() for line in text.splitlines()]
    offset = LRC_OFFSET.search("\n".join(rows))
    offset_ms = int(offset[1]) if offset else 0
    timed_text: dict[int, list[str]] = {}
    for line in rows:
        timestamps = []
        while match := LRC_TIMESTAMP.match(line):
            minutes, seconds, fraction = match.groups()
            time_ms = 60000 * int(minutes) + 1000 * int(seconds)
            time_ms += int((fraction or "").ljust(3, "0"))
            timestamps.append(time_ms)
            line = line[match.end():].lstrip()
        for time_ms in timestamps:
            texts = timed_text.setdefault(time_ms, [])
            if line and line not in texts:
                texts.append(line)

    if not any(timed_text.values()):
        raise ValueError("LRC 需要至少一行帶有時間戳的歌詞")
    # LRC 的正 offset 會讓歌詞提前出現。
    return [((time_ms - offset_ms) / 1000, "\n".join(texts))
            for time_ms, texts in sorted(timed_text.items())]


def lyric_lines(timed_text: list[tuple[float, str]], duration: float) -> list[dict]:
    # 空白的時間戳也會結束上一句。最後一句最多顯示到音檔結束。
    end_times = [start for start, _ in timed_text[1:]] + [duration]
    lines = []
    for (start, text), end in zip(timed_text, end_times):
        start = max(0.0, start)
        end = min(duration, end)
        if text and start < end:
            lines.append({"start": start, "end": end, "text": text})
    return lines


def run_demucs(src: Path, workdir: Path) -> tuple[Path, Path]:
    """呼叫 Demucs（pip install demucs），回傳 (vocals.wav, no_vocals.wav)。"""
    subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals",
                    "-o", str(workdir), str(src)], check=True)
    out = next(workdir.glob(f"*/{src.stem}"))
    return out / "vocals.wav", out / "no_vocals.wav"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path)
    ap.add_argument("--id", required=True, help="歌曲資料夾名稱，例如 song1")
    ap.add_argument("--title", default=None)
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--no-demucs", action="store_true", help="輸入已是乾淨人聲時使用")
    ap.add_argument("--accompaniment", type=Path, default=None, help="--no-demucs 時可另外指定伴奏檔")
    ap.add_argument("--method", default="pyin", choices=["pyin", "yin", "crepe"])
    ap.add_argument("--lrc", type=Path, help="有逐句時間戳的 LRC 歌詞檔")
    args = ap.parse_args()

    timed_text = None
    if args.lrc is not None:
        try:
            timed_text = read_lrc(args.lrc)
        except (OSError, ValueError) as error:
            ap.error(f"無法讀取 {args.lrc}：{error}")

    import librosa
    import soundfile as sf

    out_dir = ROOT / "data" / "songs" / args.id
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.no_demucs:
        vocals_path, acc_path = args.audio, args.accompaniment
    else:
        vocals_path, acc_path = run_demucs(args.audio, out_dir / "_demucs")

    y, sr = librosa.load(vocals_path, sr=22050, mono=True)
    duration = round(len(y) / sr, 3)
    lines = None
    if timed_text is not None:
        lines = lyric_lines(timed_text, duration)
        if not lines:
            ap.error(f"{args.lrc} 的歌詞時間全在音檔範圍外")

    sf.write(out_dir / "vocals.wav", y, sr)
    if acc_path is not None and acc_path.suffix.lower() == ".wav":
        shutil.copy(acc_path, out_dir / "accompaniment.wav")
    elif acc_path is not None:
        accompaniment, acc_sr = librosa.load(acc_path, sr=None, mono=False)
        sf.write(out_dir / "accompaniment.wav", accompaniment.T, acc_sr)

    print(f"[1/2] 偵測音高（{args.method}）…")
    times, f0, voiced, _ = detect_pitch(y, sr, method=args.method)
    midi = hz_to_midi(f0)

    print("[2/2] 切音符…")
    notes = segment_notes(times, midi)

    song = {
        "title": args.title or args.id,
        "bpm": args.bpm,
        "duration": duration,
        "accompaniment": "accompaniment.wav" if (out_dir / "accompaniment.wav").exists() else None,
        "notes": notes,
    }
    if lines is not None:
        lyrics_path = out_dir / "lyrics_timing.json"
        lyrics_path.write_text(json.dumps({"lines": lines}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已匯入 {len(lines)} 句歌詞 → {lyrics_path}")
    (out_dir / "song.json").write_text(json.dumps(song, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"完成：{len(notes)} 個音符 → {out_dir / 'song.json'}")
    print("提醒：自動結果一定會有錯，請用前端或手動檢查並修正 lyric 與錯誤音符。")


if __name__ == "__main__":
    main()
