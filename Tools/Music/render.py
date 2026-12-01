"""Cue renderer: score -> tracks -> stage -> stems (+ reverb) -> master ->
intro / steady-state loop / ending files, OGG + 16-bit WAV, spectrograms,
report and music.json metadata."""
import hashlib
import json
import math
import os
import time

import numpy as np
import soundfile as sf

import dsp
import instruments as I
import mixer as M
import perform as PF
import sampler as S
import score as SC

SR = 48000
ROOT = M.ROOT
RENDERS = os.path.join(ROOT, 'Data', 'Downloads', 'MusicRenders')

TARGETS = {  # integrated LUFS per category (MUSIC.md 5.8)
    'explore': -20.0, 'wonder': -18.0, 'tension': -18.0, 'hunt': -16.0, 'escape': -16.0,
    'captive': -20.0, 'ambient': -22.0, 'source': -22.0, 'linear': -18.0, 'stinger': -18.0,
    'soundtrack': -15.0, 'test': -23.0,
}
TP_CEIL_STEMS = -1.5     # worst case over allowed combos, before encoding
TP_CEIL_DECODED = -1.0


def _seed(*p):
    return int.from_bytes(hashlib.sha256('|'.join(map(str, p)).encode()).digest()[:8], 'little')


def notes_in(track, a_qn, b_qn, shift_qn=0.0):
    out = []
    for nt in track.notes:
        if a_qn - 1e-9 <= nt.start < b_qn - 1e-9:
            c = SC.Note(**{k: getattr(nt, k) for k in nt.__dataclass_fields__})
            c.origin = nt.origin if nt.origin is not None else nt.start
            c.start = nt.start + shift_qn
            out.append(c)
    return out


def tail_estimate(cue):
    sp = M.SPACES[M.space_for(cue)]
    longest = max(len(M.load_ir(ir, er)) for ir, _, _, er in sp) / SR
    return cue.tail_s if cue.tail_s is not None else longest + 3.0


def render_segment(cue, track_notes, n_samples, pass_len_qn, reports, qn_offset=0.0, phase_qn=0.0):
    """Render a set of {track: [notes]} into stems.  Returns {stem: (n,2)}
    covering cue time [-PRE, n_samples + tail]."""
    space = M.SPACES[M.space_for(cue)]
    tail = int(tail_estimate(cue) * SR)
    total = PF.PRE + n_samples + tail
    stems = {}
    for tr, nts in track_notes:
        if not nts:
            continue
        inst = I.get(tr.inst)
        rep = reports.setdefault(tr.name, PF.TrackReport())
        dry_track, rep = PF.render_track(cue, tr, nts, n_samples, pass_len_qn, rep, qn_offset=qn_offset,
                                         phase_qn=phase_qn)
        st = M.stage_for(inst.stage, tr)
        dry, send = M.place(dry_track, st, inst.hpf)
        bus = stems.setdefault(tr.stem, np.zeros((total, 2), np.float32))
        n = min(total, len(dry))
        bus[:n] += dry[:n]
        sends = list(space)
        if inst.stage in ('kulning', 'farhorn'):
            sends = sends + M.SPACES['distance']
        for ir_name, lvl, pdl, er in sends:
            ir = M.load_ir(ir_name, er)
            g = 10 ** ((lvl + st.get('send', 0.0) + tr.send_db) / 20)
            wet = M.reverb_return(send[:n] * g, ir, pdl)
            m = min(total, len(wet))
            bus[:m] += wet[:m]
    return stems


def warmup_bars(cue, loop_bars, ring_s=15.0):
    """Bars of the previous pass needed before a kept loop pass: the longest
    note in the body, plus the room tail, plus a ring allowance for one-shots
    (harp, lyre) whose samples outlast their written length."""
    bar_qn = float(cue.bar_qn)
    ls_q = cue.intro_bars * bar_qn
    lq = loop_bars * bar_qn
    longest = 0.0
    for tr in cue.tracks:
        for nt in tr.notes:
            if ls_q - 1e-9 <= nt.start < ls_q + lq - 1e-9:
                longest = max(longest, nt.dur)
    need_s = cue.qn_to_s(longest) + tail_estimate(cue) + ring_s
    return int(math.ceil(need_s / cue.qn_to_s(bar_qn))) + 1


