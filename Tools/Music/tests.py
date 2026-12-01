"""Chromatic / velocity tests for every roster instrument and articulation.

For each (instrument, articulation): render every semitone of the written
range (sustains 0.7 s, shorts/one-shots 0.5 s, gap 0.25 s) at mf, plus a
dynamics ladder (pp, mp, f, ff) on a middle note, dry, to
Data/Downloads/MusicRenders/tests/<inst>__<art>.wav (+ .png spectrogram).

Programmatic checks per note:
  * missing  : note window RMS below -60 dBFS (no sample / silent zone)
  * pitch    : YIN median f0 vs the written note (pitched sustains and plucks);
               |error| > 35 cents is an error (catches octave/key-centre bugs)
  * octave   : partial energies: strongest partial at 2x/4x/8x the written f0
               with no odd partials is an error even where the f0 estimators
               disagree (near-sinusoidal tones such as string harmonics)
  * level    : note level more than 12 dB from the instrument's median
               (a mis-mapped or mis-levelled zone)
  * clicks   : isolated sample discontinuities (|second difference| above
               12x the local median, in the decay/tail part of the window)
  * clipping : any sample at or above -0.1 dBFS
  * dynamics : RMS must rise monotonically pp < mp < f < ff
  * tail     : the window's last 30 ms must be quiet (release completes or is
               cut without a step)
Writes tests/summary.json.  Exit code 1 if any instrument has errors.
"""
import json
import math
import os
import sys
import time

import numpy as np
import soundfile as sf

import instruments as I
import perform as PF
import pitch as P
import render as R

SR = 48000
OUT = os.path.join(R.RENDERS, 'tests')
UNPITCHED = I.UNPITCHED


def _rms_db(x):
    return 20 * math.log10(math.sqrt(float(np.mean(x.astype(np.float64) ** 2))) + 1e-12)


def _peak_win_db(x, w=int(0.05 * SR)):
    e = (x.astype(np.float64) ** 2).mean(axis=1)
    if len(e) <= w:
        return 10 * math.log10(float(e.mean()) + 1e-24)
    import dsp
    return 10 * math.log10(float(dsp.moving_average(e, w, 'valid').max()) + 1e-24)


def click_count(x, sr=SR):
    """Isolated discontinuities: |second difference| > 12x its local mean,
    outside the first 100 ms (attack), with no comparable spike within
    +-30 ms (periodic spikes are a waveform's own pulses, e.g. low brass)."""
    import dsp
    m = x.mean(axis=1).astype(np.float64)
    d2 = np.abs(np.diff(m, 2))
    if len(d2) < 4000:
        return 0
    loc = dsp.moving_average(d2, 480) + 1e-12
    d2[: int(0.1 * sr)] = 0
    # ignore anything below -54 dBFS step size (inaudible in context)
    spikes = np.nonzero((d2 > 12 * loc) & (d2 > 0.002))[0]
    if len(spikes) == 0:
        return 0
    w = int(0.03 * sr)
    events = 0
    for i, s_ in enumerate(spikes):
        lo = np.searchsorted(spikes, s_ - w)
        hi = np.searchsorted(spikes, s_ + w)
        others = [q for q in spikes[lo:hi] if abs(q - s_) > int(0.001 * sr)]
        if not others:
            events += 1
    return events


def octave_check(body, f0, sr=SR, start=0.1, length=0.6):
    """Partial-energy test for whole-octave mapping errors that the f0
    estimators cannot settle (they disagree on near-sinusoidal tones such as
    string harmonics).  Energy in +-1.5 % bands at k*f0, k = 1..8.  A note
    that really sounds 2x/4x/8x higher has its strongest partial there AND
    nothing at the odd partials of the written f0; a real low tone with a weak
    fundamental (contrabass G1, low horn) still has odd partials.  Calibrated
    on the old SSO violin harmonics map (odd/strongest -16.8..-22.7 dB) against
    low strings, harp, horns, tuba, bassoon, timpani (-7.8..+3.3 dB).
    Returns (k_strongest, odd_db) or None; an error when k is 4 or 8 and
    odd_db < -12, or k is 2 and odd_db < -20 (see OCTAVE_ODD_DB)."""
    x = body.mean(axis=1) if body.ndim == 2 else body
    x = x[int(start * sr):int((start + length) * sr)].astype(np.float64)
    if len(x) < sr // 10:
        return None
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    E = []
    for k in range(1, 9):
        if k * f0 * 1.015 > sr / 2:
            E.append(0.0)
            continue
        m = (f > k * f0 * 0.985) & (f < k * f0 * 1.015)
        E.append(float(X[m].sum()))
    E = np.array(E) + 1e-30
    kmax = int(np.argmax(E)) + 1
    return kmax, round(10 * math.log10(E[0::2].sum() / E[kmax - 1]), 1)


