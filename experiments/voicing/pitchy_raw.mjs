// 和 experiments/pitchy_f0.mjs（E1 用的，有套前端門檻） 相同的視窗與 hop，但不套門檻：每格輸出 hz、clarity、rms。
// 用法：node pitchy_raw.mjs <sr> < audio.f32   → JSON {hop_sec, hz:[], clarity:[], rms:[]}
import { PitchDetector } from "../../frontend/vendor/pitchy.js";

const WINDOW = 2048, HOP_SEC = 0.01;
const sr = Number(process.argv[2]);
const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const buf = Buffer.concat(chunks);
const samples = new Float32Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength));
const hop = sr * HOP_SEC;
const nFrames = Math.floor(samples.length / hop) + 1;
const padded = new Float32Array(samples.length + WINDOW);
padded.set(samples, WINDOW / 2);
const det = PitchDetector.forFloat32Array(WINDOW);
const hz = [], clarity = [], rms = [];
for (let k = 0; k < nFrames; k++) {
  const start = Math.round(k * hop);
  const win = padded.subarray(start, start + WINDOW);
  let s = 0;
  for (const v of win) s += v * v;
  const [h, c] = det.findPitch(win, sr);
  hz.push(Number.isFinite(h) ? h : 0);
  clarity.push(Number.isFinite(c) ? c : 0);
  rms.push(Math.sqrt(s / win.length));
}
process.stdout.write(JSON.stringify({ hop_sec: HOP_SEC, hz, clarity, rms }));