def render_cue(cue, out_dir=None, keep_float=False, write=True, check_seam=True, log=print):
    t0 = time.time()
    out_dir = out_dir or os.path.join(RENDERS, cue.id)
    os.makedirs(out_dir, exist_ok=True)
    B = cue.bar_samples
    bar_qn = float(cue.bar_qn)
    reports = {}
    segs = {}
    tail = int(tail_estimate(cue) * SR)
    P0 = PF.PRE
    meta = {'id': cue.id, 'bpm': cue.bpm, 'meter': cue.meter, 'bar_samples': B, 'category': cue.category,
            'act': cue.act, 'space': M.space_for(cue), 'tags': sorted(cue.tags)}
    if getattr(cue, 'variant', None):
        # {'of': base cue id, 'condition': director condition}: the director plays this cue instead
        meta['variant'] = dict(cue.variant)
    if cue.loop:
        I0 = cue.intro_bars
        E = cue.ending_bars
        Lb = cue.bars - I0 - E
        if Lb <= 0:
            raise ValueError(f'{cue.id}: loop body has no bars')
        Ls = Lb * B
        Lq = Lb * bar_qn
        ls_q = I0 * bar_qn
        # Timeline: [warm-up W bars = the end of the previous pass] [pass A] [pass B] [head of the next pass].
        # Pass B (full context) is kept; pass A has only the warm-up as context, so the seam check
        # (A vs B) also proves the warm-up is long enough.  W covers the longest note, the room
        # tail and a one-shot ring allowance; short loops fall back to whole warm-up passes.
        Wb = warmup_bars(cue, Lb)
        Wq = Wb * bar_qn
        Ws = Wb * B
        head_q = 2 * bar_qn
        tn = []
        for tr in cue.tracks:
            body = notes_in(tr, ls_q, ls_q + Lq, -ls_q)
            allp = []
            for k in range(-int(math.ceil(Wb / Lb)), 3):
                for nt in body:
                    st = nt.start + k * Lq + Wq          # timeline position
                    if st < -1e-9 or st >= Wq + 2 * Lq + head_q - 1e-9:
                        continue
                    c = SC.Note(**{f: getattr(nt, f) for f in nt.__dataclass_fields__})
                    c.start = st
                    allp.append(c)
            tn.append((tr, allp))
        phase = (-Wq) % Lq
        stems = render_segment(cue, tn, Ws + 2 * Ls + int(round(head_q / bar_qn * B)), Lq, reports,
                               qn_offset=ls_q, phase_qn=phase)
        loop = {s: a[P0 + Ws + Ls: P0 + Ws + 2 * Ls].copy() for s, a in stems.items()}
        N = 2
        seam = None
        if check_seam:
            prev = {s: a[P0 + Ws: P0 + Ws + Ls] for s, a in stems.items()}
            num = sum(float(np.sum((loop[s] - prev[s]) ** 2)) for s in loop)
            den = sum(float(np.sum(loop[s] ** 2)) for s in loop) + 1e-20
            seam = 10 * math.log10(num / den + 1e-30)
        segs['loop'] = loop
        meta.update(loop_samples=Ls, loop_bars=Lb, passes_rendered=N, warmup_bars=Wb, seam_residual_db=seam)
        if I0:
            # the intro file is followed by the loop file, so like the loop it must end with the
            # head of the next pass: notes that start (by humanisation or latency compensation)
            # just before loop bar 1 put their first milliseconds at the end of the intro file
            tn = [(tr, notes_in(tr, 0, ls_q + Lq) + notes_in(tr, ls_q, ls_q + head_q, Lq)) for tr in cue.tracks]
            st = render_segment(cue, tn, I0 * B + Ls, None, reports)
            segs['intro'] = {s: a[P0: P0 + I0 * B + Ls].copy() for s, a in st.items()}
            meta['intro_samples'] = I0 * B + Ls
            meta['intro_bars'] = I0
        if E:
            # one ending per allowed exit bar b: only the W bars of the body before b can sound
            # into it, and the ending's own bars follow bar b directly
            endings = []
            for b in sorted(set(cue.ending_after or [Lb])):
                if not 1 <= b <= Lb:
                    raise ValueError(f'{cue.id}: ending_after bar {b} outside the loop body (1..{Lb})')
                Wb_e = min(Wb, b)
                sh = (b - Wb_e) * bar_qn
                e_sh = Wb_e * bar_qn - Lq            # ending notes (cue time ls_q+Lq..) -> after bar b
                tn = []
                for tr in cue.tracks:
                    body = notes_in(tr, ls_q + sh, ls_q + b * bar_qn, -ls_q - sh)
                    end = notes_in(tr, ls_q + Lq, ls_q + Lq + E * bar_qn, -ls_q + e_sh)
                    tn.append((tr, body + end))
                wq = Wb_e * bar_qn

                def qmap(q, wq=wq, sh=sh, e_sh=e_sh):
                    # segment time -> score time (for curve-driven colour): body window, then the ending
                    q = np.asarray(q, np.float64)
                    return np.where(q < wq, q + ls_q + sh, q + ls_q - e_sh)
                st = render_segment(cue, tn, Wb_e * B + E * B, None, reports, qn_offset=qmap)
                name = 'end' if b == Lb else f'end_after{b}'
                segs[name] = {s: _trim_tail(a[P0 + Wb_e * B:]) for s, a in st.items()}
                endings.append({'segment': name, 'after_loop_bar': b, 'loop_offset_samples': b * B})
            meta['ending_bars'] = E
            meta['endings'] = endings
        if cue.sections:
            meta['sections'] = [
                {'name': k, 'start_bar': v[0], 'bars': v[1], 'successors': list(v[2]),
                 'loop_offset_samples': (v[0] - I0 - 1) * B} for k, v in sorted(cue.sections.items(),
                                                                                  key=lambda kv: kv[1][0])]
            # a jump between sections (or into an ending) splices two different waveforms: the baked
            # tails at the target belong to its own predecessor, and the last milliseconds before a bar
            # line already carry the next bar's latency-compensated attacks.  The director cross-fades.
            meta['section_change'] = {'at': 'bar line', 'xfade_ms': 40, 'curve': 'equal power',
                                      'applies_to': ['section change', 'ending']}
    else:
        n = cue.bars * B
        tn = [(tr, list(tr.notes)) for tr in cue.tracks]
        st = render_segment(cue, tn, n, None, reports)
        segs['full'] = {s: _trim_tail(a[P0:], min_len=n) for s, a in st.items()}
        meta['length_samples'] = n
    # equalise stem lengths within each segment
    for seg, stems in segs.items():
        L = max(len(a) for a in stems.values())
        for s in list(stems):
            if len(stems[s]) < L:
                stems[s] = np.concatenate([stems[s], np.zeros((L - len(stems[s]), 2), np.float32)])
    # ------------------------------------------------ master gain
    stem_names = sorted({s for st in segs.values() for s in st})
    combos = cue.combos or [tuple(stem_names)]
    default = cue.default_combo or tuple(stem_names)
    main = 'loop' if 'loop' in segs else 'full'
    target = TARGETS.get(cue.category, -18.0)
    mix_default = sum(segs[main][s] for s in default if s in segs[main])
    li = dsp.lufs(mix_default)
    g_db = target - li if np.isfinite(li) else 0.0
    worst = -200.0
    worst_combo = None
    for c in combos:
        for seg in segs.values():
            m = sum(seg[s] for s in c if s in seg)
            if isinstance(m, int):
                continue
            tp = dsp.true_peak_db(m) + g_db
            if tp > worst:
                worst, worst_combo = tp, c
    limited = False
    if worst > TP_CEIL_STEMS:
        if cue.loop or cue.category == 'stinger':
            g_db -= (worst - TP_CEIL_STEMS)
        else:
            limited = True
    g = 10 ** (g_db / 20)
    for seg in segs.values():
        for s in seg:
            seg[s] = seg[s] * g
    if limited:
        # linear cue: one limiter gain curve from the full mix, applied to every stem
        for seg_name, seg in segs.items():
            full = sum(seg.values())
            gc = dsp.limiter_gain(full, TP_CEIL_STEMS + 0.3)
            for s in seg:
                seg[s] = seg[s] * gc[:, None]
    meta['gain_db'] = g_db
    meta['limited'] = limited
    meta['stems'] = {s: cue.stems.get(s, {'role': s}) for s in stem_names}
    meta['combos'] = [list(c) for c in combos]
    meta['default_combo'] = list(default)
    meta['loudness_target'] = target
    files = {}
    if write:
        files = write_outputs(cue, segs, out_dir, keep_float)
    meta['files'] = files
    # ------------------------------------------------ reports
    meta['tracks'] = {k: {'notes': r.notes, 'peak_poly': r.peak_poly, 'warnings': r.warnings[:20],
                          'range_violations': r.range_violations[:20],
                          'stretch_warnings': r.stretch_warnings[:20]} for k, r in reports.items()}
    meta['render_seconds'] = round(time.time() - t0, 1)
    meta['_segs'] = segs
    S.save_analysis()
    return meta


