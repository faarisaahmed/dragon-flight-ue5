"""Technical checks that stand in for listening (MUSIC.md section 9).

check_cue(cue, meta) -> dict with 'errors', 'warnings', and measurements.
Nobody can hear these renders; these checks catch level, peak, clipping,
DC, silence, phase, loop-seam, stem-sum, range/coverage, density and
score-rule problems.  They cannot judge tone, realism or musical quality.
"""
import hashlib
import json
import math
import os

import numpy as np
import soundfile as sf

import dsp
import instruments as I
import pitch as P

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
REF_INCIPITS = os.path.join(HERE, 'data', 'reference_incipits.json')


def _db(x):
    return 20 * math.log10(max(x, 1e-12))


def stereo_stats(x):
    L, R = x[:, 0].astype(np.float64), x[:, 1].astype(np.float64)
    den = math.sqrt(np.sum(L * L) * np.sum(R * R)) + 1e-20
    corr = float(np.sum(L * R) / den)
    mono = 0.5 * (L + R)
    st = math.sqrt(0.5 * (np.mean(L * L) + np.mean(R * R))) + 1e-20
    loss = _db(math.sqrt(np.mean(mono * mono)) / st)
    return corr, loss


def spectral_flux_at_seam(loop, n_fft=2048):
    """Spectral flux across the loop seam (end -> start) vs the median flux
    inside the loop.  Ratio ~1 means the seam is as smooth as the music."""
    mono = loop.mean(axis=1)
    hop = n_fft // 2
    win = np.hanning(n_fft)

    def frames(sig):
        n = (len(sig) - n_fft) // hop
        return np.array([np.abs(np.fft.rfft(sig[i * hop:i * hop + n_fft] * win)) for i in range(max(0, n))])
    seam = np.concatenate([mono[-4 * n_fft:], mono[:4 * n_fft]])
    fs = frames(seam)
    fl = frames(mono[: min(len(mono), 60 * SR)])
    if len(fs) < 3 or len(fl) < 3:
        return float('nan')
    flux_seam = np.sqrt(np.sum(np.diff(fs, axis=0).clip(min=0) ** 2, axis=1))
    flux_all = np.sqrt(np.sum(np.diff(fl, axis=0).clip(min=0) ** 2, axis=1))
    mid = len(flux_seam) // 2
    return float(flux_seam[mid - 1:mid + 1].max() / (np.median(flux_all) + 1e-12))


def sounding_pcs(cue):
    """Yield (t0, t1, pitch) for every note (score time, qn)."""
    for tr, nt in cue.all_notes():
        inst = I.get(tr.inst)
        if inst.family == 'perc' and inst.name not in ('timp', 'tubular', 'glock'):
            continue
        yield nt.start, nt.start + nt.dur, nt.pitch, tr


def rule_checks(cue):
    errors, warnings = [], []
    peace = bool({'peace', 'landed'} & cue.tags)
    # 1) no major third over D (D and F# sounding together) before 11.07
    if not peace:
        ev = list(sounding_pcs(cue))
        ds = [(a, b, p, t) for a, b, p, t in ev if p % 12 == 2]
        fs = [(a, b, p, t) for a, b, p, t in ev if p % 12 == 6]
        for a, b, p, t in ds:
            for c, d, q, u in fs:
                if min(b, d) - max(a, c) > 0.05:
                    errors.append(f'D-F# simultaneity ({t.name} {P.midi_to_name(p)} with {u.name} '
                                  f'{P.midi_to_name(q)} at qn {max(a, c):.2f}): only allowed in Peace/11.07 cues')
                    break
            if len(errors) > 5:
                break
    # 2) bell lock (MUSIC.md 5.7)
    if ('after_ch8' in cue.tags or (cue.act == 3 and not peace) or 'no_bells' in cue.tags):
        for tr in cue.tracks:
            if I.get(tr.inst).bell and tr.notes:
                errors.append(f'bell lock: {tr.name} ({tr.inst}) used in a cue after Ch VIII')
    # 3) Gestr motif never cadences on D before 11.07
    for tr in cue.tracks:
        if 'gestr' in tr.params.get('motifs', ()) and tr.notes and not peace:
            last = max(tr.notes, key=lambda n: n.start)
            if last.pitch % 12 == 2:
                errors.append(f'{tr.name}: Gestr statement ends on D (only allowed when landed)')
    # 4) Grid phrases 1-3: no F or F# in tracks tagged grid_p123
    for tr in cue.tracks:
        if tr.params.get('grid_p123'):
            bad = [n for n in tr.notes if n.pitch % 12 in (5, 6)]
            if bad:
                errors.append(f'{tr.name}: Grid phrases 1-3 contain a third (F/F#) at qn {bad[0].start:.2f}')
    # 5) lyre: <= 7 pitch classes per cue, <= 3 ringing
    for tr in cue.tracks:
        if tr.inst == 'lyre' and tr.notes:
            pcs = {n.pitch % 12 for n in tr.notes}
            if len(pcs) > 7:
                errors.append(f'{tr.name}: lyre uses {len(pcs)} pitch classes (max 7)')
            starts = sorted(n.start for n in tr.notes)
            for n in tr.notes:
                ring = sum(1 for m in tr.notes if m.start <= n.start < m.start + max(m.dur, 1.0))
                if ring > 3:
                    warnings.append(f'{tr.name}: {ring} lyre strings ringing at qn {n.start:.2f} (max 3)')
                    break
    # 6) hardanger double stops only with an adjacent open string
    for tr in cue.tracks:
        if tr.inst == 'hardanger':
            opens = {P.name_to_midi(x) for x in ('A3', 'D4', 'A4', 'E5')}
            by_t = {}
            for n in tr.notes:
                by_t.setdefault(round(n.start, 3), []).append(n.pitch)
            for t, ps in by_t.items():
                if len(ps) == 2 and not (set(ps) & opens):
                    warnings.append(f'{tr.name}: double stop {[P.midi_to_name(p) for p in ps]} at qn {t} '
                                    f'has no open string (A3 D4 A4 E5)')
                if len(ps) > 2:
                    warnings.append(f'{tr.name}: {len(ps)} simultaneous notes at qn {t} on a fiddle')
    # 7) Tithe readability: no horn timbre quoting the call pitches at call tempo is a composition rule;
    #    flag any horn track in hunt cues that plays exactly C4/Eb4/F4 at the call rhythm (heuristic)
    return errors, warnings


