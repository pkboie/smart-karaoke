"""一行指令匯入一首歌（任意歌曲匯入，#6）。

用法：
  # 已經有分離好的人聲、伴奏
  .venv/bin/python offline/import_song.py --vocals V.wav --accompaniment A.wav LYRICS.lrc --id song6_full --title "月亮代表我的心"
  # 只有原曲 mp3：先用 .venv-import 的 Demucs 分離
  .venv/bin/python offline/import_song.py SONG.mp3 LYRICS.lrc --id xxx --title "..."

流程：人聲 → 音高（import_pitch）→ 切音符 → 原唱自我校正（self_check）→ lrc 解析 → 歌詞逐字對齊（lyric_align）
輸出 data/songs/<id>/：song.json、lyrics_timing.json、vocals.wav、accompaniment.wav、import_report.json、
.gitignore（內容 `*`：整個資料夾不進 git，音檔和歌詞有版權）。最後一行印「通過」或「未通過：原因」。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from offline.import_pitch import make_notes, vocal_pitch  # noqa: E402
from offline.lrc import parse_lrc  # noqa: E402
from offline.lyric_align import align_lyrics, estimate_offset  # noqa: E402
from offline.self_check import frontend_check, self_check  # noqa: E402

MIN_OFFSET_CONFIDENCE = 0.5
MIN_LYRIC_COVERAGE = 0.85      # 原唱有在唱的時間，至少這麼多要有歌詞（lrc 版本不對時會很低）
IMPORT_PY = ROOT / ".venv-import" / "bin" / "python"


def separate(mp3: Path, workdir: Path) -> tuple[Path, Path]:
    """用 .venv-import 的 Demucs 分離 → (vocals.wav, no_vocals.wav)。"""
    subprocess.run([str(IMPORT_PY), "-m", "demucs", "--two-stems=vocals", "-o", str(workdir), str(mp3)], check=True)
    out = next(workdir.glob(f"*/{mp3.stem}"))
    return out / "vocals.wav", out / "no_vocals.wav"


def estimate_tuning_cents(y, sr: int) -> int:
    """整首錄音偏離標準音高（A4 = 440 Hz）幾 cent，用伴奏量（樂器音高穩定，比人聲準）。靜音 → 0。"""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    if y.ndim > 1:
        y = y.mean(axis=0) if y.shape[0] < y.shape[1] else y.mean(axis=1)
    if not np.any(np.abs(y) > 1e-6):
        return 0
    return int(round(100 * float(librosa.estimate_tuning(y=y, sr=sr))))


def to_traditional(text: str) -> str:
    """簡體 → 繁體（台灣用字，OpenCC s2tw）。OpenCC 只裝在 .venv-import，主要的 .venv 不受影響。"""
    code = "import sys; from opencc import OpenCC; sys.stdout.write(OpenCC('s2tw').convert(sys.stdin.read()))"
    r = subprocess.run([str(IMPORT_PY), "-c", code], input=text.encode("utf-8"), capture_output=True, check=True)
    return r.stdout.decode("utf-8")


def write_wav(src: Path, dst: Path) -> float:
    """任何格式 → wav（保留原取樣率、聲道），回傳秒數。"""
    import soundfile as sf

    try:
        y, sr = sf.read(src, always_2d=True)
    except RuntimeError:             # mp3 等 soundfile 讀不了的格式
        import librosa
        y, sr = librosa.load(src, sr=None, mono=False)
        y = y.T if y.ndim > 1 else y[:, None]
    sf.write(dst, y, sr)
    return len(y) / sr


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="匯入一首歌：人聲＋伴奏（或原曲）＋ lrc → data/songs/<id>/")
    ap.add_argument("inputs", nargs="+", help="[原曲 mp3] lrc")
    ap.add_argument("--vocals", type=Path)
    ap.add_argument("--accompaniment", type=Path)
    ap.add_argument("--id", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--songs-dir", type=Path, default=ROOT / "data" / "songs")
    ap.add_argument("--traditional", action="store_true", help="lrc 是簡體時轉成繁體（台灣用字）")
    ap.add_argument("--search-sec", type=float, default=30.0, help="lrc 和音檔的時間差最多幾秒")
    args = ap.parse_args(argv)

    import librosa

    lrc_path = Path(args.inputs[-1])
    out = args.songs_dir / args.id
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        if args.vocals and args.accompaniment:
            vocals, accomp = args.vocals, args.accompaniment
        elif len(args.inputs) == 2:
            print("分離人聲（Demucs）…", flush=True)
            vocals, accomp = separate(Path(args.inputs[0]), Path(tmp))
        else:
            ap.error("要給 --vocals 和 --accompaniment，或給原曲 mp3")
        write_wav(Path(vocals), out / "vocals.wav")
        duration = write_wav(Path(accomp), out / "accompaniment.wav")

    ya, sra = librosa.load(out / "accompaniment.wav", sr=22050, mono=True)
    tuning = estimate_tuning_cents(ya, sra)
    print(f"整首 tuning {tuning:+d} cent", flush=True)

    print("偵測原唱音高…", flush=True)
    y, sr = librosa.load(out / "vocals.wav", sr=None, mono=True)
    times, midi = vocal_pitch(y, sr)
    midi = midi - tuning / 100.0   # 換到標準音高的格子上再切音符（評分時使用者的音高也會扣同樣的量）
    notes, check_rep = self_check(make_notes(times, midi), times, midi)

    print("對齊歌詞…", flush=True)
    lrc_text = lrc_path.read_text(encoding="utf-8-sig")
    if args.traditional:
        lrc_text = to_traditional(lrc_text)
    lines = parse_lrc(lrc_text)
    offset, conf = estimate_offset(lines, times, midi, search_sec=args.search_sec)
    onsets = librosa.onset.onset_detect(y=y, sr=sr, units="time", backtrack=True)   # 每個字開頭的起音點
    notes, timing_lines, lyric_rep = align_lyrics(lines, notes, times, midi, offset=offset, onsets=onsets)
    lyric_rep["offset_confidence"] = conf

    print("用前端的偵測器（pitchy）重判一次…", flush=True)
    from experiments.pitch_benchmark import detect_pitchy
    from scoring.pitch_utils import HOP_SEC, hz_to_midi
    f0_front = detect_pitchy(y, sr)
    front_rep = frontend_check(notes, np.arange(len(f0_front)) * HOP_SEC, hz_to_midi(f0_front) - tuning / 100.0,
                               times, midi)

    # 原唱的顫音量（表現力改成「和原唱比」，見 offline/ref_expression.py）
    from offline.ref_expression import ref_expression_from_f0
    song = {"title": args.title, "bpm": None, "duration": round(duration, 3),
            "accompaniment": "accompaniment.wav", "tuning_cents": tuning,
            "ref_expression": ref_expression_from_f0(f0_front), "notes": notes}
    (out / "song.json").write_text(json.dumps(song, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "lyrics_timing.json").write_text(
        json.dumps({"title": args.title, "lines": timing_lines}, ensure_ascii=False, indent=1), encoding="utf-8")

    reasons = []
    if not check_rep["passed"]:
        reasons.append(f"原唱自我檢查（簡單 {check_rep['easy_hit_rate']:.1%}、困難 {check_rep['hard_hit_rate']:.1%}、"
                       f"八度錯 {check_rep['octave_errors']}）")
    if conf < MIN_OFFSET_CONFIDENCE:
        reasons.append(f"歌詞偏移信心低（{conf:.2f}，偏移 {offset:+.2f} s）")
    if lyric_rep["lyric_coverage"] < MIN_LYRIC_COVERAGE:
        reasons.append(f"歌詞只蓋到 {lyric_rep['lyric_coverage']:.0%} 的原唱（lrc 可能是別的版本，少了段落）")
    report = {"passed": not reasons, "reasons": reasons, "notes": len(notes),
              "self_check": check_rep, "frontend_check": front_rep, "lyrics": lyric_rep}
    (out / "import_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(notes)} 個音符；簡單 {check_rep['easy_hit_rate']:.1%}、困難 {check_rep['hard_hit_rate']:.1%}；"
          f"歌詞偏移 {offset:+.2f} s（信心 {conf:.2f}），歌詞覆蓋 {lyric_rep['lyric_coverage']:.0%}，低信心行 {lyric_rep['low_confidence_lines']}")
    print(f"前端偵測器（pitchy）：簡單 {front_rep['easy_hit_rate']:.1%}、困難 {front_rep['hard_hit_rate']:.1%}、"
          f"未判定 {front_rep['unjudged']}/{front_rep['notes']}、和 pYIN 差 >100 cent 的音符 {len(front_rep['detector_disagree'])}"
          "（只回報：分離人聲比真人麥克風髒，不代表音符錯）")
    print("通過" if not reasons else "未通過：" + "；".join(reasons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
