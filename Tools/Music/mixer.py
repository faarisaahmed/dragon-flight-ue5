"""Virtual stage, rooms (convolution) and stem buses.

Linear processing only on stems (gain, EQ, pan, delay, convolution) so that
sum(stems) == full mix (null-tested by check.py).  Each stem carries its own
reverb.
"""
import math
import os
from functools import lru_cache

import numpy as np
import soundfile as sf
import soxr

import dsp

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
IRDIR = os.path.join(ROOT, 'Data', 'Downloads', 'MusicSamples', 'OpenAIR')

# --------------------------------------------------------------- stage
# balance -1 (left) .. +1 (right), depth in metres, width 0..1 (side gain),
# send offset dB, distant=True applies the full propagation delay
STAGE = {
    # antiphonal orchestra (renderer research 4.1)
    'vln1': dict(bal=-0.60, depth=5, width=0.75),
    'vln2': dict(bal=0.55, depth=5, width=0.75),
    'vla': dict(bal=0.25, depth=6, width=0.7),
    'vc': dict(bal=-0.25, depth=6, width=0.7),
    'cb': dict(bal=-0.40, depth=8, width=0.6),
    'harp': dict(bal=-0.65, depth=7, width=0.6),
    'flute': dict(bal=-0.15, depth=8, width=0.4),
    'clarinet': dict(bal=-0.10, depth=8, width=0.4),
    'oboe': dict(bal=0.10, depth=8, width=0.4),
    'bassoon': dict(bal=0.15, depth=8, width=0.4),
    'hn': dict(bal=-0.35, depth=11, width=0.6, send=2.0),
    'tpt': dict(bal=0.20, depth=12, width=0.5),
    'tbn': dict(bal=0.45, depth=12, width=0.5),
    'tba': dict(bal=0.45, depth=12, width=0.4),
    'timp': dict(bal=0.05, depth=13, width=0.6),
    'perc': dict(bal=0.35, depth=13, width=0.6),
    'choir': dict(bal=0.0, depth=12, width=0.9, send=2.0),
    'malevox': dict(bal=0.0, depth=12, width=0.9, send=1.0),
    # folk soloists, near
    'hardanger': dict(bal=-0.10, depth=2.5, width=0.5, send=-2.0),
    'lyre': dict(bal=0.15, depth=3, width=0.5, send=-2.0),
    'lowflute': dict(bal=0.10, depth=4, width=0.4),
    'framedrum': dict(bal=0.25, depth=4, width=0.5),
    'horsehair': dict(bal=-0.20, depth=4, width=0.5),
    'psaltery': dict(bal=0.30, depth=6, width=0.6, send=2.0),
    'glasses': dict(bal=-0.30, depth=7, width=0.7, send=3.0),
    'tagelharpa': dict(bal=-0.15, depth=3.5, width=0.5),
    'vc_solo': dict(bal=-0.15, depth=3.5, width=0.5),
    'vla_solo': dict(bal=0.10, depth=2.5, width=0.4, send=-3.0),
    'kulning': dict(bal=0.0, depth=40, width=0.6, send=10.0, distant=True, air=True),
    'farhorn': dict(bal=-0.30, depth=25, width=0.5, send=6.0, distant=True, air=True),
}

R_REF = 3.0


def stage_for(name, track):
    st = dict(STAGE.get(name, dict(bal=0.0, depth=6, width=0.7)))
    if track.pan is not None:
        st['bal'] = track.pan
    if track.depth is not None:
        st['depth'] = track.depth
    if track.width is not None:
        st['width'] = track.width
    return st


