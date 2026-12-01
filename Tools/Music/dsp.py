"""Deterministic DSP building blocks (RBJ biquads, resonators, noise,
convolution, loudness, true peak, limiter, dither)."""
import math

import numpy as np
from scipy import signal

SR = 48000


def moving_average(x, w, mode='same'):
    """O(n) moving average via cumulative sums (np.convolve is O(n*w))."""
    x = np.asarray(x, np.float64)
    w = max(1, int(w))
    c = np.concatenate([[0.0], np.cumsum(x)])
    valid = (c[w:] - c[:-w]) / w
    if mode == 'valid':
        return valid
    pad_l = (w - 1) // 2
    out = np.empty(len(x))
    # 'same': centre the window; shrink at the edges
    idx = np.arange(len(x))
    lo = np.clip(idx - pad_l, 0, len(x))
    hi = np.clip(idx - pad_l + w, 0, len(x))
    out[:] = (c[hi] - c[lo]) / np.maximum(hi - lo, 1)
    return out


# ------------------------------------------------------------ RBJ biquads (as SOS)
def _sos(b, a):
    b = np.asarray(b, np.float64) / a[0]
    a = np.asarray(a, np.float64) / a[0]
    return np.array([[b[0], b[1], b[2], 1.0, a[1], a[2]]])


def hpf(f, q=0.7071, sr=SR):
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _sos([(1 + c) / 2, -(1 + c), (1 + c) / 2], [1 + al, -2 * c, 1 - al])