def density(cue):
    if not cue.tracks:
        return 0.0
    onsets = sorted({round(n.start, 3) for _, n in cue.all_notes()})
    secs = cue.qn_to_s(cue.length_qn)
    return len(onsets) / max(secs, 1e-6)


def originality(cue, n=6):
    """Interval n-gram guard against a user-supplied list of theme incipits."""
    try:
        with open(REF_INCIPITS) as fh:
            refs = json.load(fh)
    except (OSError, ValueError):
        return {'checked': False, 'reason': 'no reference list (Tools/Music/data/reference_incipits.json)'}
    hits = []
    ref_grams = {}
    for name, pitches in refs.items():
        iv = tuple(b - a for a, b in zip(pitches, pitches[1:]))
        for i in range(len(iv) - n + 1):
            ref_grams.setdefault(iv[i:i + n], set()).add(name)
    for tr in cue.tracks:
        line = [x.pitch for x in sorted(tr.notes, key=lambda x: (x.start, -x.pitch))]
        iv = tuple(b - a for a, b in zip(line, line[1:]))
        for i in range(len(iv) - n + 1):
            g = iv[i:i + n]
            if g in ref_grams:
                hits.append((tr.name, sorted(ref_grams[g])))
    return {'checked': True, 'refs': len(refs), 'hits': hits[:20]}