def place(x, st, hpf_hz):
    """Apply HPF, width, balance (with small ITD), distance gain/air/delay.
    Returns (dry, send_feed)."""
    y = dsp.eq_chain(x, [('hpf', hpf_hz)]) if hpf_hz else x
    w = st.get('width', 0.7)
    mid = 0.5 * (y[:, 0] + y[:, 1])
    side = 0.5 * (y[:, 0] - y[:, 1]) * w
    L, R = mid + side, mid - side
    b = float(np.clip(st.get('bal', 0.0), -1, 1))
    gl = math.sqrt(min(1.0, 1.0 - b)) if b > 0 else 1.0
    gr = math.sqrt(min(1.0, 1.0 + b)) if b < 0 else 1.0
    L, R = L * gl, R * gr
    itd = int(round(abs(b) * 0.0004 * SR))
    if itd:
        if b > 0:   # source on the right: left ear later
            L = np.concatenate([np.zeros(itd, np.float32), L[:-itd]])
        else:
            R = np.concatenate([np.zeros(itd, np.float32), R[:-itd]])
    y = np.stack([L, R], axis=1).astype(np.float32)
    send = y
    depth = float(st.get('depth', 6))
    g = min(1.6, R_REF / max(depth, 1.0))
    dry = y * g
    air_db = -(max(0.0, depth - 3.0) / 5.0)
    if st.get('air') or depth > 6:
        dry = dsp.eq_chain(dry, [('hshelf', 6000, air_db)])
        send = dsp.eq_chain(send, [('hshelf', 6000, air_db * 0.5)])
    delay_s = (depth - 2.0) / 343.0
    if not st.get('distant'):
        delay_s = min(delay_s, 0.025)
    dn = int(round(max(0.0, delay_s) * SR))
    if dn:
        dry = np.concatenate([np.zeros((dn, 2), np.float32), dry])[:len(dry)]
        send = np.concatenate([np.zeros((dn, 2), np.float32), send])[:len(send)]
    return dry, send


# --------------------------------------------------------------- impulse responses
def _bformat_to_stereo(x, angle_deg=50.0):
    W, X, Y = x[:, 0], x[:, 1], x[:, 2]
    th = math.radians(angle_deg)
    L = 0.5 * (math.sqrt(2) * W + math.cos(th) * X + math.sin(th) * Y)
    R = 0.5 * (math.sqrt(2) * W + math.cos(-th) * X + math.sin(-th) * Y)
    return np.stack([L, R], axis=1)


IR_SOURCES = {
    # name: (files, kind)
    'hall': (['usina-del-arte-symphony-hall/ir_posic2-pb_-_sfdc.wav',
              'usina-del-arte-symphony-hall/ir_posic4-1erpiso_-_sfdc.wav'], 'pair'),
    'stage_er': (['usina-del-arte-symphony-hall/mono_ir_stage_-_sfdc.wav'], 'mono'),
    'chamber': (['maes-howe/stereo_mh3_000_ortf_48k.wav'], 'stereo'),
    'church': (['st-patricks-church-patrington/stereo_ortf_s1r1.wav'], 'stereo'),
    'chapel': (['lady-chapel-st-albans-cathedral/stereo_stalbans_a_ortf.wav'], 'stereo'),
    'cathedral': (['york-minster/stereo_minster1_000_ortf_48k.wav'], 'stereo'),
    'snowfield': (['koli-national-park-winter/b-format_koli_snow_site1_1way_bformat.wav'], 'bformat'),
    'cavemouth': (['creswell-crags/b-format_4_r_cragent_s_boathouse2.wav'], 'bformat'),
    'cave': (['creswell-crags/b-format_3_s_mainlevel_r_furtherin.wav'], 'bformat'),
    'smallhall': (['jack-lyons-concert-hall-university-york/b-format_rir_jack_lyons_lp2_96k.wav'], 'bformat'),
    'mausoleum': (['hamilton-mausoleum/stereo_hm2_000_ortf_48k.wav'], 'stereo'),
}


