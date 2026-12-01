"""Score DSL for GESTR cues.

Time is measured in quarter notes (qn) from the start of the cue.  A cue
has one tempo (quarter-note bpm) and one metre; bar lengths are checked to
be a whole number of samples at 48 kHz (MUSIC.md 5.2).  Inner-bar 'lean'
(springar-like asymmetric triple time) and rubato move notes *inside* a
bar, never the bar line.

    from score import Cue, D
    cue = Cue('mus_title', bpm=72, meter='3/4', bars=48, category='explore', act=1)
    fid = cue.track('fiddle', 'hardanger', 'sus', stem='L2')
    fid.abc("D2 A2 e2- | e3 f ed |", bar=5, octave=0)
    fid.dyn([(cue.at(5), 'p'), (cue.at(9), 'mf')])
    vc = cue.track('cello drone', 'vc', 'sus', stem='L0')
    vc.note('D2', cue.at(1), cue.bars_qn(8), dyn='pp')

Pitches: MIDI ints or names ('D4', 'F#3', 'Bb2').  Durations in qn.
"""
import math
import re

import numpy as np
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Dict, List, Optional, Sequence, Tuple, Union

import pitch as P

SR = 48000
DYN = {'pppp': 12, 'ppp': 20, 'pp': 30, 'p': 45, 'mp': 60, 'mf': 75, 'f': 95, 'ff': 115, 'fff': 125}

Pitch = Union[int, str]


def midi(p: Pitch) -> int:
    if isinstance(p, (int, float)):
        return int(p)
    return P.name_to_midi(p)


def dynval(d) -> float:
    if d is None:
        return None
    if isinstance(d, (int, float)):
        return float(d)
    return float(DYN[d])


@dataclass
class Note:
    pitch: int
    start: float              # qn
    dur: float                # qn
    dyn: Optional[float] = None      # 0..127 override at onset (else track curve)
    art: Optional[str] = None        # articulation override
    accent: float = 0.0              # extra dynamic at onset (CC units)
    slur: bool = False               # legato into the NEXT note
    orn: Tuple[str, ...] = ()        # 'liten', 'mordent', 'slide', 'cry', 'glide'
    shape: Optional[str] = None      # 'messa', 'swell', 'fade', 'flat', 'fp' or None (auto)
    cents: float = 0.0               # fixed detune
    pitch_curve: Optional[Sequence[Tuple[float, float]]] = None   # [(t_qn_rel, cents)]
    damp: Optional[float] = None     # damp a one-shot after dur (seconds of release)
    tag: str = ''
    dt: float = 0.0                  # rubato offset in seconds (speech placement)
    origin: Optional[float] = None   # score position (qn) this note was copied from (loop passes)


@dataclass
class Track:
    name: str
    inst: str
    art: str
    stem: str = 'L0'
    notes: List[Note] = field(default_factory=list)
    dyn_points: List[Tuple[float, float]] = field(default_factory=list)
    humanize_ms: float = 8.0
    vel_jitter: float = 4.0
    detune_cents: float = 3.0
    legato: Optional[bool] = None    # None = instrument default (slurs only)
    gain_db: float = 0.0
    pan: Optional[float] = None      # override stage balance
    depth: Optional[float] = None    # override stage depth (m)
    send_db: float = 0.0             # extra reverb send
    width: Optional[float] = None
    quantized: bool = False          # no humanisation at all (the 'counterfeit' lure)
    params: Dict[str, object] = field(default_factory=dict)  # fx params (e.g. sympathetic strings)
    sections: Optional[List[int]] = None
    cue: object = None

    # -------------------------------------------------------------- notes
    def note(self, p, start, dur, dyn=None, **kw):
        if isinstance(p, (list, tuple)):
            for q in p:
                self.note(q, start, dur, dyn, **kw)
            return self
        self.notes.append(Note(midi(p), float(start), float(dur), dynval(dyn), **kw))
        return self

    def chord(self, ps, start, dur, dyn=None, **kw):
        return self.note(list(ps), start, dur, dyn, **kw)

    def seq(self, items, start, dyn=None, **kw):
        """items: [(pitch|None, dur_qn), ...] played one after another."""
        t = float(start)
        for p, d in items:
            if p is not None:
                self.note(p, t, d, dyn, **kw)
            t += d
        return t

    def abc(self, text, start=None, bar=None, octave=0, unit=None, dyn=None, slur_all=False,
            meter=None, key=None, transpose=0):
        """Add an ABC melody.  `bar` (1-based) or `start` (qn) places it."""
        if start is None:
            start = self.cue.at(bar or 1)
        notes = parse_abc(text, unit=unit, key=key, meter=meter)
        for nt in notes:
            nt.start += start
            nt.pitch += 12 * octave + transpose
            if dyn is not None and nt.dyn is None:
                nt.dyn = dynval(dyn)
            if slur_all:
                nt.slur = True
            self.notes.append(nt)
        return self

    def dyn(self, points):
        """Dynamics breakpoints: [(qn, 'p'|value), ...] linear between points."""
        for t, v in points:
            self.dyn_points.append((float(t), dynval(v)))
        self.dyn_points.sort()
        return self

    def hairpin(self, t0, d0, t1, d1):
        return self.dyn([(t0, d0), (t1, d1)])

    def end_qn(self):
        return max((n.start + n.dur for n in self.notes), default=0.0)


