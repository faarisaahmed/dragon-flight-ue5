"""Slice VocalSet (CC BY 4.0) singer recordings into single sustained vowel
notes and build SFZ maps for the kulning voice and the four choir parts.

For every file: YIN pitch track -> stable runs (straight tone) -> slices
with singer, technique, vowel, MIDI note, cents offset, pitch std, length.
Each part/vowel SFZ maps every key to the nearest slice of *each* singer
(within +-2 semitones), one singer per round-robin position, so a stack of
unison 'copies' with consecutive round-robin indices is a stack of
different people (MUSIC.md 6.2: 4-9 different singers per part).

Output: Data/Downloads/MusicSamples/_built/VocalSet/
"""
import glob
import json
import os
import re
import sys

import numpy as np
import soundfile as sf
import soxr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pitch as P  # noqa: E402
from build_libs import write_sfz  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'Data', 'Downloads', 'MusicSamples', 'VocalSet', 'raw', 'FULL')
OUT = os.path.join(ROOT, 'Data', 'Downloads', 'MusicSamples', '_built', 'VocalSet')

TECH_LONG = {'straight': 'soft', 'pp': 'soft', 'forte': 'loud'}
TECH_SCALE = {'straight': 'soft', 'slow_piano': 'soft', 'slow_forte': 'loud'}
VOWELS = ('a', 'e', 'i', 'o', 'u')

PARTS = {
    # name: (sex, lo, hi, prefer)
    'soprano': ('female', 60, 81),
    'alto': ('female', 53, 74),
    'tenor': ('male', 48, 69),
    'bass': ('male', 38, 62),
    'female_high': ('female', 67, 86),
}


