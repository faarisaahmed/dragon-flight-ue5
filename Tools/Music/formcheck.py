"""Melody and form analyser: the checks the first score lacked (MUSIC.md 11).

The first cues passed every technical check (loudness, peaks, ranges, seams) and still failed with
the listener: no tune to hum, no pulse, no harmony moving, no arc.  These measurements put numbers on
those things, from the score (lead line, phrases, hook, chords, cadences) and from the rendered stems
(pulse clarity, lead level against the accompaniment, loudness and peaks).  They are still no
substitute for ears; they only catch the failures that are visible on paper and in the signal.

    score_report(cue, lead, hook=None, key=None)       -> dict
    audio_report(cue, stems, lead_stems)                -> dict  (stems: {name: (n, 2) float arrays})
    pianoroll(cue, path, lead, rep)                     -> PNG (lead line over the accompaniment)

`lead` is a list of track names that carry the melody (the skyline is taken where two overlap; a
note with an explicit dyn <= `drone_dyn` is ignored as an accompanying drone).  `hook` is a list of
(semitones from the first note, duration in qn) describing the motif, e.g. [(0, 1.5), (2, .5), (4, 1)].
"""
import math
from collections import Counter

import numpy as np

import instruments as I
import pitch as P

SR = 48000
PC = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
TEMPLATES = {'': (0, 4, 7), 'm': (0, 3, 7), '5': (0, 7), 'sus2': (0, 2, 7), 'sus4': (0, 5, 7), 'dim': (0, 3, 6)}
ROMAN = {0: 'I', 1: 'bII', 2: 'II', 3: 'bIII', 4: 'III', 5: 'IV', 6: '#IV', 7: 'V', 8: 'bVI', 9: 'VI',
         10: 'bVII', 11: 'VII'}


# ------------------------------------------------------------------ score side
def _pitched(tr):
    inst = I.get(tr.inst)
    if inst.name in I.UNPITCHED or (inst.family == 'perc' and inst.name not in ('timp', 'glock', 'tubular')):
        return False
    art = inst.arts.get(tr.art)
    return art is None or art.pitched


def lead_line(cue, lead, drone_dyn=32):
    """Monophonic skyline of the lead tracks: [(start_qn, dur_qn, midi)]."""
    ns = []
    for tr in cue.tracks:
        if tr.name not in lead:
            continue
        for n in tr.notes:
            if n.dyn is not None and n.dyn <= drone_dyn:
                continue
            ns.append((n.start, n.dur, n.pitch))
    ns.sort(key=lambda x: (x[0], -x[2]))
    out = []
    for s, d, p in ns:
        if out and abs(out[-1][0] - s) < 1e-6:
            continue                              # same onset: the higher note was kept
        if out and out[-1][0] + out[-1][1] > s + 1e-6 and p < out[-1][2] and s + d <= out[-1][0] + out[-1][1] + 1e-6:
            continue                              # a lower note under a held lead note
        out.append((s, d, p))
    res = []
    for i, (s, d, p) in enumerate(out):
        if i + 1 < len(out):
            d = min(d, out[i + 1][0] - s)
        res.append((s, d, p))
    return res


def phrases(cue, line, rest_beats=0.5, long_bars=0.8):
    """Split the lead into phrases at rests >= rest_beats (of a beat), or after a note that, with the
    silence after it, fills >= long_bars of a bar."""
    beat = float(cue.beat_qn)
    bar = float(cue.bar_qn)
    out, cur = [], []
    for i, (s, d, p) in enumerate(line):
        cur.append((s, d, p))
        nxt = line[i + 1][0] if i + 1 < len(line) else None
        if nxt is None:
            break
        gap = nxt - (s + d)
        if gap >= rest_beats * beat - 1e-6 or d + gap >= long_bars * bar - 1e-6:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    res = []
    for k, ph in enumerate(out):
        s0 = ph[0][0]
        e0 = out[k + 1][0][0] if k + 1 < len(out) else ph[-1][0] + ph[-1][1]
        res.append({'start_bar': round(s0 / bar + 1, 2), 'bars': round((e0 - s0) / bar * 2) / 2,
                    'notes': len(ph), 'first': P.midi_to_name(ph[0][2]),
                    'peak': P.midi_to_name(max(x[2] for x in ph)), 'last': P.midi_to_name(ph[-1][2]),
                    'end_qn': ph[-1][0], '_notes': ph})
    return res


