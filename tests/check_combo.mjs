// 檢查 frontend/combo.js 的評價、連擊、等級。
//
// 用法：node tests/check_combo.mjs

import { applyGrade, crossedMilestone, gradeNote, newComboState, rankOf } from "../frontend/combo.js";

let failed = 0;
function check(name, got, want) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}${ok ? "" : `：應該是 ${JSON.stringify(want)}，得到 ${JSON.stringify(got)}`}`);
}

// 評價：簡單模式 tolerance 100 → PERFECT < 50、GREAT < 100
check("未判定 → null", gradeNote(null, 100), null);
check("誤差 −30 cent（簡單）→ perfect", gradeNote({ centError: -30, hit: true }, 100), "perfect");
check("誤差 50 cent（簡單）剛好在邊界 → great", gradeNote({ centError: 50, hit: true }, 100), "great");
check("誤差 30 cent（困難）→ great", gradeNote({ centError: 30, hit: true }, 50), "great");
check("沒命中 → miss", gradeNote({ centError: 150, hit: false }, 100), "miss");

// 連擊：perfect, great, null, miss, perfect
let s = newComboState();
for (const g of ["perfect", "great", null]) s = applyGrade(s, g);
check("兩個命中 + 一個未判定 → combo 2", s.combo, 2);
s = applyGrade(s, "miss");
check("miss 後 combo 歸零", s.combo, 0);
s = applyGrade(s, "perfect");
check("最終狀態", s, { combo: 1, maxCombo: 2, perfect: 2, great: 1, miss: 1 });
check("applyGrade 不改舊物件", newComboState().combo, 0);

// 里程碑
check("9 → 10 跨過 10", crossedMilestone(9, 10), 10);
check("10 → 11 沒跨過", crossedMilestone(10, 11), null);
check("24 → 25 跨過 25", crossedMilestone(24, 25), 25);

// 等級
check("95 → S", rankOf(95), "S");
check("80 → A", rankOf(80), "A");
check("59.9 → D", rankOf(59.9), "D");
check("沒有分數 → -", rankOf(undefined), "-");

console.log(failed ? `\n${failed} 個失敗` : "\n全部通過");
process.exit(failed ? 1 : 0);
