// 連擊（combo）與評價等級（負責人：#6）
// 純函式、不碰 DOM：main.js 拿來決定要跳什麼特效，tests/check_combo.mjs 在 Node 裡測。
// 判定本身仍是 note-judge.js 的 judgeNote()；這裡只把「命中 / 偏離 / 未判定」換成遊戲化的回饋。

// 評價等級：誤差在容許範圍一半以內 = PERFECT，容許範圍內 = GREAT，超過 = MISS。
// 簡單模式（tolerance 100 cent）→ PERFECT < 50、GREAT < 100；困難模式（50 cent）→ PERFECT < 25、GREAT < 50。
export const PERFECT_RATIO = 0.5;

// 連擊到這些數字時跳出大字橫幅
export const COMBO_MILESTONES = [10, 25, 50, 100];

/**
 * 一個音符的評價。
 * @param {{centError: number, hit: boolean} | null} result  judgeNote() 的結果
 * @param {number} tolerance  容許誤差（cent）
 * @returns {"perfect" | "great" | "miss" | null}  null = 未判定（沒唱或唱太少）
 */
export function gradeNote(result, tolerance) {
  if (!result) return null;
  if (!result.hit) return "miss";
  return Math.abs(result.centError) < tolerance * PERFECT_RATIO ? "perfect" : "great";
}

export function newComboState() {
  return { combo: 0, maxCombo: 0, perfect: 0, great: 0, miss: 0 };
}

/**
 * 收到一個音符的評價後，更新連擊狀態（回傳新物件，不改舊的）。
 * 規則：perfect / great → 連擊 +1；miss → 連擊歸零；
 * 未判定（null）→ 連擊不變也不加：音符邊界是自動切的，短音符常收不到夠多格，
 * 若未判定也歸零，唱得好的人也會一直被斷 combo，demo 時觀感很差。
 */
export function applyGrade(state, grade) {
  const next = { ...state };
  if (grade === "perfect" || grade === "great") {
    next[grade] += 1;
    next.combo += 1;
    next.maxCombo = Math.max(next.maxCombo, next.combo);
  } else if (grade === "miss") {
    next.miss += 1;
    next.combo = 0;
  }
  return next;
}

/** 從 prev 連擊數變成 combo 時，是否剛好跨過某個里程碑；回傳該里程碑或 null */
export function crossedMilestone(prev, combo) {
  return COMBO_MILESTONES.find((m) => prev < m && combo >= m) ?? null;
}

/** 總分 → 等級字母（結果頁的大印章） */
export function rankOf(overall) {
  if (!Number.isFinite(overall)) return "-";
  if (overall >= 90) return "S";
  if (overall >= 80) return "A";
  if (overall >= 70) return "B";
  if (overall >= 60) return "C";
  return "D";
}
