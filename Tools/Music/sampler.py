"""Offline numpy SFZ sampler for the GESTR score pipeline.

Why our own sampler (and not sfizz_render): we need things a MIDI-driven
renderer cannot script -- continuous crossfades between velocity layers
driven by a dynamics curve, scripted legato (new note started past its
attack with an equal-power crossfade), per-note pitch curves (glides,
kulning slides, choir drift), deterministic seeded round robins, and
per-note humanisation.  Everything is deterministic: the same score gives
bit-identical audio.

Supported region opcodes (the ones our libraries use):
  sample, lokey/hikey/key, pitch_keycenter, lovel/hivel, tune, transpose,
  volume/group_volume/master_volume/global_volume, pan, amp_veltrack,
  seq_length/seq_position, lorand/hirand, trigger (attack/release/first/
  legato), rt_decay, offset, end, loop_mode/loop_start/loop_end
  (+ WAV 'smpl' chunk loops), ampeg_attack/hold/decay/sustain/release,
  locc/hicc (evaluated against configured CC values), sw_last (filtered by
  configured keyswitch), pitch_keytrack.
Not supported (ignored): LFOs, filters/EQ opcodes, *_oncc modulation,
  curves, effects.  Brightness/dynamics filtering is done in performance.py.
"""
import hashlib
import json
import math
import os
import struct
import threading
from collections import OrderedDict

import numpy as np
import soundfile as sf
import soxr

import sfz as sfzparse

SR = 48000
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                         'Data', 'Downloads', 'MusicRenders', '_cache')


# ---------------------------------------------------------------- samples
def read_smpl_loop(path):
    """Return (loop_start, loop_end) from a WAV 'smpl' chunk, or None."""
    if not path.lower().endswith('.wav'):
        return None
    try:
        with open(path, 'rb') as fh:
            hdr = fh.read(12)
            if hdr[:4] != b'RIFF' or hdr[8:12] != b'WAVE':
                return None
            while True:
                ch = fh.read(8)
                if len(ch) < 8:
                    return None
                cid, size = ch[:4], struct.unpack('<I', ch[4:])[0]
                if cid == b'smpl':
                    data = fh.read(size)
                    nloops = struct.unpack('<I', data[28:32])[0]
                    if nloops < 1 or len(data) < 36 + 24:
                        return None
                    lp = data[36:60]
                    _cue, _typ, start, end, _frac, _cnt = struct.unpack('<6I', lp)
                    if end > start:
                        return (start, end)
                    return None
                fh.seek(size + (size & 1), 1)
    except (OSError, struct.error):
        return None


