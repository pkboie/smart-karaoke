// 前後端一致性：用 headless Chrome 把一個音檔「當成麥克風」唱進 sing.html，
// 在 finish() 被呼叫的那一刻，讀出前端的逐音符判定（noteStats）和要送後端的 trace（frames）。
//
// 用法（要先開後端：.venv/bin/uvicorn backend.app:app --port 8000）：
//   node experiments/frontend_replay.mjs --wav x.wav --song song6 --tolerance 100 --stop 60 --out run.json
//
// 虛擬麥克風：不用 Chrome 的假麥克風（它從開麥克風那一刻就開始播，和伴奏之間差一段不固定的時間），
// 改成在頁面載入前替換兩個 Web Audio API：
//   1. createMediaStreamSource()：回傳一個 GainNode 當「麥克風」，同時在背景解碼 wav
//   2. AudioBufferSourceNode.start(when)：main.js 排程伴奏時，在同一個 AudioContext、同一個 when
//      也啟動人聲 → 人聲第 0 秒 = 歌曲第 0 秒，時間誤差只剩音訊引擎的取樣精度
// 這樣測到的差異只來自「前端判分邏輯 vs. 後端判分邏輯」，不含設備延遲（那是 #2 的實驗）。
// main.js 完全不用改：用 Chrome DevTools Protocol 在 finish() 第一行下中斷點讀模組內的變數。
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";

const { values: a } = parseArgs({ options: {
  wav: { type: "string" }, song: { type: "string", default: "song6" },
  tolerance: { type: "string", default: "100" }, stop: { type: "string", default: "60" },
  out: { type: "string" }, base: { type: "string", default: "http://127.0.0.1:8000" },
  chrome: { type: "string", default: `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome` },
  port: { type: "string", default: "9333" },
} });
if (!a.wav || !a.out) throw new Error("需要 --wav 和 --out");
const stopSec = Number(a.stop);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- 在頁面任何 script 執行前注入的程式（跑在瀏覽器裡） ----------
const PATCH = `(() => {
  const origStart = AudioBufferSourceNode.prototype.start;
  let bus = null, ctxRef = null;
  AudioContext.prototype.createMediaStreamSource = function () {
    ctxRef = this;
    bus = this.createGain();                       // 沒有輸入 = 靜音，噪音校正會量到 0
    fetch("/__replay.wav").then((r) => r.arrayBuffer())
      .then((b) => this.decodeAudioData(b))
      .then((buf) => { window.__replayBuf = buf; })
      .catch((e) => { window.__replayError = String(e); });
    return bus;
  };
  AudioBufferSourceNode.prototype.start = function (when = 0, ...rest) {
    if (!this.__vocal && this.context === ctxRef && window.__replayWhen === undefined) {
      if (!window.__replayBuf) { window.__replayError = "人聲還沒解碼完，伴奏就開始了"; }
      else {
        const src = ctxRef.createBufferSource();
        src.__vocal = true;
        src.buffer = window.__replayBuf;
        src.connect(bus);
        origStart.call(src, when);                 // 和伴奏同一個 when
        window.__replayWhen = when;
        window.__replayCtx = ctxRef;
      }
    }
    return origStart.call(this, when, ...rest);
  };
})();`;

// ---------- 啟動 Chrome、連上 DevTools ----------
const proc = spawn(a.chrome, ["--headless=new", `--remote-debugging-port=${a.port}`, "--no-sandbox",
  "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
  "--autoplay-policy=no-user-gesture-required", "about:blank"], { stdio: "ignore" });
let tabs;
for (let i = 0; i < 50 && !tabs; i++) {
  try { tabs = await (await fetch(`http://127.0.0.1:${a.port}/json`)).json(); } catch { await sleep(200); }
}
const ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0;
const pending = new Map(), logs = [];
const handlers = {};
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result ?? m.error); pending.delete(m.id); }
  if (m.method) handlers[m.method]?.(m.params);
};
const send = (method, params = {}) => new Promise((r) => {
  const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params }));
});
const ev = async (expr) => (await send("Runtime.evaluate",
  { expression: expr, awaitPromise: true, returnByValue: true })).result.value;