def stable_runs(x, sr, min_len, max_std=25.0):
    asr = 24000
    y = soxr.resample(x, sr, asr)
    hop = 240
    f0, ap = P.yin(y, asr, fmin=70, fmax=1400, frame=2048, hop=hop, thresh=0.15)
    n = len(f0)
    if n == 0:
        return []
    rms = np.array([np.sqrt(np.mean(y[i * hop:i * hop + 2048] ** 2) + 1e-20) for i in range(n)])
    db = 20 * np.log10(rms)
    peak = np.percentile(db, 99)
    with np.errstate(invalid='ignore', divide='ignore'):
        fm = 69 + 12 * np.log2(f0 / 440.0)
    ok = np.isfinite(fm) & (ap < 0.25) & (db > peak - 30)
    runs = []
    i = 0
    while i < n:
        if not ok[i]:
            i += 1
            continue
        ref = fm[i]
        j = i
        while j < n and ok[j] and abs(fm[j] - ref) < 0.6:
            ref = 0.9 * ref + 0.1 * fm[j]
            j += 1
        if (j - i) * hop / asr >= min_len:
            seg = fm[i:j]
            k = max(1, (j - i) // 10)
            core = seg[k:-k] if len(seg) > 3 * k else seg
            med = float(np.median(core))
            # trim onset scoops / offset falls: keep only frames within 35 c of the note
            inside = np.nonzero(np.abs(fm[i:j] - med) < 0.35)[0]
            if len(inside):
                i2, j2 = i + int(inside[0]), i + int(inside[-1]) + 1
                core2 = fm[i2:j2]
                core2 = core2[np.isfinite(core2)]
                std = float(np.std((core2 - med) * 100)) if len(core2) else 999.0
                if (j2 - i2) * hop / asr >= min_len and std <= max_std:
                    runs.append((i2 * hop / asr, j2 * hop / asr, med, std, float(np.median(db[i2:j2]))))
        i = max(j, i + 1)
    return runs


def build(verbose=True):
    os.makedirs(os.path.join(OUT, 'slices'), exist_ok=True)
    slices = []
    files = []
    for singer_dir in sorted(glob.glob(os.path.join(SRC, '*'))):
        singer = os.path.basename(singer_dir)
        sex = 'female' if singer.startswith('female') else 'male'
        for tech, layer in TECH_LONG.items():
            for f in sorted(glob.glob(os.path.join(singer_dir, 'long_tones', tech, '*.wav'))):
                files.append((singer, sex, 'long_' + tech, layer, f, 0.8))
        for tech, layer in TECH_SCALE.items():
            for f in sorted(glob.glob(os.path.join(singer_dir, 'scales', tech, '*.wav'))):
                files.append((singer, sex, 'scale_' + tech, layer, f, 0.3))
    rejected_octave = [0]
    for singer, sex, tech, layer, f, min_len in files:
        m = re.search(r'_([aeiou])\.wav$', f)
        if not m:
            continue
        vowel = m.group(1)
        x, sr = sf.read(f, dtype='float32')
        if x.ndim == 2:
            x = x.mean(axis=1)
        for k, (a, b, med, std, lvl) in enumerate(stable_runs(x, sr, min_len)):
            midi = int(round(med))
            cents = (med - midi) * 100
            # independent check: subharmonic summation must agree (rejects YIN octave errors)
            seg_chk = x[int(a * sr):int(b * sr)]
            f_s, conf = P.shs_pitch(seg_chk, sr, P.midi_to_hz(med), span=14, start=0.0, length=min(0.8, b - a))
            if not np.isfinite(f_s) or abs(P.hz_to_midi(f_s) - med) > 0.4:
                rejected_octave[0] += 1
                continue
            # slice: from 50 ms before the in-tune part (a short, natural onset
            # without the scoop) to 150 ms after it
            s0 = max(0, int((a - 0.05) * sr))
            s1 = min(len(x), int((b + 0.15) * sr))
            seg = x[s0:s1].copy()
            fi = min(len(seg), int(0.03 * sr))
            fo = min(len(seg), int(0.12 * sr))
            seg[:fi] *= np.linspace(0, 1, fi)
            seg[-fo:] *= np.linspace(1, 0, fo) ** 2
            name = f'{singer}_{tech}_{vowel}_{midi}_{k}.wav'
            op = os.path.join(OUT, 'slices', name)
            sf.write(op, seg, sr, subtype='PCM_16')
            slices.append(dict(path=op, singer=singer, sex=sex, tech=tech, layer=layer, vowel=vowel, midi=midi,
                               cents=round(cents, 1), std=round(std, 1), len=round(len(seg) / sr, 3),
                               level_db=round(lvl, 1)))
    with open(os.path.join(OUT, 'slices.json'), 'w') as fh:
        json.dump(slices, fh, indent=0)
    report = {'slices': len(slices), 'rejected_pitch_disagreement': rejected_octave[0], 'parts': {}}
    # ---------------------------------------------------------------- SFZ maps
    for part, (sex, lo, hi) in PARTS.items():
        for vowel in ('a', 'o', 'u', 'e', 'i'):
            regs = []
            cover = {}
            for key in range(lo, hi + 1):
                for layer, (vlo, vhi) in (('soft', (1, 85)), ('loud', (86, 127))):
                    cands = [s for s in slices if s['sex'] == sex and s['vowel'] == vowel and s['layer'] == layer
                             and abs(s['midi'] - key) <= 2]
                    if not cands and layer == 'loud':
                        continue
                    # best slice per singer: nearest pitch, prefer long tones, longer, steadier
                    best = {}
                    for s in cands:
                        sc = (abs(s['midi'] - key), 0 if s['tech'].startswith('long') else 1, -s['len'], s['std'])
                        if s['singer'] not in best or sc < best[s['singer']][0]:
                            best[s['singer']] = (sc, s)
                    chosen = [v[1] for _, v in sorted(best.items())]
                    if not chosen:
                        continue
                    if layer == 'soft':
                        cover[key] = len(chosen)
                    for i, s in enumerate(chosen):
                        r = {'sample': s['path'], 'lokey': key, 'hikey': key, 'pitch_keycenter': s['midi'],
                             'tune': int(round(-s['cents'])), 'lovel': vlo, 'hivel': vhi,
                             'seq_length': len(chosen), 'seq_position': i + 1,
                             'ampeg_attack': 0.08 if part != 'female_high' else 0.05, 'ampeg_release': 0.45}
                        regs.append(r)
            if regs:
                write_sfz(os.path.join(OUT, f'{part}_{vowel}.sfz'), regs)
            report['parts'][f'{part}_{vowel}'] = {
                'keys_covered': len(cover), 'keys_wanted': hi - lo + 1,
                'min_singers': min(cover.values()) if cover else 0,
                'median_singers': float(np.median(list(cover.values()))) if cover else 0,
                'missing': [P.midi_to_name(k) for k in range(lo, hi + 1) if k not in cover]}
    with open(os.path.join(OUT, 'report.json'), 'w') as fh:
        json.dump(report, fh, indent=1)
    if verbose:
        print(json.dumps(report, indent=1)[:4000])
    return report


if __name__ == '__main__':
    build()