# odd-partial floor (dB under the strongest partial) below which a note is an octave error.  x2 is
# stricter: the lowest notes of violin/viola/cello pizzicato and tremolo really do radiate their
# 2nd partial far above the fundamental (the body does not radiate below its air resonance) and
# measure -12..-16.3 dB; those are reported as suspects, not errors.
OCTAVE_ODD_DB = {2: -20.0, 4: -12.0, 8: -12.0}
OCTAVE_WARN_DB = -12.0


def test_art(inst_name, art_name, write=True):
    inst = I.get(inst_name)
    art = inst.arts[art_name]
    lo, hi = art.range or inst.range
    sustain = art.kind == 'sustain'
    note_s = 0.7 if sustain else 0.5
    gap = 1.0 if sustain else 0.3
    perc = inst.name in UNPITCHED
    if art.kind in ('oneshot',) and not art.decay_t60:
        gap = 0.6
    win = note_s + gap
    keys = list(range(lo, hi + 1))
    if not perc:
        klo_, khi_ = 127, 0
        only_keyed = all(src.keys for src in art.sources)
        for src in art.sources:
            if src.keys and not only_keyed:
                continue          # a partial layer (e.g. psaltery edge on the harp) is not coverage
            si = I.load_source(src, I.is_pitched(inst, art))
            a_, b_ = si.key_range()
            if src.keys:
                a_, b_ = max(a_, src.keys[0]), min(b_, src.keys[1])
            klo_, khi_ = min(klo_, a_), max(khi_, b_)
        res_uncovered = [P.midi_to_name(k) for k in keys if not (klo_ <= k <= khi_)]
        keys = [k for k in keys if klo_ <= k <= khi_]
    else:
        res_uncovered = []
    if perc:
        # only the mapped keys of unpitched kits
        mapped = set()
        for src in art.sources:
            si = I.load_source(src, False)
            for r in si.regions:
                mapped |= set(range(r.lokey, r.hikey + 1))
        keys = [k for k in keys if k in mapped]
    out = np.zeros((int((len(keys) + 6) * win * SR) + SR * 4, 2), np.float32)
    res = {'inst': inst_name, 'art': art_name, 'label': inst.label, 'written_range': [P.midi_to_name(lo), P.midi_to_name(hi)],
           'missing': [], 'pitch_errors': [], 'level_outliers': [], 'clicks': [], 'clipped': [], 'errors': [],
           'warnings': []}
    res['written_but_not_sampled'] = res_uncovered
    if res_uncovered:
        res['warnings'].append(f'written range not covered by samples: {res_uncovered[0]}..{res_uncovered[-1]} '
                               f'({len(res_uncovered)} notes)')
    levels = {}
    tail_bad = []
    for i, k in enumerate(keys):
        try:
            y = PF.render_single(inst_name, art_name, k, dyn=75, dur=note_s)
        except KeyError:
            res['missing'].append(P.midi_to_name(k))
            continue
        n = int(win * SR)
        seg = y[:n]
        pos = int(i * win * SR)
        out[pos:pos + len(seg)] += seg
        body = seg[: int(note_s * SR)]
        lv = _peak_win_db(body) if perc else _rms_db(body)
        if lv < -60:
            res['missing'].append(P.midi_to_name(k))
            continue
        levels[k] = lv
        if np.max(np.abs(seg)) >= 10 ** (-0.1 / 20):
            res['clipped'].append(P.midi_to_name(k))
        if I.is_pitched(inst, art):
            if True:
                st_ = 0.12 if sustain else 0.03
                f_s, conf = P.shs_pitch(body, SR, P.midi_to_hz(k), span=14, start=st_, length=0.5)
                f_y, sd = P.median_pitch(body, SR, P.midi_to_hz(k) / 4.5, P.midi_to_hz(k) * 4.5, start=st_, length=0.5)
                import sampler as S_
                d = S_.agreed_cents(f_s if np.isfinite(f_s) else None, conf,
                                    f_y if (np.isfinite(f_y) and sd <= 40) else None, P.midi_to_hz(k))
                # only where the two f0 estimators have not agreed on the written pitch (an agreed
                # measurement outranks the partial test: low pizzicati have weak odd partials too)
                oc = octave_check(body, P.midi_to_hz(k), start=st_) if (d is None or abs(d) > 35) else None
                if oc and oc[0] in (2, 4, 8) and oc[1] < OCTAVE_ODD_DB[oc[0]]:
                    # sounds 1-3 octaves above the written note, whatever the estimators say
                    res.setdefault('octave_errors', []).append((P.midi_to_name(k), f'x{oc[0]}', oc[1]))
                elif oc and oc[0] == 2 and oc[1] < OCTAVE_WARN_DB:
                    res.setdefault('octave_suspects', []).append((P.midi_to_name(k), 'x2', oc[1]))
                    if d is None:
                        res.setdefault('pitch_unverified', []).append(P.midi_to_name(k))
                elif d is None:
                    res.setdefault('pitch_unverified', []).append(P.midi_to_name(k))
                elif abs(d) > 35:
                    res['pitch_errors'].append((P.midi_to_name(k), round(d)))
        c = click_count(seg)
        if c > 0:
            res['clicks'].append((P.midi_to_name(k), c))
        t = seg[-int(0.03 * SR):]
        if len(seg) == n and _rms_db(t) > lv - 25 and art.kind == 'sustain':
            tail_bad.append(P.midi_to_name(k))
    # dynamics ladder on a middle note
    mid = int(round(lo + 0.5 * (hi - lo)))
    if perc:
        mid = keys[0] if keys else lo
    ladder = []
    base = int(len(keys) * win * SR) + SR // 2
    for j, d in enumerate((30, 60, 95, 115)):
        try:
            y = PF.render_single(inst_name, art_name, mid, dyn=d, dur=note_s)
        except KeyError:
            break
        seg = y[: int(win * SR)]
        pos = base + int(j * win * SR)
        out[pos:pos + len(seg)] += seg
        ladder.append(round(_peak_win_db(seg) if perc else _rms_db(seg[: int(note_s * SR)]), 1))
    res['dynamics_ladder_db'] = ladder
    if len(ladder) == 4 and not all(b > a + 0.5 for a, b in zip(ladder, ladder[1:])):
        res['errors'].append(f'dynamics not monotonic: {ladder}')
    if levels:
        med = float(np.median(list(levels.values())))
        res['level_outliers'] = [(P.midi_to_name(k), round(v - med, 1)) for k, v in levels.items() if abs(v - med) > 12]
        ok = sorted(levels)
        res['verified_range'] = [P.midi_to_name(ok[0]), P.midi_to_name(ok[-1])]
        res['level_median_db'] = round(med, 1)
    if res['missing']:
        res['errors'].append(f"missing notes: {res['missing'][:12]}")
    if len(res.get('pitch_unverified', [])) > 0.5 * max(1, len(levels)):
        res['warnings'].append(f"pitch not verifiable (estimators disagree) on {len(res['pitch_unverified'])} notes")
    if res['pitch_errors']:
        res['errors'].append(f"pitch errors > 35 c: {res['pitch_errors'][:12]}")
    if res.get('octave_suspects'):
        res['warnings'].append(f"possible octave errors (2nd partial dominant, odd partials weak; low-register "
                               f"body radiation can do this too): {res['octave_suspects'][:8]}")
    if res.get('octave_errors'):
        res['errors'].append(f"octave errors (strongest partial at 2x/4x/8x the written f0, no odd partials): "
                             f"{res['octave_errors'][:12]}")
    if res['clipped']:
        res['warnings'].append(f"isolated note peaks >= -0.1 dBFS at mf after RMS calibration (float pipeline; the cue "
                               f"master gain sets the final level): {res['clipped'][:6]}")
    if res['clicks']:
        res['warnings'].append(f"possible clicks: {res['clicks'][:8]}")
    if res['level_outliers']:
        res['warnings'].append(f"level outliers (dB from median): {res['level_outliers'][:8]}")
    if tail_bad:
        res['warnings'].append(f'release not finished within the window: {tail_bad[:6]}')
    cov = None
    try:
        klo, khi, roots = I.coverage(inst_name, art_name)
        cov = {'sampled_keys': [P.midi_to_name(klo), P.midi_to_name(khi)], 'roots': len(roots),
               'max_gap_semitones': int(max(np.diff(roots))) if len(roots) > 1 else None}
    except Exception:
        pass
    res['coverage'] = cov
    res['source_fixes'] = []
    for src in art.sources:
        si = I.load_source(src, I.is_pitched(inst, art))
        res['source_fixes'].append({'sfz': src.sfz, 'pitch': si.pitch_report, 'level': si.level_report})
        pr = si.pitch_report or {}
        if pr.get('octave_shift'):
            how = 'library convention' if pr.get('octave_shift_forced') is not None else 'measured pitch'
            res['warnings'].append(f"{src.sfz}: key map moved by {pr['octave_shift']} octave(s) ({how})")
        if pr.get('global_fine_cents'):
            res['warnings'].append(f"{src.sfz}: library tuned {-pr['global_fine_cents']:+.0f} c off; corrected")
        if pr.get('regions_moved') or pr.get('regions_retuned_in_place'):
            res['warnings'].append(f"{src.sfz}: {pr.get('regions_moved')} mis-keyed regions moved, "
                                   f"{pr.get('regions_retuned_in_place')} retuned in place")
    end = int((len(keys) + 4) * win * SR) + SR * 2
    out = out[:end]
    pk = float(np.max(np.abs(out))) if len(out) else 0
    if write:
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, f'{inst_name}__{art_name}.wav')
        sf.write(path, out / max(1.0, pk / 0.89), SR, subtype='PCM_24')
        R.spectrogram(out, os.path.join(OUT, f'{inst_name}__{art_name}.png'),
                      f'{inst_name} / {art_name}: chromatic {P.midi_to_name(lo)}-{P.midi_to_name(hi)} at mf, '
                      f'then pp mp f ff on {P.midi_to_name(mid)}',
                      marks=[i * win for i in range(len(keys) + 1)][::12])
        res['wav'] = os.path.relpath(path, R.ROOT)
    return res


