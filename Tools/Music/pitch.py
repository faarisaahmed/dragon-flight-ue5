"""Pitch analysis (YIN) and note naming helpers."""
import math

import numpy as np

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
FLATS = {'Db': 'C#', 'Eb': 'D#', 'Gb': 'F#', 'Ab': 'G#', 'Bb': 'A#', 'Cb': 'B', 'Fb': 'E'}


def name_to_midi(name):
    """'C4' -> 60, 'A#3'/'Bb3' -> 58 (scientific pitch, C4 = middle C)."""
    name = name.strip()
    i = 1
    if len(name) > 1 and name[1] in '#b':
        i = 2
    pc = name[:i]
    pc = FLATS.get(pc, pc)
    pc = pc[0].upper() + pc[1:]
    octv = int(name[i:])
    return NOTE_NAMES.index(pc) + 12 * (octv + 1)


def midi_to_name(m):
    m = int(round(m))
    return f'{NOTE_NAMES[m % 12]}{m // 12 - 1}'


def hz_to_midi(f):
    return 69.0 + 12.0 * math.log2(f / 440.0)


def midi_to_hz(m):
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


def yin(x, sr, fmin=50.0, fmax=1500.0, frame=2048, hop=512, thresh=0.12):
    """Vectorised YIN.  x mono float.  Returns (f0[Hz] or nan, aperiodicity)."""
    x = np.asarray(x, np.float64)
    tau_min = max(2, int(sr / fmax))
    tau_max = min(frame - 2, int(sr / fmin))
    n_frames = 1 + max(0, (len(x) - frame - tau_max) // hop)
    f0 = np.full(n_frames, np.nan)
    ap = np.ones(n_frames)
    if n_frames <= 0 or len(x) < frame + tau_max:
        return f0[:0], ap[:0]
    W = frame
    for i in range(n_frames):
        s = i * hop
        seg = x[s:s + W + tau_max]
        # difference function via FFT autocorrelation
        a = seg[:W]
        nfft = 1 << int(math.ceil(math.log2(len(seg) + W)))
        A = np.fft.rfft(a, nfft)
        B = np.fft.rfft(seg, nfft)
        r = np.fft.irfft(np.conj(A) * B, nfft)[:tau_max + 1]
        e0 = np.dot(a, a)
        cs = np.concatenate([[0.0], np.cumsum(seg ** 2)])
        e_tau = cs[np.arange(tau_max + 1) + W] - cs[np.arange(tau_max + 1)]
        d = e0 + e_tau - 2 * r
        d[0] = 0
        cm = np.cumsum(d[1:])
        dn = np.ones_like(d)
        dn[1:] = d[1:] * np.arange(1, tau_max + 1) / np.maximum(cm, 1e-12)
        cand = np.nonzero(dn[tau_min:] < thresh)[0]
        if len(cand):
            t = cand[0] + tau_min
            while t + 1 <= tau_max and dn[t + 1] < dn[t]:
                t += 1
        else:
            t = int(np.argmin(dn[tau_min:]) + tau_min)
            if dn[t] > 0.35:
                ap[i] = dn[t]
                continue
        # parabolic interpolation
        if 1 <= t < tau_max:
            y0, y1, y2 = dn[t - 1], dn[t], dn[t + 1]
            den = y0 - 2 * y1 + y2
            dt = 0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0
        else:
            dt = 0.0
        f0[i] = sr / (t + dt)
        ap[i] = dn[t]
    return f0, ap


def median_pitch(x, sr, fmin=40.0, fmax=2000.0, start=0.15, length=1.0):
    """Median f0 (Hz) of the steady part of a note, plus std in cents."""
    if x.ndim == 2:
        x = x.mean(axis=1)
    s = int(start * sr)
    seg = x[s:s + int(length * sr)]
    if len(seg) < 4096:
        seg = x[: int(length * sr)]
    f0, ap = yin(seg, sr, fmin, fmax)
    good = f0[np.isfinite(f0) & (ap < 0.25)]
    if len(good) < 3:
        return float('nan'), float('nan')
    med = float(np.median(good))
    cents = 1200 * np.log2(good / med)
    return med, float(np.std(cents))


def shs_pitch(x, sr, expected_hz, span=26, start=0.1, length=0.8, n_harm=8):
    """Robust semitone-level pitch: subharmonic summation over candidate
    notes within +-span semitones of expected_hz, penalising energy at
    half-integer harmonics (which would mean the true f0 is an octave lower),
    then refined with YIN inside +-50 cents.  Returns (f0_hz, confidence)."""
    if x.ndim == 2:
        x = x.mean(axis=1)
    s = int(start * sr)
    seg = x[s:s + int(length * sr)]
    if len(seg) < int(0.15 * sr):
        seg = x[: int(length * sr)]
    if len(seg) < 2048 or not np.any(seg):
        return float('nan'), 0.0
    seg = seg * np.hanning(len(seg))
    nfft = 1 << 17
    while nfft < len(seg):
        nfft <<= 1
    A = np.abs(np.fft.rfft(seg, nfft))
    A = A / (A.max() + 1e-20)
    A = np.sqrt(A)                       # compress so a few strong partials don't dominate
    df = sr / nfft

    def amp(f):
        if f >= sr / 2 * 0.95:
            return 0.0
        lo = int(f * 2 ** (-25 / 1200) / df)
        hi = int(f * 2 ** (25 / 1200) / df) + 1
        return float(A[lo:hi + 1].max()) if hi > lo else 0.0
    best, best_sc, scores = None, -1e9, []
    for k in range(-span, span + 1):
        f = expected_hz * 2 ** (k / 12.0)
        if f < 25:
            continue
        sc = 0.0
        for h in range(1, n_harm + 1):
            w = 1.0 / h ** 0.5
            sc += w * amp(h * f)
            sc -= 0.6 * w * amp((h - 0.5) * f)
        scores.append(sc)
        if sc > best_sc:
            best, best_sc = f, sc
    if best is None:
        return float('nan'), 0.0
    conf = float(best_sc / (np.median(scores) + 1e-9)) if scores else 0.0
    f0, sd = median_pitch(x, sr, best * 2 ** (-50 / 1200), best * 2 ** (50 / 1200), start=start, length=length)
    if not np.isfinite(f0):
        f0 = best
    return float(f0), conf
