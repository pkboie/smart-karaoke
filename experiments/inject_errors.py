"""錯誤注入（W3，PROJECT_PLAN 第 9 節）：真人歌聲 + 已知大小的錯誤 → 後端各面向分數。

想回答的問題：注入某一種錯誤時，是不是「只有對應的面向扣分」？
  例：整段升 50 cent → 音準該掉，節奏不該掉。

兩個層級分開報（#5 的建議）：
  trace：偵測一次音高，直接改 (times, midi) 數字 → 只檢查評分邏輯
  audio：先把音檔變調，再用前端同一個偵測器（pitchy）重新偵測 → 包含偵測器誤差

用法：
  .venv/bin/python experiments/inject_errors.py --song song6 --seconds 60
  .venv/bin/python experiments/inject_errors.py --song song6 --level audio
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features  # noqa: E402
from scoring.pitch_utils import HOP_SEC, detect_pitch, hz_to_midi  # noqa: E402
from scoring.scorer import score  # noqa: E402

SR = 22050
ASPECTS = ["overall", "pitch", "rhythm", "contour", "expression"]


# ---------- 資料 ----------

def load_song(name: str, seconds: float):
    """讀 song.json 和 vocals.wav，只留前 seconds 秒（音符要整個落在範圍內）。"""
    import librosa

    song_dir = ROOT / "data" / "songs" / name
    song = json.loads((song_dir / "song.json").read_text(encoding="utf-8"))
    notes = [n for n in song["notes"] if n["end"] <= seconds]
    song = {**song, "duration": float(seconds), "notes": notes}
    # 多讀 2 秒：延後注入時，最後一個音符的尾巴才不會被切掉
    y, _ = librosa.load(song_dir / "vocals.wav", sr=SR, duration=seconds + 2)
    return song, y


def to_frames(times, midi, rms):
    """轉成前端送給後端的 trace 格式（和 tests/simulate_singing.py 一樣）。"""
    return [{"t": float(t), "midi": None if np.isnan(m) else float(m),
             "voiced": bool(not np.isnan(m)), "rms": float(r)}
            for t, m, r in zip(times, midi, rms)]


def run_score(song, times, midi, rms) -> dict:
    s = score(extract_features(song, to_frames(times, midi, rms)))
    return {k: s[k] for k in ASPECTS}


# ---------- 注入：trace 層級 ----------
# 約定：每個函式都回傳「新的」陣列，不能改到傳進來的原陣列
#      （同一份 baseline 要給所有條件重複使用）。

def shift_all(midi: np.ndarray, cents: float) -> np.ndarray:
    """整段音高偏移：每一格都加 cents。無聲格是 NaN，加完仍是 NaN。"""
    return midi + cents / 100


def delay_all(times: np.ndarray, ms: float) -> np.ndarray:
    """固定時間偏移：整段延後 ms 毫秒。"""
    return times + ms / 1000


def detune_notes(times: np.ndarray, midi: np.ndarray, notes: list[dict],
                 frac: float, cents: float, rng: np.random.Generator) -> np.ndarray:
    """局部唱偏：隨機挑 frac 比例的參考音符，只把落在那些音符時間內的格子加 cents。

    times : 每一格的時間（秒），長度 N
    midi  : 每一格的音高（小數 MIDI，無聲 = NaN），長度 N
    notes : song["notes"]，每個是 {"start": 秒, "end": 秒, "midi": 整數, ...}
    frac  : 要唱偏的音符比例，例如 0.25
    cents : 偏多少，例如 +100
    rng   : np.random.default_rng(seed)，用它挑音符 → 同一個 seed 每次挑一樣

    回傳：新的 midi 陣列（長度 N）
    """
    out = midi.copy()                                  # 不改到 baseline
    k = int(round(frac * len(notes)))                  # 117 × 0.25 = 29.25 → 29 個
    for i in rng.choice(len(notes), size=k, replace=False):   # 不重複地挑 k 個音符
        n = notes[i]
        inside = (times >= n["start"]) & (times < n["end"])   # 用 < end：相鄰音符共用邊界時不會重複加
        out[inside] += cents / 100                     # NaN + 1 仍是 NaN，無聲格不受影響
    return out


def delay_after(times: np.ndarray, split_sec: float, ms: float) -> np.ndarray:
    """局部拖拍：split_sec 之後的格子延後 ms 毫秒，前半段不動。

    效果：split_sec 那裡出現 ms 長的空白，之後每個音都晚 ms 進來。
    和 delay_all 不同，前後兩段的延遲不一樣 → 全域時間對齊只能補一個常數，補不掉。
    """
    out = times.copy()
    out[times >= split_sec] += ms / 1000
    return out


def scramble_segments(midi: np.ndarray, frac: float, rng: np.random.Generator,
                      seg_frames: int = 25) -> np.ndarray:
    """部分段落亂唱：每 seg_frames 格（25 格 = 250 ms）一段，挑 frac 比例的段落，
    整段加上一個隨機的 ±1～±5 半音（不含 0，確保挑到的段落真的唱錯）。"""
    out = midi.copy()
    n_seg = int(np.ceil(len(midi) / seg_frames))       # 最後一段可能不滿 25 格
    k = int(round(frac * n_seg))
    for s in rng.choice(n_seg, size=k, replace=False):
        step = rng.integers(1, 6) * rng.choice([-1, 1])     # ±1..±5
        out[s * seg_frames:(s + 1) * seg_frames] += step   # 切片超過尾端時 numpy 會自動截斷
    return out


def trace_conditions(times, midi, notes, seconds, seed):
    """產生 (條件名稱, 大小, times, midi)。每個條件用自己的 rng，加減條件不會影響別的條件挑到什麼。"""
    def rng():
        return np.random.default_rng(seed)

    yield "baseline", 0, lambda: (times, midi)
    for c in [-100, -50, -25, 25, 50, 100, 200]:
        yield "shift_all", c, lambda c=c: (times, shift_all(midi, c))
    for c in [-100, 100]:
        yield "detune_25pct", c, lambda c=c: (times, detune_notes(times, midi, notes, 0.25, c, rng()))
    for d in [100, 200, 350, 500]:
        yield "delay_all", d, lambda d=d: (delay_all(times, d), midi)
    for d in [100, 200, 350]:
        yield "delay_2nd_half", d, lambda d=d: (delay_after(times, seconds / 2, d), midi)
    for p in [20, 50]:
        yield "scramble", p, lambda p=p: (times, scramble_segments(midi, p / 100, rng()))


# ---------- 主程式 ----------

def run_trace(song, y, args):
    times, f0, _, rms = detect_pitch(y, SR, method=args.detector)
    midi = hz_to_midi(f0)
    rows = []
    for cond, size, make in trace_conditions(times, midi, song["notes"], args.seconds, args.seed):
        try:
            t, m = make()
        except NotImplementedError:
            print(f"  {cond:<15}{size:>5}  （尚未實作，跳過）")
            continue
        rows.append({"condition": cond, "size": size, **run_score(song, t, m, rms)})
    return rows


def run_audio(song, y, args):
    """音訊層級：librosa 變調 → pitchy 偵測（前端同一個偵測器）→ 評分。只做整段音高偏移。"""
    import librosa
    from experiments.pitch_benchmark import detect_pitchy

    hop = int(SR * HOP_SEC)
    rows = []
    for c in [0, -100, -50, -25, 25, 50, 100]:
        yy = y if c == 0 else librosa.effects.pitch_shift(y, sr=SR, n_steps=c / 100)
        f0 = detect_pitchy(yy, SR)
        times = np.arange(len(f0)) * HOP_SEC
        rms = np.resize(librosa.feature.rms(y=yy, frame_length=2048, hop_length=hop)[0], len(f0))
        rows.append({"condition": "baseline" if c == 0 else "shift_all", "size": c,
                     **run_score(song, times, hz_to_midi(f0), rms)})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--song", default="song6")
    ap.add_argument("--seconds", type=float, default=60.0, help="只用前幾秒（song6 人工校正到約 60 s）")
    ap.add_argument("--level", choices=["trace", "audio"], default="trace")
    ap.add_argument("--detector", default="yin", help="trace 層級用的偵測器（和 simulate_singing 一樣預設 yin）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, default=None, help="CSV 路徑；不給就只印出來")
    args = ap.parse_args()

    song, y = load_song(args.song, args.seconds)
    print(f"{args.song} 前 {args.seconds:g} 秒：{len(song['notes'])} 個音符，層級 {args.level}")
    rows = run_trace(song, y, args) if args.level == "trace" else run_audio(song, y, args)

    df = pd.DataFrame(rows)
    df.insert(0, "level", args.level)
    df.insert(0, "song", args.song)
    base = df[df.condition == "baseline"].iloc[0]
    for k in ASPECTS:  # 和沒注入時比，扣了幾分（負數 = 扣分）
        df[f"d_{k}"] = df[k] - base[k]
    print(df[["condition", "size", *ASPECTS, "d_pitch", "d_rhythm"]].to_string(index=False))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(args.out, index=False)
        print(f"→ {args.out}")


if __name__ == "__main__":
    main()
