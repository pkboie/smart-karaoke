"""前後端一致性（W3，#6）：同一個音檔當成麥克風唱進前端，比較「前端即時判定」和「後端判分」。

問題：使用者唱的時候，畫面上音符變綠／變紅（前端 note-judge.js），
     唱完後端算出的逐音符誤差和命中率（scoring/features.py → scorer.py），兩邊說的是同一件事嗎？

流程：
  1. prepare：把 vocals.wav 前 N 秒轉成 48 kHz，並用 librosa 變調做出 +50、+100 cent 等版本（命中／沒命中都要有）
  2. replay ：每個音檔 × 每個難度，用 experiments/frontend_replay.mjs 在 headless Chrome 唱一次，
              在 finish() 讀出前端判定與 trace（需要先開後端：.venv/bin/uvicorn backend.app:app --port 8000）
  3. analyze：同一份 trace 送進後端的 extract_features() → per_note，逐音符和前端比對

用法：
  .venv/bin/python experiments/frontend_consistency.py --song song6 --seconds 60
  .venv/bin/python experiments/frontend_consistency.py --skip-replay     # 只重跑分析
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features  # noqa: E402
from scoring.pitch_utils import fold_cents  # noqa: E402
from scoring.scorer import score  # noqa: E402

WORK = ROOT / "data" / "replay"          # 音檔和每次重播的 JSON（.gitignore，不進 repo）
SR = 48000

# 和 frontend/note-judge.js 相同的常數
MIN_COVERAGE = 0.3


# ---------- 1. 準備音檔 ----------

def prepare(song: str, seconds: float, cents_list: list[int]) -> list[Path]:
    import librosa
    import soundfile as sf

    y, _ = librosa.load(ROOT / "data" / "songs" / song / "vocals.wav", sr=SR, duration=seconds + 2)
    WORK.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in cents_list:
        p = WORK / f"{song}_{c:+d}c.wav"
        if not p.exists():
            yy = y if c == 0 else librosa.effects.pitch_shift(y, sr=SR, n_steps=c / 100)
            sf.write(p, yy, SR, subtype="PCM_16")
        paths.append(p)
    return paths


# ---------- 2. 前端重播 ----------

def replay(wav: Path, song: str, tolerance: int, seconds: float) -> Path:
    out = wav.with_name(f"{wav.stem}_tol{tolerance}.json")
    subprocess.run(["node", str(ROOT / "experiments" / "frontend_replay.mjs"), "--wav", str(wav),
                    "--song", song, "--tolerance", str(tolerance), "--stop", str(seconds),
                    "--out", str(out)], check=True)
    return out


# ---------- 3. 分析 ----------

def front_judge(midis: list[float], target: int, tolerance: int, expected_frames: float):
    """frontend/note-judge.js 的 judgeNote() 照抄成 Python：先每格折八度、再取中位數，|中位數| < tolerance 算命中。"""
    if len(midis) == 0 or len(midis) < MIN_COVERAGE * expected_frames:
        return None
    cents = np.median(fold_cents(np.asarray(midis) - target))
    return {"centError": float(cents), "hit": bool(abs(cents) < tolerance)}


def label(r) -> str:
    """前端結果 → hit / miss / unjudged / pending"""
    if r == "pending":
        return "pending"
    if r is None:
        return "unjudged"
    return "hit" if r["hit"] else "miss"


def analyze(run_json: Path, song_name: str) -> tuple[pd.DataFrame, dict]:
    run = json.loads(run_json.read_text())
    song = json.loads((ROOT / "data" / "songs" / song_name / "song.json").read_text(encoding="utf-8"))
    tol = run["tolerance"]
    strict = tol == 50

    # 後端：和 backend/app.py 一樣（offset_ms=0、完整 song.json）
    feats = extract_features(song, run["frames"], offset_ms=0.0)
    scores = score(feats, strict=strict)

    rows = []
    for i, (note, live, midis, back) in enumerate(zip(song["notes"], run["results"], run["replayMidis"], feats["per_note"])):
        if note["end"] > run["stopSec"] - 0.5:     # 按下結束前還沒唱完的音符不比
            break
        # 唱完後收到的所有格子重新判一次 → 和即時判定不同，代表有格子在判定之後才送到
        final = front_judge(midis, note["midi"], tol, (note["end"] - note["start"]) / run["hopSec"])
        b_ok = back["abs_cent_error"] is not None and back["coverage"] >= MIN_COVERAGE
        rows.append({
            "index": i, "lyric": note.get("lyric", ""), "start": note["start"], "end": note["end"],
            "target_midi": note["midi"],
            "front_live": label(live),
            "front_final": label(final),
            "back": ("hit" if back["abs_cent_error"] < tol else "miss") if b_ok else "unjudged",
            "front_cents": None if not isinstance(live, dict) else round(live["centError"], 1),
            "back_cents": None if back["cent_error"] is None else round(back["cent_error"], 1),
            "back_abs_cents": None if back["abs_cent_error"] is None else round(back["abs_cent_error"], 1),
            "back_coverage": round(back["coverage"], 2),
            "front_frames": len(midis),
        })
    df = pd.DataFrame(rows)
    judged_f = df[df.front_live.isin(["hit", "miss"])]
    judged_b = df[df.back.isin(["hit", "miss"])]
    summary = {
        "run": run_json.stem, "tolerance": tol, "notes": len(df),
        "agree": round(float((df.front_live == df.back).mean()), 3),
        "front_hit_rate": round(float((judged_f.front_live == "hit").mean()), 3),
        "back_hit_rate": round(float((judged_b.back == "hit").mean()), 3),
        "front_unjudged": int((df.front_live == "unjudged").sum()),
        "back_unjudged": int((df.back == "unjudged").sum()),
        "live_ne_final": int((df.front_live != df.front_final).sum()),
        "back_offset_ms": round(feats["offset_sec"] * 1000),
        "back_pitch": scores["pitch"], "back_overall": scores["overall"],
    }
    return df, summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--song", default="song6")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--cents", type=int, nargs="+", default=[0, 50, 100], help="音檔變調幾 cent")
    ap.add_argument("--tolerances", type=int, nargs="+", default=[100, 50], help="前端難度：100 簡單、50 困難")
    ap.add_argument("--skip-replay", action="store_true", help="不重播，直接分析 data/replay/ 裡已有的 JSON")
    ap.add_argument("--out", type=Path, default=ROOT / "experiments" / "results" / "consistency_song6.csv")
    args = ap.parse_args()

    runs = []
    for wav in prepare(args.song, args.seconds, args.cents):
        for tol in args.tolerances:
            j = wav.with_name(f"{wav.stem}_tol{tol}.json")
            runs.append(j if args.skip_replay else replay(wav, args.song, tol, args.seconds))

    notes, summaries = [], []
    for j in runs:
        df, s = analyze(j, args.song)
        notes.append(df.assign(run=j.stem, tolerance=s["tolerance"]))
        summaries.append(s)
        print(f"\n== {j.stem}：前端 × 後端（列 = 前端即時、欄 = 後端）")
        print(pd.crosstab(df.front_live, df.back, margins=True))

    summary = pd.DataFrame(summaries)
    print("\n" + summary.to_string(index=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.out, index=False)
    pd.concat(notes).to_csv(args.out.with_name(args.out.stem + "_notes.csv"), index=False)
    print(f"→ {args.out}、{args.out.stem}_notes.csv")


if __name__ == "__main__":
    main()
