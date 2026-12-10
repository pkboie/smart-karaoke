"""量原唱的顫音量，寫進 song.json 的 `ref_expression`（#3）。

為什麼：表現力規則原本用固定門檻（顫音越多分數越高），但有些歌本來就不太需要顫音，
連原唱也只拿 47 分（weimong）、60 分（simple_love），現場每個人都會被提示「加一點顫音」。
有 `ref_expression` 的歌，scorer 改成「唱到跟原唱一樣多就滿分」；沒有的舊歌維持固定門檻。

量法和 demo 一致：用前端同一個偵測器 pitchy，取樣間隔也換成瀏覽器的 1024 樣本／48 kHz（約 21.3 ms）。

用法（song.json 旁邊要有 vocals.wav；只改 `ref_expression` 欄位，其他內容和格式不動）：
  python offline/ref_expression.py                 # data/songs/ 底下所有有 vocals.wav 的歌
  python offline/ref_expression.py weimong song6_full
offline/import_song.py 匯入新歌時會自動寫入，不用另外跑。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scoring.pitch_utils import HOP_SEC, hz_to_midi  # noqa: E402
from scoring.vibrato import extract_vibrato_features  # noqa: E402

BROWSER_HOP_SEC = 1024 / 48000   # frontend/main.js HOP_SAMPLES ÷ 常見麥克風取樣率


def ref_expression_from_f0(f0_hz: np.ndarray, hop_sec: float = HOP_SEC) -> dict:
    """由原唱的 f0（每 hop_sec 一筆，無聲 = NaN）算出 ref_expression。"""
    f0_hz = np.asarray(f0_hz, dtype=float)
    t_src = np.arange(len(f0_hz)) * hop_sec
    t = np.arange(0.0, t_src[-1] if len(t_src) else 0.0, BROWSER_HOP_SEC)
    idx = np.clip(np.round(t / hop_sec).astype(int), 0, max(len(f0_hz) - 1, 0))
    midi = hz_to_midi(f0_hz[idx]) if len(f0_hz) else np.array([])
    frames = [{"t": float(a), "midi": None if not np.isfinite(m) else float(m),
               "voiced": bool(np.isfinite(m))} for a, m in zip(t, midi)]
    v = extract_vibrato_features(frames, resample=True)
    return {
        "vibrato_band_energy": round(float(v["vibrato_band_energy"]), 4),
        "vibrato_band_rms_cents": round(float(v["vibrato_band_rms_cents"]), 2),
        "detector": "pitchy",
        "hop_sec": round(BROWSER_HOP_SEC, 5),
    }


def with_ref_expression(song: dict, ref: dict) -> dict:
    """回傳加上 ref_expression 的 song（放在 notes 前面，notes 維持最後一個欄位）。"""
    out = {k: v for k, v in song.items() if k not in ("ref_expression", "notes")}
    out["ref_expression"] = ref
    if "notes" in song:
        out["notes"] = song["notes"]
    return out


def update_song(song_dir: Path) -> dict:
    import librosa
    from experiments.pitch_benchmark import detect_pitchy

    path = song_dir / "song.json"
    text = path.read_text(encoding="utf-8")
    song = json.loads(text)
    y, sr = librosa.load(song_dir / "vocals.wav", sr=None, mono=True)
    ref = ref_expression_from_f0(detect_pitchy(y, sr))
    # 保留原本的縮排（import_song 用 1 格、手動做的歌用 2 格）
    second = text.splitlines()[1] if len(text.splitlines()) > 1 else ""
    indent = len(second) - len(second.lstrip(" ")) or 1
    tail = "\n" if text.endswith("\n") else ""
    path.write_text(json.dumps(with_ref_expression(song, ref), ensure_ascii=False, indent=indent) + tail,
                    encoding="utf-8")
    return ref


def main():
    songs_dir = ROOT / "data" / "songs"
    names = sys.argv[1:] or sorted(p.name for p in songs_dir.iterdir()
                                   if (p / "vocals.wav").exists() and (p / "song.json").exists())
    for name in names:
        d = songs_dir / name
        if not (d / "vocals.wav").exists():
            print(f"{name}：沒有 vocals.wav，略過（評分維持固定門檻）")
            continue
        ref = update_song(d)
        print(f"{name}：vibrato_band_energy {ref['vibrato_band_energy']:.3f}、"
              f"vibrato_band_rms_cents {ref['vibrato_band_rms_cents']:.1f}", flush=True)


if __name__ == "__main__":
    main()
