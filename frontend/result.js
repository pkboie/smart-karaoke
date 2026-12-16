import { RESULT_KEY } from "./song-flow.js";
import { rankOf } from "./combo.js?v=1";

const $ = (id) => document.getElementById(id);

const RADAR_AXES = [
  { key: "pitch", x: 0, y: -1 },
  { key: "rhythm", x: 1, y: 0 },
  { key: "contour", x: 0, y: 1 },
  { key: "expression", x: -1, y: 0 },
];

function drawRadar(values) {
  const canvas = $("score-radar");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  ctx.clearRect(0, 0, canvas.width, canvas.height);   // 動畫會一直重畫，先清掉上一幀
  const center = canvas.width / 2;
  const radius = center - 12;
  const palette = getComputedStyle(canvas);
  const pointsAt = (scales) => RADAR_AXES.map(({ x, y }, i) => [
    center + x * radius * scales[i],
    center + y * radius * scales[i],
  ]);

  function tracePolygon(points) {
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (const point of points.slice(1)) ctx.lineTo(...point);
    ctx.closePath();
  }

  ctx.lineJoin = "round";
  ctx.lineWidth = 2;
  ctx.strokeStyle = palette.getPropertyValue("--radar-grid").trim();
  for (const scale of [0.25, 0.5, 0.75, 1]) {
    tracePolygon(pointsAt(RADAR_AXES.map(() => scale)));
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(center, center - radius);
  ctx.lineTo(center, center + radius);
  ctx.moveTo(center - radius, center);
  ctx.lineTo(center + radius, center);
  ctx.stroke();

  const points = pointsAt(values);
  tracePolygon(points);
  ctx.fillStyle = palette.getPropertyValue("--radar-fill").trim();
  ctx.fill();
  ctx.strokeStyle = palette.getPropertyValue("--radar-outline").trim();
  ctx.lineWidth = 4;
  ctx.stroke();

  ctx.fillStyle = palette.getPropertyValue("--radar-marker").trim();
  for (const [x, y] of points) {
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, 2 * Math.PI);
    ctx.fill();
  }
}

// cent → 半音（100 cent = 1 個半音），規則和 scoring/scorer.py 的 semitone_text 相同
function semitoneText(cents) {
  const c = Math.abs(cents);
  if (c < 45) return "一點點";
  if (c < 75) return "約半個半音";
  return `約 ${Math.round(c / 50) / 2} 個半音`;
}

function toleranceText(cents) {
  return cents === 50 ? "半個半音" : `${cents / 100} 個半音`;
}

function renderNotes(notes, tolerance) {
  let hits = 0;
  let misses = 0;
  const items = notes.map((note, i) => {
    const item = document.createElement("li");
    item.style.setProperty("--i", Math.min(i, 60));   // 逐張浮現；超過 60 張就不再延遲，避免等太久
    const lyric = document.createElement("strong");
    const status = document.createElement("span");
    const time = document.createElement("span");
    lyric.textContent = note.lyric || `第 ${note.index + 1} 音`;
    status.className = "note-status";
    time.className = "note-time";
    time.textContent = `${note.start.toFixed(1)} 秒`;
    if (note.cent_error == null || note.coverage < 0.3) {
      status.textContent = "未判定";
    } else if (Math.abs(note.cent_error) < tolerance) {
      status.textContent = "命中";
      item.className = "note-hit";
      hits += 1;
    } else {
      const direction = note.cent_error > 0 ? "偏高" : "偏低";
      status.textContent = `${direction}${semitoneText(note.cent_error)}`;
      status.title = `${Math.round(Math.abs(note.cent_error))} cent`;
      item.className = "note-miss";
      misses += 1;
    }
    item.append(lyric, status, time);
    return item;
  });
  $("note-results").replaceChildren(...items);
  $("note-counts").textContent = `容許誤差 ${toleranceText(tolerance)}（鋼琴相鄰兩鍵＝1 個半音）· 命中 ${hits} · 偏離 ${misses} · 未判定 ${notes.length - hits - misses}`;
  $("note-summary").hidden = !notes.length;
}

const ASPECT_LABELS = { pitch: "音準", rhythm: "節奏", contour: "旋律走向", expression: "表現力" };

// 有 advice（依面向分組）就分組顯示；舊版結果只有 tips 時照舊逐條列出。
function renderAdvice(result) {
  const advice = result.advice;
  if (!advice) {
    return (result.tips ?? []).map((tip) => {
      const item = document.createElement("li");
      item.textContent = tip;
      return item;
    });
  }
  const items = (advice.general ?? []).map((tip) => {
    const item = document.createElement("li");
    item.textContent = tip;
    return item;
  });
  for (const [key, label] of Object.entries(ASPECT_LABELS)) {
    const tips = advice[key] ?? [];
    if (!tips.length) continue;
    const item = document.createElement("li");
    item.className = "tip-aspect";
    const head = document.createElement("b");
    head.textContent = label;
    const list = document.createElement("ul");
    list.replaceChildren(...tips.map((tip) => {
      const li = document.createElement("li");
      li.textContent = tip;
      return li;
    }));
    item.append(head, list);
    items.push(item);
  }
  return items;
}

// 總分從 0 跑到最終分數、雷達圖同時長出來，跑完再「蓋」上等級印章
function revealScores(overall, radarValues) {
  const target = Number(overall);
  const rank = $("rank");
  const finish = () => {
    $("s-overall").textContent = overall;
    $("m-overall").value = target;
    drawRadar(radarValues);
    rank.textContent = rankOf(target);
    rank.dataset.rank = rank.textContent;
    rank.classList.add("stamp");
  };
  if (!Number.isFinite(target) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    finish();
    return;
  }
  const DURATION_MS = 1200;
  const t0 = performance.now();
  const step = (nowMs) => {
    const k = Math.min(1, (nowMs - t0) / DURATION_MS);
    const eased = 1 - (1 - k) ** 3;            // ease-out：一開始跑很快，接近終點變慢
    if (k >= 1) { finish(); return; }
    $("s-overall").textContent = Math.round(target * eased);
    $("m-overall").value = target * eased;
    drawRadar(radarValues.map((v) => v * eased));
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// 演唱時的連擊統計（main.js 存進 sessionStorage 的 live）；舊版結果沒有這欄就不顯示
function renderLiveStats(live) {
  if (!live) return;
  for (const key of ["maxCombo", "perfect", "great", "miss"]) {
    const id = key === "maxCombo" ? "ls-combo" : `ls-${key}`;
    $(id).textContent = live[key] ?? 0;
  }
  $("live-stats").hidden = false;
}

function loadResult() {
  try {
    return JSON.parse(sessionStorage.getItem(RESULT_KEY));
  } catch {
    return null;
  }
}

const saved = loadResult();
if (saved?.songId && saved.result) {
  const { songId, title, tolerance, latency, result } = saved;
  $("result-song").textContent = title || songId;
  $("retry").href = `./?${new URLSearchParams({ difficulty: tolerance, latency })}`;

  const radarValues = RADAR_AXES.map(({ key }) => {
    const score = result[key];
    $(`s-${key}`).textContent = score ?? "-";
    return Number.isFinite(score) ? Math.min(100, Math.max(0, score)) / 100 : 0;
  });
  revealScores(result.overall, radarValues);
  renderLiveStats(saved.live);
  $("tips").replaceChildren(...renderAdvice(result));
  renderNotes(result.per_note ?? [], tolerance);
  $("result").hidden = false;
} else {
  $("result-status").hidden = false;
}
