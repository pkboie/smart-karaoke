// Smart Karaoke 前端（負責人：#4 畫面、#6 即時判分、#1 收音、#2 延遲）
// 即時音高偵測在瀏覽器裡做（pitchy），唱完把 trace 送到後端評分。
// pitchy 4.1.0 已打包在 vendor/，現場 demo 沒有網路也能用
import { PitchDetector } from "./vendor/pitchy.js";
import { displayMidi, foldCents, inJudgeWindow, judgeNote, targetAt, tuningSemitones, WINDOW_PAD_SEC } from "./note-judge.js?v=4";
import { applyGrade, crossedMilestone, gradeNote, newComboState } from "./combo.js?v=1";
import { measureLoopbackLatency } from "./latency-calibration.js?v=v1safe";
import { loadLyricLines, lyricsAt } from "./lyrics.js?v=2";
import { RESULT_KEY } from "./song-flow.js";

const $ = (id) => document.getElementById(id);
const audio = $("audio");
const canvas = $("canvas");
const ctx = canvas.getContext("2d");
const currentLyric = $("lyric");
const nextLyric = $("next-lyric");

const VIEW_SEC = 6;          // 畫面寬度代表幾秒
const NOW_X = 0.25;          // 「現在」線在畫面的位置（比例）
const CLARITY_MIN = 0.85;    // pitchy 的 clarity 門檻
const RMS_MIN = 0.01;        // 低於這個音量視為沒在唱（簡易 VAD，#1 可改進）
const NOISE_MULTIPLIER = 3;     // Threshold = noise RMS * 3
const RMS_MAX = 0.05;           // Maximum adaptive threshold
const CALIBRATION_MS = 1000;    // Measure background noise for 1 second

const params = new URLSearchParams(window.location.search);
const songId = params.get("song");
let song = null;
let lyricLines = [];
let frames = [];             // 送給後端的 trace
let noteStats = [];          // 每個音符：判斷窗內有聲格的 MIDI、唱完後的判定結果
let comboState = newComboState();   // 連擊、PERFECT / GREAT / MISS 次數（combo.js）
let micCtx = null;
let analyser = null;
let detector = null;
let stream = null;

let micSource = null;
let micWorklet = null;

// H/G: The accompaniment and captured microphone frames share this AudioContext clock.
let songSource = null;
let songStartCtxTime = null;
let songBufferDuration = 0;
const currentSongTime = () => (micCtx && songStartCtxTime !== null)
  ? Math.max(0, micCtx.currentTime - songStartCtxTime)
  : 0;


let running = false;
let rmsThreshold = RMS_MIN;
let backgroundRms = 0;

let pitchTolerance = 100;
const HOP_SAMPLES = 1024;    // 和 mic-processor.js 的 hopSize 相同：每 1024 樣本送一格
let hopSec = HOP_SAMPLES / 48000;   // 開麥克風後依實際取樣率更新

// E2: Enable instrumentation only when opening the page with ?e2=1.
// Time only pitchy's findPitch(), not Node startup, VAD, rendering, or network.
const E2_MODE = new URLSearchParams(window.location.search).get("e2") === "1";
const E2_WARMUP_FRAMES = 20;
let e2PitchSamples = [];
// E2: Software pipeline estimates. Uses AudioContext timestamps throughout.
// These do NOT include physical microphone input or actual screen scanout.
let e2PipelineSamples = [];
let e2NextUndrawnIndex = 0;

function e2AgeMs(captureContextTime, observedContextTime) {
  const delta = (observedContextTime - captureContextTime) * 1000;
  // Negative values mean that the incoming Worklet timestamp and main-thread
  // AudioContext time are not comparable at this point; leave them blank.
  return Number.isFinite(delta) && delta >= 0 ? delta : null;
}

function e2FormatMs(value) {
  return Number.isFinite(value) ? value.toFixed(6) : "";
}

