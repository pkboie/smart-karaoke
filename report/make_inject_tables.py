"""把 experiments/results/inject_*.csv 轉成報告用的 Quarto 表格（扣分上色 + 自動判讀）。

用法：python report/make_inject_tables.py > /tmp/tables.md，再貼進 w3_scoring_validation.qmd。
判讀規則：預期面向（粗體）扣分；其他面向扣 ≥ 20 分 → ✗；預期面向扣不到 5 分 → △。
"""
import sys, pandas as pd
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "experiments" / "results"
LABEL = {"shift_all": ("整首音高偏移", "cent", {"pitch"}),
         "detune_25pct": ("局部唱偏（25% 音符）", "cent", {"pitch"}),
         "delay_all": ("整首延遲", "ms", {"rhythm"}),
         "delay_2nd_half": ("後半段拖拍", "ms", {"rhythm"}),
         "scramble": ("亂唱", "% 音符", {"pitch", "contour"})}
ASP = [("pitch", "音準"), ("rhythm", "節奏"), ("contour", "走向"), ("expression", "表現力")]
NAME = dict(ASP)

def sign(d):
    return f"{d:+d}".replace("-", "−") if d else "0"


def cell(d, expected):
    s = f"{d:+d}".replace("-", "−") if d else "0"
    cls = "d0" if d > -5 else "d1" if d > -20 else "d2" if d > -50 else "d3"
    if d >= 5: cls = "dp"
    s = f"[{s}]{{.{cls}}}"
    return f"**{s}**" if expected else s

def table(song, level):
    df = pd.read_csv(f"{R}/inject_{song}_{level}.csv")
    base = df[df.condition == "baseline"].iloc[0]
    out = [f"| 錯誤 | 大小 | 總分 | 音準 | 節奏 | 走向 | 表現力 | 判讀 |",
           "|---|---|---|---|---|---|---|---|",
           f"| 原唱（基準） | — | {base.overall} | {base.pitch} | {base.rhythm} | {base.contour} | {base.expression} | |"]
    for _, r in df[df.condition != "baseline"].iterrows():
        lab, unit, exp = LABEL[r.condition]
        size = f"{r['size']:+d}".replace("-", "−") if r.condition in ("shift_all", "detune_25pct") else str(r['size'])
        cells = [cell(int(r[f"d_{a}"]), a in exp) for a, _ in ASP]
        leaks = [NAME[a] for a, _ in ASP if a not in exp and r[f"d_{a}"] <= -20]
        miss = all(r[f"d_{a}"] > -5 for a in exp)
        verdict = ("✗ 也扣" + "、".join(leaks)) if leaks else ("△ 幾乎沒扣" if miss else "✓")
        out.append(f"| {lab} | {size} {unit} | {sign(int(r.d_overall))} | " + " | ".join(cells) + f" | {verdict} |")
    return "\n".join(out)

for song, level in [(a, b) for b in ("trace", "audio") for a in ("song6_full", "song6", "song2")]:
    print(f"<!-- {song} {level} -->"); print(table(song, level)); print()
