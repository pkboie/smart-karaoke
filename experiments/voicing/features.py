"""MIR-1K 逐格特徵抽取（voicing detector 原型）。

每一格（對齊 .pv 標註：20 ms 一格，第一格在 20 ms）算：
  rms_db, rms_rel_db（相對整段最大）、zcr、spectral flatness / centroid / rolloff、
  nsdf_clarity（≈ pitchy 的 clarity）、yin_aperiodicity（CMND 最小值）、best_lag
標籤：.pv > 0 → 有聲（1）。
每段在 clean、20、10、5、0 dB SNR 各算一次。

用法：python experiments/voicing/features.py all data/voicing/feats_all.npz [workers]
"""
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import soundfile as sf

from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]
DATA = ROOT / "data" / "voicing"          # 中間產物（npz，不進 git）
OUT = ROOT / "experiments" / "results" / "voicing"
MIR = ROOT / "data" / "datasets" / "mir1k" / "MIR-1K"
HOP, FIRST = 0.02, 0.02
N = 1024                      # 64 ms @ 16 kHz，至少 2 個週期 @ 60 Hz 以上
LAG_MIN, LAG_MAX = 16, 267    # 1000 Hz ~ 60 Hz
SNRS = [None, 20, 10, 5, 0]
FEATS = ["rms_db", "rms_rel_db", "zcr", "flatness", "centroid", "rolloff",
         "clarity", "aperiodicity", "lag"]


def frame_matrix(x, centers):
    pad = N // 2
    xp = np.pad(x, (pad, pad + N))
    idx = centers[:, None] + np.arange(N)[None, :]   # center c → xp[c : c+N]
    return xp[idx]


def frame_feats(fr, sr):
    """fr: (n_frames, N) → (n_frames, len(FEATS))"""
    eps = 1e-10
    e = np.sum(fr ** 2, axis=1)
    rms = np.sqrt(e / N)
    rms_db = 20 * np.log10(rms + eps)
    zcr = np.mean(np.abs(np.diff(np.signbit(fr).astype(np.int8), axis=1)), axis=1)

    win = np.hanning(N)
    mag = np.abs(np.fft.rfft(fr * win, axis=1)) + eps
    freqs = np.fft.rfftfreq(N, 1 / sr)
    flat = np.exp(np.mean(np.log(mag), axis=1)) / np.mean(mag, axis=1)
    p = mag ** 2
    ps = p.sum(axis=1)
    centroid = (p @ freqs) / ps / (sr / 2)
    cum = np.cumsum(p, axis=1)
    rolloff = np.argmax(cum >= 0.85 * ps[:, None], axis=1) / p.shape[1]

    # 自相關 r(τ)（FFT，零填充避免環繞）
    F = np.fft.rfft(fr, n=2 * N, axis=1)
    r = np.fft.irfft(np.abs(F) ** 2, axis=1)[:, :LAG_MAX + 1]
    # m(τ) = Σ_{j<N-τ} x_j² + x_{j+τ}²
    c = np.cumsum(fr ** 2, axis=1)
    taus = np.arange(LAG_MAX + 1)
    head = c[:, N - 1 - taus]                                    # Σ_{j=0}^{N-1-τ} x_j²
    tail = c[:, -1][:, None] - np.where(taus > 0, c[:, np.maximum(taus - 1, 0)], 0)
    m = head + tail
    nsdf = 2 * r / (m + eps)
    clarity = nsdf[:, LAG_MIN:].max(axis=1)
    lag = (np.argmax(nsdf[:, LAG_MIN:], axis=1) + LAG_MIN) / LAG_MAX
    # YIN：d(τ) = m(τ) − 2 r(τ)，CMND
    d = np.maximum(m - 2 * r, 0)
    cs = np.cumsum(d[:, 1:], axis=1)
    cmnd = d[:, 1:] * taus[1:] / (cs + eps)
    aper = cmnd[:, LAG_MIN - 1:].min(axis=1)

    out = np.stack([rms_db, np.zeros_like(rms_db), zcr, flat, centroid, rolloff,
                    clarity, aper, lag], axis=1)
    out[:, 1] = rms_db - rms_db.max()
    return out.astype(np.float32)


def one_clip(wav):
    y, sr = sf.read(wav, dtype="float32")          # (n, 2)：左伴奏、右人聲
    acc, voc = y[:, 0], y[:, 1]
    pv = np.loadtxt(MIR / "PitchLabel" / f"{wav.stem}.pv", ndmin=1)
    centers = np.round((FIRST + np.arange(len(pv)) * HOP) * sr).astype(int)
    label = (pv > 0).astype(np.int8)
    rows = []
    for snr in SNRS:
        if snr is None:
            x = voc
        else:
            g = np.sqrt(np.mean(voc ** 2) / (np.mean(acc ** 2) * 10 ** (snr / 10) + 1e-12))
            x = voc + g * acc
        rows.append((snr, frame_feats(frame_matrix(x, centers), sr)))
    return wav.stem, label, rows


def main():
    n = sys.argv[1]
    out = Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    wavs = sorted((MIR / "Wavfile").glob("*.wav"))
    if n != "all":
        rng = np.random.default_rng(0)
        wavs = sorted(rng.choice(wavs, int(n), replace=False))
    t0 = time.time()
    X, y, snr_col, clip_col, singer_col, frame_col = [], [], [], [], [], []
    with Pool(workers) as pool:
        for stem, label, rows in pool.imap_unordered(one_clip, wavs, chunksize=4):
            for snr, f in rows:
                X.append(f)
                y.append(label)
                snr_col.append(np.full(len(label), -99 if snr is None else snr, np.int8))
                clip_col.append(np.full(len(label), stem, dtype=object))
                singer_col.append(np.full(len(label), stem.split("_")[0], dtype=object))
                frame_col.append(np.arange(len(label), dtype=np.int32))
    X = np.concatenate(X)
    np.savez_compressed(out, X=X, y=np.concatenate(y), snr=np.concatenate(snr_col),
                        clip=np.concatenate(clip_col).astype(str),
                        singer=np.concatenate(singer_col).astype(str),
                        frame=np.concatenate(frame_col), feats=np.array(FEATS))
    print(f"{len(wavs)} clips, {len(X)} frame-rows, {time.time() - t0:.1f} s -> {out}")


if __name__ == "__main__":
    main()
