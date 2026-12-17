"""每段 × 每個 SNR 跑一次不套門檻的 pitchy，取樣到 MIR-1K 標註時間。

混音方式與 extract.py 相同。輸出 data/voicing/pitchy_raw.npz（clip, snr, frame, hz, clarity, rms）。
用法：python experiments/voicing/pitchy_frames.py [n_clips|all] [workers]
"""
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MIR = ROOT / "data" / "datasets" / "mir1k" / "MIR-1K"
DATA = ROOT / "data" / "voicing"
SNRS = [None, 20, 10, 5, 0]
SR_OUT = 48000      # 同 E1：前端視窗 2048 樣本 @48 kHz ≈ 43 ms


def run(wav):
    import librosa
    y, sr = sf.read(wav, dtype="float32")
    acc, voc = y[:, 0], y[:, 1]
    pv = np.loadtxt(MIR / "PitchLabel" / f"{wav.stem}.pv", ndmin=1)
    times = 0.02 + np.arange(len(pv)) * 0.02
    out = []
    for snr in SNRS:
        if snr is None:
            x = voc
        else:
            g = np.sqrt(np.mean(voc ** 2) / (np.mean(acc ** 2) * 10 ** (snr / 10) + 1e-12))
            x = voc + g * acc
        x48 = librosa.resample(x, orig_sr=sr, target_sr=SR_OUT).astype("<f4")
        r = subprocess.run(["node", str(HERE / "pitchy_raw.mjs"), str(SR_OUT)], input=x48.tobytes(),
                           capture_output=True, check=True)
        res = json.loads(r.stdout)
        k = np.clip(np.round(times / res["hop_sec"]).astype(int), 0, len(res["hz"]) - 1)
        out.append((-99 if snr is None else snr, np.array(res["hz"])[k], np.array(res["clarity"])[k],
                    np.array(res["rms"])[k]))
    return wav.stem, out


def main():
    n = sys.argv[1] if len(sys.argv) > 1 else "all"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    wavs = sorted((MIR / "Wavfile").glob("*.wav"))
    if n != "all":   # 和 features.py 相同的抽法，兩邊的格子才對得上
        wavs = sorted(np.random.default_rng(0).choice(wavs, int(n), replace=False))
    t0 = time.time()
    cols = {k: [] for k in ["clip", "snr", "frame", "hz", "clarity", "rms"]}
    with Pool(workers) as pool:
        for i, (stem, out) in enumerate(pool.imap_unordered(run, wavs, chunksize=2)):
            for snr, hz, cl, rms in out:
                cols["clip"].append(np.full(len(hz), stem))
                cols["snr"].append(np.full(len(hz), snr, np.int8))
                cols["frame"].append(np.arange(len(hz), dtype=np.int32))
                cols["hz"].append(hz.astype(np.float32))
                cols["clarity"].append(cl.astype(np.float32))
                cols["rms"].append(rms.astype(np.float32))
            if (i + 1) % 100 == 0:
                print(f"{i + 1}/{len(wavs)} {time.time() - t0:.0f}s", flush=True)
    DATA.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(DATA / "pitchy_raw.npz", **{k: np.concatenate(v) for k, v in cols.items()})
    print(f"done {len(wavs)} clips {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