function exportE2PitchCsv() {
  if (!e2PitchSamples.length) return;
  // Keep all existing columns; append pipeline estimates to the same CSV.
  // One download avoids Chrome blocking multiple automatic downloads.
  const header = "frame_index,song_time_sec,find_pitch_ms,sample_rate,hop_samples,warmup,capture_to_js_ms,capture_to_canvas_ms";
  const rows = e2PitchSamples.map((sample, i) => [
    i + 1,
    sample.songTime.toFixed(6),
    sample.durationMs.toFixed(6),
    sample.sampleRate,
    HOP_SAMPLES,
    i < E2_WARMUP_FRAMES ? 1 : 0,
    e2FormatMs(e2PipelineSamples[i]?.captureToJsMs),
    e2FormatMs(e2PipelineSamples[i]?.captureToCanvasMs),
  ].join(","));
  const csv = [header, ...rows].join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `e2_pitchy_${songId || "demo"}_${Date.now()}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function summarizeE2Pitch() {
  const values = e2PitchSamples.slice(E2_WARMUP_FRAMES).map(s => s.durationMs).sort((a, b) => a - b);
  if (!values.length) {
    console.info("[E2] Not enough frames after warmup; still possible to export the raw CSV.");
    return;
  }
  const meanMs = values.reduce((sum, value) => sum + value, 0) / values.length;
  const medianMs = values.length % 2
    ? values[Math.floor(values.length / 2)]
    : (values[values.length / 2 - 1] + values[values.length / 2]) / 2;
  const p95Ms = values[Math.ceil(values.length * 0.95) - 1];
  const sampleRate = e2PitchSamples[e2PitchSamples.length - 1].sampleRate;
  const pitchMsPerAudioSec = (values.reduce((sum, value) => sum + value, 0) * sampleRate) / (values.length * HOP_SAMPLES);
  console.table({
    song: songId,
    measured_frames: values.length,
    warmup_skipped: Math.min(E2_WARMUP_FRAMES, e2PitchSamples.length),
    mean_ms_per_frame: Number(meanMs.toFixed(4)),
    median_ms_per_frame: Number(medianMs.toFixed(4)),
    p95_ms_per_frame: Number(p95Ms.toFixed(4)),
    pitch_ms_per_audio_sec: Number(pitchMsPerAudioSec.toFixed(2)),
  });
}

function summarizeE2Pipeline() {
  const samples = e2PipelineSamples.slice(E2_WARMUP_FRAMES);
  const summarize = (key) => {
    const values = samples.map(sample => sample[key])
      .filter(Number.isFinite).sort((a, b) => a - b);
    if (!values.length) return { count: 0, median_ms: "N/A", p95_ms: "N/A" };
    const middle = Math.floor(values.length / 2);
    const median = values.length % 2
      ? values[middle]
      : (values[middle - 1] + values[middle]) / 2;
    return {
      count: values.length,
      median_ms: Number(median.toFixed(3)),
      p95_ms: Number(values[Math.ceil(values.length * 0.95) - 1].toFixed(3)),
    };
  };
  console.info("[E2] AudioContext timestamp to JS callback / Canvas draw command (software estimates only)");
  console.table({
    capture_to_js: summarize("captureToJsMs"),
    capture_to_canvas: summarize("captureToCanvasMs"),
  });
}

if (E2_MODE) {
  const exportButton = document.createElement("button");
  exportButton.id = "e2-export";
  exportButton.type = "button";
  exportButton.textContent = "下載 E2 pitchy CSV";
  exportButton.disabled = true;
  $("stop").insertAdjacentElement("afterend", exportButton);
  exportButton.addEventListener("click", exportE2PitchCsv);
}

// ---------- 載入歌曲 ----------
async function loadSong() {
  const msg = $("msg");
  if (!songId) {
    msg.textContent = "請先從選歌頁選一首歌。";
    return;
  }

  msg.textContent = "正在載入歌曲…";
  try {
    const base = `/songs/${encodeURIComponent(songId)}/`;
    const response = await fetch(`${base}song.json`);
    if (!response.ok) throw new Error("無法載入這首歌的音準與歌詞資料。");
    const selected = await response.json();
    if (!selected.notes?.length) throw new Error("這首歌還沒有可用的音符資料。");
    lyricLines = await loadLyricLines(base, selected);
    $("lyrics").hidden = !lyricLines.length;
    song = selected;
    const title = song.title || songId;
    $("song-title").textContent = title;
    document.title = `${title} · Smart Karaoke`;
    if (selected.accompaniment) audio.src = base + selected.accompaniment;
    resetStats();
    draw();
    msg.textContent = "";
    $("start").disabled = false;
  } catch (error) {
    msg.textContent = error.message;
  }
}

if (params.get("difficulty") === "50") {
  $("difficulty").querySelector('input[value="50"]').checked = true;
}
const latencyInput = $("latency");
const replayLatency = Number(params.get("latency"));
if (replayLatency >= Number(latencyInput.min) && replayLatency <= Number(latencyInput.max)) {
  latencyInput.value = String(replayLatency);
}

function resetStats() {
  frames = [];
  // result：undefined = 還沒唱完；null = 唱完但沒有格子（未判定）；{centError, hit} = 已判定
  noteStats = song.notes.map(() => ({ midis: [], result: undefined }));
  comboState = newComboState();
  particles = [];
  glow = 0;
  glowNote = null;
  showCombo(0);
}

// ---------- 音高 ----------
const hzToMidi = (hz) => 69 + 12 * Math.log2(hz / 440);
const latencySec = () => Number($("latency").value) / 1000;
// H: Beep loopback is an approximate acoustic estimate, NOT a guaranteed mic-only offset.
$("calibrate-latency").onclick = async () => {
  const button = $("calibrate-latency");
  const status = $("latency-status");
  if (running) return;
  button.disabled = true;
  try {
    const measurement = await measureLoopbackLatency((message) => {
      status.textContent = message;
    });

    const all = measurement.samplesMs.map(v => v.toFixed(1)).join(", ");
    const used = measurement.validSamplesMs.map(v => v.toFixed(1)).join(", ");

    if (measurement.reliable) {
      $("latency").value = measurement.medianMs.toFixed(1);

      status.textContent =
      `聲學回錄粗估 ${measurement.medianMs.toFixed(1)} ms` +
      `（原始 ${all}；採用 ${used}）` +
      `；波動較小，已填入。`;
    } else {
    status.textContent =
      `聲學回錄初測 ${measurement.medianMs.toFixed(1)} ms` +
      `（原始 ${all}；採用 ${used}）` +
      `；結果不穩定，未自動套用。`;
    }
  } catch (error) {
    console.error(error);
    status.textContent = `校正失敗：${error.message}`;
  } finally {
    button.disabled = false;
  }
};

const midiRange = () => {
  const ms = song.notes.map((n) => n.midi);
  return [Math.min(...ms) - 3, Math.max(...ms) + 3];
};


async function startMic() {
  stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: false,
      noiseSuppression: false,
      autoGainControl: false
    }
  });

  micCtx = new AudioContext();
  await micCtx.resume();
  hopSec = HOP_SAMPLES / micCtx.sampleRate;

  // Keep analyser for background noise calibration.
  analyser = micCtx.createAnalyser();
  analyser.fftSize = 2048;

  micSource = micCtx.createMediaStreamSource(stream);
  micSource.connect(analyser);

  // Pitch detector uses 2048-sample frames.
  detector = PitchDetector.forFloat32Array(2048);
}


async function setupAudioWorklet() {
  await micCtx.audioWorklet.addModule(
    new URL("./mic-processor.js", import.meta.url)
  );

  micWorklet = new AudioWorkletNode(
    micCtx,
    "mic-processor",
    {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1]
    }
  );

  // Audio frames will be received here.
  micWorklet.port.onmessage = (event) => {
    if (!running) return;

    // Timestamp is generated by AudioWorklet on the audio rendering thread.
    processAudioFrame(event.data);
  };

  micSource.connect(micWorklet);

  // The processor outputs silence, preventing feedback.
  micWorklet.connect(micCtx.destination);
}


async function calibrateNoise() {
  const calibrationBuffer = new Float32Array(analyser.fftSize);
  const rmsValues = [];

  const intervalMs = 50;
  const sampleCount = CALIBRATION_MS / intervalMs;

  // Collect background audio for approximately 1 second
  for (let i = 0; i < sampleCount; i++) {
    analyser.getFloatTimeDomainData(calibrationBuffer);

    let sum = 0;

    for (const value of calibrationBuffer) {
      sum += value * value;
    }

    const rms = Math.sqrt(sum / calibrationBuffer.length);
    rmsValues.push(rms);

    await new Promise(resolve => setTimeout(resolve, intervalMs));
  }

  // Calculate average background RMS
  backgroundRms =
    rmsValues.reduce((sum, value) => sum + value, 0) /
    rmsValues.length;

  // Set adaptive threshold
  rmsThreshold = Math.max(
    RMS_MIN,
    Math.min(RMS_MAX, backgroundRms * NOISE_MULTIPLIER)
  );

  console.log("Background RMS:", backgroundRms);
  console.log("Adaptive RMS threshold:", rmsThreshold);
}


// G: Play the reference track with AudioBufferSourceNode in micCtx.
// Both the song start and the Worklet frame timestamps now share one clock.
async function startAccompaniment() {
  const startDelaySec = 0.15;
  songBufferDuration = Number(song?.duration) || 0;

  if (song?.accompaniment) {
    const response = await fetch(audio.src);
    if (!response.ok) throw new Error("無法取得伴奏音檔。");
    const bytes = await response.arrayBuffer();
    const buffer = await micCtx.decodeAudioData(bytes);
    songBufferDuration = buffer.duration;

    songSource = micCtx.createBufferSource();
    songSource.buffer = buffer;
    songSource.connect(micCtx.destination);
  }

  songStartCtxTime = micCtx.currentTime + startDelaySec;
  if (songSource) {
    songSource.onended = () => { if (running) finish(); };
    songSource.start(songStartCtxTime);
  }
}

function stopMic() {
  if (songSource) {
    songSource.onended = null;
    try { songSource.stop(); } catch { /* already stopped */ }
    songSource.disconnect();
    songSource = null;
  }
  songStartCtxTime = null;
  songBufferDuration = 0;

  if (micWorklet) {
    micWorklet.port.onmessage = null;
    micWorklet.disconnect();
  }

  if (micSource) {
    micSource.disconnect();
  }

  stream?.getTracks().forEach(track => track.stop());

  if (micCtx && micCtx.state !== "closed") {
    micCtx.close();
  }

  micWorklet = null;
  micSource = null;
  analyser = null;
  detector = null;
  stream = null;
  micCtx = null;
}



function processAudioFrame(packet) {
  if (!running || !micCtx || !detector || songStartCtxTime === null) {
    return;
  }

  const { frame: audioFrame, contextTime } = packet;
  if (!(audioFrame instanceof Float32Array) || !Number.isFinite(contextTime)) return;
  // Window-center acquisition time, not delayed message-handling time.
  const t = contextTime - songStartCtxTime - latencySec();
  if (t < 0 || (songBufferDuration > 0 && t > songBufferDuration)) return;

  // E2: Timestamp-to-callback estimate before RMS and pitch calculation.
  // contextTime comes from the AudioWorklet (window-center timestamp).
  const captureToJsMs = E2_MODE
    ? e2AgeMs(contextTime, micCtx.currentTime)
    : null;

  // Calculate RMS
  let sum = 0;

  for (const value of audioFrame) {
    sum += value * value;
  }

  const rms = Math.sqrt(sum / audioFrame.length);

  // Detect pitch using pitchy; E2 measures the algorithm call only.
  const pitchStart = E2_MODE ? performance.now() : 0;
  const [hz, clarity] = detector.findPitch(
    audioFrame,
    micCtx.sampleRate
  );
  if (E2_MODE) {
    e2PitchSamples.push({
      songTime: t,
      durationMs: performance.now() - pitchStart,
      sampleRate: micCtx.sampleRate,
    });
    e2PipelineSamples.push({
      contextTime,
      captureToJsMs,
      captureToCanvasMs: null,
    });
  }

  // Adaptive RMS VAD
  const voiced =
    rms > rmsThreshold &&
    clarity > CLARITY_MIN &&
    hz > 60 &&
    hz < 1100;

  const midi = voiced ? hzToMidi(hz) : null;

  // Save data for backend scoring
  frames.push({
    t,
    f0_hz: voiced ? hz : null,
    midi,
    voiced,
    rms
  });

  // 逐音符判分：先收集判斷窗內（音符前後各放寬 WINDOW_PAD_SEC）的有聲格，音符唱完再由 noteResult() 取中位數判定。
  // 相鄰音符的判斷窗會重疊，所以一格可能要放進兩個音符（不能用 findIndex 只放第一個）
  if (voiced) {
    const judged = midi - tuningSemitones(song);   // 扣掉整首錄音的 tuning 偏差再判
    song.notes.forEach((n, i) => { if (inJudgeWindow(t, n)) noteStats[i].midis.push(judged); });
  }
}

// 第 i 個音符的判定結果。判斷窗結束（end + WINDOW_PAD_SEC）後再多等 2 格才判定一次並記下來：
// AudioWorklet 要湊滿 2048 樣本、再傳到主執行緒，最後幾格會比畫面時間晚到（12/02 實驗：
// 不等的話每次約 5～10 個音符判定後才收到最後幾格）。多等約 0.1 秒，使用者看不出來。
function noteResult(i) {
  const st = noteStats[i], n = song.notes[i];
  const judgeAt = n.end + WINDOW_PAD_SEC + 2 * hopSec;
  if (st.result === undefined && currentSongTime() - latencySec() >= judgeAt) {
    st.result = judgeNote(st.midis, n.midi, pitchTolerance, (n.end - n.start) / hopSec);
    if (running) onNoteJudged(i, st.result);
  }
  return st.result;
}

// ---------- 特效：連擊、粒子、評價文字 ----------
const stage = $("stage");
const fxLayer = $("fx");
const comboBox = $("combo");
const comboNum = $("combo-num");
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
// canvas 的顏色從 theme.css 的 :root 變數讀，換配色只要改 CSS（變數要用 #rrggbb，mixColor 才讀得懂）
const rootStyle = getComputedStyle(document.documentElement);
const cssColor = (name, fallback) => rootStyle.getPropertyValue(name).trim() || fallback;
const COLORS = {
  pending: cssColor("--pending", "#8a8279"),
  perfect: cssColor("--perfect", "#f2c14e"),
  great: cssColor("--great", "#5fc9a8"),
  miss: cssColor("--miss", "#c0675a"),
  skipped: cssColor("--skipped", "#3d3832"),
  now: cssColor("--accent", "#ff5a36"),
  ink: cssColor("--ink", "#f1ece4"),
  muted: cssColor("--muted", "#9b948a"),
};
// #rrggbb + 透明度 → rgba()，畫背景格線用
function withAlpha(hex, a) {
  const [r, g, b] = [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16));
  return `rgba(${r},${g},${b},${a})`;
}
const MAX_PARTICLES = 400;
let particles = [];      // {x, y, vx, vy, life, maxLife, size, color}，單位是 canvas 像素、秒
let lastFrameMs = 0;     // 上一次 draw() 的時間，用來算粒子移動的 dt
let viewport = null;     // draw() 算好的 x(t)、y(midi)，onNoteJudged() 用來找音符在畫面上的位置
let DPR = 1;
// 「唱對了」的發光不直接開/關，而是用 glow（0～1）慢慢變亮、慢慢變暗。
// 人聲每幾十毫秒就有一格偵測不到（換氣、子音），直接開關會一直閃。
const GLOW_RISE_SEC = 0.12;   // 從暗到全亮要多久
const GLOW_FALL_SEC = 0.4;    // 從全亮到全暗要多久（比較慢，短暫斷掉看不出來）
const LINE_BRIDGE_SEC = 0.12; // 音高線：沒聲音的空檔短於這個就直接連過去，不斷線
let glow = 0;
let glowNote = null;          // 正在發光的音符 index（glow 降到 0 才清掉）

// 兩個 #rrggbb 顏色之間內插，t = 0 → a、t = 1 → b
function mixColor(a, b, t) {
  const pa = [1, 3, 5].map((k) => parseInt(a.slice(k, k + 2), 16));
  const pb = [1, 3, 5].map((k) => parseInt(b.slice(k, k + 2), 16));
  return `rgb(${pa.map((v, k) => Math.round(v + (pb[k] - v) * t)).join(",")})`;
}             // 螢幕像素密度：canvas 解析度 = CSS 尺寸 × DPR，線條才不會糊

// canvas 的實際解析度跟著畫面大小走（原本固定 1200×360 再被 CSS 拉伸，音符會變形）
function fitCanvas() {
  DPR = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  const w = Math.round(rect.width * DPR), h = Math.round(rect.height * DPR);
  if (!w || !h || (canvas.width === w && canvas.height === h)) return;
  canvas.width = w;
  canvas.height = h;
  if (!running) draw();
}
new ResizeObserver(fitCanvas).observe(canvas);

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// 讓同一個 CSS 動畫可以連續重播：先拿掉 class、強制排版一次，再加回去
function replayClass(el, cls) {
  el.classList.remove(cls);
  void el.offsetWidth;
  el.classList.add(cls);
}

function stageFx(cls) {
  stage.classList.remove("flash-hit", "flash-miss", "shake");
  replayClass(stage, cls);
}

// 在特效層放一段文字（PERFECT、10 COMBO!…），動畫跑完就移除。xPct/yPct 省略 = 用 CSS 的預設位置（中央）
function spawnText(className, text, xPct, yPct) {
  const el = document.createElement("div");
  el.className = className;
  el.textContent = text;
  if (xPct !== undefined) {
    el.style.left = `${xPct}%`;
    el.style.top = `${yPct}%`;
  }
  fxLayer.append(el);
  setTimeout(() => el.remove(), 1500);
}

// 從 (x, y) 炸出 count 顆粒子；speed 調整爆開的力道
function burst(x, y, color, count, speed = 1) {
  if (REDUCED_MOTION) return;
  for (let k = 0; k < count && particles.length < MAX_PARTICLES; k++) {
    const angle = Math.random() * 2 * Math.PI;
    const v = (80 + Math.random() * 260) * speed * DPR;
    particles.push({
      x, y,
      vx: Math.cos(angle) * v,
      vy: Math.sin(angle) * v - 60 * DPR,
      life: 0,
      maxLife: 0.45 + Math.random() * 0.4,
      size: (2 + Math.random() * 3) * DPR,
      color,
    });
  }
}

function showCombo(n, bump = false) {
  comboBox.hidden = n < 2;          // 連續 2 個以上才顯示，1 個就跳 COMBO 有點吵
  comboNum.textContent = n;
  if (bump && n >= 2) replayClass(comboBox, "bump");
}

// 一個音符剛判定完（noteResult() 第一次算出結果時呼叫）：更新連擊、跳評價字、放粒子
function onNoteJudged(i, result) {
  const grade = gradeNote(result, pitchTolerance);
  if (!grade) return;                       // 未判定：不加也不斷 combo（規則見 combo.js）
  const prev = comboState.combo;
  comboState = applyGrade(comboState, grade);

  const n = song.notes[i];
  const px = viewport ? clamp(viewport.x(n.end), 0, canvas.width) : canvas.width * NOW_X;
  const py = viewport ? viewport.y(n.midi) : canvas.height / 2;
  // 左右隨機錯開一點：同一瞬間判定好幾個短音符時，字才不會疊在同一個位置
  const jitter = (Math.random() - 0.5) * 8;
  spawnText(`judge-pop ${grade}`, grade.toUpperCase(),
    clamp((100 * px) / canvas.width + jitter, 4, 96), clamp((100 * py) / canvas.height, 12, 88));

  if (grade === "miss") {
    if (prev >= 5) stageFx("flash-miss");   // 斷掉一段像樣的連擊才閃紅，零星 miss 不打擾
    showCombo(0);
    return;
  }
  burst(px, py, COLORS[grade], grade === "perfect" ? 26 : 14);
  showCombo(comboState.combo, true);

  const milestone = crossedMilestone(prev, comboState.combo);
  if (milestone) {
    spawnText("banner", `${milestone} COMBO!`);
    stageFx("shake");
    burst(canvas.width / 2, canvas.height / 2, COLORS.perfect, 50, 1.6);
    burst(canvas.width / 2, canvas.height / 2, COLORS.great, 40, 1.3);
  } else if (comboState.combo % 5 === 0) {
    stageFx("flash-hit");
  }
}

// 即時「鎖定」：最新一格有聲、而且和當下的目標音符差在容許範圍內 → 回傳那個音符的 index，否則 null。
// 這只是畫面回饋（音符發光），真正的判分仍是音符唱完後的 judgeNote()。
function liveLock(now) {
  if (!running) return null;
  const f = frames[frames.length - 1];
  if (!f?.voiced || now - latencySec() - f.t > 0.15) return null;
  const i = song.notes.findIndex((n) => f.t >= n.start && f.t < n.end);
  if (i < 0) return null;
  const cents = foldCents(f.midi - tuningSemitones(song) - song.notes[i].midi);
  return Math.abs(cents) < pitchTolerance ? i : null;
}

function roundRect(x0, y0, w, h, r) {
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x0, y0, w, h, Math.min(r, w / 2, h / 2));
  else ctx.rect(x0, y0, w, h);
}

// ---------- 畫面 ----------
function draw() {
  const W = canvas.width, H = canvas.height;
  const nowMs = performance.now();
  const dt = lastFrameMs ? Math.min(0.05, (nowMs - lastFrameMs) / 1000) : 0;
  lastFrameMs = nowMs;
  ctx.clearRect(0, 0, W, H);
  if (!song || !W || !H) return;
  const now = currentSongTime();
  const [lo, hi] = midiRange();
  const pxPerSec = W / VIEW_SEC;
  const x = (t) => W * NOW_X + (t - now) * pxPerSec;
  const y = (m) => H - ((m - lo) / (hi - lo)) * H;
  const noteH = H / (hi - lo) * 0.8;
  viewport = { x, y };

  // 背景：每個半音一條淡線，C（每個八度）稍亮；「現在」線左邊（已唱過）稍微變暗
  ctx.lineWidth = DPR;
  for (let m = Math.ceil(lo); m <= hi; m++) {
    ctx.strokeStyle = withAlpha(COLORS.ink, m % 12 === 0 ? 0.12 : 0.04);
    const yy = Math.round(y(m)) + 0.5;
    ctx.beginPath();
    ctx.moveTo(0, yy);
    ctx.lineTo(W, yy);
    ctx.stroke();
  }
  ctx.fillStyle = "rgba(0,0,0,0.22)";
  ctx.fillRect(0, 0, W * NOW_X, H);
  // 每個八度的 C 標上音名（C3、C4…），像儀器的刻度；放右邊，才不會被已唱過的音高線蓋住
  ctx.font = `${11 * DPR}px ui-monospace, "Cascadia Mono", Consolas, Menlo, monospace`;
  ctx.fillStyle = withAlpha(COLORS.muted, 0.8);
  ctx.textAlign = "right";
  for (let m = Math.ceil(lo); m <= hi; m++) {
    if (m % 12 === 0) ctx.fillText(`C${m / 12 - 1}`, W - 10 * DPR, y(m) - 4 * DPR);
  }
  ctx.textAlign = "left";

  const lock = liveLock(now);
  if (lock !== null) glowNote = lock;
  glow = lock !== null
    ? Math.min(1, glow + dt / GLOW_RISE_SEC)
    : Math.max(0, glow - dt / GLOW_FALL_SEC);
  if (glow === 0) glowNote = null;

  // 目標音符：還沒判定 = 紫、PERFECT = 金、GREAT = 青、MISS = 紅、未判定 = 灰；正在唱對的音符發青光
  song.notes.forEach((n, i) => {
    const x0 = x(n.start), x1 = x(n.end);
    if (x1 < 0 || x0 > W) return;
    const r = noteResult(i);
    const grade = r ? gradeNote(r, pitchTolerance) : null;
    const g = i === glowNote ? glow : 0;   // 這個音符的發光程度 0～1
    const base = r === undefined ? COLORS.pending : (COLORS[grade] ?? COLORS.skipped);
    ctx.save();
    ctx.globalAlpha = r === undefined ? 0.8 + 0.15 * g : 0.95;
    ctx.fillStyle = g > 0 ? mixColor(base, COLORS.great, g) : base;
    if (g > 0) {
      ctx.shadowColor = COLORS.great;
      ctx.shadowBlur = 14 * g * DPR;
    }
    roundRect(x0, y(n.midi) - noteH / 2, Math.max(2 * DPR, x1 - x0), noteH, 8 * DPR);
    ctx.fill();
    ctx.restore();
  });

  // 使用者的音高軌跡（整個八度搬到目標音附近，方便男女生對照）
  // displayMidi 會跟著上一格選八度 → 唱的音很穩時，線不會在 ±6 半音的邊界上整個八度來回跳
  ctx.save();
  ctx.strokeStyle = COLORS.ink;
  ctx.lineWidth = 3 * DPR;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.beginPath();
  let prevShown = null;   // 上一格畫的高度；null = 線斷了，下一格重新對齊目標
  let head = null;        // 最後一個有聲格的位置：畫發光的「筆尖」
  for (const f of frames) {
    const fx = x(f.t);
    if (!f.voiced) continue;              // 沒聲音的格子先跳過，下面看空檔多長再決定要不要斷線
    if (fx < 0) { prevShown = null; continue; }
    // 和上一個有聲格隔太久（真的停下來了）才斷線；短空檔直接連過去，線就不會一閃一閃
    if (head && f.t - head.t > LINE_BRIDGE_SEC) prevShown = null;
    const target = targetAt(song.notes, f.t) ?? (lo + hi) / 2;
    const shown = displayMidi(f.midi - tuningSemitones(song), target, prevShown);
    if (prevShown !== null) ctx.lineTo(fx, y(shown)); else ctx.moveTo(fx, y(shown));
    prevShown = shown;
    head = { x: fx, y: y(shown), t: f.t };
  }
  ctx.stroke();
  // 筆尖：停止出聲後 0.3 秒內慢慢淡掉，不會一下有一下沒有
  const headAge = head ? now - latencySec() - head.t : Infinity;
  if (running && headAge < 0.3) {
    ctx.globalAlpha = headAge < 0.1 ? 1 : 1 - (headAge - 0.1) / 0.2;
    ctx.fillStyle = mixColor(COLORS.ink, COLORS.great, glow);
    ctx.beginPath();
    ctx.arc(head.x, head.y, 6 * DPR, 0, 2 * Math.PI);
    ctx.fill();
    if (glow > 0.6 && Math.random() < 0.4) burst(head.x, head.y, COLORS.great, 1, 0.4);
  }
  ctx.restore();

  // 「現在」線：唱對時變青色
  ctx.save();
  ctx.fillStyle = mixColor(COLORS.now, COLORS.great, glow);   // 唱對時慢慢轉成青色
  ctx.fillRect(W * NOW_X - 1.5 * DPR, 0, 3 * DPR, H);
  ctx.restore();

  // 粒子：每顆依速度移動、受重力往下掉、越來越淡，壽命到了就移除
  if (particles.length) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";   // 疊在一起會更亮，像光點
    particles = particles.filter((pt) => (pt.life += dt) < pt.maxLife);
    for (const pt of particles) {
      pt.vy += 420 * DPR * dt;
      pt.x += pt.vx * dt;
      pt.y += pt.vy * dt;
      const fade = 1 - pt.life / pt.maxLife;
      ctx.globalAlpha = fade;
      ctx.fillStyle = pt.color;
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, pt.size * (0.5 + 0.5 * fade), 0, 2 * Math.PI);
      ctx.fill();
    }
    ctx.restore();
  }

  // 歌詞、進度、即時命中率
  const { current, next, currentLine } = lyricsAt(lyricLines, now);
  renderLyric(currentLine, current, now);
  if (nextLyric.textContent !== next) nextLyric.textContent = next;
  $("bar").style.width = `${(100 * now) / (songBufferDuration || song.duration || 1)}%`;
  // 即時命中率 = 已判定的音符中命中幾個（和結果頁一樣以音符為單位）
  const judged = song.notes.map((_, i) => noteResult(i)).filter((r) => r);
  const hits = judged.filter((r) => r.hit).length;
  $("live").textContent = `即時命中率 ${judged.length ? Math.round((100 * hits) / judged.length) : 0}%`;
}

// 卡拉 OK 跑字：有逐字時間（chars）就每字一個 <span>，唱到的字加 class "sung"；沒有就照舊顯示整行文字。
// 換行時才重建 span，之後每一幀只切換 class（不重建 DOM）。
let shownLine = null;
function renderLyric(line, text, now) {
  if (!line?.chars?.length) {
    shownLine = null;
    if (currentLyric.textContent !== text) currentLyric.textContent = text;
    return;
  }
  if (shownLine !== line) {
    shownLine = line;
    currentLyric.replaceChildren(...line.chars.map((c) => {
      const span = document.createElement("span");
      span.textContent = c.text;
      return span;
    }));
  }
  line.chars.forEach((c, i) => currentLyric.children[i]?.classList.toggle("sung", c.start <= now));
}

function loop() {
  if (!running) return;

  draw();
  if (E2_MODE && micCtx) {
    // All new audio frames have now been included in the Canvas draw commands.
    // Measure before the browser presents pixels; this is NOT display latency.
    const drawContextTime = micCtx.currentTime;
    while (e2NextUndrawnIndex < e2PipelineSamples.length) {
      const sample = e2PipelineSamples[e2NextUndrawnIndex++];
      sample.captureToCanvasMs = e2AgeMs(sample.contextTime, drawContextTime);
    }
  }
  if (!songSource && songBufferDuration > 0 && currentSongTime() >= songBufferDuration) {
    finish();
    return;
  }
  requestAnimationFrame(loop);
}

// ---------- 開始 / 結束 ----------
const MIC_ERRORS = {
  NotAllowedError: "麥克風權限被拒絕：請點網址列左邊的圖示，把麥克風改成「允許」後重新整理。也請確認 Windows 設定 > 隱私權與安全性 > 麥克風 已開啟。",
  NotFoundError: "找不到麥克風：請接上麥克風或耳機麥克風，並確認 Windows 的聲音設定裡有輸入裝置。",
  NotReadableError: "麥克風被其他程式佔用或無法啟動：請關閉視訊會議等正在用麥克風的程式後再試。",
};


$("start").onclick = async () => {
  const msg = $("msg");

  $("start").disabled = true;
  $("calibrate-latency").disabled = true;
  if (E2_MODE) {
    e2PitchSamples = [];
    e2PipelineSamples = [];
    e2NextUndrawnIndex = 0;
    $("e2-export").disabled = true;
  }

  try {
    if (!song) {
      throw new Error(
        "歌曲還沒載入，請先執行 python offline/make_demo_song.py。"
      );
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(
        "無法使用麥克風，請透過 http://localhost:8000 開啟。"
      );
    }

    pitchTolerance = Number($("difficulty").querySelector("input:checked").value);
    $("difficulty").disabled = true;

    // Step 1: Start microphone
    msg.textContent = "正在要求麥克風權限…";
    await startMic();

    // Step 2: Calibrate background noise
    msg.textContent = "正在校正環境噪音，請保持安靜 1 秒…";
    await calibrateNoise();

    // Step 3: Set up AudioWorklet
    msg.textContent = "正在初始化音訊處理…";
    await setupAudioWorklet();

    // Step 4: Reset previous recording
    resetStats();

    // Step 5: Schedule accompaniment on the mic AudioContext timeline.
    msg.textContent = "正在載入伴奏與同步音訊時鐘…";
    await startAccompaniment();

    // Step 6: Start pitch detection and drawing
    running = true;
    lastFrameMs = 0;
    $("stop").disabled = false;
    msg.textContent = "";
    spawnText("banner", "GO!");

    loop();

  } catch (e) {
    console.error(e);

    running = false;
    stopMic();

    $("start").disabled = false;
    $("stop").disabled = true;
    $("calibrate-latency").disabled = false;

    $("difficulty").disabled = false;
    $("start").disabled = !song;
    msg.textContent =
      MIC_ERRORS[e.name] ||
      `無法開始：${e.message || e.name}`;
  }
};


window.addEventListener("error", (e) => { $("msg").textContent = `程式錯誤：${e.message}`; });
window.addEventListener("unhandledrejection", (e) => { $("msg").textContent = `程式錯誤：${e.reason?.message || e.reason}`; });
$("stop").onclick = () => finish();

async function finish() {
  if (!running) return;
  running = false;
  // 中途按「結束」：後端只評這個時間以前的音符（要在 stopMic() 之前算，之後時鐘就沒了）
  const stopSec = currentSongTime() - latencySec();
  if (E2_MODE) {
    summarizeE2Pitch();
    summarizeE2Pipeline();

    // E2: 在跳轉結果頁之前，自動下載量測 CSV
    if (e2PitchSamples.length > 0) {
      exportE2PitchCsv();
    }

    if ($("e2-export")) {
      $("e2-export").disabled = e2PitchSamples.length === 0;
    }
  }
  stopMic();
  $("stop").disabled = true;
  const tolerance = pitchTolerance;
  const latency = latencyInput.value;
  $("msg").textContent = "正在評分…";
  try {
    const response = await fetch("/api/score", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        song: songId,
        offset_ms: 0,
        strict: tolerance === 50,
        stop_sec: Number.isFinite(stopSec) && stopSec > 0 ? stopSec : null,
        frames,
        label: $("trace-label").value.trim() || undefined,
      }),
    });
    if (!response.ok) throw new Error("評分失敗，請重新唱一次。");
    const result = await response.json();
    try {
      sessionStorage.setItem(RESULT_KEY, JSON.stringify({
        songId, title: song.title || songId, tolerance, latency, result,
        live: { maxCombo: comboState.maxCombo, perfect: comboState.perfect, great: comboState.great, miss: comboState.miss },
      }));
    } catch {
      throw new Error("評分已完成，但無法保存結果頁資料。請確認瀏覽器允許此網站使用分頁儲存空間。");
    }
    window.location.assign("./result.html");
  } catch (error) {
    $("msg").textContent = error.message;
  } finally {
    $("calibrate-latency").disabled = false;
    $("difficulty").disabled = false;
    $("start").disabled = false;
  }
}

loadSong();
