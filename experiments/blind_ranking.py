"""組員盲測：系統分數和「人耳」排序一不一致（#3）。

驗證 demo 情境（瀏覽器 + 真人）的規則式評分。Acapella 人評只能驗證離線特徵，
這裡改用我們自己錄的 trace + 音檔，請組員在不知道分數的情況下打分，再算 Spearman ρ。

步驟：
  1. 準備清單 manifest.csv（兩欄：trace,audio），每列一段演唱：
       trace = data/traces/ 裡的 trace JSON；audio = 同一次演唱的錄音檔
  2. 產生盲測包（音檔改名成 A、B、C…並打亂順序；答案另存，評分者不要打開）：
       python experiments/blind_ranking.py prepare manifest.csv --out data/replay/blind/
     → data/replay/blind/ 底下：audio/A.wav …、sheet.csv（給評分者填）、key.csv（答案）；此資料夾不進 git
  3. 每位評分者複製一份 sheet.csv，各面向填 1–10 分（整數即可，可同分）：
       data/replay/blind/sheet_ed.csv、sheet_powerlun.csv …
  4. 分析：
       python experiments/blind_ranking.py analyze data/replay/blind/
     → 每位評分者 vs. 系統的 Spearman ρ、評分者之間的一致性（平均兩兩 ρ）

判讀：系統 vs. 評分者的 ρ 接近「評分者彼此之間的 ρ」，就代表系統和一般人耳一樣可靠。
"""
from __future__ import annotations

import argparse
import json
import shutil
import string
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features  # noqa: E402
from scoring.scorer import score  # noqa: E402

ASPECTS = ["overall", "pitch", "rhythm", "expression"]


def system_scores(trace_path: Path) -> dict:
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    song = json.loads((ROOT / "data" / "songs" / trace["song"] / "song.json").read_text(encoding="utf-8"))
    feats = extract_features(song, trace["frames"], offset_ms=trace.get("offset_ms", 0.0),
                             stop_sec=trace.get("stop_sec"))
    s = score(feats, strict=trace.get("strict", True))
    return {k: s[k] for k in ASPECTS}


def prepare(args):
    manifest = pd.read_csv(args.manifest)
    if len(manifest) > 26:
        sys.exit("一次最多 26 段（A–Z）")
    out = args.out
    (out / "audio").mkdir(parents=True, exist_ok=True)
    order = np.random.default_rng(args.seed).permutation(len(manifest))
    key_rows = []
    for letter, i in zip(string.ascii_uppercase, order):
        row = manifest.iloc[i]
        audio = Path(row["audio"])
        shutil.copy(audio, out / "audio" / f"{letter}{audio.suffix}")
        key_rows.append({"id": letter, "trace": row["trace"], "audio": str(audio),
                         **system_scores(Path(row["trace"]))})
    key = pd.DataFrame(key_rows).sort_values("id")
    key.to_csv(out / "key.csv", index=False, encoding="utf-8-sig")
    sheet = pd.DataFrame({"id": key["id"], **{a: "" for a in ASPECTS}, "note": ""})
    sheet.to_csv(out / "sheet.csv", index=False, encoding="utf-8-sig")
    print(f"{len(key)} 段 → {out / 'audio'}；評分表 {out / 'sheet.csv'}；答案 {out / 'key.csv'}（評分者不要打開）")


def analyze(args):
    key = pd.read_csv(args.dir / "key.csv").set_index("id")
    sheets = sorted(args.dir.glob("sheet_*.csv"))
    if not sheets:
        sys.exit(f"{args.dir} 裡沒有 sheet_<名字>.csv")
    raters = {p.stem[len("sheet_"):]: pd.read_csv(p).set_index("id").reindex(key.index) for p in sheets}

    rows = []
    for aspect in ASPECTS:
        sys_s = key[aspect]
        for name, df in raters.items():
            ok = df[aspect].notna()
            rho = spearmanr(sys_s[ok], df.loc[ok, aspect]).correlation if ok.sum() >= 3 else np.nan
            rows.append({"aspect": aspect, "pair": f"系統 vs {name}", "rho": rho, "n": int(ok.sum())})
        if len(raters) >= 2:
            pair_rhos = []
            for (a, da), (b, db) in combinations(raters.items(), 2):
                ok = da[aspect].notna() & db[aspect].notna()
                if ok.sum() >= 3:
                    pair_rhos.append(spearmanr(da.loc[ok, aspect], db.loc[ok, aspect]).correlation)
            rows.append({"aspect": aspect, "pair": "評分者彼此（平均兩兩）",
                         "rho": float(np.nanmean(pair_rhos)) if pair_rhos else np.nan, "n": len(key)})
            mean_r = pd.concat([d[aspect] for d in raters.values()], axis=1).mean(axis=1)
            ok = mean_r.notna()
            rows.append({"aspect": aspect, "pair": "系統 vs 評分者平均",
                         "rho": spearmanr(sys_s[ok], mean_r[ok]).correlation, "n": int(ok.sum())})

    res = pd.DataFrame(rows)
    print(res.to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
    out = args.dir / "result.csv"
    res.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"→ {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("manifest", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "data" / "replay" / "blind")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=prepare)
    a = sub.add_parser("analyze")
    a.add_argument("dir", type=Path)
    a.set_defaults(func=analyze)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
