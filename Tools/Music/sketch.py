"""Render candidate sketches (cues/sketch_*.py) for listening, with the melody/form report.

    Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/sketch.py               # every sketch
    Data/Downloads/MusicTools/venv/bin/python -I Tools/Music/sketch.py sk_title_a     # selected ids
    ... --score-only        # analyse the score and draw the piano roll, no audio render
    ... --deliver DIR       # also write <cue.deliver>.m4a (AAC 192 kb/s, afconvert) into DIR

Sketches are linear (non-looping) listening pieces, not game cues: make.py skips them and they never
reach Data/Audio/music.json.  Each sketch cue carries `cue.analysis = {'lead': [track names],
'lead_stems': [...], 'hook': [(semitones, qn), ...], 'key': ('D', 'major')}` and `cue.deliver` (file
name).  Output per sketch in Data/Downloads/MusicRenders/sketches/<id>/: mix.wav (24-bit), stems,
pianoroll.png, spectrogram.png and form.json.
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'Data', 'Downloads', 'MusicRenders', 'sketches')


def discover():
    cues = []
    d = os.path.join(HERE, 'cues')
    for fn in sorted(os.listdir(d)):
        if fn.startswith('sketch_') and fn.endswith('.py'):
            spec = importlib.util.spec_from_file_location('sk_' + fn[:-3], os.path.join(d, fn))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            b = mod.build()
            cues += list(b) if isinstance(b, (list, tuple)) else [b]
    return cues


def run(cue, score_only=False, deliver=None):
    import numpy as np
    import soundfile as sf
    import formcheck as F
    od = os.path.join(OUT, cue.id)
    os.makedirs(od, exist_ok=True)
    an = cue.analysis
    rep = F.score_report(cue, an['lead'], hook=an.get('hook'), key=an.get('key'))
    F.pianoroll(cue, os.path.join(od, 'pianoroll_score.png' if score_only else 'pianoroll.png'), an['lead'], rep,
                title=f"{cue.id} ({cue.title}): lead {rep['range']} in orange, hook x{rep.get('hook', {}).get('total', '-')}"
                      f" (blue boxes), phrases {rep['phrase_lengths_bars']}")
    out = {'id': cue.id, 'title': cue.title, 'bpm': cue.bpm, 'meter': cue.meter, 'bars': cue.bars,
           'key': an.get('key'), 'score': F.strip(rep)}
    if not score_only:
        import render as R
        import sampler as S
        S.STORE.max_bytes = 1_500_000_000
        t0 = time.time()
        # one stem per accompanying track (the lead tracks share 'lead'), so the report can show
        # every track's loudness: the stems sum to the same mix
        for tr in cue.tracks:
            tr.stem = 'lead' if tr.name in an['lead'] else tr.name
        cue.combos, cue.default_combo = None, None
        meta = R.render_cue(cue, out_dir=od, write=False)
        stems = meta['_segs']['full']
        if an.get('balance'):
            out['balance_gains_db'] = balance(stems, an['balance'])
        if an.get('ride'):
            stems['lead'], out['ride'] = ride(stems['lead'], sum(a for k, a in stems.items() if k != 'lead'),
                                              *an['ride'])
        mix = master(sum(stems.values()), stems)
        sf.write(os.path.join(od, 'mix.wav'), np.clip(mix, -1, 1), 48000, subtype='PCM_24')
        import dsp
        lead = stems.get('lead')
        acc = sum(a for k, a in stems.items() if k != 'lead')
        sf.write(os.path.join(od, 'stem_lead.wav'), np.clip(lead, -1, 1), 48000, subtype='PCM_16')
        sf.write(os.path.join(od, 'stem_accomp.wav'), np.clip(acc, -1, 1), 48000, subtype='PCM_16')
        out['track_lufs'] = {k: round(dsp.lufs(a), 1) for k, a in sorted(stems.items())}
        out['track_active_lufs'] = {k: F.active_level(a) for k, a in sorted(stems.items())}
        F.pianoroll(cue, os.path.join(od, 'pianoroll_score.png' if score_only else 'pianoroll.png'), an['lead'], rep,
                    title=f"{cue.id} ({cue.title}): lead {rep['range']} in orange, hook x{rep.get('hook', {}).get('total', '-')}"
                          f" (blue boxes), phrases {rep['phrase_lengths_bars']}",
                    levels=(F.momentary(lead), F.momentary(acc)))
        R.spectrogram(mix, os.path.join(od, 'spectrogram.png'), f'{cue.id} [mix]')
        out['audio'] = F.audio_report(cue, stems, an.get('lead_stems', ['lead']), mix=mix)
        out['render'] = {'seconds': round(time.time() - t0, 1), 'gain_db': round(meta['gain_db'], 2),
                         'limited': meta['limited'],
                         'warnings': {k: v['warnings'][:5] + v['range_violations'][:5] + v['stretch_warnings'][:5]
                                      for k, v in meta['tracks'].items()
                                      if v['warnings'] or v['range_violations'] or v['stretch_warnings']}}
        m4a = os.path.join(od, 'mix.m4a')
        subprocess.run(['afconvert', '-f', 'm4af', '-d', 'aac', '-b', '192000',
                        os.path.join(od, 'mix.wav'), m4a], check=True)
        if deliver:
            os.makedirs(deliver, exist_ok=True)
            shutil.copyfile(m4a, os.path.join(deliver, cue.deliver + '.m4a'))
    with open(os.path.join(od, 'form_score.json' if score_only else 'form.json'), 'w') as fh:
        json.dump(out, fh, indent=1, default=str)
    return out


def balance(stems, spec, limit_db=12.0):
    """Static faders: set each accompanying stem's level while playing (median momentary loudness
    over its active windows) to `spec[name]` dB relative to the lead's.  `spec` keys are track names
    or name prefixes ending in '*'.  Stems are linear and carry their own reverb, so this is the
    same as moving a fader on a console.  Returns the gains applied (dB)."""
    import formcheck as F
    ref = F.active_level(stems['lead'])
    gains = {}
    for name in list(stems):
        if name == 'lead':
            continue
        tgt = spec.get(name)
        if tgt is None:
            for k, v in spec.items():
                if k.endswith('*') and name.startswith(k[:-1]):
                    tgt = v
                    break
        lv = F.active_level(stems[name])
        if tgt is None or lv is None:
            continue
        g = max(-limit_db, min(limit_db, ref + tgt - lv))
        stems[name] = stems[name] * (10 ** (g / 20))
        gains[name] = round(g, 1)
    return gains


def ride(lead, acc, target_db=4.0, max_boost_db=6.0, max_cut_db=3.0, smooth_s=1.5):
    """Fader-ride the lead stem (a mixing move, not a change of performance): where the lead's
    momentary loudness is less than `target_db` over the accompaniment, raise it by 70 % of the
    deficit (up to max_boost_db); where it is more than target + 6 dB over, lower it a little.  The
    gain curve is smoothed over smooth_s so phrase shapes survive."""
    import numpy as np
    import formcheck as F
    ml, ma = F.momentary(lead), F.momentary(acc)
    n = min(len(ml), len(ma))
    ml, ma = ml[:n], ma[:n]
    act = ml > ml.max() - 25
    want = ma + target_db
    g = np.zeros(n)
    g[act] = np.clip(0.7 * (want[act] - ml[act]), 0, max_boost_db)
    over = act & (ml - ma > target_db + 6)
    g[over] = -np.clip(0.5 * (ml[over] - ma[over] - target_db - 6), 0, max_cut_db)
    # hold the last active gain through rests, then smooth
    last = 0.0
    for i in range(n):
        if act[i]:
            last = g[i]
        else:
            g[i] = last
    k = max(1, int(smooth_s / 0.1))
    g = np.convolve(np.pad(g, (k, k), mode='edge'), np.ones(k) / k, mode='same')[k:-k]
    t = np.arange(n) * 0.1 + 0.2                      # window centres (s)
    ts = np.arange(len(lead)) / 48000.0
    gs = 10 ** (np.interp(ts, t, g) / 20)
    return (lead * gs[:, None]).astype(np.float32), {'boost_db_max': round(float(g.max()), 1),
                                                     'cut_db_max': round(float(-g.min()), 1),
                                                     'mean_db': round(float(g.mean()), 1)}


def master(mix, stems=None, target=-15.0, tp_ceiling=-1.2):
    """Loudness to `target` LUFS-I, then a look-ahead true-peak limiter at `tp_ceiling` dBTP."""
    import dsp
    g = 10 ** ((target - dsp.lufs(mix)) / 20)
    mix = mix * g
    if dsp.true_peak_db(mix) > tp_ceiling:
        gc = dsp.limiter_gain(mix, tp_ceiling - 0.2)
        mix = mix * gc[:, None]
        if stems is not None:
            for k in stems:
                stems[k] = stems[k] * g * gc[:len(stems[k]), None]
    elif stems is not None:
        for k in stems:
            stems[k] = stems[k] * g
    return mix


def summary(o):
    s = o['score']
    h = s.get('hook', {})
    lines = [f"{o['id']}  {o['title']}  {o['bpm']} bpm {o['meter']}, {o['bars']} bars, key {o.get('key')}",
             f"  lead {s['range']} ({s['range_semitones']} st), peak {s['peak']['note']} at bar {s['peak']['bar']} "
             f"({s['peak']['position_in_lead']:.0%} through), steps {s['motion']['steps_pct']}% leaps {s['motion']['leaps_ge4th_pct']}%",
             f"  hook {h.get('total')} (exact {h.get('exact')}, variants {h.get('variants')}) at bars {h.get('bars')}",
             f"  phrases (bars) {s['phrase_lengths_bars']}; repeated bar patterns {s['bar_patterns_repeated']}",
             f"  harmony: {s['harmony']['chord_changes_per_bar']} changes/bar, {s['harmony']['distinct_chords']} chords, "
             f"longest same bass {s['harmony']['longest_same_bass_bars']} bars, pedals>4 bars {s['harmony']['time_on_bass_pedals_gt4bars_pct']}%",
             '  cadences: ' + '; '.join(f"b{c['bar']:g} {c['names']} = {c['kind']}" for c in s['cadences'])]
    a = o.get('audio')
    if a:
        ld = a.get('lead_minus_accomp_db') or {}
        lines.append(f"  audio: {a['lufs_i']} LUFS-I, LRA {a['lra']}, TP {a['true_peak_dbtp']} dBTP, clipped {a['clipped_samples']}, "
                     f"{a['duration_s']} s; lead-accomp median {ld.get('median')} dB (p10 {ld.get('p10')}); "
                     f"pulse clarity {a['pulse_clarity_median']} (p10 {a['pulse_clarity_p10']}), tempo windows on grid "
                     f"{a['tempo_windows_on_score_grid_pct']}%")
        lines.append('  track level while playing (LUFS-M median): ' + ', '.join(
            f'{k} {v}' for k, v in sorted(o['track_active_lufs'].items(), key=lambda kv: -(kv[1] or -99))))
        if o.get('balance_gains_db'):
            lines.append('  balance gains (dB): ' + ', '.join(f'{k} {v:+}' for k, v in o['balance_gains_db'].items()))
        if o['render']['warnings']:
            lines.append(f"  render warnings: {json.dumps(o['render']['warnings'])[:600]}")
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*')
    ap.add_argument('--score-only', action='store_true')
    ap.add_argument('--deliver', default=None)
    a = ap.parse_args()
    cues = [c for c in discover() if not a.ids or c.id in a.ids]
    for c in cues:
        o = run(c, a.score_only, a.deliver)
        print(summary(o), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
