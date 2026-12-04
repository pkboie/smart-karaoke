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


def cropped_reference(song: str, spec: dict) -> dict:
    p = reference_path(song)
    ref = json.loads(p.read_text(encoding='utf-8'))
    for field in ('start_sec', 'end_sec', 'target_duration_sec'):
        if spec.get(field) is None:
            raise RuntimeError(f'{song}: {field} missing in {CFG_PATH}; cannot safely align automatically')
    start, end, target = (float(spec[f]) for f in ('start_sec', 'end_sec', 'target_duration_sec'))
    if not (0 <= start < end <= float(ref['duration']) and 1 < target < 600):
        raise ValueError(f'{song}: invalid interval / duration: {start}, {end}, {target}')
    scale = target / (end - start)
    if not 0.5 <= scale <= 2.0:
        raise ValueError(f'{song}: implausible tempo scale {scale:.3f}; inspect segment')
    notes = []
    for note in ref['notes']:
        a = max(start, float(note['start']))
        b = min(end, float(note['end']))
        if b - a < 0.05:
            continue
        n = dict(note)
        n['start'] = round((a - start) * scale, 3)
        n['end'] = round((b - start) * scale, 3)
        if n['end'] > n['start']:
            notes.append(n)
    if len(notes) < 10:
        raise RuntimeError(f'{song}: only {len(notes)} aligned notes, wrong song section?')
    return {'title': f'{song} E4 independently aligned original',
            'duration': target, 'notes': notes}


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
        'notes': ('Independent original vocals as references. Manual excerpt matching required. '
                  'Check alignment quality before calling LOSO unbiased; per-singer offset/key shift '
                  'still uses each evaluation audio as an input feature transform.'),
        'feature_source_sha256': feature_hash, 'alignments': provenance},
        ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'SUCCESS: 132 rows, {len(combined.columns)} columns -> {OUT_PATH}', flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true', help='Extract independent original notes and alignment template')
    action.add_argument('--build', action='store_true', help='Build label-free features using independently curated alignment')
    parser.add_argument('--method', choices=['pyin', 'yin', 'crepe'], default='pyin')
    parser.add_argument('--force', action='store_true', help='Explicitly recompute stale or existing caches')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.method, args.force)
    else:
        build(args.force)


if __name__ == '__main__':
    main()