handlers["Runtime.consoleAPICalled"] = (p) => logs.push(p.args.map((x) => x.value).join(" "));
handlers["Runtime.exceptionThrown"] = (p) => logs.push("EXC " + p.exceptionDetails.exception?.description);

// 虛擬麥克風的音檔：攔截 /__replay.wav 的請求，直接回傳本機檔案（不用把音檔放進 repo 讓後端提供）
const wavB64 = readFileSync(a.wav).toString("base64");
handlers["Fetch.requestPaused"] = (p) => send("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: 200,
  responseHeaders: [{ name: "Content-Type", value: "audio/wav" }], body: wavB64 });

// finish() 第一行（if (!running) return;）下中斷點：在送出 /api/score 之前讀資料
const mainLines = readFileSync(new URL("../frontend/main.js", import.meta.url), "utf8").split("\n");
const finishLine = mainLines.findIndex((l) => l.startsWith("async function finish()")) + 1;
let captured = null;
handlers["Debugger.paused"] = async (p) => {
  const frame = p.callFrames[0];
  const r = await send("Debugger.evaluateOnCallFrame", { callFrameId: frame.callFrameId, returnByValue: true,
    expression: `({
      results: noteStats.map((s) => s.result === undefined ? "pending" : s.result),
      replayMidis: noteStats.map((s) => s.midis),
      frames, hopSec, pitchTolerance, rmsThreshold, latency: latencySec(),
      songTimeAtStop: currentSongTime(),
    })` });
  captured = r.result.value;
  // 讓 finish() 直接 return：不送後端（後端判分由 Python 用同一份 frames 重算，也不會在 data/traces 留檔）
  await send("Debugger.evaluateOnCallFrame", { callFrameId: frame.callFrameId, expression: "running = false" });
  await send("Debugger.resume");
};

await send("Runtime.enable");
await send("Page.enable");
await send("Debugger.enable");
await send("Fetch.enable", { patterns: [{ urlPattern: "*__replay.wav*" }] });
await send("Page.addScriptToEvaluateOnNewDocument", { source: PATCH });
await send("Debugger.setBreakpointByUrl", { urlRegex: "main\\.js", lineNumber: finishLine });

await send("Page.navigate", { url: `${a.base}/sing.html?song=${a.song}` });
for (let i = 0; i < 50 && !(await ev(`!document.getElementById('start').disabled`)); i++) await sleep(200);

// 設定：難度、延遲 0，按開始
await ev(`document.querySelector('#difficulty input[value="${a.tolerance}"]').checked = true;
          document.getElementById('latency').value = '0'; document.getElementById('start').click(); true`);

// 等到歌曲時間 = stopSec 才按「結束並評分」
const songTime = () => ev(`window.__replayCtx ? window.__replayCtx.currentTime - window.__replayWhen : -1`);
let last = -1;
for (let i = 0; i < (stopSec + 20) * 5; i++) {
  const err = await ev(`window.__replayError || ''`);
  if (err) throw new Error(err);
  last = await songTime();
  if (last >= stopSec) break;
  await sleep(200);
}
await ev(`document.getElementById('stop').click(); true`);
for (let i = 0; i < 50 && !captured; i++) await sleep(100);
if (!captured) throw new Error(`沒有在 finish() 停下來（歌曲時間 ${last.toFixed(1)} s）\n${logs.join("\n")}`);

writeFileSync(a.out, JSON.stringify({ song: a.song, wav: a.wav, tolerance: Number(a.tolerance), stopSec, ...captured }));
const judged = captured.results.filter((r) => r && r !== "pending");
console.log(`${a.out}：${captured.frames.length} 格、${judged.length} 個音符已判定、` +
  `命中 ${judged.filter((r) => r.hit).length}；hopSec ${captured.hopSec.toFixed(5)}、RMS 門檻 ${captured.rmsThreshold}`);
if (logs.length) console.log("console:", logs.join(" | "));
ws.close();
proc.kill();
