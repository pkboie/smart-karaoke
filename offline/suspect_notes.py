"""可疑音符清單：人工校正 demo 歌之前，先挑出「最可能是假音符」的地方給人聽（#6）。

可疑音符 = 有音符、但原唱幾乎沒聲音的地方。多半是 Demucs 分離出來的人聲裡，殘留的伴奏或和聲
被 pYIN 抓成音高，變成一個「原唱其實沒唱」的音符。真人唱的時候這些音符一定判不到 → 拉低分數。

每個音符算三種證據：
  rel_db      ：音符範圍內人聲的音量（dB）減掉「整首所有音符音量的中位數」。越負 = 越小聲
  unjudged    ：前端偵測器（pitchy）在分離人聲上判不到這個音符（有聲格子 < 30%）
  disagree    ：pitchy 和 pYIN 在這個音符差 > 100 cent（可能是和聲、伴奏殘留，或滑音）

輸出（data/replay/ 已在 .gitignore，不會進 git）：
  data/replay/review/<id>/suspects.csv   ：每個音符一列，可疑的排前面
  data/replay/review/<id>/clips/         ：每個可疑音符兩段 wav（前後各多 1 秒）
      <index>_<秒>_vocals.wav ：分離人聲  → 聽「人聲裡到底有沒有人在唱」
      <index>_<秒>_mix.wav    ：人聲 + 伴奏（≈ 原曲）→ 聽「這個音是不是伴奏的樂器」

用法：
  .venv/bin/python offline/suspect_notes.py song6_full
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from offline.self_check import EASY, judge_all  # noqa: E402
from scoring.pitch_utils import HOP_SEC, hz_to_midi  # noqa: E402

CLIP_PAD_SEC = 1.0
DISAGREE_CENTS = 100


def suspect_level(rel_db: float, unjudged: bool, disagree: bool) -> str:
    """一個音符有多可疑 → "HIGH"、"MEDIUM"、"LOW" 或 ""（不可疑）。

    rel_db：這個音符的人聲音量 − 整首音符音量中位數（dB）。0 = 普通音量，−20 = 小聲 10 倍。
    unjudged：pitchy 在分離人聲上判不到。
    disagree：pitchy 和 pYIN 差 > 100 cent。

    規則：兩種證據都指向「沒人在唱」→ HIGH；只有一種強證據 → MEDIUM；只是偏小聲 → LOW。
    """
    if rel_db <= -20 or (unjudged and rel_db <= -15):
        return "HIGH"     # 幾乎沒聲音，或小聲到連前端偵測器都判不到 → 最可能是假音符
    if unjudged or disagree or rel_db <= -15:
        return "MEDIUM"   # 單一證據：可能是假音符，也可能只是唱得輕／滑音
    if rel_db <= -10:
        return "LOW"      # 偏小聲但偵測器都抓得到 → 多半是真的，有空再聽
    return ""


def note_db(y: np.ndarray, sr: int, start: float, end: float) -> float:
    """音符範圍內的 RMS 音量（dBFS）。"""
    seg = y[int(start * sr):max(int(end * sr), int(start * sr) + 1)]
    rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2))) if len(seg) else 0.0
    return 20 * np.log10(rms + 1e-9)


def main(argv: list[str] | None = None) -> int:
    import librosa
    import soundfile as sf

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("song_id")
    ap.add_argument("--no-clips", action="store_true", help="只產生 CSV，不剪音檔")
    args = ap.parse_args(argv)

    song_dir = ROOT / "data" / "songs" / args.song_id
    song = json.loads((song_dir / "song.json").read_text(encoding="utf-8"))
    notes = song["notes"]
    tuning = song.get("tuning_cents", 0)

    voc, sr = sf.read(song_dir / "vocals.wav", dtype="float32", always_2d=True)
    voc = voc.mean(axis=1)
    acc, sr_acc = sf.read(song_dir / "accompaniment.wav", dtype="float32", always_2d=True)
    acc = acc.mean(axis=1)
    if sr_acc != sr:
        acc = librosa.resample(acc, orig_sr=sr_acc, target_sr=sr)
    n = min(len(voc), len(acc))
    mix = voc[:n] + acc[:n]

    # 1. 音量
    dbs = np.array([note_db(voc, sr, x["start"], x["end"]) for x in notes])
    rel = dbs - np.median(dbs)

    # 2. 前端偵測器（pitchy）重判 + 和 pYIN 比
    print("跑 pitchy（約 10 秒）…", flush=True)
    from experiments.pitch_benchmark import detect_pitchy
    from offline.import_pitch import vocal_pitch
    f0 = detect_pitchy(voc, sr)
    front = judge_all(notes, np.arange(len(f0)) * HOP_SEC, hz_to_midi(f0) - tuning / 100.0, EASY)
    print("跑 pYIN（約 1 分鐘）…", flush=True)
    t_ref, m_ref = vocal_pitch(voc, sr)
    ref = judge_all(notes, t_ref, m_ref - tuning / 100.0, EASY)

    rows = []
    for i, (x, r, a, b) in enumerate(zip(notes, rel, front, ref)):
        unjudged = a is None
        disagree = bool(a and b and abs(a["centError"] - b["centError"]) > DISAGREE_CENTS)
        rows.append({
            "index": i, "start": x["start"], "end": x["end"], "dur": round(x["end"] - x["start"], 2),
            "midi": x["midi"], "lyric": x.get("lyric", ""),
            "rel_db": round(float(r), 1), "unjudged": int(unjudged), "disagree": int(disagree),
            "pitchy_cents": "" if a is None else round(a["centError"]),
            "pyin_cents": "" if b is None else round(b["centError"]),
            "level": suspect_level(float(r), unjudged, disagree),
            # 音符在剪出來的片段裡的位置（片段前面多剪了 CLIP_PAD_SEC 秒）
            "clip_note_sec": f"{CLIP_PAD_SEC:.2f}-{CLIP_PAD_SEC + x['end'] - x['start']:.2f}",
            "decision": "",   # 人工填：keep / delete / fix
            "comment": "",
        })

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "": 3}
    rows.sort(key=lambda row: (order[row["level"]], row["rel_db"]))

    out = ROOT / "data" / "replay" / "review" / args.song_id
    (out / "clips").mkdir(parents=True, exist_ok=True)

    # 重跑時保留已經填好的 decision、comment（用 start 對應，index 可能因為改過音符而變）
    old_csv = out / "suspects.csv"
    if old_csv.exists():
        with open(old_csv, encoding="utf-8-sig") as f:
            filled = {float(r["start"]): r for r in csv.DictReader(f) if r.get("decision")}
        for row in rows:
            if row["start"] in filled:
                row["decision"] = filled[row["start"]]["decision"]
                row["comment"] = filled[row["start"]].get("comment", "")
    with open(out / "suspects.csv", "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig：Excel 開中文不會亂碼
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    sus = [row for row in rows if row["level"]]
    if not args.no_clips:
        for row in sus:
            a = max(0, int((row["start"] - CLIP_PAD_SEC) * sr))
            b = min(n, int((row["end"] + CLIP_PAD_SEC) * sr))
            stem = f"{row['index']:03d}_{row['start']:.2f}s"
            sf.write(out / "clips" / f"{stem}_vocals.wav", voc[a:b], sr)
            sf.write(out / "clips" / f"{stem}_mix.wav", np.clip(mix[a:b], -1, 1), sr)

    counts = {lv: sum(row["level"] == lv for row in rows) for lv in ("HIGH", "MEDIUM", "LOW")}
    print(f"{len(notes)} 個音符；音量中位數 {np.median(dbs):.1f} dBFS；可疑 {counts}")
    print(f"清單：{out / 'suspects.csv'}")
    if not args.no_clips:
        print(f"音檔：{out / 'clips'}（{len(sus)} 個音符 × 2 段）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