@dataclass
class Stinger:
    pass


class Cue:
    def __init__(self, id, bpm, meter='4/4', bars=8, category='explore', act=1, beat_unit=None,
                 loop=True, intro_bars=0, ending_bars=0, tail_s=None, space=None, tags=(),
                 lean=None, title='', notes=''):
        """bpm is in `beat_unit` notes (default: the metre's natural beat:
        quarter for x/4, dotted quarter for 6/8 9/8 12/8, half for x/2,
        quarter for 7/8 and 5/8)."""
        self.id = id
        num, den = (int(x) for x in meter.split('/'))
        self.meter = meter
        self.num, self.den = num, den
        bar_qn = Fraction(num * 4, den)
        if beat_unit is None:
            if den == 8 and num % 3 == 0:
                beat_unit = Fraction(3, 2)
            elif den == 2:
                beat_unit = Fraction(2)
            elif den == 8:
                beat_unit = Fraction(1)
            else:
                beat_unit = Fraction(4, den)
        self.beat_qn = Fraction(beat_unit)
        self.bpm = bpm
        self.bpm_q = Fraction(bpm) * self.beat_qn  # quarter notes per minute
        self.bar_qn = bar_qn
        bar_samples = bar_qn * 60 * SR / self.bpm_q
        if bar_samples.denominator != 1:
            raise ValueError(f'{id}: bar is not a whole number of samples ({float(bar_samples)}) at {bpm} {meter}')
        self.bar_samples = int(bar_samples)
        self.bars = bars
        self.category = category
        self.act = act
        self.loop = loop
        self.intro_bars = intro_bars
        self.ending_bars = ending_bars
        self.tail_s = tail_s
        self.space = space
        self.tags = set(tags)
        self.lean = lean
        self.title = title
        self.notes = notes
        self.tracks: List[Track] = []
        self.stems: Dict[str, dict] = {}
        self.combos: Optional[List[Tuple[str, ...]]] = None
        self.default_combo: Optional[Tuple[str, ...]] = None
        self.sections: Dict[str, Tuple[int, int, List[str]]] = {}
        # loop-body bars (1-based, bar n = after the n-th loop bar) after which the ending may be
        # queued; one ending file is rendered per entry ('end' for the last bar, 'end_after<n>'
        # otherwise), each with that bar's own context ringing into it.  None = last bar only.
        self.ending_after: Optional[List[int]] = None
        self.sync_offset_qn = 0.0
        self.quantise = 'beat'

    # ------------------------------------------------------------ time
    def at(self, bar, beat=0.0):
        """qn position of `bar` (1-based) plus `beat` beats (in beat units)."""
        return float((bar - 1) * self.bar_qn) + float(beat) * float(self.beat_qn)

    def bars_qn(self, nbars):
        return float(nbars * self.bar_qn)

    def beats_qn(self, nbeats):
        return float(nbeats * self.beat_qn)

    def qn_to_s(self, qn):
        return float(qn) * 60.0 / float(self.bpm_q)

    def qn_to_samples(self, qn):
        return qn * 60.0 * SR / float(self.bpm_q)

    def warp(self, qn):
        """Inner-bar lean: move beat positions inside a bar, keeping bar lines."""
        if not self.lean:
            return qn
        bq = float(self.bar_qn)
        b = math.floor(qn / bq + 1e-9)
        x = (qn - b * bq) / bq          # 0..1 position in bar
        k = len(self.lean)
        edges = [0.0]
        for w in self.lean:
            edges.append(edges[-1] + w)
        tot = edges[-1]
        edges = [e / tot for e in edges]
        i = min(int(x * k), k - 1)
        f = x * k - i
        return (b + edges[i] + f * (edges[i + 1] - edges[i])) * bq

    @property
    def length_qn(self):
        return self.bars_qn(self.bars)

    @property
    def length_samples(self):
        return self.bars * self.bar_samples

    # ------------------------------------------------------------ structure
    def track(self, name, inst, art='sus', stem='L0', **kw):
        t = Track(name, inst, art, stem, cue=self, **kw)
        self.tracks.append(t)
        self.stems.setdefault(stem, {'role': stem})
        return t

    def stem(self, name, role='', default=True, condition=''):
        self.stems[name] = {'role': role, 'default': default, 'condition': condition}

    def allow(self, combos, default=None):
        """Stem combinations the director may play (for headroom checks)."""
        self.combos = [tuple(c) for c in combos]
        self.default_combo = tuple(default) if default else self.combos[-1]

    def section(self, name, start_bar, nbars, successors=()):
        self.sections[name] = (start_bar, nbars, list(successors))

    def all_notes(self):
        for t in self.tracks:
            for nt in t.notes:
                yield t, nt


