// 檢查 frontend/lyrics.js 的 lyricsAt()：跑字需要的 currentLine。
//
// 用法：node tests/check_lyrics.mjs

import { lyricsAt } from "../frontend/lyrics.js";

let failed = 0;
function check(name, ok) {
  if (ok) console.log(`ok    ${name}`);
  else { failed++; console.log(`FAIL  ${name}`); }
}

const lines = [{ start: 1, end: 3, text: "月亮代表", chars: [
  { text: "月", start: 1, end: 1.5 }, { text: "亮", start: 1.5, end: 2 },
  { text: "代", start: 2, end: 2.5 }, { text: "表", start: 2.5, end: 3 }] }];
check("currentLine 有 chars", lyricsAt(lines, 2.1).currentLine?.chars?.length === 4);
check("current 文字不變", lyricsAt(lines, 2.1).current === "月亮代表");
check("舊格式（沒有 chars）不壞", lyricsAt([{ start: 1, end: 3, text: "你問我" }], 2).current === "你問我");
check("舊格式 currentLine 是那一行", lyricsAt([{ start: 1, end: 3, text: "你問我" }], 2).currentLine?.text === "你問我");
check("行之前 currentLine 是 null", lyricsAt(lines, 0.5).currentLine === null);
check("行結束很久之後 currentLine 是 null", lyricsAt(lines, 10).currentLine === null);
check("next 不變", lyricsAt([...lines, { start: 4, end: 5, text: "我的心" }], 2).next === "我的心");

console.log(failed ? `\n${failed} 個失敗` : "\n全部通過");
process.exit(failed ? 1 : 0);