def _test_inst(name):
    import sampler as S
    S.STORE.max_bytes = 1_000_000_000
    S.STORE.max_raw_bytes = 1_200_000_000
    inst = I.get(name)
    rows = []
    for art in inst.arts:
        try:
            r = test_art(name, art)
        except Exception as e:
            import traceback
            r = {'inst': name, 'art': art, 'errors': [f'exception: {e}'], 'warnings': [],
                 'trace': traceback.format_exc()}
        rows.append(r)
        S.save_analysis()
    return rows


def main(selected=(), jobs=6):
    import concurrent.futures as cf
    t0 = time.time()
    rows = []
    bad = 0
    names = []
    for name, inst in I.get_roster().items():
        if selected and name not in selected:
            continue
        if not I.available(name):
            rows.append({'inst': name, 'skipped': 'sources missing'})
            print(f'[SKIP] {name}: sources missing', flush=True)
            continue
        names.append(name)
    with cf.ProcessPoolExecutor(max_workers=jobs) as ex:
        for res in ex.map(_test_inst, names):
            for r in res:
                rows.append(r)
                st = 'OK' if not r['errors'] else 'ERR'
                bad += 1 if r['errors'] else 0
                print(f"[{st}] {r['inst']}/{r['art']}: range {r.get('verified_range')} ladder {r.get('dynamics_ladder_db')} "
                      f"{'; '.join(r['errors'] + r['warnings'])[:400]}", flush=True)
    os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(OUT, 'summary.json')
    merged = rows
    if selected:
        try:
            with open(sp) as fh:
                prev = json.load(fh).get('rows', [])
            tested = {r['inst'] for r in rows}
            merged = [r for r in prev if r.get('inst') not in tested] + rows
        except (OSError, ValueError):
            pass
    with open(sp, 'w') as fh:
        json.dump({'rows': merged, 'seconds': round(time.time() - t0)}, fh, indent=1)
    print(f'{len(rows)} articulations tested, {bad} with errors ({time.time() - t0:.0f} s)')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))