def lpf(f, q=0.7071, sr=SR):
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _sos([(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + al, -2 * c, 1 - al])


def bpf(f, q=1.0, sr=SR):
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _sos([al, 0, -al], [1 + al, -2 * c, 1 - al])


def peak(f, gain_db, q=1.0, sr=SR):
    A = 10 ** (gain_db / 40)
    w = 2 * math.pi * f / sr
    al = math.sin(w) / (2 * q)
    c = math.cos(w)
    return _sos([1 + al * A, -2 * c, 1 - al * A], [1 + al / A, -2 * c, 1 - al / A])


def shelf(f, gain_db, high=True, s=1.0, sr=SR):
    A = 10 ** (gain_db / 40)
    w = 2 * math.pi * f / sr
    c = math.cos(w)
    al = math.sin(w) / 2 * math.sqrt((A + 1 / A) * (1 / s - 1) + 2)
    sq = 2 * math.sqrt(A) * al
    if high:
        b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
        a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    else:
        b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
        a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
    return _sos(b, a)


def apply(x, *sos_list):
    if not sos_list:
        return x
    sos = np.concatenate(sos_list, axis=0)
    return signal.sosfilt(sos, x, axis=0).astype(np.float32)


def eq_chain(x, spec):
    """spec: list of ('hpf', f) | ('lpf', f) | ('peak', f, db, q) | ('hshelf', f, db) | ('lshelf', f, db)."""
    sos = []
    for s in spec:
        k = s[0]
        if k == 'hpf':
            sos.append(hpf(s[1], s[2] if len(s) > 2 else 0.7071))
        elif k == 'lpf':
            sos.append(lpf(s[1], s[2] if len(s) > 2 else 0.7071))
        elif k == 'peak':
            sos.append(peak(s[1], s[2], s[3] if len(s) > 3 else 1.0))
        elif k == 'hshelf':
            sos.append(shelf(s[1], s[2], True))
        elif k == 'lshelf':
            sos.append(shelf(s[1], s[2], False))
    return apply(x, *sos)


# ------------------------------------------------------------ resonators
def resonator_bank(x, freqs, t60s, gains, sr=SR):
    """Sum of 2-pole resonators (constant-peak-gain bandpass) driven by x.
    Implemented as one FFT convolution with the bank's summed impulse
    response (identical to running the IIR filters, to within the IR
    truncation at -80 dB)."""
    L = int(min(max(t60s) * 80.0 / 60.0, 8.0) * sr)
    n = np.arange(L, dtype=np.float64)
    h = np.zeros(L)
    for f, t60, g in zip(freqs, t60s, gains):
        if f >= sr * 0.45:
            continue
        r = 10 ** (-3.0 / (t60 * sr))
        w = 2 * math.pi * f / sr
        # impulse response of b=[c,0,-c], a=[1,-2r cos w, r^2] with c=(1-r^2)/2*g
        c = (1 - r * r) / 2 * g
        base = r ** n * np.sin(w * (n + 1)) / math.sin(w)        # response of 1/(a)
        hk = base.copy()
        hk[2:] -= base[:-2]
        h += c * hk
    return signal.oaconvolve(np.asarray(x, np.float64), h)[: len(x)].astype(np.float32)


def sympathetic(x, strings_hz, wet_db=-13.0, harmonics=10, t60=(2.6, 1.4), seed=0, sr=SR, cap_db=None,
                cap_release=1.2):
    """Hardanger-style sympathetic-string halo: each understring rings at its
    harmonics when the played signal excites them.  Returns the wet signal
    (stereo, decorrelated L/R by slightly different T60 and +-0.7 cent).

    cap_db (opt-in): the bank's gain on an exact unison with an understring
    (a held open D or A) is ~30 dB above its gain between strings, so with the
    global normalisation alone the halo of a held unison can exceed the bowed
    note itself (measured: +17 dB at 293.7 Hz on a held D4).  With cap_db the
    wet envelope is held at least -cap_db below the dry envelope (dry follower
    release `cap_release` s, so the halo still rings after the note), then
    re-normalised to wet_db; two passes, then a final cap."""
    mono = x.mean(axis=1) if x.ndim == 2 else x
    outs = []
    for ch, (det, tscale) in enumerate(((-0.7, 1.0), (0.7, 0.92))):
        fr, ts, gs = [], [], []
        for f0 in strings_hz:
            for k in range(1, harmonics + 1):
                f = f0 * k * 2 ** (det / 1200)
                fr.append(f)
                ts.append((t60[0] + (t60[1] - t60[0]) * (k - 1) / max(1, harmonics - 1)) * tscale)
                gs.append(1.0 / (k ** 0.7))
        outs.append(resonator_bank(mono, fr, ts, gs, sr))
    y = np.stack(outs, axis=1)
    # normalise relative to the dry RMS, then set wet level
    rd = np.sqrt(np.mean(mono.astype(np.float64) ** 2) + 1e-20)
    rw = np.sqrt(np.mean(y.astype(np.float64) ** 2) + 1e-20)
    y = y * (rd / rw) * 10 ** (wet_db / 20)
    if cap_db is not None:
        ed = env_follow(np.asarray(mono, np.float32), sr, attack=0.01, release=cap_release).astype(np.float64)
        lim = ed * 10 ** (cap_db / 20)

        def cap(v):
            ew = env_follow(v.astype(np.float32), sr, attack=0.005, release=0.05).astype(np.float64)
            g = np.minimum(1.0, lim / (ew + 1e-9))
            g = moving_average(g, int(0.02 * sr))          # no zipper noise
            return v * g[:, None]
        for _ in range(2):
            y = cap(y)
            rw = np.sqrt(np.mean(y.astype(np.float64) ** 2) + 1e-20)
            y = y * (rd / rw) * 10 ** (wet_db / 20)
        y = cap(y)
    return y.astype(np.float32)


# ------------------------------------------------------------ noise
def pink_noise(n, seed, channels=2):
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, channels))
    # Paul Kellet's refined pink filter as a cascade (approximate, deterministic)
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    return signal.lfilter(b, a, w, axis=0).astype(np.float32)


def env_follow(x, sr=SR, attack=0.01, release=0.08):
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    # one-pole smoothing (block-free, deterministic)
    a_up = math.exp(-1.0 / (attack * sr))
    a_dn = math.exp(-1.0 / (release * sr))
    # use filtfilt-like approach for speed: RMS in 10 ms windows then interp
    hop = int(0.005 * sr)
    n = len(m) // hop + 1
    pad = np.zeros(n * hop, np.float32)
    pad[:len(m)] = m
    blk = np.sqrt(np.mean(pad.reshape(n, hop) ** 2, axis=1))
    y = np.zeros_like(blk)
    s = 0.0
    au = math.exp(-hop / (attack * sr))
    ad = math.exp(-hop / (release * sr))
    for i, v in enumerate(blk):
        s = au * s + (1 - au) * v if v > s else ad * s + (1 - ad) * v
        y[i] = s
    return np.interp(np.arange(len(m)), np.arange(n) * hop, y).astype(np.float32)


# ------------------------------------------------------------ convolution reverb
def convolve_stereo(x, ir):
    """x (n,2), ir (m,2) -> (n+m-1, 2): L->L, R->R (true-stereo IRs not used)."""
    out = np.zeros((len(x) + len(ir) - 1, 2), np.float32)
    for c in range(2):
        out[:, c] = signal.oaconvolve(x[:, c], ir[:, c]).astype(np.float32)
    return out


