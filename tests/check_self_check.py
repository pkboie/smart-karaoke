"""對答案：offline/self_check.py（原唱自我校正）。用法：.venv/bin/python tests/check_self_check.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline.self_check import frontend_check, judge_all, self_check  # noqa: E402

failed = 0


def check(name, ok):
    global failed
    print(("PASS " if ok else "FAIL ") + name)
    failed += not ok


def N(start, end, midi):
    return {"start": start, "end": end, "midi": midi, "lyric": ""}


# 原唱 = 60（0–1 s）、62（1–2 s）、64（2–2.6 s 有聲，2.6–3 s 無聲）
times = np.round(np.arange(0, 3, 0.01), 2)
midi = np.full(len(times), np.nan)
midi[times < 1] = 60
midi[(times >= 1) & (times < 2)] = 62
midi[(times >= 2) & (times < 2.6)] = 64

notes = [N(0, 1, 60), N(1, 2, 74), N(2, 3, 65)]   # 第 2 個高八度、第 3 個差半音且邊界太長
fixed, rep = self_check(notes, times, midi)
check("八度錯被修正", fixed[1]["midi"] == 62)
check("音高錯被修正", fixed[2]["midi"] == 64)
check("邊界縮到有聲範圍", abs(fixed[2]["end"] - 2.6) < 0.05)
check("原本對的不動", fixed[0] == notes[0])
check("通過門檻", rep["passed"] and rep["easy_hit_rate"] == 1.0)
check("報告列出 2 個修正", {f["index"] for f in rep["fixed"]} == {1, 2})
check("不改到輸入的 notes", notes[1]["midi"] == 74)

# judge_all：同 frontend/note-judge.js（先折八度再取中位數）
j = judge_all([N(0, 1, 72), N(1, 2, 63)], times, midi, 50)
check("judge_all：高八度仍算命中（前端不管八度）", j[0]["hit"] and abs(j[0]["centError"]) < 1e-6)
check("judge_all：差 100 cent 在 ±50 沒命中", (not j[1]["hit"]) and abs(j[1]["centError"] + 100) < 1e-6)
check("judge_all：完全沒唱 → None", judge_all([N(2.7, 2.9, 64)], times, midi, 50) == [None])

# 原唱根本沒唱的位置（伴奏殘留造成的假音符）→ 刪掉
fixed2, rep2 = self_check([N(0, 1, 60), N(2.65, 2.95, 70)], times, midi)
check("沒有原唱的假音符被刪掉", len(fixed2) == 1 and rep2["fixed"][0]["reason"] == "removed")
check("八度錯誤數 = 0", rep["octave_errors"] == 0)

# 很短的滑音（0.12 s，60.2 → 61.8 一路滑上去）：前端判斷窗前後各放寬 50 ms，混進隔壁音符的格子後
# 中位數被拉走 → 原唱也唱不中 → 併進音高較近的鄰居，不留空洞
tm = np.round(np.arange(0, 2, 0.01), 2)
mm_ = np.full(len(tm), np.nan)
mm_[tm < 0.8] = 58
mm_[(tm >= 0.8) & (tm < 0.92)] = np.linspace(60.2, 61.8, 12)
mm_[(tm >= 0.92) & (tm < 1.8)] = 59
short_notes = [N(0.0, 0.8, 58), N(0.8, 0.92, 61), N(0.92, 1.8, 59)]
fixed3, rep3 = self_check(short_notes, tm, mm_)
check("短過渡音併進鄰居", [n["midi"] for n in fixed3] == [58, 59])
check("併完沒有空洞", abs(fixed3[0]["end"] - fixed3[1]["start"]) < 1e-6)
check("報告記 merged", any(f["reason"] == "merged" for f in rep3["fixed"]))
# 短但原唱唱得中的音符不能動
mm2 = mm_.copy(); mm2[(tm >= 0.8) & (tm < 0.92)] = 61
check("唱得中的短音符不併", len(self_check(short_notes, tm, mm2)[0]) == 3)

# frontend_check：用前端的偵測器（pitchy）結果照前端規則判一次，只回報、不改音符
notes_f = [N(0, 1, 60), N(1, 2, 62), N(2, 2.6, 64)]
mp = midi.copy()
mp[(times >= 1) & (times < 2)] = 64          # pitchy 在第 2 個音符誤判差 200 cent（pYIN 是對的）
mp[(times >= 2) & (times < 2.6)] = np.nan    # pitchy 在第 3 個音符完全沒抓到
fc = frontend_check(notes_f, times, mp, times, midi)
check("frontend_check：未判定 1 個", fc["unjudged"] == 1)
check("frontend_check：簡單模式命中率只算有判定的（1/2）", abs(fc["easy_hit_rate"] - 0.5) < 1e-9)
check("frontend_check：列出偵測器差很多的音符", [d["index"] for d in fc["detector_disagree"]] == [1])
check("frontend_check：不改音符", notes_f[1]["midi"] == 62)

print("\n全部通過" if not failed else f"\n{failed} 個失敗")
sys.exit(1 if failed else 0)