def hook_hits(line, hook, tol=2):
    """Occurrences of a motif in the lead: same rhythm (all but the last duration), same contour,
    every interval within `tol` semitones of the motif (diatonic transposition).  Returns
    (exact, variant, positions)."""
    k = len(hook)
    hi = [hook[j + 1][0] - hook[j][0] for j in range(k - 1)]
    hd = [hook[j][1] for j in range(k)]
    exact = var = 0
    pos = []
    for i in range(len(line) - k + 1):
        seg = line[i:i + k]
        # consecutive (no rest > a sixteenth between)
        if any(seg[j + 1][0] - (seg[j][0] + seg[j][1]) > 0.26 for j in range(k - 1)):
            continue
        if any(abs(seg[j][1] - hd[j]) > 1e-3 for j in range(k - 1)) or seg[-1][1] < 0.5 * hd[-1] - 1e-3:
            continue
        iv = [seg[j + 1][2] - seg[j][2] for j in range(k - 1)]
        if any((a > 0) != (b > 0) or (a < 0) != (b < 0) for a, b in zip(iv, hi)):
            # allow the mirror image (inversion) of the whole motif as a variant
            if all((a > 0) == (b < 0) and (a < 0) == (b > 0) for a, b in zip(iv, hi)) and \
                    all(abs(abs(a) - abs(b)) <= tol for a, b in zip(iv, hi)):
                var += 1
                pos.append((seg[0][0], seg[-1][0] + seg[-1][1], 'inv'))
            continue
        if all(a == b for a, b in zip(iv, hi)):
            exact += 1
            pos.append((seg[0][0], seg[-1][0] + seg[-1][1], 'exact'))
        elif all(abs(a - b) <= tol for a, b in zip(iv, hi)):
            var += 1
            pos.append((seg[0][0], seg[-1][0] + seg[-1][1], 'var'))
    return exact, var, pos


def top_pattern(line, n=4):
    """Most repeated n-note rhythm+contour cell in the lead (what a listener would recognise)."""
    c = Counter()
    for i in range(len(line) - n + 1):
        seg = line[i:i + n]
        if any(seg[j + 1][0] - (seg[j][0] + seg[j][1]) > 0.26 for j in range(n - 1)):
            continue
        key = (tuple(round(x[1], 3) for x in seg[:-1]),
               tuple(int(np.sign(seg[j + 1][2] - seg[j][2])) for j in range(n - 1)))
        c[key] += 1
    if not c:
        return None, 0
    key, cnt = c.most_common(1)[0]
    return key, cnt