# ------------------------------------------------------------ loudness & peaks
def true_peak_db(x, os_factor=4):
    import soxr
    y = soxr.resample(np.ascontiguousarray(x, dtype=np.float32), SR, SR * os_factor, quality='HQ')
    p = float(np.max(np.abs(y))) if len(y) else 0.0
    return 20 * math.log10(max(p, 1e-12))


def sample_peak_db(x):
    p = float(np.max(np.abs(x))) if len(x) else 0.0
    return 20 * math.log10(max(p, 1e-12))


def lufs(x, sr=SR):
    import pyloudnorm as pyln
    if len(x) < sr * 0.5:
        x = np.concatenate([x, np.zeros((int(sr * 0.5) - len(x) + 1, x.shape[1]), np.float32)])
    meter = pyln.Meter(sr)
    v = meter.integrated_loudness(x.astype(np.float64))
    return float(v)


def short_term_max(x, sr=SR):
    import pyloudnorm as pyln
    meter = pyln.Meter(sr, block_size=3.0)
    win = int(3 * sr)
    hop = int(sr)
    best = -200.0
    for s in range(0, max(1, len(x) - win + 1), hop):
        seg = x[s:s + win]
        if len(seg) < win:
            break
        try:
            v = meter.integrated_loudness(seg.astype(np.float64))
        except ValueError:
            continue
        if np.isfinite(v):
            best = max(best, v)
    return best


def lra(x, sr=SR):
    """Loudness range (EBU Tech 3342 approximation): 10-95 percentile of
    gated 3 s short-term loudness, hop 1 s."""
    import pyloudnorm as pyln
    meter = pyln.Meter(sr, block_size=3.0)
    win, hop = int(3 * sr), int(sr)
    vals = []
    for s in range(0, max(1, len(x) - win + 1), hop):
        seg = x[s:s + win]
        if len(seg) < win:
            break
        v = meter.integrated_loudness(seg.astype(np.float64))
        if np.isfinite(v) and v > -70:
            vals.append(v)
    if len(vals) < 3:
        return 0.0
    vals = np.array(vals)
    integ = 10 * np.log10(np.mean(10 ** (vals / 10)))
    vals = vals[vals > integ - 20]
    return float(np.percentile(vals, 95) - np.percentile(vals, 10))


def limiter_gain(x, ceiling_db=-1.5, lookahead=0.005, release=0.15, sr=SR, os_factor=4):
    """Look-ahead peak limiter gain curve (computed on 4x oversampled peaks).
    Returns a gain array (len(x),) to multiply into x (or into every stem)."""
    ceil = 10 ** (ceiling_db / 20)
    y = signal.resample_poly(np.abs(x).max(axis=1), os_factor, 1)
    pk = np.abs(y).reshape(-1, os_factor).max(axis=1) if len(y) % os_factor == 0 else \
        np.abs(np.pad(y, (0, os_factor - len(y) % os_factor))).reshape(-1, os_factor).max(axis=1)
    pk = pk[:len(x)]
    need = np.minimum(1.0, ceil / np.maximum(pk, 1e-12))
    la = int(lookahead * sr)
    # running minimum over the look-ahead window (so gain is down before the peak)
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(need, size=2 * la + 1, mode='nearest')
    g = np.concatenate([g[la:], np.full(la, g[-1])])
    # smooth: attack within look-ahead (linear ramp via moving average), release exponential
    k = np.ones(la) / la
    g = np.minimum(g, moving_average(g, la))
    # release smoothing at block rate (32 samples), block = min gain
    B = 32
    nb = (len(g) + B - 1) // B
    gp = np.concatenate([g, np.full(nb * B - len(g), g[-1])]).reshape(nb, B).min(axis=1)
    a = math.exp(-B / (release * sr))
    sm = np.empty(nb)
    s_ = 1.0
    for i in range(nb):
        v = gp[i]
        s_ = v if v < s_ else a * s_ + (1 - a) * v
        sm[i] = s_
    # hold each block's value from its start (never above the instantaneous need)
    out = np.minimum(np.repeat(sm, B)[:len(g)], g)
    return out.astype(np.float32)


def tpdf_dither_16(x, seed):
    rng = np.random.default_rng(seed)
    lsb = 1.0 / 32768.0
    d = (rng.random(x.shape) - rng.random(x.shape)) * lsb
    y = np.clip(np.round((x + d) * 32767.0), -32768, 32767).astype(np.int16)
    return y