def check_cue(cue, meta):
    errors, warnings = [], []
    out = {'id': cue.id}
    segs = meta['_segs']
    main = 'loop' if 'loop' in segs else 'full'
    default = meta['default_combo']
    mix = sum(segs[main][s] for s in default if s in segs[main])
    out['lufs_i'] = round(dsp.lufs(mix), 2)
    out['lufs_target'] = meta['loudness_target']
    if abs(out['lufs_i'] - out['lufs_target']) > 1.0 and not meta.get('limited'):
        warnings.append(f"integrated loudness {out['lufs_i']} vs target {out['lufs_target']}")
    out['short_term_max'] = round(dsp.short_term_max(mix), 2)
    out['lra'] = round(dsp.lra(mix), 2)
    if cue.category == 'explore' and out['lra'] > 10:
        warnings.append(f"Explore LRA {out['lra']} LU > 10")
    tps = {}
    for c in meta['combos']:
        for seg_name, seg in segs.items():
            m = sum(seg[s] for s in c if s in seg)
            if isinstance(m, int):
                continue
            tps['+'.join(c) + '@' + seg_name] = round(dsp.true_peak_db(m), 2)
    out['true_peak_combos'] = tps
    worst = max(tps.values()) if tps else -200
    if worst > -1.0:
        errors.append(f'true peak {worst} dBTP > -1.0 on some allowed stem combination')
    # decoded OGG of the main mix
    try:
        f = meta['files'][main]['mix']['ogg']
        dec, sr = sf.read(os.path.join(ROOT, f), dtype='float32', always_2d=True)
        out['ogg_true_peak'] = round(dsp.true_peak_db(dec), 2)
        out['ogg_frames_match'] = len(dec) == meta['files'][main]['mix']['frames']
        if out['ogg_true_peak'] > -1.0:
            errors.append(f"decoded OGG true peak {out['ogg_true_peak']} > -1.0 dBTP")
        if not out['ogg_frames_match']:
            errors.append('decoded OGG frame count differs from the master')
        w = meta['files'][main]['mix']['wav16']
        d16, _ = sf.read(os.path.join(ROOT, w), dtype='float32', always_2d=True)
        out['wav16_clipped_samples'] = int(np.sum(np.abs(d16) >= 32767 / 32768))
        if out['wav16_clipped_samples']:
            errors.append(f"{out['wav16_clipped_samples']} clipped samples in the 16-bit delivery")
        # stem null test on the delivered 16-bit files
        stems16 = [sf.read(os.path.join(ROOT, v['wav16']), dtype='float64', always_2d=True)[0]
                   for k, v in meta['files'][main].items() if k not in ('mix', 'png')]
        if stems16:
            n = min(len(a) for a in stems16 + [d16])
            ssum = sum(a[:n] for a in stems16)
            all_mix = sum(segs[main].values())
            resid = ssum - all_mix[:n]
            out['stem_null_db'] = round(_db(np.sqrt(np.mean(resid ** 2))) - _db(np.sqrt(np.mean(all_mix[:n] ** 2))), 1)
            if out['stem_null_db'] > -60:
                errors.append(f"stem null test {out['stem_null_db']} dB > -60 dB")
    except (KeyError, OSError) as e:
        warnings.append(f'delivery files not checked: {e}')
    # DC, correlation, silence
    dc = [float(np.mean(mix[:, c])) for c in range(2)]
    out['dc'] = [round(v, 6) for v in dc]
    if max(abs(v) for v in dc) > 1e-3:
        warnings.append(f'DC offset {dc}')
    corr, loss = stereo_stats(mix)
    out['stereo_corr'] = round(corr, 3)
    out['mono_loss_db'] = round(loss, 2)
    if corr < 0.0:
        errors.append(f'negative stereo correlation {corr:.2f}')
    elif loss < -4.5:
        warnings.append(f'mono sum loses {loss:.1f} dB')
    head = _db(np.sqrt(np.mean(mix[: int(0.1 * SR)] ** 2) + 1e-20))
    tail = _db(np.sqrt(np.mean(mix[-int(0.1 * SR):] ** 2) + 1e-20))
    out['head_db'], out['tail_db'] = round(head, 1), round(tail, 1)
    if main == 'loop':
        if meta.get('loop_samples') != cue.bar_samples * meta.get('loop_bars', 0):
            errors.append('loop length is not a whole number of bars')
        out['seam_residual_db'] = meta.get('seam_residual_db')
        if meta.get('seam_residual_db') is not None and meta['seam_residual_db'] > -60:
            errors.append(f"loop not steady: last two passes differ ({meta['seam_residual_db']:.1f} dB)")
        out['seam_flux_ratio'] = round(spectral_flux_at_seam(sum(segs['loop'].values())), 2)
        if out['seam_flux_ratio'] > 4:
            warnings.append(f"spectral flux at the loop seam is {out['seam_flux_ratio']}x the median")
        if head < -70 and tail < -70:
            warnings.append('loop starts and ends in silence')
    # range / coverage / polyphony
    for name, tr in meta['tracks'].items():
        for v in tr['range_violations']:
            errors.append(f'{name}: note {P.midi_to_name(v[1])} outside the written range')
        for w in tr['warnings']:
            errors.append(w)
        for s in tr['stretch_warnings'][:3]:
            warnings.append(f'{name}: {P.midi_to_name(s[1])} is {s[2]} semitones from the nearest sampled root'
                            + (f' of {s[3]}' if len(s) > 3 else ''))
    e2, w2 = rule_checks(cue)
    errors += e2
    warnings += w2
    out['onsets_per_s'] = round(density(cue), 2)
    if cue.category == 'explore' and cue.act == 1 and out['onsets_per_s'] > 4:
        warnings.append(f"Act I Explore density {out['onsets_per_s']} onsets/s > 4")
    out['originality'] = originality(cue)
    out['sso_used'] = sorted({tr.inst for tr in cue.tracks if I.get(tr.inst).sso})
    # deterministic hash of the delivery files
    h = hashlib.sha256()
    for seg in sorted(meta['files']):
        for k in sorted(meta['files'][seg]):
            if k == 'png':
                continue
            with open(os.path.join(ROOT, meta['files'][seg][k]['wav16']), 'rb') as fh:
                h.update(fh.read())
    out['delivery_sha256'] = h.hexdigest()
    out['errors'] = errors
    out['warnings'] = warnings
    return out