def _trim_tail(a, thr_db=-70.0, min_len=0):
    m = np.abs(a).max(axis=1)
    pk = m.max() if len(m) else 0
    if pk <= 0:
        return a[:max(min_len, 1)]
    idx = np.nonzero(m > pk * 10 ** (thr_db / 20))[0]
    end = max(min_len, (idx[-1] + int(0.05 * SR)) if len(idx) else min_len)
    y = a[:min(len(a), end)].copy()
    f = min(len(y) - min_len, int(0.05 * SR)) if len(y) > min_len else 0
    if f > 0:
        y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)[:, None]
    return y


def write_outputs(cue, segs, out_dir, keep_float=False):
    files = {}
    dd = os.path.join(out_dir, 'deliver')
    od = os.path.join(out_dir, 'ogg')
    fd = os.path.join(out_dir, 'float')
    pd = os.path.join(out_dir, 'png')
    for d in (dd, od, pd) + ((fd,) if keep_float else ()):
        os.makedirs(d, exist_ok=True)
    default = cue.default_combo or tuple(sorted(next(iter(segs.values())).keys()))
    for seg, stems in segs.items():
        # 'mix' is what the director plays by default (the default stem combination), not every stem
        mix = sum(stems[s] for s in default if s in stems)
        if isinstance(mix, int):
            mix = sum(stems.values())
        items = list(stems.items()) + [('mix', mix)]
        for name, a in items:
            base = f'{cue.id}_{seg}_{name}'
            w16 = os.path.join(dd, base + '.wav')
            sf.write(w16, dsp.tpdf_dither_16(np.clip(a, -1, 1), _seed(cue.id, seg, name)), SR, subtype='PCM_16')
            og = os.path.join(od, base + '.ogg')
            # Written in blocks: libvorbis' _preextrapolate_helper allocas scratch for everything
            # buffered so far, so one sf.write() of a segment longer than ~40 s overflows the 8 MB
            # stack (SIGSEGV in ___chkstk_darwin).  Block writes keep the encoder's buffer small.
            ac = np.clip(a, -1, 1)
            with sf.SoundFile(og, 'w', SR, ac.shape[1], format='OGG', subtype='VORBIS',
                              compression_level=0.3 if name == 'mix' else 0.4) as fh:
                for i0 in range(0, len(ac), 65536):
                    fh.write(ac[i0:i0 + 65536])
            if keep_float:
                sf.write(os.path.join(fd, base + '.wav'), a, SR, subtype='FLOAT')
            files.setdefault(seg, {})[name] = {'wav16': os.path.relpath(w16, ROOT), 'ogg': os.path.relpath(og, ROOT),
                                               'frames': len(a)}
        spectrogram(mix, os.path.join(pd, f'{cue.id}_{seg}.png'), f'{cue.id} [{seg}]')
        files[seg]['png'] = os.path.relpath(os.path.join(pd, f'{cue.id}_{seg}.png'), ROOT)
    return files