@lru_cache(maxsize=32)
def load_ir(name, er_only_ms=None):
    files, kind = IR_SOURCES[name]
    chans = []
    for f in files:
        x, sr = sf.read(os.path.join(IRDIR, f), dtype='float64', always_2d=True)
        if sr != SR:
            x = soxr.resample(x, sr, SR, quality='VHQ')
        chans.append(x)
    if kind == 'pair':
        n = max(len(c) for c in chans)
        y = np.zeros((n, 2))
        y[:len(chans[0]), 0] = chans[0][:, 0]
        y[:len(chans[1]), 1] = chans[1][:, 0]
    elif kind == 'mono':
        y = np.repeat(chans[0][:, :1], 2, axis=1)
    elif kind == 'bformat':
        y = _bformat_to_stereo(chans[0])
    else:
        y = chans[0][:, :2]
    # align: start 2 ms before the direct peak; remove the direct sound (send use)
    env = np.abs(y).max(axis=1)
    pk = int(np.argmax(env))
    y = y[max(0, pk - int(0.002 * SR)):]
    d = int(0.004 * SR)
    ramp = np.ones(len(y))
    ramp[:d] = 0.0
    ramp[d:2 * d] = np.linspace(0, 1, d)
    y = y * ramp[:, None]
    # truncate at the noise floor (-65 dB below peak in 50 ms windows) with a 200 ms fade
    w = int(0.05 * SR)
    nb = len(y) // w
    if nb > 4:
        e = np.sqrt(np.mean(y[:nb * w].reshape(nb, w, 2) ** 2, axis=(1, 2)))
        thr = e.max() * 10 ** (-65 / 20)
        floor = np.median(e[-max(2, nb // 10):])
        thr = max(thr, floor * 2.0)
        above = np.nonzero(e > thr)[0]
        end = min(len(y), (above[-1] + 2) * w if len(above) else len(y))
        y = y[:end]
    if er_only_ms:
        n = int(er_only_ms * SR / 1000)
        y = y[:n]
        f = min(len(y), int(0.03 * SR))
        y[-f:] *= np.linspace(1, 0, f)[:, None]
    else:
        f = min(len(y), int(0.2 * SR))
        y[-f:] *= np.cos(np.linspace(0, np.pi / 2, f))[:, None]
    # unit energy per channel (send levels are comparable across rooms)
    y = y / np.sqrt(np.sum(y ** 2, axis=0, keepdims=True) + 1e-20)
    return y.astype(np.float32)


def t30(ir):
    """Approximate T30 (s) from Schroeder integration of a (mono-summed) IR."""
    x = ir.mean(axis=1).astype(np.float64)
    e = np.cumsum(x[::-1] ** 2)[::-1]
    e = 10 * np.log10(e / e[0] + 1e-30)
    i5 = np.argmax(e <= -5)
    i35 = np.argmax(e <= -35)
    if i35 <= i5:
        return float('nan')
    slope = (e[i35] - e[i5]) / ((i35 - i5) / SR)
    return float(-60.0 / slope)


# spaces per act / use: list of (ir, send level dB, predelay ms, er_only_ms)
SPACES = {
    'act1': [('snowfield', -8.0, 0, 250), ('hall', -17.0, 18, None)],
    'act2': [('chamber', -9.0, 0, None), ('smallhall', -22.0, 10, None)],
    'act3': [('hall', -13.0, 18, None), ('church', -19.0, 12, None), ('cathedral', -27.0, 30, None)],
    'hall': [('hall', -13.0, 18, None)],
    # main title: outdoor early reflections (the soloist in a big sky), the hall
    # for the orchestra, and a little stone church under the choir (no York
    # Minster: its 8 s tail would blur the 2.5 s bars and lengthen every pass)
    'title': [('snowfield', -10.0, 0, 250), ('hall', -14.0, 18, None), ('church', -21.0, 12, None)],
    'distance': [('cavemouth', -6.0, 0, None)],
}


def space_for(cue):
    if cue.space:
        return cue.space
    return {1: 'act1', 2: 'act2', 3: 'act3'}.get(cue.act, 'hall')


def reverb_return(send_bus, ir, predelay_ms):
    wet = dsp.convolve_stereo(send_bus, ir)
    wet = dsp.eq_chain(wet, [('hpf', 170), ('hshelf', 7000, -3.0)])
    pd = int(round(predelay_ms * SR / 1000))
    if pd:
        wet = np.concatenate([np.zeros((pd, 2), np.float32), wet])
    return wet