def bar_repetition(cue, line):
    """Share of lead bars whose rhythm+interval pattern (transposition-free) occurs in another bar."""
    bar = float(cue.bar_qn)
    by = {}
    for s, d, p in line:
        by.setdefault(int(s // bar + 1e-9), []).append((round(s % bar, 3), p))
    sigs = {}
    for b, ns in by.items():
        if len(ns) < 2:
            continue
        sig = (tuple(x[0] for x in ns), tuple(ns[j + 1][1] - ns[j][1] for j in range(len(ns) - 1)))
        sigs[b] = sig
    cnt = Counter(sigs.values())
    rep = sum(1 for b in sigs if cnt[sigs[b]] >= 2)
    return rep, len(sigs)


def chord_at(weights, bass_pc):
    tot = weights.sum()
    if tot < 1e-6:
        return None
    best, bs = None, -1e9
    for r in range(12):
        for q, iv in TEMPLATES.items():
            pcs = {(r + i) % 12 for i in iv}
            inw = sum(weights[pc] for pc in pcs)
            outw = tot - inw
            sc = inw - 1.2 * outw + (0.35 * tot if bass_pc == r else 0) - (0.08 * tot if q in ('5', 'sus2', 'sus4') else 0)
            # a triad needs its third to be heard, any chord its root; a missing fifth costs a little
            if q in ('', 'm', 'dim') and weights[(r + iv[1]) % 12] < 0.1 * tot:
                sc -= 0.5 * tot
            if weights[r] < 0.1 * tot:
                sc -= 0.6 * tot
            if weights[(r + iv[-1]) % 12] < 0.05 * tot:
                sc -= 0.1 * tot
            if sc > bs:
                best, bs = (r, q), sc
    return best


def harmony(cue, lead, t_end=None):
    """Chord per beat from the accompaniment (every pitched track that is not the lead)."""
    beat = float(cue.beat_qn)
    t_end = t_end or cue.length_qn
    nb = int(math.ceil(t_end / beat))
    W = np.zeros((nb, 12))
    low = np.full(nb, 200)
    lowd = np.zeros(nb)
    for tr in cue.tracks:
        if tr.name in lead or not _pitched(tr) or tr.inst in I.UNPITCHED:
            continue
        if tr.art in ('legno', 'legno_v') or tr.inst in ('horsehair', 'oceandrum'):
            continue
        for n in tr.notes:
            a, b = n.start, n.start + n.dur
            for k in range(max(0, int(a // beat)), min(nb, int(math.ceil(b / beat)))):
                ov = min(b, (k + 1) * beat) - max(a, k * beat)
                if ov <= 0.05 * beat:
                    continue
                W[k, n.pitch % 12] += ov
                if n.pitch < low[k] or (n.pitch == low[k]):
                    if n.pitch < low[k]:
                        lowd[k] = 0
                    low[k] = n.pitch
                    lowd[k] += ov
    chords = []
    for k in range(nb):
        bpc = int(low[k] % 12) if low[k] < 200 else None
        chords.append((chord_at(W[k], bpc), bpc))
    return chords


def chord_name(c):
    if c is None:
        return 'N'
    r, q = c
    return PC[r] + q


def roman(c, tonic):
    if c is None:
        return 'N'
    r, q = c
    s = ROMAN[(r - tonic) % 12]
    return (s.lower() if q in ('m', 'dim') else s) + ('' if q in ('', 'm') else q)


def cadence_kind(prev, last, tonic, minor):
    if last is None:
        return 'none'
    d = (last[0] - tonic) % 12
    pd = None if prev is None else (prev[0] - tonic) % 12
    if d == 0:
        return {7: 'authentic V-I', 5: 'plagal IV-I', 10: 'modal bVII-I', 1: 'phrygian bII-I',
                8: 'bVI-I', 2: 'II-I'}.get(pd, 'arrival on I')
    if d == 7:
        return 'half (on V)'
    if pd == 7 and d in (8, 9):
        return 'deceptive V-vi'
    return f'open (on {roman(last, tonic)})'


def score_report(cue, lead, hook=None, key=None):
    """key: (tonic name, 'major'|'minor'|mode) or None (tonic = the lead's last note)."""
    line = lead_line(cue, lead)
    if not line:
        return {'error': 'no lead notes'}
    bar = float(cue.bar_qn)
    beat = float(cue.beat_qn)
    ps = [p for _, _, p in line]
    lo, hi = min(ps), max(ps)
    ivs = [b - a for a, b in zip(ps, ps[1:])]
    steps = sum(1 for x in ivs if 0 < abs(x) <= 2)
    reps = sum(1 for x in ivs if x == 0)
    leaps = sum(1 for x in ivs if abs(x) >= 5)
    peak_i = int(np.argmax(ps))
    t_last = line[-1][0] + line[-1][1]
    # key: (tonic, mode) or a list of (from_bar, tonic, mode) for a cue that modulates
    keys = [(1, key[0], key[1])] if key and isinstance(key[0], str) else (list(key) if key else [])

    def key_at(qn):
        k = None
        for b0, t, md in keys:
            if qn >= (b0 - 1) * bar - 1e-6:
                k = (P.name_to_midi(t + '4') % 12, md)
        return k if k else (ps[-1] % 12, 'major')
    tonic, mode0 = key_at(0)
    minor = mode0 in ('minor', 'aeolian', 'dorian', 'phrygian')
    phr = phrases(cue, line)
    ch = harmony(cue, lead)
    # chord spans
    spans = []
    for k, (c, b) in enumerate(ch):
        if spans and spans[-1][0] == c:
            spans[-1][2] = k + 1
        else:
            spans.append([c, k, k + 1])
    sounding = [s for s in spans if s[0] is not None]
    music_beats = sum(s[2] - s[1] for s in sounding)
    changes = max(0, len(sounding) - 1)
    beats_per_bar = bar / beat
    # bass pedal: longest run of an unchanged bass pitch class
    bass = [b for _, b in ch]
    longest, run, prev = 0, 0, None
    pedal_beats = 0
    runs = []
    for b in bass:
        if b is not None and b == prev:
            run += 1
        else:
            if prev is not None:
                runs.append(run)
            run = 1 if b is not None else 0
        prev = b
    runs.append(run)
    longest = max(runs) if runs else 0
    pedal_beats = sum(r for r in runs if r > 4 * beats_per_bar)
    cad = []
    for ph in phr:
        k = int((ph['end_qn'] + 1e-6) // beat)
        k = min(k, len(ch) - 1)
        last = ch[k][0]
        prevc = None
        j = k - 1
        while j >= max(0, k - int(2 * beats_per_bar)):
            if ch[j][0] is not None and ch[j][0] != last:
                prevc = ch[j][0]
                break
            j -= 1
        tk, md = key_at(ph['end_qn'])
        cad.append({'bar': round(ph['end_qn'] / bar + 1, 2), 'chords': f'{roman(prevc, tk)} -> {roman(last, tk)}',
                    'names': f'{chord_name(prevc)} -> {chord_name(last)}', 'kind': cadence_kind(prevc, last, tk, minor),
                    'lead_ends_on': P.midi_to_name(ph['_notes'][-1][2])})
    rep = {
        'lead_tracks': list(lead),
        'lead_notes': len(line),
        'range': f'{P.midi_to_name(lo)}-{P.midi_to_name(hi)}',
        'range_semitones': hi - lo,
        'peak': {'note': P.midi_to_name(hi), 'bar': round(line[peak_i][0] / bar + 1, 2),
                 'position_in_lead': round((line[peak_i][0] - line[0][0]) / max(1e-6, t_last - line[0][0]), 2)},
        'motion': {'steps_pct': round(100 * steps / max(1, len(ivs))), 'repeats_pct': round(100 * reps / max(1, len(ivs))),
                   'leaps_ge4th_pct': round(100 * leaps / max(1, len(ivs))),
                   'largest_leap': max((abs(x) for x in ivs), default=0)},
        'lead_onsets_on_beat_pct': round(100 * sum(1 for s, _, _ in line if abs((s / beat) - round(s / beat)) < 1e-3)
                                         / len(line)),
        'phrases': [{k: v for k, v in p.items() if not k.startswith('_') and k != 'end_qn'} for p in phr],
        'phrase_lengths_bars': [p['bars'] for p in phr],
        'bar_patterns_repeated': '%d/%d' % bar_repetition(cue, line),
        'harmony': {
            'chord_changes_per_bar': round(changes / max(1e-6, music_beats / beats_per_bar), 2),
            'distinct_chords': len({s[0] for s in sounding}),
            'longest_same_bass_bars': round(longest / beats_per_bar, 1),
            'time_on_bass_pedals_gt4bars_pct': round(100 * pedal_beats / max(1, sum(1 for b in bass if b is not None))),
            'progression_by_bar': _by_bar(ch, beats_per_bar, tonic),
        },
        'cadences': cad,
    }
    top, cnt = top_pattern(line, 4)
    rep['most_repeated_4note_cell'] = {'durations_qn': top[0] if top else None, 'contour': top[1] if top else None,
                                       'count': cnt}
    if hook:
        ex, var, pos = hook_hits(line, hook)
        rep['hook'] = {'motif': [(P.midi_to_name(60 + i) if False else i, d) for i, d in hook], 'exact': ex,
                       'variants': var, 'total': ex + var,
                       'bars': [round(a / bar + 1, 2) for a, _, _ in pos]}
        rep['_hook_pos'] = pos
    rep['_line'] = line
    rep['_phr'] = phr
    rep['_chords'] = ch
    rep['_tonic'] = tonic
    return rep


def _by_bar(ch, bpb, tonic):
    out = []
    nb = int(math.ceil(len(ch) / bpb))
    for b in range(nb):
        seg = ch[int(b * bpb): int((b + 1) * bpb)]
        names = []
        for c, _ in seg:
            nm = chord_name(c)
            if not names or names[-1] != nm:
                names.append(nm)
        out.append(' '.join(names))
    return out


# ------------------------------------------------------------------ audio side
_K1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
_K2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])


def momentary(x, win_s=0.4, hop_s=0.1):
    """K-weighted momentary loudness (LUFS) series, 400 ms windows, 100 ms hop."""
    from scipy.signal import lfilter
    y = lfilter(*_K1, x.astype(np.float64), axis=0)
    y = lfilter(*_K2, y, axis=0)
    e = (y ** 2).sum(axis=1)
    w, h = int(win_s * SR), int(hop_s * SR)
    c = np.concatenate([[0.0], np.cumsum(e)])
    n = max(0, (len(e) - w) // h + 1)
    idx = np.arange(n) * h
    ms = (c[idx + w] - c[idx]) / w
    return -0.691 + 10 * np.log10(ms + 1e-12)


def onset_envelope(x, hop=480, n_fft=2048):
    m = x.mean(axis=1).astype(np.float64)
    nfr = 1 + (len(m) - n_fft) // hop
    if nfr < 4:
        return np.zeros(1)
    idx = np.arange(n_fft)[None, :] + hop * np.arange(nfr)[:, None]
    fr = m[idx] * np.hanning(n_fft)
    S = np.log1p(100 * np.abs(np.fft.rfft(fr, axis=1)))
    fl = np.maximum(0, np.diff(S, axis=0)).sum(axis=1)
    fl = fl - np.convolve(fl, np.ones(50) / 50, mode='same')
    return np.maximum(fl, 0)


def pulse(cue, mix, win_s=8.0, hop_s=2.0):
    """Tempo stability and pulse clarity from the rendered mix: for each 8 s window, the onset-
    envelope autocorrelation at the score's beat (pulse clarity, 0..1) and the strongest tempo
    between 50 and 220 bpm folded onto the score tempo's metrical levels."""
    env = onset_envelope(mix)
    fps = SR / 480
    beat_s = 60.0 / float(cue.bpm_q) * float(cue.beat_qn)
    q_s = 60.0 / float(cue.bpm_q)
    W, H = int(win_s * fps), int(hop_s * fps)
    clar, est = [], []
    for s in range(0, max(1, len(env) - W + 1), H):
        e = env[s:s + W]
        e = e - e.mean()
        if np.sum(e * e) < 1e-9:
            continue
        ac = np.correlate(e, e, mode='full')[len(e) - 1:]
        ac /= ac[0]

        def at(lag_s):
            L = lag_s * fps
            i0 = int(L)
            if i0 + 1 >= len(ac):
                return 0.0
            lo_, hi_ = max(1, int(L * 0.97)), min(len(ac) - 1, int(math.ceil(L * 1.03)) + 1)
            return float(ac[lo_:hi_].max())
        clar.append(max(at(beat_s), at(q_s)))
        lags = np.arange(int(fps * 60 / 220), int(fps * 60 / 50))
        lags = lags[lags < len(ac)]
        if len(lags):
            bpm = 60 * fps / lags
            w = np.exp(-0.5 * (np.log2(bpm / 120.0) / 0.9) ** 2)
            i = int(np.argmax(ac[lags] * w))
            est.append(float(bpm[i]))
    score_bpm = float(cue.bpm_q)
    rel = []
    for b in est:
        best = min((abs(b * f - score_bpm) / score_bpm for f in (0.25, 1 / 3, 0.5, 2 / 3, 1, 1.5, 2, 3, 4)))
        rel.append(best)
    return {'pulse_clarity_median': round(float(np.median(clar)), 2) if clar else 0.0,
            'pulse_clarity_p10': round(float(np.percentile(clar, 10)), 2) if clar else 0.0,
            'tempo_windows_on_score_grid_pct': round(100 * float(np.mean(np.array(rel) < 0.03)), 0) if rel else 0,
            'tempo_estimates_bpm': [round(b, 1) for b in est[::2]]}


def audio_report(cue, stems, lead_stems, mix=None):
    """Lead stem against the rest, plus loudness, true peak and clipping of the mix."""
    import dsp
    names = list(stems)
    mix = mix if mix is not None else sum(stems[s] for s in names)
    L = max(len(a) for a in stems.values())

    def pad(a):
        return np.concatenate([a, np.zeros((L - len(a), 2), np.float32)]) if len(a) < L else a
    lead = sum(pad(stems[s]) for s in lead_stems if s in stems)
    acc = sum(pad(stems[s]) for s in names if s not in lead_stems)
    out = {}
    if not isinstance(lead, int) and not isinstance(acc, int):
        ml, ma = momentary(lead), momentary(acc)
        n = min(len(ml), len(ma))
        ml, ma = ml[:n], ma[:n]
        act = ml > (np.max(ml) - 20)
        d = (ml - ma)[act]
        out['lead_minus_accomp_db'] = {'median': round(float(np.median(d)), 1),
                                       'p10': round(float(np.percentile(d, 10)), 1),
                                       'p90': round(float(np.percentile(d, 90)), 1),
                                       'active_pct': round(100 * float(np.mean(act)))} if len(d) else None
        out['lead_lufs'] = round(dsp.lufs(lead), 1)
        out['accomp_lufs'] = round(dsp.lufs(acc), 1)
    out['lufs_i'] = round(dsp.lufs(mix), 1)
    out['lra'] = round(dsp.lra(mix), 1)
    out['short_term_max'] = round(dsp.short_term_max(mix), 1)
    out['true_peak_dbtp'] = round(dsp.true_peak_db(mix), 2)
    out['sample_peak_dbfs'] = round(dsp.sample_peak_db(mix), 2)
    out['clipped_samples'] = int(np.sum(np.abs(mix) >= 0.999))
    out['duration_s'] = round(len(mix) / SR, 1)
    out.update(pulse(cue, mix))
    return out


# ------------------------------------------------------------------ piano roll
FAM_COL = {'strings': '#7a8fa6', 'brass': '#b89a5a', 'wind': '#7fa67a', 'woodwind': '#7fa67a', 'perc': '#999999',
           'folk': '#9a7fb0', 'voice': '#b07f8f'}


def active_level(x, rel_db=20.0):
    """Median momentary loudness while a track is playing (windows within rel_db of its loudest):
    the level a listener hears when it plays, which integrated LUFS hides for sparse tracks."""
    ml = momentary(x)
    if not len(ml) or not np.isfinite(ml.max()) or ml.max() < -90:
        return None
    return round(float(np.median(ml[ml > ml.max() - rel_db])), 1)


def pianoroll(cue, path, lead, rep, title=None, levels=None):
    """Piano roll (lead in orange over the accompaniment, hook boxes, phrase starts, chords by bar,
    sections) and, given levels=(lead_momentary, accomp_momentary), a lane with both loudness curves."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    bar = float(cue.bar_qn)
    if levels is not None:
        fig, (ax, lx) = plt.subplots(2, 1, figsize=(20, 10), dpi=100, sharex=True,
                                     gridspec_kw={'height_ratios': [4, 1]})
        ml, ma = levels
        bar_s = cue.qn_to_s(bar)
        tx = np.arange(len(ml)) * 0.1 / bar_s + 1 + 0.2 / bar_s
        lx.plot(tx, ml, color='#d9480f', lw=1.2, label='lead (momentary LUFS)')
        lx.plot(tx[:len(ma)], ma, color='#495057', lw=1.0, label='accompaniment')
        lx.set_ylim(-45, -5)
        lx.grid(alpha=0.3)
        lx.legend(loc='lower left', fontsize=8)
        lx.set_xlabel('bar')
    else:
        fig, ax = plt.subplots(figsize=(20, 8), dpi=100)
    lo, hi = 127, 0
    for tr in cue.tracks:
        if tr.name in lead or not _pitched(tr) or tr.inst in I.UNPITCHED:
            continue
        fam = I.get(tr.inst).family
        col = FAM_COL.get(fam, '#8899aa')
        for n in tr.notes:
            ax.add_patch(Rectangle((n.start / bar + 1, n.pitch - 0.35), n.dur / bar, 0.7, color=col, alpha=0.45, lw=0))
            lo, hi = min(lo, n.pitch), max(hi, n.pitch)
    for s, d, p in rep['_line']:
        ax.add_patch(Rectangle((s / bar + 1, p - 0.5), d / bar, 1.0, color='#d9480f', lw=0))
        lo, hi = min(lo, p), max(hi, p)
    for a, b, kind in rep.get('_hook_pos', []):
        seg = [x for x in rep['_line'] if a - 1e-6 <= x[0] < b - 1e-6]
        if seg:
            y0, y1 = min(x[2] for x in seg) - 1.2, max(x[2] for x in seg) + 1.2
            ax.add_patch(Rectangle((a / bar + 1, y0), (b - a) / bar, y1 - y0, fill=False,
                                   ec='#1864ab' if kind == 'exact' else '#4dabf7', lw=1.4))
    for b in range(1, cue.bars + 2):
        ax.axvline(b, color='#dddddd', lw=0.5, zorder=0)
    for ph in rep['_phr']:
        x = ph['_notes'][0][0] / bar + 1
        ax.axvline(x, color='#d9480f', lw=0.8, ls='--', alpha=0.6)
    # chords by bar along the top
    prev = None
    for b, nm in enumerate(rep['harmony']['progression_by_bar']):
        if nm != prev:
            ax.text(b + 1.05, hi + 2.2 + (b % 2) * 1.6, nm, fontsize=7, color='#333333', va='bottom')
        prev = nm
    for nm, (sb, nb, _) in sorted(cue.sections.items(), key=lambda kv: kv[1][0]):
        ax.text(sb + 0.05, lo - 3.5, nm, fontsize=9, color='#1864ab', va='top')
        ax.axvline(sb, color='#1864ab', lw=1.0, alpha=0.5)
    ax.set_xlim(1, cue.bars + 1)
    ax.set_ylim(lo - 5, hi + 5)
    yt = [m for m in range(lo - 5, hi + 6) if m % 12 in (0,)]
    ax.set_yticks(yt)
    ax.set_yticklabels([P.midi_to_name(m) for m in yt])
    if levels is None:
        ax.set_xlabel('bar')
    h = rep.get('hook')
    ax.set_title(title or f"{cue.id}: lead {rep['range']} (orange), hook x{h['total'] if h else '-'} (blue boxes), "
                          f"phrases (dashed) {rep['phrase_lengths_bars']}", fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def strip(rep):
    return {k: v for k, v in rep.items() if not k.startswith('_')}