class SampleStore:
    """Loads samples (any soundfile format) and caches pitched resamples."""

    def __init__(self, max_bytes=3_000_000_000, max_raw_bytes=2_000_000_000):
        self.raw = OrderedDict()
        self.raw_bytes = 0
        self.max_raw_bytes = max_raw_bytes
        self.pitched = OrderedDict()
        self.bytes = 0
        self.max_bytes = max_bytes
        self.lock = threading.Lock()
        self.meta = {}

    def load(self, path):
        r = self.raw.get(path)
        if r is not None:
            self.raw.move_to_end(path)
            return r
        data, sr = sf.read(path, dtype='float32', always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
            mono = True
        else:
            data = data[:, :2]
            mono = False
        loop = read_smpl_loop(path)
        r = (np.ascontiguousarray(data), sr, mono, loop)
        self.raw[path] = r
        self.raw_bytes += r[0].nbytes
        while self.raw_bytes > self.max_raw_bytes and len(self.raw) > 1:
            _, old = self.raw.popitem(last=False)
            self.raw_bytes -= old[0].nbytes
        return r

    def get(self, path, ratio, out_sr=SR, max_out=None):
        """Sample resampled so that playing it at out_sr shifts pitch by `ratio`.
        With max_out, only the first max_out output frames are guaranteed
        (the source is resampled in 2-second chunks of output, cached)."""
        data, sr, mono, loop = self.load(path)
        full_out = int(len(data) * out_sr / (sr * ratio))
        if max_out is not None and max_out < full_out * 0.7:
            chunk = 2 * out_sr
            nout = min(full_out, ((max_out + chunk - 1) // chunk) * chunk)
        else:
            nout = full_out
        key = (path, round(ratio, 9), out_sr, nout)
        with self.lock:
            v = self.pitched.get(key)
            if v is not None:
                self.pitched.move_to_end(key)
                return v
        in_rate = sr * ratio
        if abs(in_rate - out_sr) < 1e-6:
            y = data[:nout]
        else:
            if nout < full_out:
                nin = min(len(data), int(nout * sr * ratio / out_sr) + 4096)
                y = soxr.resample(data[:nin], in_rate, out_sr, quality='VHQ')[:nout]
            else:
                y = soxr.resample(data, in_rate, out_sr, quality='VHQ')
        y = np.ascontiguousarray(y, dtype=np.float32)
        with self.lock:
            self.pitched[key] = y
            self.bytes += y.nbytes
            while self.bytes > self.max_bytes and len(self.pitched) > 1:
                _, old = self.pitched.popitem(last=False)
                self.bytes -= old.nbytes
        return y


STORE = SampleStore()


# ------------------------------------------------------- sample analysis
_analysis = None
_analysis_dirty = False


def _analysis_path():
    return os.path.join(CACHE_DIR, 'sample_analysis.json')


def analysis_db():
    global _analysis
    if _analysis is None:
        try:
            with open(_analysis_path()) as fh:
                _analysis = json.load(fh)
        except (OSError, ValueError):
            _analysis = {}
    return _analysis


def save_analysis():
    global _analysis_dirty
    if _analysis is not None and _analysis_dirty:
        os.makedirs(CACHE_DIR, exist_ok=True)
        # merge with what other processes wrote meanwhile
        try:
            with open(_analysis_path()) as fh:
                disk = json.load(fh)
            for k, v in disk.items():
                _analysis.setdefault(k, v)
        except (OSError, ValueError):
            pass
        tmp = _analysis_path() + f'.{os.getpid()}.tmp'
        with open(tmp, 'w') as fh:
            json.dump(_analysis, fh, indent=0, sort_keys=True)
        os.replace(tmp, _analysis_path())
        _analysis_dirty = False


def envelope(x, sr, win_ms=5.0):
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    w = max(1, int(sr * win_ms / 1000))
    k = np.ones(w, dtype=np.float32) / w
    import dsp
    return dsp.moving_average(m, w).astype(np.float32)


def analyse_sample(path):
    """Onset latency, attack-skip point, peak, length.  Cached on disk."""
    global _analysis_dirty
    db = analysis_db()
    st = os.stat(path)
    key = f'{path}|{st.st_size}|{int(st.st_mtime)}'
    a = db.get(key)
    if a is not None and 'body_db' in a:
        return a
    data, sr, mono, loop = STORE.load(path)
    env_full = envelope(data, sr)
    pk_env = float(env_full.max()) if len(env_full) else 0.0
    # leading near-silence (> 150 ms below -40 dB of the envelope peak) is skipped
    lead = 0
    if pk_env > 0:
        idx = np.nonzero(env_full >= pk_env * 0.0316)[0]   # first point within 30 dB of the peak
        if len(idx) and idx[0] > int(0.15 * sr):
            lead = int(idx[0] - 0.02 * sr)
    env = env_full[lead:]
    n = len(env)
    peak = float(np.abs(data).max()) if n else 0.0
    head = env[: int(sr * 0.8)]
    hp = float(head.max()) if len(head) else 0.0
    # onset: first crossing of -20 dB below the early peak (perceptual start)
    lat = 0.0
    if hp > 0:
        idx = np.nonzero(head >= hp * 0.1)[0]
        lat = float(idx[0]) / sr if len(idx) else 0.0
    # attack skip for legato: first point the envelope reaches -6 dB of the
    # level measured 0.3-0.8 s in (the body of the note)
    body = env[int(sr * 0.3): int(sr * 0.8)]
    skip = lat
    if len(body) > 10:
        lvl = float(np.median(body))
        idx = np.nonzero(env[: int(sr * 0.6)] >= lvl * 0.5)[0]
        if len(idx):
            skip = float(idx[0]) / sr
    # level: loudest 300 ms window within the first 2 s (RMS, dBFS)
    w = int(0.3 * sr)
    e = (data[lead: lead + int(2.0 * sr)].astype(np.float64) ** 2).mean(axis=1)
    if len(e) > w:
        import dsp
        c = dsp.moving_average(e, w, 'valid')
        rms_db = 10 * math.log10(float(c.max()) + 1e-20)
    else:
        rms_db = 10 * math.log10(float(e.mean()) + 1e-20) if len(e) else -200.0
    b0, b1 = lead + int(0.08 * sr), lead + int(0.8 * sr)
    eb = (data[b0:b1].astype(np.float64) ** 2).mean() if b1 <= len(data) else None
    body_db = 10 * math.log10(float(eb) + 1e-20) if eb is not None else rms_db
    a = {'latency': lat, 'skip': max(skip, lat), 'peak': peak, 'len': n / sr, 'rms_db': rms_db, 'body_db': body_db,
         'lead': lead,
         'sr': sr, 'mono': bool(mono), 'loop': list(loop) if loop else None}
    db[key] = a
    _analysis_dirty = True
    return a


def measure_f0(path, expect_hz, start=0.12):
    """Two independent pitch estimates of a sample (cached):
    subharmonic summation (robust to weak fundamentals) and wide-range YIN.
    Returns (shs_hz, shs_confidence, yin_hz) with None where not found."""
    global _analysis_dirty
    import pitch as P
    db = analysis_db()
    st = os.stat(path)
    key = f'dual|{path}|{st.st_size}|{int(st.st_mtime)}|{expect_hz:.2f}|{start}'
    if key in db:
        return tuple(db[key])
    data, sr, mono, loop = STORE.load(path)
    f_s, conf = P.shs_pitch(data, sr, expect_hz, span=26, start=start, length=0.7)
    f_y, sd = P.median_pitch(data, sr, max(25.0, expect_hz / 4.5), min(5000.0, expect_hz * 4.5),
                             start=start, length=0.7)
    if np.isfinite(sd) and sd > 40:
        f_y = float('nan')
    db[key] = [f_s if np.isfinite(f_s) else None, float(conf), f_y if np.isfinite(f_y) else None]
    _analysis_dirty = True
    return tuple(db[key])


def agreed_cents(f_s, conf, f_y, exp_hz):
    """Deviation (cents) of the sounding pitch from exp_hz when both
    estimators agree within 25 cents and SHS is confident; else None."""
    if f_s is None or f_y is None or conf < 4.0:
        return None
    if abs(1200 * math.log2(f_s / f_y)) > 25:
        return None
    return 1200 * math.log2(math.sqrt(f_s * f_y) / exp_hz)


# ---------------------------------------------------------------- regions
def _db(x):
    return 10.0 ** (x / 20.0)


class PRegion:
    """A prepared region: numeric opcodes resolved once."""

    def __init__(self, r):
        self.src = r
        self.sample = r.sample
        self.lokey = r.i('lokey', 0)
        self.hikey = r.i('hikey', 127)
        self.keycenter = r.i('pitch_keycenter', self.lokey if r.get('lokey') == r.get('hikey') else 60)
        if r.get('pitch_keycenter') is None and r.get('lokey') is not None and r.get('lokey') != r.get('hikey'):
            self.keycenter = 60
        self.keytrack = r.f('pitch_keytrack', 100.0)
        self.lovel = r.i('lovel', 0)
        self.hivel = r.i('hivel', 127)
        self.tune = r.f('tune', 0.0) + 100.0 * r.f('transpose', 0.0)
        self.volume = (r.f('volume', 0.0) + r.f('group_volume', 0.0) +
                       r.f('master_volume', 0.0) + r.f('global_volume', 0.0))
        self.pan = r.f('pan', 0.0)
        self.veltrack = r.f('amp_veltrack', 100.0)
        self.seq_length = r.i('seq_length', 1)
        self.seq_position = r.i('seq_position', 1)
        self.lorand = r.f('lorand', 0.0)
        self.hirand = r.f('hirand', 1.0)
        self.trigger = r.get('trigger', 'attack')
        self.rt_decay = r.f('rt_decay', 0.0)
        self.offset = r.i('offset', 0)
        self.end = r.i('end', 0)
        self.loop_mode = r.get('loop_mode')
        self.loop_start = r.get('loop_start')
        self.loop_end = r.get('loop_end')
        self.attack = r.f('ampeg_attack', 0.0)
        self.hold = r.f('ampeg_hold', 0.0)
        self.decay = r.f('ampeg_decay', 0.0)
        self.sustain = r.f('ampeg_sustain', 100.0) / 100.0
        self.release = r.f('ampeg_release', 0.0)
        self.sw_last = r.get('sw_last')
        self.group = r.i('group', 0)
        self.ccs = {}
        for k, v in r.op.items():
            if k.startswith('locc') or k.startswith('hicc'):
                try:
                    num = int(k[4:])
                except ValueError:
                    continue
                lo_hi = self.ccs.setdefault(num, [0, 127])
                lo_hi[0 if k.startswith('lo') else 1] = int(float(v))
        self.tune_fix = 0.0  # measured tuning correction (cents), set by SFZInstrument.verify
        self.level_fix = 0.0  # measured level-anomaly correction (dB)

    def matches_cc(self, ccvals):
        for num, (lo, hi) in self.ccs.items():
            v = ccvals.get(num, 0)
            if not (lo <= v <= hi):
                return False
        return True

    def __repr__(self):
        return f'PRegion({os.path.basename(self.sample)} k{self.lokey}-{self.hikey}@{self.keycenter} v{self.lovel}-{self.hivel} rr{self.seq_position}/{self.seq_length})'


class SFZInstrument:
    """One SFZ program (one articulation) with selection logic."""

    def __init__(self, path, cc=None, keyswitch=None, tune_cents=0.0, gain_db=0.0,
                 region_filter=None, defines=None, transpose=0, level_mode='anomaly', verify_pitch=True,
                 octave_shift=None):
        self.path = path
        # known library-wide octave offset (whole octaves, + = samples sound higher than their keys);
        # None = decide from the measured consensus
        self.force_octaves = octave_shift
        regs, ctl = sfzparse.parse(path, extra_defines=defines)
        self.control = ctl
        self.cc = dict(cc or {})
        self.keyswitch = keyswitch
        self.tune_cents = tune_cents
        self.gain_db = gain_db
        self.transpose = transpose
        prs = []
        for r in regs:
            if not r.sample or r.sample.startswith('*'):
                continue
            pr = PRegion(r)
            if not pr.matches_cc(self.cc):
                continue
            if keyswitch is not None and pr.sw_last is not None and int(pr.sw_last) != keyswitch:
                continue
            if region_filter and not region_filter(pr):
                continue
            if not os.path.exists(pr.sample):
                continue
            prs.append(pr)
        self.regions = [p for p in prs if p.trigger in ('attack', 'first', 'legato')]
        self.release_regions = [p for p in prs if p.trigger == 'release']
        if not self.regions:
            raise ValueError(f'no playable regions in {path}')
        self.pitch_report = None
        self.level_report = None
        if level_mode:
            self._fix_levels(level_mode)
        if verify_pitch:
            self._verify_pitch()

    # ------------------------------------------------------------ measurement-based fixes
    def _fix_levels(self, mode):
        """'anomaly': correct single regions that deviate more than 3 dB from
        the rolling median of their neighbours in the same velocity layer
        (keeps the instrument's register tilt, removes hot/cold samples).
        'full': bring every region to its layer's median (different singers)."""
        layers = {}
        for r in self.regions:
            a = analyse_sample(r.sample)
            r._lvl = (a['rms_db'] if r.loop_mode == 'one_shot' else a['body_db']) + r.volume
            layers.setdefault((r.lovel, r.hivel), []).append(r)
        fixes = []
        for regs in layers.values():
            regs.sort(key=lambda r: (r.keycenter, r.seq_position))
            vals = np.array([r._lvl for r in regs])
            med_all = float(np.median(vals))
            for i, r in enumerate(regs):
                if mode == 'full':
                    d = r._lvl - med_all
                    r.level_fix = float(np.clip(-d, -18, 18))
                else:
                    keys = np.array([q.keycenter for q in regs])
                    nb = vals[np.abs(keys - r.keycenter) <= 4]
                    d = r._lvl - float(np.median(nb))
                    r.level_fix = float(-np.sign(d) * (abs(d) - 3.0)) if abs(d) > 3.0 else 0.0
                    r.level_fix = float(np.clip(r.level_fix, -18, 18))
                if r.level_fix:
                    fixes.append(round(r.level_fix, 1))
        # level-match the velocity layers: dynamics then come from the layer's
        # timbre plus one controlled gain curve (Art.dyn_range_db), so pp < mp
        # < f < ff is guaranteed whatever the library's own layer gains were
        layer_shift = {}
        if len(layers) > 1:
            meds = {k: float(np.median([r._lvl + r.level_fix for r in regs])) for k, regs in layers.items()}
            ref = float(np.median(list(meds.values())))
            for k, regs in layers.items():
                sh = float(np.clip(ref - meds[k], -24, 24))
                layer_shift[f'{k[0]}-{k[1]}'] = round(sh, 1)
                for r in regs:
                    r.level_fix += sh
        # per key: pull every layer to that key's mean so that, at every note,
        # dynamics are monotonic (timbre from the layer, level from the curve)
        if len(layers) > 1 and mode != 'full':
            bykey = {}
            for r in self.regions:
                bykey.setdefault(r.keycenter, []).append(r)
            for regs in bykey.values():
                if len({(r.lovel, r.hivel) for r in regs}) < 2:
                    continue
                m = float(np.mean([r._lvl + r.level_fix for r in regs]))
                for r in regs:
                    r.level_fix = float(np.clip(m - r._lvl, -30, 30))
        self.level_report = {'mode': mode, 'fixed_regions': len(fixes),
                             'max_fix_db': max(fixes, key=abs) if fixes else 0.0, 'layer_shift_db': layer_shift}

    def _verify_pitch(self):
        """Measure every region's sounding pitch (YIN) against its
        pitch_keycenter (+tune) and repair the key map:
          * a consistent library-wide octave offset (e.g. a harmonics patch
            mapped by fingered note, or C3=middle-C file naming) moves the
            whole map by whole octaves -- samples are NOT re-pitched;
          * single regions wrong by whole semitones are moved to their true
            key (if that key is not already covered in their layer/round
            robin) and the hole is filled by stretching the neighbours;
          * remaining deviations of 8..60 cents are fine-tuned.
        """
        import pitch as P
        for r in self.regions:
            exp = P.midi_to_hz(r.keycenter)
            an = analyse_sample(r.sample)
            start = an.get('lead', 0) / an['sr'] + (0.04 if (r.loop_mode == 'one_shot' or an['len'] < 1.2)
                                                     else 0.15)
            f_s, conf, f_y = measure_f0(r.sample, exp, round(start, 3))
            d = agreed_cents(f_s, conf, f_y, exp)
            if d is None:
                # octave-level evidence from SHS alone (used only for the
                # library-wide consensus, never for single regions)
                r._dev = None
                r._oct = (1200.0 * math.log2(f_s / exp) + r.tune) if (f_s and conf >= 4.0) else None
                continue
            r._dev = d + r.tune
            r._oct = r._dev
        devs = np.array([r._oct for r in self.regions if getattr(r, '_oct', None) is not None])
        forced = self.force_octaves
        if len(devs) < 3 and forced is None:
            self.pitch_report = {'measured': int(len(devs)), 'applied': False}
            return
        if len(devs) == 0:
            devs = np.array([1200.0 * forced])
        med = float(np.median(devs))
        share = float(np.mean(np.abs(devs - med) < 80))
        octs_measured = int(round(med / 1200.0))
        octs = octs_measured
        global_fine = 0.0
        apply = bool(octs) and share >= 0.6 and abs(med - 1200 * octs) < 80
        if forced is not None:
            # a documented library convention (e.g. SSO string harmonics are keyed by the
            # fingered note and sound two octaves up): applied whatever the vote says, because a
            # few mis-measured regions can sink the consensus below its share threshold and leave
            # the whole patch two octaves high (that happened to SSO 1st Violins Harmonics)
            octs, apply = int(forced), bool(forced)
        if not apply:
            octs = 0
        if apply:
            for r in self.regions:
                r.lokey += 12 * octs
                r.hikey += 12 * octs
                r.keycenter += 12 * octs
                if r._dev is not None:
                    r._dev -= 1200 * octs
            med -= 1200 * octs
            devs = devs - 1200 * octs
        agreed = np.array([r._dev for r in self.regions if r._dev is not None])
        if len(agreed) >= 3:
            amed = float(np.median(agreed))
            if abs(amed) > 30 and float(np.mean(np.abs(agreed - amed) < 30)) >= 0.6:
                global_fine = -amed     # e.g. a library tuned to a different A
        # single-region semitone errors -> move to the true key
        moved, dropped = 0, 0
        groups = {}
        for r in self.regions:
            groups.setdefault((r.lovel, r.hivel, r.seq_length, r.seq_position, r.trigger), []).append(r)
        keep = []
        for gk, regs in groups.items():
            span = (min(r.lokey for r in regs), max(r.hikey for r in regs))
            good, bad = [], []
            for r in regs:
                d = None if r._dev is None else r._dev + global_fine
                k = int(round(d / 100.0)) if d is not None else 0
                ok = d is not None and k != 0 and abs(d - 100 * k) < 30 and abs(k) <= 24
                if ok and (k % 12 == 0 or abs(k) > 11):
                    # octave-type errors are where estimators fail most: demand a
                    # second, later analysis window that agrees on the same error
                    an = analyse_sample(r.sample)
                    st2 = an.get('lead', 0) / an['sr'] + 0.5
                    ok = False
                    if an['len'] > 1.3:
                        f_s2, c2, f_y2 = measure_f0(r.sample, P.midi_to_hz(r.keycenter), round(st2, 3))
                        d2 = agreed_cents(f_s2, c2, f_y2, P.midi_to_hz(r.keycenter))
                        ok = d2 is not None and c2 >= 4 and int(round((d2 + r.tune + global_fine) / 100.0)) == k
                if ok:
                    r._shift = k
                    bad.append(r)
                else:
                    good.append(r)
            for r in bad:
                nk = r.keycenter + r._shift
                if any(q.lokey <= nk <= q.hikey for q in good):
                    # its true key is already covered: keep the region where it
                    # is but retune it to the key it serves (reported)
                    r.tune_fix_extra = -100.0 * r._shift
                    dropped += 1
                    good.append(r)
                    continue
                r.keycenter = nk
                r.lokey = r.hikey = nk
                r._dev -= 100 * r._shift
                good.append(r)
                moved += 1
            # fill holes inside the group's original span from the nearest region
            if bad:
                for key in range(span[0], span[1] + 1):
                    if any(q.lokey <= key <= q.hikey for q in good):
                        continue
                    near = min(good, key=lambda q: abs(q.keycenter - key))
                    near.lokey = min(near.lokey, key)
                    near.hikey = max(near.hikey, key)
            keep += good
        self.regions = keep
        fine_n = 0
        for r in self.regions:
            fine = 0.0
            extra = getattr(r, 'tune_fix_extra', 0.0)
            if r._dev is not None:
                resid = r._dev + global_fine + extra
                if 8 < abs(resid) <= 60:
                    fine = -resid
                    fine_n += 1
            r.tune_fix = global_fine + fine + extra
        after = np.array([r._dev + r.tune_fix for r in self.regions if r._dev is not None])
        self.pitch_report_agreed = int(len(after))
        self.pitch_report = {'measured': int(len(devs)), 'median_dev_cents': round(float(np.median(devs)), 1),
                             'share_near_median': round(share, 2), 'octave_shift': octs,
                             'octave_shift_measured': octs_measured, 'octave_shift_forced': forced,
                             'global_fine_cents': round(global_fine, 1), 'regions_moved': moved,
                             'regions_retuned_in_place': dropped, 'fine_tuned_regions': fine_n,
                             'p90_abs_dev_after': round(float(np.percentile(np.abs(after), 90)), 1) if len(after) else None}

    # ------------------------------------------------------------ query
    def key_range(self):
        return (min(r.lokey for r in self.regions), max(r.hikey for r in self.regions))

    def roots(self):
        return sorted({r.keycenter for r in self.regions})

    def velocity_layers(self, key):
        """Distinct (lovel, hivel) ranges covering `key`, sorted."""
        return sorted({(r.lovel, r.hivel) for r in self.regions if r.lokey <= key <= r.hikey})

    def candidates(self, key, trigger='attack'):
        out = []
        for r in self.regions:
            if r.lokey <= key <= r.hikey:
                if r.trigger == 'attack' or r.trigger == trigger or \
                   (trigger == 'attack' and r.trigger == 'first'):
                    out.append(r)
        return out

    def select(self, key, vel, rr, rand, trigger='attack'):
        """Regions that play for (key, vel) with round-robin index rr and
        random value rand in [0,1).  Mirrors SFZ semantics."""
        out = []
        for r in self.candidates(key, trigger):
            if not (r.lovel <= vel <= r.hivel):
                continue
            if r.seq_length > 1 and ((rr % r.seq_length) + 1) != r.seq_position:
                continue
            if not (r.lorand <= rand < r.hirand or (r.hirand >= 1.0 and rand >= r.lorand)):
                continue
            out.append(r)
        return out

    def layer_regions(self, key, rr, rand, trigger='attack'):
        """For continuous dynamics: list of (vel_center, [regions]) per layer."""
        layers = {}
        for r in self.candidates(key, trigger):
            if r.seq_length > 1 and ((rr % r.seq_length) + 1) != r.seq_position:
                continue
            if not (r.lorand <= rand < r.hirand or (r.hirand >= 1.0 and rand >= r.lorand)):
                continue
            layers.setdefault((r.lovel, r.hivel), []).append(r)
        out = []
        for (lo, hi), regs in sorted(layers.items()):
            out.append(((lo + hi) / 2.0, regs))
        return out


# ------------------------------------------------------------ voice render
def _equal_power_in(n):
    t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
    return np.sin(0.5 * np.pi * t)


def _extend_with_loop(y, need, ls, le, xfade):
    """Extend array y to `need` frames looping [ls, le) with a crossfade."""
    if le - ls < 2 * xfade + 16:
        xfade = max(16, (le - ls) // 4)
    seg = y[ls:le].copy()
    # crossfade the loop's end into its start for a seamless seam
    fi = _equal_power_in(xfade)[:, None]
    fo = np.sqrt(np.maximum(0.0, 1.0 - fi ** 2))
    pre = y[max(0, ls - xfade):ls]
    if len(pre) == xfade:
        seg[-xfade:] = seg[-xfade:] * fo + pre * fi
    out = [y[:le]]
    total = le
    while total < need:
        out.append(seg)
        total += len(seg)
    return np.concatenate(out, axis=0)[:need]


def _best_splice(y, ls, le, xf, search):
    """Shift ls by d in [-search, search] so that the crossfade windows
    y[le-xf:le] and y[ls+d:ls+d+xf] are best correlated (phase-aligned
    splice).  Returns (d, correlation)."""
    a = y[le - xf:le].mean(axis=1).astype(np.float64)
    lo = max(0, ls - search)
    hi = min(len(y) - xf, ls + search)
    if hi <= lo:
        return 0, 0.0
    seg = y[lo:hi + xf].mean(axis=1).astype(np.float64)
    nfft = 1 << int(math.ceil(math.log2(len(seg) + len(a))))
    c = np.fft.irfft(np.fft.rfft(seg, nfft) * np.conj(np.fft.rfft(a, nfft)), nfft)[:hi - lo + 1]
    e = np.cumsum(np.concatenate([[0.0], seg ** 2]))
    en = np.sqrt((e[xf:xf + hi - lo + 1] - e[:hi - lo + 1]) * np.dot(a, a)) + 1e-20
    r = c / en
    k = int(np.argmax(r))
    return lo + k - ls, float(r[k])


def _auto_extend(y, need, sr=SR):
    """Extend a non-looped sustain sample by crossfading back into its body.

    The loop window is taken from 35%..80% of the sample (avoids attack and
    any natural decay).  The loop start is moved (within +-12 ms) to the
    point whose waveform best matches the loop end, so the splice is phase
    aligned; correlated splices use an equal-gain crossfade, others
    equal-power.
    """
    n = len(y)
    if n >= need:
        return y[:need]
    ls = int(n * 0.35)
    le = int(n * 0.80)
    xf = min(int(0.12 * sr), (le - ls) // 3)
    if le - ls < 3 * xf or xf < 64:
        return np.concatenate([y, np.zeros((need - n, y.shape[1]), np.float32)])
    d, r = _best_splice(y, ls, le, xf, int(0.012 * sr))
    ls += d
    if le >= need:
        return y[:need].copy()
    out = np.zeros((need, y.shape[1]), np.float32)
    out[:le] = y[:le]
    t = np.linspace(0.0, 1.0, xf, endpoint=False, dtype=np.float32)
    if r > 0.7:
        fi = t[:, None]
        fo = 1.0 - fi
    else:
        fi = np.sin(0.5 * np.pi * t)[:, None]
        fo = np.cos(0.5 * np.pi * t)[:, None]
    body = y[ls:le]
    L = len(body)
    pos = le
    while pos < need:
        start = pos - xf
        k = min(xf, need - start)
        out[start:start + k] *= fo[:k]
        m = min(L, need - start)
        add = body[:m].copy()
        kk = min(xf, m)
        add[:kk] *= fi[:kk]
        out[start:start + m] += add
        pos = start + L
    return out


def warp_pitch(y, cents, ctrl_hop):
    """Time-varying resample of y by a pitch curve (cents, one value per
    ctrl_hop output frames).  y should be oversampled 2x; returns 2x data."""
    n_out = len(cents) * ctrl_hop
    rate = np.repeat(2.0 ** (np.asarray(cents, np.float64) / 1200.0), ctrl_hop)[:n_out]
    pos = np.concatenate([[0.0], np.cumsum(rate)[:-1]])
    pos = pos[pos < len(y) - 3]
    i = pos.astype(np.int64)
    f = (pos - i)[:, None].astype(np.float32)
    y0 = y[np.maximum(i - 1, 0)]
    y1 = y[i]
    y2 = y[i + 1]
    y3 = y[i + 2]
    # 4-point cubic Hermite
    c0 = y1
    c1 = 0.5 * (y2 - y0)
    c2 = y0 - 2.5 * y1 + 2.0 * y2 - 0.5 * y3
    c3 = 0.5 * (y3 - y0) + 1.5 * (y1 - y2)
    return ((c3 * f + c2) * f + c1) * f + c0


class Voice:
    """Parameters for one note on one SFZ articulation."""
    __slots__ = ('key', 'cents', 'vel', 'dur', 'dyn', 'pitch', 'legato_in', 'legato_xfade',
                 'release', 'damp', 'gain_db', 'rr', 'rand', 'xfade_layers', 'dyn_range_db',
                 'veltrack', 'offset_s', 'start_skip', 'one_shot', 'max_len', 'trigger')

    def __init__(self, key, vel=90, dur=1.0, cents=0.0, dyn=None, pitch=None,
                 legato_in=False, legato_xfade=0.08, release=None, damp=None,
                 gain_db=0.0, rr=0, rand=0.0, xfade_layers=False, dyn_range_db=None,
                 veltrack=None, offset_s=0.0, one_shot=None, max_len=None, trigger='attack'):
        self.key = key
        self.cents = cents
        self.vel = vel
        self.dur = dur
        self.dyn = dyn            # array of dynamic values (0..127) at CTRL_HOP rate, or None
        self.pitch = pitch        # array of cents at CTRL_HOP rate, or None
        self.legato_in = legato_in
        self.legato_xfade = legato_xfade
        self.release = release
        self.damp = damp
        self.gain_db = gain_db
        self.rr = rr
        self.rand = rand
        self.xfade_layers = xfade_layers
        self.dyn_range_db = dyn_range_db
        self.veltrack = veltrack
        self.offset_s = offset_s
        self.one_shot = one_shot
        self.max_len = max_len
        self.trigger = trigger


CTRL_HOP = 240   # 5 ms control rate at 48 kHz


def _layer_weights(dyn, centers):
    """Equal-power crossfade weights between adjacent layers for a dynamics
    curve.  dyn: (m,) values 0..127.  centers: sorted layer centres.
    Returns (len(centers), m)."""
    c = np.asarray(centers, np.float64)
    m = len(dyn)
    w = np.zeros((len(c), m), np.float32)
    if len(c) == 1:
        w[0] = 1.0
        return w
    d = np.clip(dyn, c[0], c[-1])
    idx = np.clip(np.searchsorted(c, d, side='right') - 1, 0, len(c) - 2)
    frac = (d - c[idx]) / (c[idx + 1] - c[idx])
    a = np.cos(0.5 * np.pi * frac)
    b = np.sin(0.5 * np.pi * frac)
    for j in range(len(c) - 1):
        sel = idx == j
        w[j, sel] += a[sel]
        w[j + 1, sel] += b[sel]
    return w


def render_region(reg, inst, v, n_needed, pitch_os=False):
    """Render one region for voice v.  Returns stereo float32 array of
    n_needed frames (or shorter for one-shots), plus the latency (s)."""
    data, sr, mono, smpl_loop = STORE.load(reg.sample)
    semis = (v.key - reg.keycenter) * reg.keytrack / 100.0 + inst.transpose
    cents = reg.tune + reg.tune_fix + inst.tune_cents + v.cents
    ratio = 2.0 ** (semis / 12.0 + cents / 1200.0)
    out_sr = SR * 2 if pitch_os else SR
    scale = out_sr / (sr * ratio)          # source frames -> output frames
    want = int(max(reg.offset, analyse_sample(reg.sample).get('lead', 0)) * scale) + int(v.offset_s * out_sr) + n_needed * (2 if pitch_os else 1) + out_sr
    if v.legato_in:
        want += out_sr
    one_shot_ = v.one_shot if v.one_shot is not None else (reg.loop_mode == 'one_shot')
    y = STORE.get(reg.sample, ratio, out_sr, None if one_shot_ else want)
    lead = analyse_sample(reg.sample).get('lead', 0)
    off = int(round(max(reg.offset, lead) * scale))
    if v.offset_s:
        off += int(round(v.offset_s * out_sr))
    if v.legato_in:
        a = analyse_sample(reg.sample)
        off += int(round(a['skip'] / ratio * out_sr))
    end = len(y)
    if reg.end > 0:
        end = min(end, int(round(reg.end * scale)))
    y = y[min(off, end):end]
    need = n_needed * (2 if pitch_os else 1)
    one_shot = v.one_shot if v.one_shot is not None else (reg.loop_mode == 'one_shot')
    if len(y) < need and not one_shot:
        loop = None
        if reg.loop_mode in ('loop_continuous', 'loop_sustain'):
            if reg.loop_start is not None and reg.loop_end is not None:
                loop = (int(reg.loop_start), int(reg.loop_end))
            elif smpl_loop:
                loop = smpl_loop
        elif reg.loop_mode is None and smpl_loop:
            loop = smpl_loop
        if loop:
            ls = int(round(loop[0] * scale)) - min(off, end)
            le = int(round(loop[1] * scale)) - min(off, end)
            if 0 <= ls < le <= len(y):
                y = _extend_with_loop(y, need, ls, le, int(0.01 * out_sr))
            else:
                y = _auto_extend(y, need, out_sr)
        else:
            y = _auto_extend(y, need, out_sr)
    if v.max_len is not None:
        y = y[: int(v.max_len * out_sr)]
    if v.pitch is not None and pitch_os:
        y = warp_pitch(y, v.pitch, CTRL_HOP * 2)
    if pitch_os:
        y = soxr.resample(y, SR * 2, SR, quality='VHQ').astype(np.float32)
    if one_shot:
        return y[: max(n_needed, len(y))] if len(y) <= n_needed else y
    return y[:n_needed]


def _amp_env(n, attack, hold, decay, sustain, gate_n, release, sr=SR, legato_xfade=None):
    """SFZ-style amplitude envelope; gate_n = note length in frames."""
    env = np.ones(n, np.float32)
    a = int(attack * sr)
    if legato_xfade is not None:
        a = max(a, int(legato_xfade * sr))
        if a > 0:
            env[:min(a, n)] = _equal_power_in(a)[:min(a, n)]
    elif a > 0:
        env[:min(a, n)] = np.linspace(0, 1, a, endpoint=False, dtype=np.float32)[:min(a, n)]
    h = int(hold * sr)
    d = int(decay * sr)
    if d > 0 and sustain < 1.0:
        s0 = a + h
        s1 = min(n, s0 + d)
        if s1 > s0:
            t = np.arange(s1 - s0, dtype=np.float32) / max(d, 1)
            env[s0:s1] *= (sustain + (1 - sustain) * np.exp(-5.0 * t)).astype(np.float32)
            env[s1:] *= sustain
    if gate_n < n:
        r = max(1, int(release * sr))
        t = np.arange(n - gate_n, dtype=np.float32)
        lvl = env[gate_n - 1] if gate_n > 0 else 1.0
        # exponential to -60 dB at `release`, with a short cosine tail to 0
        rel = np.exp(-6.91 * t / r).astype(np.float32)
        tail = int(min(r, 0.02 * sr))
        cut = min(len(rel), r + tail)
        rel[cut:] = 0.0
        if cut > r:
            rel[r:cut] *= np.cos(0.5 * np.pi * np.arange(cut - r) / max(cut - r, 1)).astype(np.float32)
        env[gate_n:] = env[gate_n:] * 0 + lvl * rel
    return env


def render_voice(inst, v):
    """Render a voice on an SFZInstrument.  Returns (audio, latency_s).

    Audio starts at the sample start; the caller places it at
    note_time - latency so the perceived onset lands on the beat (unless the
    voice is legato_in, where latency is 0)."""
    gate_n = int(round(v.dur * SR))
    reg_rel = v.release
    pitch_os = v.pitch is not None
    if v.xfade_layers and v.dyn is not None:
        layers = inst.layer_regions(v.key, v.rr, v.rand, v.trigger)
        if not layers:
            raise KeyError(f'no regions for key {v.key} in {inst.path}')
        regs_all = [r for _, rs in layers for r in rs]
    else:
        regs_all = inst.select(v.key, v.vel, v.rr, v.rand, v.trigger)
        if not regs_all:
            # fall back to the nearest velocity layer
            cands = inst.candidates(v.key, v.trigger)
            if not cands:
                raise KeyError(f'no regions for key {v.key} in {inst.path}')
            best = min(cands, key=lambda r: (min(abs(v.vel - r.lovel), abs(v.vel - r.hivel)),
                                             r.seq_position))
            regs_all = [r for r in cands if (r.lovel, r.hivel) == (best.lovel, best.hivel)
                        and (r.seq_length <= 1 or ((v.rr % r.seq_length) + 1) == r.seq_position)] or [best]
        layers = None
    rel = reg_rel if reg_rel is not None else max(r.release for r in regs_all)
    # floor: libraries that drive release by MIDI CC (e.g. Karoryfer ampeg_release_oncc104)
    # declare ~1 ms; a cut that short clicks
    rel = max(rel, 0.12)
    if v.damp is not None:
        rel = max(v.damp, 0.02)
    n_total = gate_n + int(max(rel, 0.005) * SR) + int(0.03 * SR)
    lat = 0.0
    if not v.legato_in:
        lat = max(analyse_sample(r.sample)['latency'] /
                  (2.0 ** ((v.key - r.keycenter) / 12.0)) for r in regs_all)

    def one(reg):
        y = render_region(reg, inst, v, n_total, pitch_os)
        one_shot = v.one_shot if v.one_shot is not None else (reg.loop_mode == 'one_shot')
        n = len(y)
        if one_shot and v.damp is None:
            env = _amp_env(n, reg.attack, 0, 0, 1.0, n, 0.01, legato_xfade=v.legato_xfade if v.legato_in else None)
        else:
            n = min(n, n_total)
            y = y[:n]
            env = _amp_env(n, reg.attack, reg.hold, reg.decay, reg.sustain, min(gate_n, n),
                           rel, legato_xfade=v.legato_xfade if v.legato_in else None)
        g = _db(reg.volume + reg.level_fix + inst.gain_db + v.gain_db)
        y = y * (env * g)[:, None]
        if reg.pan:
            p = np.clip(reg.pan / 100.0, -1, 1)
            y[:, 0] *= min(1.0, 1.0 - p)
            y[:, 1] *= min(1.0, 1.0 + p)
        return y

    if layers is not None:
        centers = [c for c, _ in layers]
        m = int(math.ceil(n_total / CTRL_HOP)) + 1
        dyn = np.asarray(v.dyn, np.float64)
        if len(dyn) < m:
            dyn = np.concatenate([dyn, np.full(m - len(dyn), dyn[-1] if len(dyn) else v.vel)])
        dyn = dyn[:m]
        W = _layer_weights(dyn, centers)
        out = None
        for li, (c, regs) in enumerate(layers):
            if W[li].max() < 1e-4:
                continue
            wl = np.repeat(W[li], CTRL_HOP)
            for reg in regs:
                y = one(reg)
                nn = min(len(y), len(wl))
                y = y[:nn] * wl[:nn, None]
                if out is None:
                    out = np.zeros((max(n_total, len(y)), 2), np.float32)
                out[:nn] += y
        if out is None:
            out = np.zeros((n_total, 2), np.float32)
        # dynamics -> level (on top of the sampled layers' own level)
        rng = v.dyn_range_db if v.dyn_range_db is not None else 12.0
        lvl = _db(rng * (dyn / 127.0 - 1.0)).astype(np.float32)
        lv = np.repeat(lvl, CTRL_HOP)
        nn = min(len(out), len(lv))
        out[:nn] *= lv[:nn, None]
        return out, lat

    out = None
    vt = v.veltrack
    dyn_env = None
    if v.dyn is not None and v.one_shot is not True and v.damp is None:
        rng_db = v.dyn_range_db if v.dyn_range_db is not None else 12.0
        dd = np.asarray(v.dyn, np.float64)
        dyn_env = np.repeat(_db(rng_db * (dd - dd[0]) / 127.0), CTRL_HOP).astype(np.float32)
    for reg in regs_all:
        y = one(reg)
        if v.dyn_range_db is not None and vt is None:
            g = _db(v.dyn_range_db * (v.vel / 127.0 - 1.0))
        else:
            track = reg.veltrack if vt is None else vt
            vg = (v.vel / 127.0) ** 2
            g = 10 ** ((20 * math.log10(max(vg, 1e-6))) * track / 100.0 / 20.0)
        y = y * g
        if dyn_env is not None and reg.loop_mode != 'one_shot':
            nn = min(len(y), len(dyn_env))
            y[:nn] *= dyn_env[:nn, None]
            if len(y) > nn:
                y[nn:] *= dyn_env[-1]
        if out is None:
            out = y
        else:
            n = max(len(out), len(y))
            o2 = np.zeros((n, 2), np.float32)
            o2[:len(out)] += out
            o2[:len(y)] += y
            out = o2
    # release-trigger samples
    if inst.release_regions and not v.legato_in:
        rr = [r for r in inst.release_regions if r.lokey <= v.key <= r.hikey and r.lovel <= v.vel <= r.hivel]
        for reg in rr:
            vv = Voice(v.key, v.vel, 0.0, v.cents, one_shot=True)
            y = render_region(reg, inst, vv, int(2 * SR))
            att = _db(-reg.rt_decay * v.dur) if reg.rt_decay else 1.0
            y = y * (_db(reg.volume + inst.gain_db + v.gain_db) * att)
            n = max(len(out), gate_n + len(y))
            o2 = np.zeros((n, 2), np.float32)
            o2[:len(out)] += out
            o2[gate_n:gate_n + len(y)] += y
            out = o2
    return out, lat


def seeded_rand(*parts):
    h = hashlib.sha256('|'.join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(h[:8], 'little') / 2.0 ** 64
