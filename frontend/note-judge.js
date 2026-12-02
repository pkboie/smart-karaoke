// 逐音符判分（負責人：#6）
// 純函式、不碰 DOM：main.js 在瀏覽器裡 import，tests/check_note_judge.mjs 在 Node 裡測。
// 判定方式和後端 scoring/features.py 的 per_note 一致：一個音符取一個中位數再判斷命中。

// 判斷窗前後各放寬 50 ms：song.json 的音符邊界是自動切的、常差幾十毫秒，放寬才不會把唱對的格子排除。
// 12/02 前後端一致性實驗（experiments/frontend_consistency.py）：原本「跳開頭 80 ms」在 song6 的短音符
// （中位數 0.2 s）上會把大部分格子跳掉 → 原唱只判 53% 命中；改成放寬 50 ms → 模擬 87%（後端 91%）。
export const WINDOW_PAD_SEC = 0.05;
export const MIN_COVERAGE = 0.3;      // 唱到的格數 ÷ 音符應有格數，低於這個 → 未判定（和後端 coverage < 0.3 一致）

// 兩個 MIDI 的差 → cent，折到 [-600, 600)，忽略八度（和 main.js 原本的 foldCents 相同）
export const foldCents = (d) => ((((d * 100) % 1200) + 1800) % 1200) - 600;

/**
 * 時間 t 的這一格要不要拿來判斷 note？
 *
 * @param {number} t     這一格的時間（秒，已扣掉延遲）
 * @param {{start: number, end: number}} note  目標音符（秒）
 * @returns {boolean}
 *
 * 規則：t 在 [start − WINDOW_PAD_SEC, end + WINDOW_PAD_SEC) 裡就算。
 * 相鄰音符的判斷窗會重疊 → 同一格可能同時屬於兩個音符（main.js 要每個音符都收）。
 * 借到隔壁音符的格子不超過一半時，中位數不會被拉走。
 */
export function inJudgeWindow(t, note) {
  return t >= note.start - WINDOW_PAD_SEC && t < note.end + WINDOW_PAD_SEC;
}

/**
 * 一個音符唱完後，判斷有沒有命中。
 *
 * @param {number[]} midis       這個音符判斷窗內所有有聲格的 MIDI（小數）
 * @param {number}   targetMidi  目標音高
 * @param {number}   tolerance   容許誤差（cent），|誤差| < tolerance 才算命中
 * @param {number}   expectedFrames  整個音符應有的格數（音符長度 ÷ hop）；省略 = 不檢查覆蓋率
 * @returns {{centError: number, hit: boolean} | null}  沒有格子或唱到的太少時回傳 null（未判定）
 *
 * centError 是這個音符的代表誤差（cent，正 = 偏高），要忽略八度。
 */
export function judgeNote(midis, targetMidi, tolerance, expectedFrames = 0) {
  if (midis.length === 0 || midis.length < MIN_COVERAGE * expectedFrames) return null;
  // 先每格折八度再取中位數：若先取中位數，一半高八度的格子會把中位數拉到兩群中間
  const cents = midis.map((m) => foldCents(m - targetMidi)).sort((a, b) => a - b);
  const mid = Math.floor(cents.length / 2);
  const centError = cents.length % 2 === 1 ? cents[mid] : (cents[mid - 1] + cents[mid]) / 2;
  return { centError, hit: Math.abs(centError) < tolerance };
}
