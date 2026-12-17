"""後端伺服器（負責人：#5、#3）。

同時提供：
- 網頁（frontend/）
- 歌曲檔案（data/songs/<id>/song.json、accompaniment.wav）
- API：GET /api/songs、POST /api/score

啟動：uvicorn backend.app:app --reload --port 8000
然後打開 http://localhost:8000
（一定要用 localhost，瀏覽器才允許使用麥克風）
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features  # noqa: E402
from scoring.scorer import score  # noqa: E402

SONGS = ROOT / "data" / "songs"
TRACES = ROOT / "data" / "traces"
app = FastAPI(title="Smart Karaoke")


class Frame(BaseModel):
    t: float
    f0_hz: float | None = None
    midi: float | None = None
    voiced: bool = False
    rms: float = 0.0


class Trace(BaseModel):
    song: str
    offset_ms: float = 0.0
    strict: bool = True
    stop_sec: float | None = None   # 中途停止時的歌曲時間；只評這之前的音符
    frames: list[Frame]
    label: str | None = None

    @field_validator("label")
    @classmethod
    def normalize_label(cls, label: str | None) -> str | None:
        if label is None:
            return None
        return label.strip() or None


@app.get("/api/songs")
def list_songs():
    out = []
    for d in sorted(SONGS.glob("*/song.json")):
        meta = json.loads(d.read_text(encoding="utf-8"))
        # 只列可以唱的歌：song.json 寫的伴奏檔案要真的存在（song1～5 只有音符、沒有伴奏）
        accompaniment = meta.get("accompaniment")
        if not accompaniment or not (d.parent / accompaniment).is_file():
            continue
        # song.json 寫 "hidden": true 的歌不列在選歌頁（資料夾留著給實驗用，例如 song2、song6 已由完整版取代）
        if meta.get("hidden"):
            continue
        out.append({"id": d.parent.name, "title": meta.get("title", d.parent.name)})
    return out


@app.post("/api/score")
def score_trace(trace: Trace):
    path = SONGS / trace.song / "song.json"
    if not path.exists():
        raise HTTPException(404, f"找不到歌曲 {trace.song}")
    song = json.loads(path.read_text(encoding="utf-8"))
    frames = [f.model_dump() for f in trace.frames]

    # 每次演唱都存下來：之後可當作實驗資料（#3、#6 會用到）
    TRACES.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    trace_prefix = f"{path.parent.name}_{timestamp}"
    if trace.label:
        filename_label = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', trace.label)[:32]
        trace_prefix = f"{trace_prefix}_{filename_label}"
    trace_path = TRACES / f"{trace_prefix}_{uuid4().hex}.json"
    payload = trace.model_dump_json(exclude={"label"} if trace.label is None else None)
    trace_file = trace_path.open("x", encoding="utf-8")
    try:
        with trace_file:
            trace_file.write(payload)
    except OSError:
        trace_path.unlink(missing_ok=True)
        raise

    feats = extract_features(song, frames, offset_ms=trace.offset_ms, stop_sec=trace.stop_sec)
    result = score(feats, strict=trace.strict)
    result["per_note"] = feats["per_note"]
    return result



class NoCacheStaticFiles(StaticFiles):
    """網頁檔加上 Cache-Control: no-cache：瀏覽器每次都會用 ETag 回來確認，
    檔案沒改只回 304（不重傳），有改就拿新版，不會沿用舊的 HTML／JS。"""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


# 歌曲檔（song.json、歌詞、音檔）也要 no-cache：改了歌名或音符後，瀏覽器才不會沿用舊的 song.json
SONGS.mkdir(parents=True, exist_ok=True)
app.mount("/songs", NoCacheStaticFiles(directory=SONGS), name="songs")
app.mount("/", NoCacheStaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
