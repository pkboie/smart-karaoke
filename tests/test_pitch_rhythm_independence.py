"""Regression check for W3 global-transposition -> false Rhythm deduction.

Place in tests/test_w3_pitch_rhythm_independence.py and run from repo root:
    .venv\\Scripts\\python.exe tests/test_w3_pitch_rhythm_independence.py
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scoring.features import extract_features
from scoring.scorer import rule_scores


def frames(notes, pitch_shift=0.0, time_shift=0.0):
    out = []
    for note in notes:
        for t in np.arange(note['start'], note['end'] - 0.01, 0.01):
            out.append({'t': float(t + time_shift),
                        'midi': float(note['midi'] + pitch_shift),
                        'voiced': True, 'rms': 0.12})
    return out


def evaluate(song, sample):
    f = extract_features(song, sample, apply_key_shift=False,
                         apply_global_offset=False)
    return f, rule_scores(f)


def main():
    notes = [
        {'start': round(1.0 + i * 0.9, 3),
         'end': round(1.0 + i * 0.9 + 0.65, 3),
         'midi': m, 'lyric': ''}
        for i, m in enumerate([60, 62, 64, 65, 67, 65, 64, 62, 60, 62, 64, 67])
    ]
    song = {'duration': 13.0, 'notes': notes}
    cases = {
        'baseline': frames(notes),
        'pitch_plus_100c': frames(notes, pitch_shift=1),
        'pitch_plus_200c': frames(notes, pitch_shift=2),
        'pitch_minus_100c': frames(notes, pitch_shift=-1),
        'delay_350ms': frames(notes, time_shift=0.35),
    }
    results = {name: evaluate(song, sample) for name, sample in cases.items()}
    print(f"{'case':<20} {'rhythm_ms':>12} {'rhythm_score':>14} {'pitch_score':>12}")
    for name, (f, s) in results.items():
        print(f"{name:<20} {f['rhythm']['median_abs_onset_ms']:>12.1f} "
              f"{s['rhythm']:>14} {s['pitch']:>12}")
    baseline_f, baseline_s = results['baseline']
    for name in ('pitch_plus_100c', 'pitch_plus_200c', 'pitch_minus_100c'):
        f, s = results[name]
        assert abs(f['rhythm']['median_abs_onset_ms'] -
                   baseline_f['rhythm']['median_abs_onset_ms']) <= 1e-6, name
        assert s['rhythm'] == baseline_s['rhythm'], name
    assert results['pitch_plus_200c'][1]['pitch'] < baseline_s['pitch'], (
        'The patch must NOT erase pitch penalties!')
    print('PASS: Global pitch shifts leave Rhythm unchanged and Pitch still penalizes.')
    delayed = results['delay_350ms'][1]['rhythm']
    if delayed >= baseline_s['rhythm']:
        print('WARNING: delay 350ms did not reduce Rhythm in this synthetic case; '
              'existing onset/DTW sensitivity needs separate investigation.')
    else:
        print('PASS: 350ms delayed onset still reduces Rhythm.')


if __name__ == '__main__':
    main()