# ------------------------------------------------------------------ ABC
KEY_SIGS = {
    # major-key accidental counts (positive sharps)
    'C': 0, 'G': 1, 'D': 2, 'A': 3, 'E': 4, 'B': 5, 'F#': 6, 'C#': 7,
    'F': -1, 'Bb': -2, 'Eb': -3, 'Ab': -4, 'Db': -5, 'Gb': -6, 'Cb': -7,
}
MODE_SHIFT = {'maj': 0, 'ion': 0, 'min': -3, 'm': -3, 'aeo': -3, 'dor': -2, 'phr': -4, 'lyd': 1, 'mix': -1, 'loc': -5}
SHARP_ORDER = 'FCGDAEB'
FLAT_ORDER = 'BEADGCF'


def key_accidentals(key):
    """ABC K: field -> {letter: semitone offset}."""
    key = key.strip()
    m = re.match(r'^([A-G][#b]?)\s*([A-Za-z]*)', key)
    if not m:
        return {}
    tonic, mode = m.group(1), m.group(2).lower()[:3]
    mode = mode if mode in MODE_SHIFT else ('m' if mode == 'm' else 'maj')
    if mode == '':
        mode = 'maj'
    # find count of the relative major
    names = list(KEY_SIGS.keys())
    # semitone of tonic
    tsemi = P.name_to_midi(tonic + '4') % 12
    shift = {'maj': 0, 'ion': 0, 'min': 9, 'm': 9, 'aeo': 9, 'dor': 2, 'phr': 4, 'lyd': 5, 'mix': 7, 'loc': 11}[mode]
    major_semi = (tsemi - shift) % 12
    best = None
    for nme, cnt in KEY_SIGS.items():
        if P.name_to_midi(nme + '4') % 12 == major_semi:
            if best is None or abs(cnt) < abs(best):
                best = cnt
    acc = {}
    if best and best > 0:
        for c in SHARP_ORDER[:best]:
            acc[c] = 1
    elif best and best < 0:
        for c in FLAT_ORDER[:-best]:
            acc[c] = -1
    return acc


NOTE_RX = re.compile(r"(\^\^|\^|__|_|=)?([A-Ga-gz])([,']*)(\d*/*\d*)(-?)")


