// 檢查 frontend/note-judge.js 的 inJudgeWindow() 和 judgeNote()。
//
// 用法：node tests/check_note_judge.mjs
//
// 每個案例的答案都可以手算，算法寫在旁邊的註解。

import { inJudgeWindow, judgeNote, WINDOW_PAD_SEC } from "../frontend/note-judge.js";

let failed = 0;
function check(name, fn) {
  try {
    const msg = fn();
    if (msg) { failed++; console.log(`FAIL  ${name}：${msg}`); }
    else console.log(`ok    ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}：丟出例外 ${e.message}`);
  }
}
const near = (a, b) => Math.abs(a - b) < 1e-6;
const expectWindow = (t, note, want) => () => {
  const got = inJudgeWindow(t, note);
  return got === want ? "" : `t=${t} 應該是 ${want}，得到 ${got}`;
};
const expectJudge = (midis, target, tol, want) => () => {
  const got = judgeNote(midis, target, tol);
  if (want === null) return got === null ? "" : `應該是 null，得到 ${JSON.stringify(got)}`;
  if (!got) return `應該是 ${JSON.stringify(want)}，得到 ${got}`;
  if (!near(got.centError, want.centError)) return `centError 應該是 ${want.centError}，得到 ${got.centError}`;
  if (got.hit !== want.hit) return `hit 應該是 ${want.hit}，得到 ${got.hit}`;
  return "";
};

console.log(`WINDOW_PAD_SEC = ${WINDOW_PAD_SEC}\n`);

// ---------- inJudgeWindow：音符 2.0–3.0 秒，前後各放寬 50 ms → [1.95, 3.05) ----------
const note = { start: 2.0, end: 3.0 };
check("音符前 100 ms → 不算", expectWindow(1.9, note, false));
check("音符前 30 ms（放寬範圍內）→ 算", expectWindow(1.97, note, true));
check("音符開頭 → 算（不再跳開頭）", expectWindow(2.0, note, true));
check("中間 → 算", expectWindow(2.5, note, true));
check("end 後 30 ms（放寬範圍內）→ 算", expectWindow(3.03, note, true));
check("end 後 60 ms → 不算", expectWindow(3.06, note, false));

// ---------- 相鄰音符 5.00–5.12、5.12–5.30：5.10 同時屬於兩個（main.js 兩個都要收）----------
const a = { start: 5.0, end: 5.12 }, b = { start: 5.12, end: 5.3 };
check("相鄰：5.10 屬於前一個", expectWindow(5.1, a, true));
check("相鄰：5.10 也屬於後一個（放寬）", expectWindow(5.1, b, true));
check("相鄰：5.20 不屬於前一個（超過 5.17）", expectWindow(5.2, a, false));

// ---------- judgeNote ----------
// 沒有格子 → 未判定
check("沒有格子 → null", expectJudge([], 64, 50, null));

// 奇數個：差 [+5, -8, +10] cent → 排序 [-8, +5, +10] → 中位數 +5
check("唱準", expectJudge([64.05, 63.92, 64.10], 64, 50, { centError: 5, hit: true }));

// 中位數 +100，|100| < 100 不成立 → 沒命中；容許 150 就命中
check("偏高 100、容許 100 → 剛好不算", expectJudge([65.0, 65.1, 64.9], 64, 100, { centError: 100, hit: false }));
check("偏高 100、容許 150 → 命中", expectJudge([65.0, 65.1, 64.9], 64, 150, { centError: 100, hit: true }));

// 偏低：差 [-50, -40, -60] → 中位數 -50（符號要保留）
check("偏低 50", expectJudge([63.5, 63.6, 63.4], 64, 100, { centError: -50, hit: true }));

// 一格亂跳（+600）不影響中位數：[0, 0, 0, -600, 0] → 0
check("一格亂跳", expectJudge([64.0, 64.0, 64.0, 70.0, 64.0], 64, 50, { centError: 0, hit: true }));

// 一半格子被偵測成高八度：卡拉 OK 不管八度，這個音符應該算唱準
// 偶數個 → 中位數是中間兩個的平均
check("一半高八度", expectJudge([64.0, 64.1, 76.0, 76.1], 64, 50, { centError: 5, hit: true }));

// ---------- 覆蓋率：唱到的格數 < 0.3 × 應有格數 → 未判定 ----------
// 應有 10 格 → 門檻 3 格：2 格 → null；3 格 → 判定（中位數 +5）
const expectCov = (midis, expectedFrames, want) => () => {
  const got = judgeNote(midis, 64, 50, expectedFrames);
  if (want === null) return got === null ? "" : `應該是 null，得到 ${JSON.stringify(got)}`;
  return got && got.hit === want ? "" : `應該判定 hit=${want}，得到 ${JSON.stringify(got)}`;
};
check("覆蓋率不足：10 格只唱到 2 格 → 未判定", expectCov([64.05, 63.92], 10, null));
check("覆蓋率剛好：10 格唱到 3 格 → 判定", expectCov([64.05, 63.92, 64.10], 10, true));
check("省略 expectedFrames → 不檢查", expectCov([64.05], undefined, true));

console.log(failed ? `\n${failed} 個失敗` : "\n全部通過");
process.exit(failed ? 1 : 0);
