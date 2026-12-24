"""Check the demo score handler and the LRC path used by make_song.py."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import app as api  # noqa: E402
from offline.make_song import lyric_lines, read_lrc  # noqa: E402
from scoring import scorer  # noqa: E402


def demo_frames(song, shift=0, stop_sec=None):
    """Use the checked-in reference notes as fixed input to the score handler."""
    end = song["duration"] if stop_sec is None else stop_sec
    frames = []
    for tick in range(int(end * 50)):
        t = tick / 50
        note = next((note for note in song["notes"] if note["start"] <= t < note["end"]), None)
        frames.append(api.Frame(
            t=t,
            midi=note["midi"] + shift if note else None,
            voiced=note is not None,
            rms=0.08 if note else 0.0,
        ))
    return frames


def check_score_handler(workdir):
    song = json.loads((api.SONGS / "demo" / "song.json").read_text(encoding="utf-8"))
    stop_sec = 5.5
    traces = (
        api.Trace(song="demo", strict=False, frames=demo_frames(song), label="  驗證  "),
        api.Trace(song="demo", strict=False, frames=demo_frames(song, shift=1), label="  "),
        api.Trace(song="demo", strict=False, frames=demo_frames(song, stop_sec=stop_sec), stop_sec=stop_sec),
    )
    trace_dir = workdir / "traces"
    with patch.object(api, "TRACES", trace_dir), patch.object(scorer, "MODELS_DIR", workdir / "models"):
        with ThreadPoolExecutor(max_workers=3) as pool:
            normal, higher, partial = pool.map(api.score_trace, traces)

    recorded = [json.loads(path.read_text(encoding="utf-8")) for path in trace_dir.glob("*.json")]
    assert len(recorded) == 3
    assert [trace["label"] for trace in recorded if "label" in trace] == ["驗證"]
    assert higher["pitch"] < normal["pitch"]
    skipped = [note["index"] for note in partial["per_note"] if note.get("skipped")]
    assert skipped == [index for index, note in enumerate(song["notes"]) if note["end"] > stop_sec]
    print(f"Score handler: {normal['overall']}, {higher['overall']}, {partial['overall']}; "
          f"{len(skipped)} skipped notes; 3 separate trace files.")


def check_lrc_import(workdir):
    fixture = workdir / "fixture.lrc"
    fixture.write_text("[offset:500]\n[00:01.50]測試甲\n[00:03.00]測試乙\n", encoding="utf-8")
    assert lyric_lines(read_lrc(fixture), 4.0) == [
        {"start": 1.0, "end": 2.5, "text": "測試甲"},
        {"start": 2.5, "end": 4.0, "text": "測試乙"},
    ]
    print("make_song.py LRC: timestamps, global offset and line endings verified.")


if __name__ == "__main__":
    with TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        check_score_handler(workdir)
        check_lrc_import(workdir)
