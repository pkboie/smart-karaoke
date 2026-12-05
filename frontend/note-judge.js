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

// 畫線時「跟著上一格」的最大範圍（半音）：離目標 6～7 個半音之間，兩個八度的位置一樣合理，
// 這時選離上一格近的那個，線就不會在 ±6 半音的邊界上一整個八度來回跳。
export const DISPLAY_KEEP_SEMITONES = 7;

/**
 * 時間 t 的目標音高：在某個音符裡 → 那個音符；在音符之間的空檔 → 時間上最近的音符。
 * （原本空檔用「整首歌音域的正中間」，和前後的音符可能差半個八度以上，線會在空檔突然跳開。）
 *
 * @param {{start: number, end: number, midi: number}[]} notes  依時間排序的音符
 * @param {number} t  秒
 * @returns {number|null}  沒有任何音符時回傳 null
 */
export function targetAt(notes, t) {
  let best = null, bestDist = Infinity;
  for (const n of notes) {
    if (t >= n.start && t < n.end) return n.midi;
    const dist = t < n.start ? n.start - t : t - n.end;
    if (dist < bestDist) { bestDist = dist; best = n.midi; }
  }
  return best;
}

/**
 * 畫音準線時，這一格要畫在哪個高度（MIDI）。卡拉 OK 不管八度，所以可以把唱的音整個八度搬移。
 *
 * @param {number} midi        這一格唱的音高
 * @param {number} target      目前的目標音高（音符之間的空檔：用時間上最近的音符）
 * @param {number|null} prev   上一格畫的高度；線斷掉（上一格沒聲音）時傳 null
 * @returns {number}           要畫的高度 = midi + 12 × 整數
 *
 * 規則：
 *   1. 沒有上一格 → 選離目標最近的八度（和原本一樣，結果落在 target ± 6 半音）
 *   2. 有上一格 → 選離上一格最近的八度；但如果離目標超過 DISPLAY_KEEP_SEMITONES，改回規則 1
 *      （避免跟著上一格越跑越遠）
 */
export function displayMidi(midi, target, prev) {
  const nearTarget = target + foldCents(midi - target) / 100;
  if (prev === null || prev === undefined) return nearTarget;
  const nearPrev = prev + foldCents(midi - prev) / 100;
  return Math.abs(nearPrev - target) <= DISPLAY_KEEP_SEMITONES ? nearPrev : nearTarget;
}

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

// tuning 補償：song.json 的 tuning_cents = 整首錄音偏離標準音高幾 cent（song6 是 −37）。
// 音符是標準音高的整數 MIDI，判分和畫線前要從偵測到的 midi 扣掉這麼多半音；送後端的 frames 保留原始值（後端自己扣）。
export function tuningSemitones(song) {
  const cents = Number(song?.tuning_cents);
  return Number.isFinite(cents) ? cents / 100 : 0;
}
