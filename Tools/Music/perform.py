"""Performance: turns score Tracks into rendered (dry) stereo audio.

Expressive layer (MUSIC.md 7 / renderer research 3):
  * dynamics curves at 5 ms control rate (CC1-like) drive continuous
    crossfades between sampled dynamic layers and a level change, plus a
    dynamics-dependent brightness (low-pass blend);
  * long notes are shaped (messa di voce, fp, swell) and drift slowly;
  * humanisation: correlated timing walk per track, tighter on downbeats,
    velocity jitter, fixed per-player detune; seeded by position within the
    loop so loop passes are identical;
  * scripted legato for monophonic lines (overlap + start past the attack
    + equal-power crossfade, optional glide);
  * ornaments: liten (upper grace), mordent, slide from below, cry (fall-off);
  * onset-latency compensation per sample (perceived attack lands on the beat);
  * section building from unison copies (detune, delay, rotated round robins).
"""
import hashlib
import json
import math
import os

import numpy as np

import dsp
import instruments as I
import sampler as S

SR = S.SR
HOP = S.CTRL_HOP
PRE = int(0.6 * SR)       # pre-roll margin for latency compensation and graces

CALIB_PATH = os.path.join(S.CACHE_DIR, 'calibration.json')
_calib = None
TARGET_RMS_DB = -20.0     # mf reference level of every articulation after calibration