def spectrogram(x, path, title, fmax=20000, marks=None):
    """Spectrogram PNG: log-frequency view (30 Hz - 20 kHz), 0-2 kHz linear
    zoom and a peak/RMS lane.  Images are pooled to ~1200 time columns
    (max-pooling, so short events stay visible)."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy import signal
    mono = x.mean(axis=1) if x.ndim == 2 else x
    if len(mono) < 4096:
        mono = np.pad(mono, (0, 4096 - len(mono)))
    f, t, Sxx = signal.spectrogram(mono, SR, nperseg=4096, noverlap=3072, window='hann')
    cols = 1200
    if Sxx.shape[1] > cols:
        k = int(np.ceil(Sxx.shape[1] / cols))
        n = Sxx.shape[1] // k * k
        Sxx = Sxx[:, :n].reshape(Sxx.shape[0], -1, k).max(axis=2)
    db = 10 * np.log10(Sxx + 1e-14)
    vmax = np.percentile(db, 99.7)
    dur = len(mono) / SR
    # log-frequency image: interpolate rows onto log-spaced bins
    lf = np.geomspace(30, fmax, 360)
    img_log = np.array([np.interp(lf, f, db[:, j]) for j in range(db.shape[1])]).T
    sel2 = f <= 2000
    fig, ax = plt.subplots(3, 1, figsize=(14, 9), gridspec_kw={'height_ratios': [3, 2, 1]})
    ax[0].imshow(img_log, origin='lower', aspect='auto', cmap='magma', vmin=vmax - 90, vmax=vmax,
                 extent=[0, dur, 0, len(lf)], interpolation='nearest')
    ticks = [50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
    ax[0].set_yticks([np.searchsorted(lf, v) for v in ticks])
    ax[0].set_yticklabels([str(v) for v in ticks])
    ax[0].set_ylabel('Hz (log)')
    ax[0].set_title(title)
    ax[1].imshow(db[sel2], origin='lower', aspect='auto', cmap='magma', vmin=vmax - 80, vmax=vmax,
                 extent=[0, dur, 0, f[sel2][-1]], interpolation='nearest')
    ax[1].set_ylabel('Hz (0-2k)')
    hop = int(0.05 * SR)
    nb = len(mono) // hop
    if nb > 0:
        st = x[: nb * hop].reshape(nb, hop, -1) if x.ndim == 2 else mono[: nb * hop].reshape(nb, hop, 1)
        rms = 20 * np.log10(np.sqrt(np.mean(st ** 2, axis=(1, 2))) + 1e-9)
        pk = 20 * np.log10(np.abs(st).max(axis=(1, 2)) + 1e-9)
        tt = np.arange(nb) * hop / SR
        ax[2].plot(tt, pk, lw=0.6, label='peak dBFS')
        ax[2].plot(tt, rms, lw=0.8, label='RMS dBFS')
        ax[2].axhline(-1.0, color='r', lw=0.5)
        ax[2].set_ylim(-90, 3)
        ax[2].legend(loc='lower right', fontsize=7)
    if marks:
        for m in marks:
            for a_ in ax:
                a_.axvline(m, color='c', lw=0.5)
    for a_ in ax:
        a_.set_xlim(0, dur)
    ax[2].set_xlabel('s')
    fig.tight_layout()
    fig.savefig(path, dpi=70)
    plt.close(fig)