def parse_abc(text, unit=None, key=None, meter=None):
    """Parse an ABC tune or fragment into Notes (start/dur in qn).

    Supports headers L: K: M: (and X/T/Q ignored), notes with accidentals,
    octave marks, lengths (2, /2, 3/2, /), rests z, ties (-), slurs ( ),
    bar lines (accidentals reset at bars), chord symbols in "quotes" and
    decorations !...! (!>! = accent, !fermata! = x1.5), %-comments, and
    V: voices (only the first voice is read unless voice= given)."""
    L = Fraction(unit) if unit else Fraction(1, 8)
    acc_key = key_accidentals(key) if key else {}
    lines = []
    for raw in text.splitlines():
        line = raw.split('%')[0].rstrip()
        if not line.strip():
            continue
        m = re.match(r'^([A-Za-z]):\s*(.*)$', line.strip())
        if m and m.group(1) in 'XTMLKQVCRNPSWwZ' and len(line.strip()) > 1 and line.strip()[1] == ':':
            f, v = m.group(1), m.group(2)
            if f == 'L':
                L = Fraction(v.strip())
            elif f == 'K':
                acc_key = key_accidentals(v)
            continue
        lines.append(line)
    body = ' '.join(lines)
    body = re.sub(r'"[^"]*"', ' ', body)          # chord symbols
    notes = []
    t = Fraction(0)
    bar_acc = {}
    pending_tie = None
    in_slur = False
    accent = 0.0
    fermata = False
    i = 0
    tuplet = None  # (n, remaining)
    while i < len(body):
        c = body[i]
        if c == '!':
            j = body.find('!', i + 1)
            dec = body[i + 1:j]
            if dec in ('>', 'accent'):
                accent = 20.0
            elif dec == 'fermata':
                fermata = True
            i = j + 1
            continue
        if c in '|:]':
            bar_acc = {}
            i += 1
            continue
        if c == '(':
            if i + 1 < len(body) and body[i + 1].isdigit():
                tuplet = [int(body[i + 1]), int(body[i + 1])]
                i += 2
                continue
            in_slur = True
            if notes:
                pass
            i += 1
            continue
        if c == ')':
            in_slur = False
            if notes:
                notes[-1].slur = False
            i += 1
            continue
        m = NOTE_RX.match(body, i)
        if m and m.group(2):
            accs, letter, octs, length, tie = m.groups()
            ln = Fraction(1)
            if length:
                if '/' in length:
                    num, _, den = length.partition('/')
                    slashes = length.count('/')
                    num = Fraction(int(num)) if num else Fraction(1)
                    den_digits = re.sub('/', '', den)
                    if den_digits:
                        ln = num / int(den_digits)
                    else:
                        ln = num / (2 ** slashes)
                else:
                    ln = Fraction(int(length))
            dur = ln * L * 4      # in quarter notes
            if tuplet:
                n_ = tuplet[0]
                q = {2: 3, 3: 2, 4: 3, 5: 2, 6: 2, 7: 2}.get(n_, 2)
                dur = dur * q / n_
                tuplet[1] -= 1
                if tuplet[1] <= 0:
                    tuplet = None
            if fermata:
                dur = dur * Fraction(3, 2)
                fermata = False
            if letter == 'z':
                t += dur
                pending_tie = None
                i = m.end()
                continue
            base = letter.upper()
            octave = 4 if letter.isupper() else 5
            octave += octs.count("'") - octs.count(',')
            semi = P.name_to_midi(base + str(octave))
            if accs:
                a = {'^': 1, '^^': 2, '_': -1, '__': -2, '=': 0}[accs]
                bar_acc[(base, octave)] = a
            a = bar_acc.get((base, octave), acc_key.get(base, 0))
            p = semi + a
            if pending_tie is not None and pending_tie.pitch == p:
                pending_tie.dur += float(dur)
                nt = pending_tie
            else:
                nt = Note(p, float(t), float(dur), accent=accent)
                notes.append(nt)
                if in_slur and len(notes) >= 2:
                    pass
            if in_slur:
                nt.slur = True
            accent = 0.0
            pending_tie = nt if tie else None
            t += dur
            i = m.end()
            continue
        i += 1
    # a slur flag on the last note of a slur group means 'legato into next';
    # the closing ')' cleared it for the final note
    return notes


# ------------------------------------------------------------------ MIDI export
def export_midi(cue: Cue, path_prefix, ppq=480):
    """One SMF per track (type 1, tempo + notes + CC1 dynamics), for inspection."""
    import mido
    import os
    os.makedirs(os.path.dirname(path_prefix), exist_ok=True)
    tempo = mido.bpm2tempo(float(cue.bpm_q))
    paths = []
    for tr in cue.tracks:
        mid = mido.MidiFile(type=1, ticks_per_beat=ppq)
        meta = mido.MidiTrack()
        meta.append(mido.MetaMessage('set_tempo', tempo=tempo, time=0))
        meta.append(mido.MetaMessage('time_signature', numerator=cue.num, denominator=cue.den, time=0))
        meta.append(mido.MetaMessage('track_name', name=f'{cue.id}:{tr.name}', time=0))
        mid.tracks.append(meta)
        mt = mido.MidiTrack()
        evs = []
        pts = sorted(tr.dyn_points)

        def curve(q):
            if not pts:
                return 75.0
            return float(np.interp(q, [p[0] for p in pts], [p[1] for p in pts]))
        for nt in tr.notes:
            on = int(round(cue.warp(nt.start) * ppq))
            off = int(round(cue.warp(nt.start + nt.dur) * ppq))
            # velocity = the dynamic the renderer plays at the onset (note override or the
            # track curve) plus half the accent, as in perform.render_track
            base = nt.dyn if nt.dyn is not None else curve(nt.start)
            v = int(max(1, min(127, round(base + 0.5 * nt.accent))))
            evs.append((on, 1, mido.Message('note_on', note=max(0, min(127, nt.pitch)), velocity=v)))
            evs.append((max(on + 1, off), 0, mido.Message('note_off', note=max(0, min(127, nt.pitch)), velocity=0)))
        # CC1: the dynamics curve sampled every eighth note (sent when it changes)
        if pts:
            last_v = None
            q = pts[0][0]
            while q <= pts[-1][0] + 1e-9:
                v = int(max(0, min(127, round(curve(q)))))
                if v != last_v:
                    evs.append((int(round(q * ppq)), 0, mido.Message('control_change', control=1, value=v)))
                    last_v = v
                q += 0.5
        evs.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for t, _, msg in evs:
            mt.append(msg.copy(time=t - last))
            last = t
        mid.tracks.append(mt)
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', tr.name)
        p = f'{path_prefix}_{safe}.mid'
        mid.save(p)
        paths.append(p)
    return paths