def _seed(*parts):
    h = hashlib.sha256('|'.join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(h[:8], 'little')


def _rng(*parts):
    return np.random.default_rng(_seed(*parts))


# ------------------------------------------------------------ calibration
def calib_key(inst_name, art_name):
    art = I.get(inst_name).arts[art_name]
    srcs = ';'.join(f'{s.sfz}:{s.gain_db}:{s.keys}' + (f':oct{s.octave_shift}' if s.octave_shift is not None else '')
                    for s in art.sources)
    return f'{inst_name}/{art_name}/{srcs}/{art.kind}/{art.decay_t60}'


def get_calibration(inst_name, art_name):
    global _calib
    if _calib is None:
        try:
            with open(CALIB_PATH) as fh:
                _calib = json.load(fh)
        except (OSError, ValueError):
            _calib = {}
    k = calib_key(inst_name, art_name)
    if k in _calib:
        return _calib[k]['gain_db']
    inst = I.get(inst_name)
    art = inst.arts[art_name]
    lo, hi = inst.range
    probe = []
    # probe three pitches across the range (lower third, middle, upper third)
    for frac in (0.3, 0.5, 0.7):
        probe.append(int(round(lo + (hi - lo) * frac)))
    if inst.family == 'perc' and hi - lo <= 6:
        probe = [lo]
    levels = []
    for p in probe:
        try:
            y = render_single(inst_name, art_name, p, dyn=75, dur=1.5, calibrated=False)
        except KeyError:
            continue
        if y is None or len(y) < 100:
            continue
        w = int(0.4 * SR)
        e = y.astype(np.float64) ** 2
        e = e.mean(axis=1)
        if len(e) > w:
            c = dsp.moving_average(e, w, 'valid')
            r = float(np.sqrt(c.max()))
        else:
            r = float(np.sqrt(e.mean()))
        if r > 0:
            levels.append(20 * math.log10(r))
    if not levels:
        g = 0.0
    else:
        g = TARGET_RMS_DB - float(np.median(levels))
    g = float(np.clip(g, -30, 40))
    _calib[k] = {'gain_db': g, 'levels': levels}
    os.makedirs(os.path.dirname(CALIB_PATH), exist_ok=True)
    try:
        with open(CALIB_PATH) as fh:
            for kk, vv in json.load(fh).items():
                _calib.setdefault(kk, vv)
    except (OSError, ValueError):
        pass
    tmp = CALIB_PATH + f'.{os.getpid()}.tmp'
    with open(tmp, 'w') as fh:
        json.dump(_calib, fh, indent=1, sort_keys=True)
    os.replace(tmp, CALIB_PATH)
    return g


# ------------------------------------------------------------ evenness (opt-in per track)
EVEN_PATH = os.path.join(S.CACHE_DIR, 'evenness.json')
EVEN_TILT_KEEP = 0.5       # keep half of the measured register tilt
_even = None


def _layers_of(inst_name, art_name):
    """Velocity layers (lo, hi) of the articulation's first source, over its range."""
    inst = I.get(inst_name)
    art = inst.arts[art_name]
    si = I.load_source(art.sources[0], I.is_pitched(inst, art))
    lo, hi = art.range or inst.range
    return sorted({lh for k in range(lo, hi + 1) for lh in si.velocity_layers(k)})


def key_trims(inst_name, art_name):
    """Per-key gain trims (dB) that put every rendered note of an articulation
    on a register line (half the measured tilt kept; the note-to-note jumps of
    mis-cut or badly matched samples removed).  Measured once per velocity
    layer by rendering each key of the written range at the layer's centre
    velocity (RMS of the loudest 0.4 s in 2 s), cached in evenness.json.
    Returns [(lovel, hivel, {key: trim_db}), ...]; trims clipped to +-12 dB."""
    global _even
    if _even is None:
        try:
            with open(EVEN_PATH) as fh:
                _even = json.load(fh)
        except (OSError, ValueError):
            _even = {}
    k = calib_key(inst_name, art_name)
    if k in _even:
        return [(lo, hi, {int(q): v for q, v in t.items()}) for lo, hi, t in _even[k]]
    inst = I.get(inst_name)
    rlo, rhi = inst.arts[art_name].range or inst.range
    out = []
    for vlo, vhi in _layers_of(inst_name, art_name):
        d = 0.5 * (vlo + vhi)
        keys, lv = [], []
        for p in range(rlo, rhi + 1):
            try:
                y = render_single(inst_name, art_name, p, dyn=d, dur=2.0, calibrated=False)
            except KeyError:
                continue
            e = (y[: 2 * SR].astype(np.float64) ** 2).mean(axis=1)
            w = int(0.4 * SR)
            r = float(np.sqrt(dsp.moving_average(e, w, 'valid').max())) if len(e) > w else float(np.sqrt(e.mean()))
            keys.append(p)
            lv.append(20 * math.log10(r + 1e-12))
        t = {}
        if len(keys) >= 3:
            slope, icpt = np.polyfit(keys, lv, 1)
            mid = 0.5 * (keys[0] + keys[-1])
            target = icpt + slope * mid + EVEN_TILT_KEEP * slope * (np.array(keys) - mid)
            t = {int(p): float(np.clip(f - v, -12, 12)) for p, f, v in zip(keys, target, lv)}
        out.append((int(vlo), int(vhi), {p: round(v, 2) for p, v in t.items()}))   # same values as the cache
    _even[k] = [(lo, hi, {str(p): v for p, v in t.items()}) for lo, hi, t in out]
    try:
        with open(EVEN_PATH) as fh:
            for kk, vv in json.load(fh).items():
                _even.setdefault(kk, vv)
    except (OSError, ValueError):
        pass
    tmp = EVEN_PATH + f'.{os.getpid()}.tmp'
    with open(tmp, 'w') as fh:
        json.dump(_even, fh, indent=1, sort_keys=True)
    os.replace(tmp, EVEN_PATH)
    return out


def key_trim(inst_name, art_name, key, vel):
    for lo, hi, t in key_trims(inst_name, art_name):
        if lo <= vel <= hi:
            return t.get(int(key), 0.0)
    return 0.0


# ------------------------------------------------------------ dynamics
class DynCurve:
    def __init__(self, points, default=75.0):
        self.t = np.array([p[0] for p in points], np.float64) if points else None
        self.v = np.array([p[1] for p in points], np.float64) if points else None
        self.default = default

    def __call__(self, qn):
        if self.t is None:
            return np.full_like(np.asarray(qn, np.float64), self.default)
        return np.interp(qn, self.t, self.v)

    def flat_over(self, a, b):
        if self.t is None:
            return True
        v = self(np.linspace(a, b, 8))
        return float(v.max() - v.min()) < 3.0


def note_dyn_curve(cue, track, nt, curve, dur_s, extra_s, rng, qn0=None):
    """Per-note dynamics (CC units) at control rate over dur + release."""
    m = int(math.ceil((dur_s + extra_s) * SR / HOP)) + 2
    t_s = np.arange(m) * HOP / SR
    qn0 = nt.start if qn0 is None else qn0
    qn_per_s = float(cue.bpm_q) / 60.0
    qn = qn0 + t_s * qn_per_s
    if nt.dyn is not None and (track.dyn_points == [] or nt.shape == 'flat'):
        d = np.full(m, nt.dyn, np.float64)
        base_flat = True
    else:
        d = curve(qn)
        if nt.dyn is not None:
            d = d - d[0] + nt.dyn
        base_flat = curve.flat_over(qn0, qn0 + nt.dur)
    shape = nt.shape
    if shape is None:
        shape = 'messa' if (dur_s >= 1.5 and base_flat) else 'flat'
    u = np.clip(t_s / max(dur_s, 1e-3), 0, 1)
    if shape == 'messa':
        amt = 10.0 + 6.0 * rng.random()
        pk = 0.55 + 0.1 * rng.random()
        bump = np.where(u < pk, np.sin(0.5 * np.pi * u / pk) ** 2,
                        np.cos(0.5 * np.pi * (u - pk) / (1 - pk)) ** 2)
        d = d - amt * 0.35 + amt * bump
    elif shape == 'swell':
        d = d - 18 + 22 * u
    elif shape == 'fade':
        d = d - 25 * u
    elif shape == 'fp':
        drop = np.where(t_s < 0.15, 25 * t_s / 0.15, 25 * (1 - np.clip((t_s - 0.15) / max(dur_s - 0.15, 0.1), 0, 1)))
        d = d + 10 - drop
    elif shape == 'fp_hold':
        # fp that stays piano: +10 attack, down to -15 in 150 ms, then held (no crescendo back up)
        d = d + 10 - 25 * np.clip(t_s / 0.15, 0, 1)
    if dur_s >= 1.5 and not track.quantized:
        f = 0.15 + 0.15 * rng.random()
        ph = rng.random() * 2 * np.pi
        d = d + (4.0 + 2.0 * rng.random()) * np.sin(2 * np.pi * f * t_s + ph) * np.clip(t_s / 0.5, 0, 1)
    if nt.accent:
        d = d + nt.accent * np.exp(-t_s / 0.2)
    return np.clip(d, 1, 127)


def note_shape_env_db(cue, track, nt, dur_s, extra_s, rng, base_flat=None):
    """Amplitude envelope (dB, control rate) for the note shapes, applied on top of the
    dynamics curve and independent of the articulation's dyn_range_db.  Through CC alone a
    'fade' is about -3 dB on a 16 dB instrument (dyn_range_db * 25/127), which is not a
    fade.  Opt-in per cue (`cue.shape_amp = True`) so older cues render unchanged.
      fade   0 -> -40 dB (cosine in dB over the written length, held through the release);
             'fade:-18' fades to -18 dB instead; 'ramp:-6:-14' goes from -6 to -14 dB
      swell  -24 -> 0 dB
      messa  -4 -> +4 -> -4 dB (explicit), +-2.5 dB for the automatic messa on long flat notes
    Returns None when the note has no amplitude shape."""
    if not getattr(cue, 'shape_amp', False):
        return None
    shape = nt.shape
    auto = False
    if shape is None:
        if dur_s >= 1.5 and (base_flat if base_flat is not None else True) and not (
                nt.dyn is not None and track.dyn_points == []):
            shape, auto = 'messa', True
        else:
            return None
    depth = 40.0
    ramp = None
    if shape.startswith('fade:'):            # 'fade:-18': a partial fade, to -18 dB at the written end
        depth, shape = abs(float(shape.split(':', 1)[1])), 'fade'
    elif shape.startswith('ramp:'):          # 'ramp:-6:-14': from -6 to -14 dB (one bow of a re-bowed fade)
        a_, b_ = (float(v) for v in shape.split(':')[1:3])
        ramp, shape = (a_, b_), 'ramp'
    if shape not in ('fade', 'swell', 'messa', 'ramp'):
        return None
    m = int(math.ceil((dur_s + extra_s) * SR / HOP)) + 2
    t_s = np.arange(m) * HOP / SR
    u = np.clip(t_s / max(dur_s, 1e-3), 0, 1)
    if shape == 'ramp':
        return ramp[0] + (ramp[1] - ramp[0]) * 0.5 * (1 - np.cos(np.pi * u))
    if shape == 'fade':
        return -depth * 0.5 * (1 - np.cos(np.pi * u))
    if shape == 'swell':
        return -24.0 * 0.5 * (1 + np.cos(np.pi * u))
    amt = 2.5 if auto else 4.0
    pk = 0.5 + 0.1 * rng.random()
    bump = np.where(u < pk, np.sin(0.5 * np.pi * u / pk) ** 2, np.cos(0.5 * np.pi * (u - pk) / (1 - pk)) ** 2)
    return -amt + 2 * amt * bump


def _apply_env_db(y, env_db):
    g = np.repeat(10 ** (env_db / 20.0), HOP).astype(np.float32)
    if len(g) < len(y):
        g = np.concatenate([g, np.full(len(y) - len(g), g[-1], np.float32)])
    return y * g[:len(y), None]


# ------------------------------------------------------------ render helpers
def _pitch_curve_array(cue, nt, dur_s, extra_s, slide_from=None, glide_ms=110):
    m = int(math.ceil((dur_s + extra_s) * SR / HOP)) + 2
    t_s = np.arange(m) * HOP / SR
    c = np.zeros(m)
    used = False
    if nt.pitch_curve:
        qn_per_s = float(cue.bpm_q) / 60.0
        pts_t = np.array([p[0] / qn_per_s for p in nt.pitch_curve])
        pts_c = np.array([p[1] for p in nt.pitch_curve])
        c += np.interp(t_s, pts_t, pts_c)
        used = True
    if 'slide' in nt.orn:
        dur = 0.06 + 0.06 * ((nt.pitch * 7) % 5) / 4.0
        c += -100 * np.clip(1 - t_s / dur, 0, 1) ** 1.5
        used = True
    if slide_from is not None:
        g = glide_ms / 1000.0
        c += slide_from * 100.0 * np.clip(1 - t_s / g, 0, 1) ** 2
        used = True
    if 'cry' in nt.orn:
        st = max(0.0, dur_s - 0.16)
        c += np.where(t_s > st, -140 * np.clip((t_s - st) / 0.16, 0, 1) ** 2, 0.0)
        used = True
    return c if used else None


def render_voice_layers(inst, art, key, voice_kw, src_filter=True):
    """Render a voice on every source of an articulation and sum."""
    out = None
    lat = 0.0
    for src in art.sources:
        if src.keys and not (src.keys[0] <= key <= src.keys[1]):
            continue
        si = I.load_source(src, I.is_pitched(inst, art))
        lo, hi = si.key_range()
        if not (lo <= key <= hi):
            continue
        kw = dict(voice_kw)
        kw['gain_db'] = kw.get('gain_db', 0.0) + src.gain_db
        v = S.Voice(key, **kw)
        try:
            y, l = S.render_voice(si, v)
        except KeyError:
            continue
        if out is None:
            out, lat = y, l
        else:
            if len(y) > len(out):
                out = np.concatenate([out, np.zeros((len(y) - len(out), 2), np.float32)])
            out[:len(y)] += y
            lat = max(lat, l) if src is art.sources[0] else lat
    return out, lat


def render_single(inst_name, art_name, key, dyn=75, dur=1.0, calibrated=True):
    """Render one isolated note (used by calibration and tests)."""
    inst = I.get(inst_name)
    art = inst.arts[art_name]
    d = np.full(int(dur * SR / HOP) + 400, float(dyn))
    kw = dict(vel=int(dyn), dur=dur, dyn=d, xfade_layers=art.xfade and art.kind == 'sustain',
              dyn_range_db=art.dyn_range_db, release=art.release)
    if art.kind in ('oneshot', 'perc'):
        kw['one_shot'] = True
    y, lat = render_voice_layers(inst, art, key, kw)
    if y is None:
        raise KeyError(f'{inst_name}/{art_name}: no sample for key {key}')
    if art.decay_t60:
        t = np.arange(len(y)) / SR
        y = y * np.exp(-6.91 * t / art.decay_t60)[:, None].astype(np.float32)
    if calibrated:
        y = y * 10 ** ((get_calibration(inst_name, art_name) + art.gain_db) / 20)
    return y


# ------------------------------------------------------------ the track renderer
class TrackReport:
    def __init__(self):
        self.warnings = []
        self.notes = 0
        self.peak_poly = 0
        self.range_violations = []
        self.stretch_warnings = []


def plan_legato(track, notes, cue, art, inst):
    """Mark legato transitions on a monophonic line.  Returns list of dicts."""
    plan = [dict(legato_in=False, ext_s=0.0, xfade=0.08, slide_from=None) for _ in notes]
    allow = art.legato and (track.legato is not False)
    if not allow:
        return plan
    order = sorted(range(len(notes)), key=lambda i: (notes[i].start, notes[i].pitch))
    for a, b in zip(order, order[1:]):
        na, nb = notes[a], notes[b]
        if abs(nb.start - na.start) < 1e-6:
            continue  # chord, not a line
        gap_s = cue.qn_to_s(nb.start - (na.start + na.dur))
        connected = (na.slur or track.legato is True) and -0.3 <= gap_s <= 0.06
        if not connected:
            continue
        iv = abs(nb.pitch - na.pitch)
        # never longer than 30 % of the outgoing note: a 70-140 ms fade on a 104 ms sixteenth means
        # every note fades in for longer than it lasts and two or three always overlap
        xf = min(0.14, 0.07 + 0.006 * iv, 0.3 * cue.qn_to_s(na.dur))
        plan[b]['legato_in'] = True
        plan[b]['xfade'] = xf
        # outgoing note overlaps into the next by the crossfade time
        plan[a]['ext_s'] = max(plan[a]['ext_s'], -gap_s + xf)
        if 'glide' in nb.orn:
            plan[b]['slide_from'] = (na.pitch - nb.pitch) * 0.7
    return plan


def render_track(cue, track, notes, total_samples, pass_len_qn=None, report=None, fx_on=True, qn_offset=0.0,
                 phase_qn=0.0):
    """Render `notes` (already placed in cue time, qn) of a Track.  Returns
    a float32 stereo array of total_samples + PRE frames (index PRE = cue
    time 0)."""
    inst = I.get(track.inst)
    report = report or TrackReport()
    buf = np.zeros((total_samples + PRE + int(12 * SR), 2), np.float32)
    curve = DynCurve(track.dyn_points)
    # group notes by articulation (each art may differ in legato/xfade)
    by_art = {}
    for idx, nt in enumerate(notes):
        a = nt.art or track.art
        by_art.setdefault(a, []).append((idx, nt))
    poly_events = []
    # stroke parity for thin percussion sets: a per-track hit counter in score order (each distinct
    # score onset is one hit), looked up by the note's score position so loop passes are identical
    hit_index = {}
    if 'rr_augment' in inst.fx:
        for i_, q in enumerate(sorted({round(x.start * 960) for x in track.notes})):
            hit_index[q] = i_
    for art_name, lst in by_art.items():
        if art_name not in inst.arts:
            raise KeyError(f'{track.inst} has no articulation {art_name!r}')
        art = inst.arts[art_name]
        calib = get_calibration(track.inst, art_name)
        nts = [nt for _, nt in lst]
        plan = plan_legato(track, nts, cue, art, inst)
        # coverage info
        roots = set()
        klo, khi = 127, 0
        src_roots = []      # (lo, hi, roots) per audible source (>= -12 dB): stretch is checked per source
        for s in art.sources:
            si = I.load_source(s, I.is_pitched(inst, art))
            a_, b_ = si.key_range()
            if s.keys:
                a_, b_ = max(a_, s.keys[0]), min(b_, s.keys[1])
            klo, khi = min(klo, a_), max(khi, b_)
            rs = set(r for r in si.roots() if (not s.keys or s.keys[0] <= r <= s.keys[1]))
            roots |= rs
            if s.gain_db >= -12.0 and rs:
                src_roots.append((a_, b_, sorted(rs), s.sfz.split('/')[-1]))
        roots = sorted(roots)
        # humanisation walk (per track, seeded by track name; value looked up by
        # position in the loop so every pass is identical)
        for j, nt in enumerate(nts):
            report.notes += 1
            p = nt.pitch
            if not (inst.range[0] <= p <= inst.range[1]):
                report.range_violations.append((track.name, p, nt.start))
            if not (klo <= p <= khi):
                report.warnings.append(f'{track.name}: pitch {p} outside sampled range {klo}-{khi}; skipped')
                continue
            if src_roots and I.is_pitched(inst, art):
                for a_, b_, rs, sname in src_roots:
                    if a_ <= p <= b_:
                        dist = min(abs(p - r) for r in rs)
                        if dist > art.max_stretch:
                            report.stretch_warnings.append((track.name, p, dist, sname))
            else:
                dist = min(abs(p - r) for r in roots) if roots else 99
                if dist > art.max_stretch:
                    report.stretch_warnings.append((track.name, p, dist))
            # every random choice is seeded by the note's *score* position, so
            # loop passes (copies of the same score notes) render identically
            loop_pos = nt.origin if nt.origin is not None else nt.start
            rng = _rng(cue.id, track.name, round(loop_pos * 960), p, nt.tag)
            # timing
            beat_pos = (loop_pos % float(cue.beat_qn)) / float(cue.beat_qn)
            on_beat = beat_pos < 0.02 or beat_pos > 0.98
            if track.quantized:
                dt_ms = 0.0
            else:
                walk = _walk(cue.id, track.name, loop_pos, track.humanize_ms)
                dt_ms = walk * (0.5 if on_beat else 1.0) + rng.normal(0, 1.5)
            t_qn = cue.warp(nt.start)
            t_s = cue.qn_to_s(t_qn) + nt.dt + dt_ms / 1000.0
            end_s = cue.qn_to_s(cue.warp(nt.start + nt.dur)) + nt.dt + dt_ms / 1000.0
            dur_s = max(0.02, end_s - t_s)
            pl = plan[j]
            if pl['ext_s'] > 0:
                dur_s += pl['ext_s']
            rel = art.release
            extra = (rel if rel is not None else 1.0) + 0.2
            dyn = note_dyn_curve(cue, track, nt, curve, dur_s, extra, rng, loop_pos)
            # amplitude shape (opt-in per cue): its own seeded rng so the dynamics draws are unchanged
            env_db = note_shape_env_db(cue, track, nt, dur_s, extra, _rng(cue.id, track.name, round(loop_pos * 960),
                                                                            p, 'shape'),
                                       base_flat=curve.flat_over(loop_pos, loop_pos + nt.dur))
            vel = float(dyn[0]) + (0 if track.quantized else rng.normal(0, track.vel_jitter))
            vel = int(np.clip(round(vel + nt.accent * 0.5), 1, 127))
            pc = _pitch_curve_array(cue, nt, dur_s, extra, slide_from=pl['slide_from'])
            det = nt.cents + (0 if track.quantized else rng.normal(0, track.detune_cents))
            if 'rr_augment' in inst.fx and not track.quantized:
                det += rng.uniform(-25, 25)
            voice_kw = dict(vel=vel, dur=dur_s, dyn=dyn, xfade_layers=art.xfade and art.kind == 'sustain',
                            dyn_range_db=art.dyn_range_db, legato_in=pl['legato_in'], legato_xfade=pl['xfade'],
                            release=rel, cents=det, pitch=pc, rand=rng.random())
            if art.kind in ('oneshot', 'perc'):
                voice_kw['one_shot'] = True
                if nt.damp is not None:
                    voice_kw['damp'] = nt.damp
                    voice_kw['one_shot'] = False
            grace = []
            if not pl['legato_in'] and 'liten' in nt.orn and art.kind == 'sustain':
                gp = _orn_pitch(nt, 'liten', p + 2)
                grace = [(gp, -0.045, 0.045 + 0.03)]
                voice_kw['legato_in'] = True
                voice_kw['legato_xfade'] = 0.03
            if 'mordent' in nt.orn and art.kind == 'sustain':
                up = _orn_pitch(nt, 'mordent', p + 2)
                grace = [(p, 0.0, 0.035 + 0.025), (up, 0.03, 0.03 + 0.025)]
                voice_kw['legato_in'] = True
                voice_kw['legato_xfade'] = 0.025
                t_s += 0.06
                dur_s = max(0.03, dur_s - 0.06)
                voice_kw['dur'] = dur_s
            for ci, (cdet, cdel, cgain, crr) in enumerate(inst.copies):
                player_det = 0.0 if ci == 0 else (_rng(cue.id, track.name, 'player', ci).normal(0, 2.0))
                # opt-in: narrower spread between the unison copies (a +-6 c spread on a low pedal
                # beats at about 0.5 Hz, heard as a pulse)
                cscale = float(track.params.get('copy_detune_scale', 1.0))
                kw = dict(voice_kw)
                if cscale == 1.0:
                    kw['cents'] = round((det + cdet + player_det) * 2.0) / 2.0
                else:
                    kw['cents'] = round((det + (cdet + player_det) * cscale) * 2.0) / 2.0
                kw['gain_db'] = calib + art.gain_db + inst.level_db + track.gain_db + cgain
                if track.params.get('even'):
                    kw['gain_db'] += key_trim(track.inst, art_name, p, vel)
                if track.params.get('key_gain'):
                    # explicit per-pitch level corrections from the score (measured cold/hot samples)
                    kw['gain_db'] += float(track.params['key_gain'].get(p, 0.0))
                kw['rr'] = int(_seed(cue.id, track.name, round(loop_pos * 960), p, 'rr') % 64) + crr
                pdt = 0.0 if (ci == 0 or track.quantized) else rng.normal(0, 3.0) / 1000.0
                # grace notes first (each a short legato chain into the main note)
                for gi, (gpitch, goff, gdur) in enumerate(grace):
                    gkw = dict(kw)
                    gkw.update(dur=gdur, pitch=None, legato_in=gi > 0, legato_xfade=0.025,
                               dyn=dyn[: int(gdur * SR / HOP) + 400])
                    y, lat = render_voice_layers(inst, art, gpitch, gkw)
                    if y is not None:
                        pos = PRE + int(round((t_s + goff + cdel / 1000 + pdt - (0 if gi > 0 else lat)) * SR))
                        _mix_into(buf, y, pos)
                y, lat = render_voice_layers(inst, art, p, kw)
                if y is None:
                    continue
                if art.decay_t60:
                    tt = np.arange(len(y)) / SR
                    y = y * np.exp(-6.91 * tt / art.decay_t60)[:, None].astype(np.float32)
                if env_db is not None:
                    y = _apply_env_db(y, env_db)
                if 'rr_augment' in inst.fx:
                    # stroke parity from the track's hit counter at the note's score position, not
                    # its index in the render: a loop pass with an odd note count would otherwise swap
                    # every stroke on the next pass and the loop would never reach a steady state
                    y = _rr_augment(y, rng, hit_index.get(round(loop_pos * 960), int(round(loop_pos * 4))) % 2)
                comp = lat if (art.latency_comp and not kw['legato_in']) else 0.0
                pos = PRE + int(round((t_s + cdel / 1000.0 + pdt - comp) * SR))
                _mix_into(buf, y, pos)
                if ci == 0:
                    poly_events.append((pos, +1))
                    poly_events.append((pos + int(dur_s * SR), -1))
    # polyphony (per voice, main copy)
    poly_events.sort()
    cur = 0
    for _, d in poly_events:
        cur += d
        report.peak_poly = max(report.peak_poly, cur)
    # trim trailing silence
    nz = np.nonzero(np.abs(buf).max(axis=1) > 1e-7)[0]
    end = (nz[-1] + 1) if len(nz) else PRE
    buf = buf[:max(end, PRE + total_samples)]
    if fx_on:
        buf = track_fx(cue, track, inst, buf, curve, qn_offset, pass_len_qn, phase_qn)
    return buf, report


def _orn_pitch(nt, name, default):
    for o in nt.orn:
        if o.startswith(name + ':'):
            return int(o.split(':')[1])
    return default


def _mix_into(buf, y, pos):
    if pos < 0:
        y = y[-pos:]
        pos = 0
    end = min(len(buf), pos + len(y))
    if end > pos:
        buf[pos:end] += y[:end - pos]


def _walk(cue_id, name, loop_pos_qn, sigma_ms):
    """Correlated timing offset (ms) as a smooth function of loop position:
    sum of a few seeded sinusoids (period 2-9 qn) scaled to sigma."""
    r = _rng(cue_id, name, 'walk')
    periods = r.uniform(2.0, 9.0, 4)
    phases = r.uniform(0, 2 * np.pi, 4)
    v = sum(math.sin(2 * math.pi * loop_pos_qn / p + ph) for p, ph in zip(periods, phases))
    return sigma_ms * v / 2.0


def _rr_augment(y, rng, j):
    """Round-robin augmentation for thin percussion sets: +-1.5 dB gain and
    alternating tilt EQ (down-stroke darker, up-stroke brighter).  The +-25
    cent resample is applied through Voice.cents by the caller's detune."""
    g = 10 ** (rng.uniform(-1.5, 1.5) / 20)
    if j % 2 == 0:
        y = dsp.eq_chain(y, [('hshelf', 2500, -2.0)])
    else:
        y = dsp.eq_chain(y, [('hshelf', 2500, 1.5)])
    return y * g


# ------------------------------------------------------------ track-level colour
def _noise(n, seed, cue, wrap_qn, phase_qn=0.0):
    """Pink noise; periodic with the loop length when rendering loop passes
    (so every pass is identical and the loop seam is exact).  `phase_qn` is
    the loop position of buffer index PRE (non-zero when a loop render starts
    with a warm-up window taken from the end of the previous pass)."""
    if wrap_qn:
        L = int(round(cue.qn_to_samples(wrap_qn)))
        # generate 2 loops and keep the second (filter state settled), then tile
        base = dsp.pink_noise(2 * L, seed)[L:]
        reps = int(np.ceil((n + PRE) / L)) + 1
        tiled = np.tile(base, (reps, 1))
        ph = int(round(cue.qn_to_samples(phase_qn))) if phase_qn else 0
        off = (ph - PRE) % L         # buffer index PRE is loop position phase_qn
        return tiled[off:off + n]
    return dsp.pink_noise(n, seed)


def track_fx(cue, track, inst, buf, curve, qn_offset=0.0, wrap_qn=None, phase_qn=0.0):
    fx = list(inst.fx)
    n = len(buf)
    if inst.brightness and inst.family in ('strings', 'brass', 'woodwind', 'folk') and track.dyn_points:
        # dynamics-driven brightness: blend toward a 2.8 kHz low-passed copy at soft dynamics
        qn = np.maximum((np.arange(0, n, HOP) - PRE) / SR * float(cue.bpm_q) / 60.0, 0)
        if wrap_qn:
            qn = np.mod(qn + phase_qn, wrap_qn)
        d = curve(qn_offset(qn) if callable(qn_offset) else qn + qn_offset)
        b = np.clip(0.35 + 0.65 * (d - 20) / 95.0, 0.35, 1.0)
        bb = np.repeat(b, HOP)[:n, None].astype(np.float32)
        lp = dsp.apply(buf, dsp.lpf(2800, 0.6))
        buf = buf * bb + lp * (1 - bb)
    if 'hardanger_body' in fx:
        buf = dsp.eq_chain(buf, [('peak', 275, -2.0, 1.0), ('peak', 3000, 2.5, 0.9)])
    if 'sympathetic' in fx:
        strings = track.params.get('sympathetic', ['D4', 'E4', 'A4', 'B4'])
        hz = [440.0 * 2 ** ((I.n(s) - 69) / 12.0) if isinstance(s, str) else float(s) for s in strings]
        wet = dsp.sympathetic(buf, hz, wet_db=track.params.get('sympathetic_db', -13.0),
                              cap_db=track.params.get('sympathetic_cap_db'))   # opt-in unison cap (dsp.py)
        buf = buf + wet
    if 'lyre_body' in fx:
        buf = dsp.eq_chain(buf, [('peak', 260, 3.0, 1.2), ('hshelf', 6500, -5.0)])
    if 'breath' in fx:
        env = dsp.env_follow(buf, attack=0.02, release=0.12)
        noise = _noise(n, _seed(cue.id, track.name, 'breath'), cue, wrap_qn, phase_qn)
        blo, bhi = track.params.get('breath_band', (1200, 7000))
        noise = dsp.eq_chain(noise, [('hpf', blo), ('lpf', bhi), ('peak', 2500, 3, 0.8)])
        nr = np.sqrt(np.mean(noise ** 2) + 1e-20)
        lvl = 10 ** (track.params.get('breath_db', -24.0) / 20)
        buf = buf + noise / nr * env[:, None] * lvl
    if 'rasp' in fx:
        env = dsp.env_follow(buf, attack=0.01, release=0.08)
        noise = _noise(n, _seed(cue.id, track.name, 'rasp'), cue, wrap_qn, phase_qn)
        noise = dsp.eq_chain(noise, [('hpf', 2000), ('lpf', 6000)])
        jn = _noise(n, _seed(cue.id, track.name, 'bow'), cue, wrap_qn, phase_qn)[:, :1]
        jitter = 1.0 + 0.3 * np.clip(dsp.apply(jn, dsp.lpf(12, 0.7)) * 40, -1, 1)
        nr = np.sqrt(np.mean(noise ** 2) + 1e-20)
        buf = buf + noise / nr * env[:, None] * jitter * 10 ** (track.params.get('rasp_db', -20.0) / 20)
    if 'sul_pont' in fx:
        buf = dsp.eq_chain(buf, [('peak', 300, -3.0, 0.8), ('hshelf', 3000, 4.0)])
    if 'voice' in fx:
        # VocalSet is close-miked in a booth: tame booth hiss/breath summed over many singers
        buf = dsp.eq_chain(buf, [('peak', 250, -1.5, 0.8), ('peak', 3200, 1.0, 1.0), ('hshelf', 7000, -4.0),
                                 ('lpf', 13000, 0.6)])
    if track.params.get('eq'):
        # per-track corrective EQ from the score (dsp.eq_chain spec), e.g. a low-mid dip
        buf = dsp.eq_chain(buf, track.params['eq'])
    return buf.astype(np.float32)
