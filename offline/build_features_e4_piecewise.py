"""E4 independent-original reference feature pipeline.

Run from smart-karaoke repository root:
    .venv\\Scripts\\python.exe offline/build_features_e4_leakfree.py --prepare
    # Review/fill data/features/e4_reference_alignment.json with independently annotated
    # matching original-song time intervals for the Acapella performance excerpts.
    .venv\\Scripts\\python.exe offline/build_features_e4_leakfree.py --build

No human labels are read. No existing song.json or features CSV is overwritten.
IMPORTANT: Valid reference alignment is mandatory; the pipeline will not guess offsets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SONGS = [f"song{i}" for i in range(1, 7)]
REF_DIR = ROOT / 'data' / 'features' / 'e4_independent_references'
CFG_PATH = ROOT / 'data' / 'features' / 'e4_reference_alignment.json'
OUT_PATH = ROOT / 'data' / 'features' / 'features_e4_leakfree.csv'
ARROW_ROOT = ROOT / 'data' / 'datasets' / 'acapella_hf'
HOP = 0.05


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fd:
        for chunk in iter(lambda: fd.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def reference_path(song: str) -> Path:
    return REF_DIR / f'{song}_full_original.json'


def prepare(method: str, force: bool) -> None:
    import librosa
    from scoring.pitch_utils import detect_pitch, hz_to_midi, segment_notes
    REF_DIR.mkdir(parents=True, exist_ok=True)
    for song in SONGS:
        source = ROOT / 'data' / 'songs' / song / 'vocals.wav'
        if not source.is_file():
            raise FileNotFoundError(source)
        dest = reference_path(song)
        sha = file_sha256(source)
        if dest.exists() and not force:
            obj = json.loads(dest.read_text(encoding='utf-8'))
            if obj.get('e4_metadata', {}).get('vocals_sha256') == sha and obj.get('e4_metadata', {}).get('method') == method:
                print(f'[{song}] cached reference: {len(obj["notes"])} notes', flush=True)
                continue
            raise RuntimeError(f'{dest} is stale; use --force only after checking the input changed')
        print(f'[{song}] detecting independent original pitch ({method})...', flush=True)
        y, sr = librosa.load(source, sr=22050, mono=True)
        times, f0, _, _ = detect_pitch(y, sr, method=method)
        notes = segment_notes(times, hz_to_midi(f0))
        if len(notes) < 10:
            raise RuntimeError(f'{song}: only {len(notes)} notes; inspect original vocal extraction')
        obj = {
            'title': f'{song} independent-original E4',
            'duration': round(len(y) / sr, 3),
            'notes': notes,
            'e4_metadata': {
                'reference_type': 'external_original_vocals',
                'relative_source': str(source.relative_to(ROOT)).replace('\\', '/'),
                'vocals_sha256': sha,
                'method': method,
            },
        }
        dest.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'[{song}] saved {len(notes)} notes -> {dest}', flush=True)
    if not CFG_PATH.exists():
        template = {
            '_instructions': ('Independently listen/inspect original and Acapella excerpts. Fill start_sec, end_sec and '
                              'target_duration_sec for each song. Do not consult labels or model test scores. '
                              'start/end: matching interval in FULL original vocals; target duration: Acapella excerpt '
                              'timeline length. Do not infer these from singer ratings.'),
            'songs': {song: {'start_sec': None, 'end_sec': None, 'target_duration_sec': None,
                             'alignment_source': 'manual_ear_or_independent_score'} for song in SONGS},
        }
        CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CFG_PATH.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'Alignment template created: {CFG_PATH}', flush=True)
    print('Prepared all 6 independent references. Fill alignment JSON, then run --build.', flush=True)


def load_config() -> dict:
    if not CFG_PATH.is_file():
        raise RuntimeError(f'Missing {CFG_PATH}; run --prepare first')
    cfg = json.loads(CFG_PATH.read_text(encoding='utf-8'))
    if set(cfg.get('songs', {})) != set(SONGS):
        raise RuntimeError('Alignment JSON must contain exactly song1..song6')
    return cfg


def _seconds_map(t: float, knots: list[tuple[float, float]]) -> float:
    """Map original seconds -> Acapella seconds with local piecewise slopes.

    Outside anchored positions, extrapolate with nearest slope. Knots must be
    independently reviewed; this routine cannot authenticate alignment.
    """
    import bisect
    xs = [x for x, _ in knots]
    k = max(0, min(len(xs) - 2, bisect.bisect_right(xs, t) - 1))
    x0, y0 = knots[k]
    x1, y1 = knots[k + 1]
    return y0 + (t - x0) * (y1 - y0) / (x1 - x0)


def cropped_reference(song: str, spec: dict) -> dict:
    p = reference_path(song)
    ref = json.loads(p.read_text(encoding='utf-8'))
    for field in ('start_sec', 'end_sec', 'target_duration_sec'):
        if spec.get(field) is None:
            raise RuntimeError(f'{song}: {field} missing in {CFG_PATH}')
    start, end, target = (float(spec[f]) for f in ('start_sec', 'end_sec', 'target_duration_sec'))
    if not (0 <= start < end <= float(ref['duration']) and 1 < target < 600):
        raise ValueError(f'{song}: invalid interval / duration: {start}, {end}, {target}')

    anchors = spec.get('anchors')
    if anchors:
        # Explicit correspondence anchors are in ORIGINAL and QUERY seconds.
        knots = [(float(a['original_sec']), float(a['target_sec'])) for a in anchors]
        knots.sort()
        if len(knots) < 2 or any(x1 <= x0 or y1 <= y0 for (x0, y0), (x1, y1) in zip(knots, knots[1:])):
            raise ValueError(f'{song}: anchors must strictly increase in both clocks')
        if any(not (start <= x <= end and 0 <= y <= target) for x, y in knots):
            raise ValueError(f'{song}: anchor outside valid original/target interval')
        for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
            tempo_ratio = (x1 - x0) / (y1 - y0)
            if not 0.6 <= tempo_ratio <= 1.8:
                raise ValueError(f'{song}: unexpected local tempo ratio {tempo_ratio:.2f}')
        # Include boundaries so that all notes map exactly into target duration.
        knots = [(start, 0.0), *knots, (end, target)]
        if any(x1 <= x0 or y1 <= y0 for (x0, y0), (x1, y1) in zip(knots, knots[1:])):
            raise ValueError(f'{song}: inferred boundary conflicts with anchors')
    else:
        ratio = (end - start) / target
        if not 0.5 <= ratio <= 2.0:
            raise ValueError(f'{song}: implausible global tempo ratio {ratio:.2f}')
        knots = [(start, 0.0), (end, target)]

    notes = []
    for note in ref['notes']:
        a = max(start, float(note['start']))
        b = min(end, float(note['end']))
        if b - a < 0.05:
            continue
        n = dict(note)
        n['start'] = round(_seconds_map(a, knots), 3)
        n['end'] = round(_seconds_map(b, knots), 3)
        if n['end'] > n['start']:
            notes.append(n)
    if len(notes) < 10:
        raise RuntimeError(f'{song}: only {len(notes)} aligned notes, wrong song section?')
    return {'title': f'{song} E4 independent original (reviewed time warp)',
            'duration': target, 'notes': notes}


# All values below were supplied in conversation and are MANUALLY REVIEWED
# candidate regions, not precise note-level ground truth. The three 10-second
# song1 comparisons are taken from the initial, middle, and final query excerpts.
REVIEWED = {
    'song1': {'start_sec': 32.6, 'end_sec': 120.6, 'target_duration_sec': 77.01,
              'anchors': [
                  {'original_sec': 42.0, 'target_sec': 7.7},
                  {'original_sec': 52.0, 'target_sec': 17.7},
                  {'original_sec': 75.0, 'target_sec': 34.7},
                  {'original_sec': 85.0, 'target_sec': 44.7},
                  {'original_sec': 104.0, 'target_sec': 61.6},
                  {'original_sec': 114.0, 'target_sec': 71.6},
              ], 'alignment_source': 'manual_3_segment_listening_approximate_using_test_singer0'},
    'song2': {'start_sec': 30.1, 'end_sec': 106.4, 'target_duration_sec': 72.45},
    'song3': {'start_sec': 12.3, 'end_sec': 110.5, 'target_duration_sec': 98.21},
    'song4': {'start_sec': 149.2, 'end_sec': 244.8, 'target_duration_sec': 95.53},
    'song5': {'start_sec': 11.7, 'end_sec': 112.8, 'target_duration_sec': 100.89},
    'song6': {'start_sec': 10.4, 'end_sec': 87.3, 'target_duration_sec': 76.74},
}


def configure_reviewed() -> None:
    """Populate reviewed approximate intervals, preserving a backup and prior settings."""
    cfg = load_config()
    already = [s for s in SONGS if cfg['songs'][s].get('start_sec') is not None]
    if already:
        raise RuntimeError(f'Existing configured intervals for {already}; refuse overwrite. Edit JSON manually.')
    backup = CFG_PATH.with_suffix('.before_reviewed.bak.json')
    if backup.exists():
        raise RuntimeError(f'Backup exists, refusing overwrite: {backup}')
    backup.write_bytes(CFG_PATH.read_bytes())
    for song, settings in REVIEWED.items():
        cfg['songs'][song].update(settings)
        if song != 'song1':
            cfg['songs'][song]['alignment_source'] = 'v2_chroma_candidate_manually_listened_using_test_singer0'
    cfg['_limitations'] = ('Alignment candidates used held-out singer 0 audio; transductive, NOT strict '
                           'inductive leak-free LOSO. Song1 anchors approximate; other songs use '
                           'one global time stretch. Inspect alignment diagnostics before reporting.')
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Configured reviewed approximate regions. Backup: {backup}', flush=True)


def check_alignment() -> None:
    """Print note coverage and obvious issues without calculating 132 features."""
    cfg = load_config()
    for song in SONGS:
        spec = cfg['songs'][song]
        ref = cropped_reference(song, spec)
        notes = ref['notes']
        covered = sum(float(n['end'])-float(n['start']) for n in notes)
        print(f'[{song}] {len(notes)} notes, summed note durations={covered:.1f}s; '
              f'output span={min(n["start"] for n in notes):.1f}..{max(n["end"] for n in notes):.1f}s '
              f'/ {ref["duration"]:.1f}s, anchors={len(spec.get("anchors", []))}', flush=True)
    print('DIAGNOSTIC ONLY: these checks do not establish note-level correctness or strict LOSO.', flush=True)


def build(force: bool) -> None:
    from scoring.extract_dataset import read_arrow_audio, audio_to_frames
    from scoring.features import extract_features, flatten

    cfg = load_config()
    baseline = ROOT / 'data' / 'features' / 'features_v2.csv'
    col_order = pd.read_csv(baseline, nrows=0, encoding='utf-8-sig').columns.tolist() if baseline.exists() else None
    REF_DIR.mkdir(parents=True, exist_ok=True)
    feature_hash = file_sha256(ROOT / 'scoring' / 'features.py')
    frames_hash = file_sha256(ROOT / 'scoring' / 'extract_dataset.py')
    results = []
    provenance = []
    for song in SONGS:
        ref = cropped_reference(song, cfg['songs'][song])
        arrow_files = sorted((ARROW_ROOT / song).glob('*.arrow'))
        if not arrow_files:
            raise FileNotFoundError(f'No Arrow file for {song}: {ARROW_ROOT / song}')
        ref_sha = file_sha256(reference_path(song))
        config_sha = hashlib.sha256(json.dumps(cfg['songs'][song], sort_keys=True).encode()).hexdigest()
        arrow_shas = {str(p.relative_to(ROOT)).replace('\\', '/'): file_sha256(p) for p in arrow_files}
        fingerprint = hashlib.sha256(json.dumps({'ref': ref_sha, 'config': config_sha, 'feature': feature_hash,
                        'frames': frames_hash, 'arrow': arrow_shas}, sort_keys=True).encode()).hexdigest()
        cache = REF_DIR / f'{song}_features.csv'
        meta = REF_DIR / f'{song}_features.meta.json'
        if cache.is_file() and meta.is_file() and not force and json.loads(meta.read_text(encoding='utf-8')).get('fingerprint') == fingerprint:
            df = pd.read_csv(cache, encoding='utf-8-sig')
            print(f'[{song}] using validated cache', flush=True)
        else:
            records = {}
            for ap in arrow_files:
                for singer_id, y, sr in read_arrow_audio(ap):
                    if singer_id in records:
                        raise RuntimeError(f'{song}: duplicate singer_id {singer_id}')
                    records[singer_id] = (y, sr)
            if set(records) != set(range(22)):
                raise RuntimeError(f'{song}: expected 22 singers 0..21, found {sorted(records)}')
            rows = []
            for i, sid in enumerate(sorted(records), start=1):
                print(f'[{song}] singer {sid}, {i}/22', flush=True)
                y, sr = records[sid]
                frames = audio_to_frames(y, sr, 'pyin')
                feats = flatten(extract_features(ref, frames, apply_key_shift=True, apply_global_offset=True))
                rows.append({'song': song, 'singer_id': sid, **feats})
            df = pd.DataFrame(rows)
            tmp = cache.with_suffix('.csv.tmp')
            df.to_csv(tmp, index=False, encoding='utf-8-sig')
            tmp.replace(cache)
            meta.write_text(json.dumps({'fingerprint': fingerprint, 'reference_sha256': ref_sha,
                'feature_source_sha256': feature_hash, 'arrow_sha256': arrow_shas,
                'alignment': cfg['songs'][song]}, indent=2), encoding='utf-8')
        if len(df) != 22 or set(df['singer_id']) != set(range(22)):
            raise RuntimeError(f'{song}: bad cache shape')
        results.append(df)
        provenance.append({'song': song, 'reference': str(reference_path(song).relative_to(ROOT)).replace('\\', '/'),
                           'start_sec': cfg['songs'][song]['start_sec'],
                           'end_sec': cfg['songs'][song]['end_sec'],
                           'target_duration_sec': cfg['songs'][song]['target_duration_sec'],
                           'alignment_source': cfg['songs'][song].get('alignment_source', '')})
    combined = pd.concat(results, ignore_index=True)
    if len(combined) != 132 or combined[['song', 'singer_id']].duplicated().any():
        raise RuntimeError('Expected 132 unique (song, singer_id) rows')
    numbers = combined.select_dtypes(include=[np.number]).to_numpy(dtype=float)
    if not np.isfinite(numbers).all():
        raise RuntimeError('NaN or infinite numeric features')
    if col_order:
        missing = set(col_order) - set(combined.columns)
        if missing:
            raise RuntimeError(f'Missing features_v2 columns: {sorted(missing)}')
        combined = combined[col_order]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_PATH.with_suffix('.csv.tmp')
    combined.to_csv(tmp, index=False, encoding='utf-8-sig')
    tmp.replace(OUT_PATH)
    (REF_DIR / 'e4_provenance.json').write_text(json.dumps({
        'no_human_labels_used': True,
        'strict_inductive_loso': False,
        'test_audio_used_for_alignment': True,
        'notes': ('Independent original vocals as references. Manual excerpt matching required. '
                  'This is transductive (held-out singer 0 used for coarse alignment): do NOT call LOSO unbiased. Per-singer offset/key shift '
                  'still uses each evaluation audio as an input feature transform.'),
        'feature_source_sha256': feature_hash, 'alignments': provenance},
        ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'SUCCESS: 132 rows, {len(combined.columns)} columns -> {OUT_PATH}', flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true', help='Extract independent original notes and alignment template')
    action.add_argument('--build', action='store_true', help='Build label-free features using independently curated alignment')
    action.add_argument('--configure-reviewed', action='store_true', help='Backup and set six reviewed approximate candidate alignments')
    action.add_argument('--check-alignment', action='store_true', help='Inspect mapped note coverage without building features')
    parser.add_argument('--method', choices=['pyin', 'yin', 'crepe'], default='pyin')
    parser.add_argument('--force', action='store_true', help='Explicitly recompute stale or existing caches')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.method, args.force)
    elif args.configure_reviewed:
        configure_reviewed()
    elif args.check_alignment:
        check_alignment()
    else:
        build(args.force)


if __name__ == '__main__':
    main()
