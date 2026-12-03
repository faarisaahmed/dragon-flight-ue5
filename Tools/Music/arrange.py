"""Arranging helpers for tune-led cues: chord symbols, voice-led voicings, bass lines and
accompaniment figures written from a chord chart.

    ch = chart('D | F#m | Bm | A', bar=3, cue=c)     # [(start_qn, dur_qn, 'D'), ...]
    v = Voicer('A3', 'A4', 3)
    for s, d, sym in ch:
        pad.note(v(sym), s, d)

Chord symbols: root (A-G, # or b), quality '', 'm', '5', 'sus2', 'sus4', 'dim', '+', optional '7',
'maj7', 'add9', '6', and an optional slash bass ('G/B').  A bar in a chart may hold several chords
separated by spaces ('Em A'): they share the bar equally, or give lengths in beats with ':'
('Em:2 A:1').
"""
import itertools
import re

import pitch as P

PCS = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
QUAL = {'': (0, 4, 7), 'm': (0, 3, 7), '5': (0, 7), 'sus2': (0, 2, 7), 'sus4': (0, 5, 7), 'dim': (0, 3, 6),
        '+': (0, 4, 8)}
EXT = {'7': 10, 'maj7': 11, 'add9': 2, '6': 9, '9': 2}


def m(p):
    return p if isinstance(p, int) else P.name_to_midi(p)


def _pc(s):
    v = PCS[s[0]]
    for ch in s[1:]:
        v += 1 if ch == '#' else -1
    return v % 12


def parse(sym):
    """'F#m7/C#' -> (root_pc, [chord pcs in order root, third, fifth, ext], bass_pc)."""
    mm = re.match(r'^([A-G][#b]?)(m(?!aj)|5|sus2|sus4|dim|\+)?(maj7|7|add9|6|9)?(?:/([A-G][#b]?))?$', sym)
    if not mm:
        raise ValueError(f'bad chord symbol {sym!r}')
    root = _pc(mm.group(1))
    q = QUAL[mm.group(2) or '']
    pcs = [(root + i) % 12 for i in q]
    if mm.group(3):
        pcs.append((root + EXT[mm.group(3)]) % 12)
    bass = _pc(mm.group(4)) if mm.group(4) else root
    return root, pcs, bass


def transpose_sym(sym, semis):
    names = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']

    def tr(s):
        return names[(_pc(s) + semis) % 12]
    mm = re.match(r'^([A-G][#b]?)(.*?)(?:/([A-G][#b]?))?$', sym)
    out = tr(mm.group(1)) + mm.group(2)
    if mm.group(3):
        out += '/' + tr(mm.group(3))
    return out


def chart(text, bar, cue, transpose=0):
    """'D | F#m | Em A | D' starting at `bar` -> [(start_qn, dur_qn, sym)]."""
    out = []
    bq = cue.bars_qn(1)
    beat = float(cue.beat_qn)
    for i, cell in enumerate([c.strip() for c in text.split('|') if c.strip()]):
        items = cell.split()
        t0 = cue.at(bar + i)
        if any(':' in x for x in items):
            t = t0
            for x in items:
                sym, _, b = x.partition(':')
                d = float(b) * beat if b else bq
                out.append((t, d, transpose_sym(sym, transpose) if transpose else sym))
                t += d
        else:
            d = bq / len(items)
            for k, sym in enumerate(items):
                out.append((t0 + k * d, d, transpose_sym(sym, transpose) if transpose else sym))
    return out


class Voicer:
    """Voice-led close/open voicings of n notes inside [lo, hi]: each chord takes the voicing with the
    least total movement from the previous one that holds root, third and (n>=3) fifth, with no
    adjacent upper voices more than an octave apart and no second below `low_limit`."""

    def __init__(self, lo, hi, n=3, low_limit='C3', top=None):
        self.lo, self.hi, self.n = m(lo), m(hi), n
        self.prev = None
        self.low_limit = m(low_limit)
        self.top = m(top) if top is not None else None

    def __call__(self, sym, top=None):
        root, pcs, bass = parse(sym)
        cand = [p for p in range(self.lo, self.hi + 1) if p % 12 in pcs]
        if self.n >= 3:
            needs = [pcs[:3], pcs[:2], pcs[1:2] or pcs[:1]]
        elif self.n == 2:
            needs = [[pcs[1]] if len(pcs) > 2 else pcs[:1], pcs[:1]]   # the third (or the root of a fifth)
        else:
            needs = [pcs[:1]]
        best = None
        for need in needs:                  # fall back to fewer required tones in a narrow range
            best = self._search(cand, need, top)
            if best is not None:
                break
        if best is None:
            raise ValueError(f'no voicing of {sym} in {self.lo}-{self.hi} with {self.n} notes')
        self.prev = best
        return list(best)


    def _search(self, cand, need, top):
        best, bs = None, 1e9
        for combo in itertools.combinations(cand, self.n):
            got = {p % 12 for p in combo}
            if not all(x in got for x in need) or (self.n >= 2 and len(got) < 2):
                continue
            if any(b - a > 12 or (b - a <= 2 and a < self.low_limit) for a, b in zip(combo, combo[1:])):
                continue
            if self.prev:
                sc = sum(abs(a - b) for a, b in zip(combo, self.prev))
            else:
                sc = abs(sum(combo) / len(combo) - (self.lo + self.hi) / 2)
            t = top if top is not None else self.top
            if t is not None:
                sc += 0.7 * abs(combo[-1] - m(t))
            if sc < bs:
                best, bs = combo, sc
        return best


class Bass:
    """Bass note of each chord (the slash bass if given), nearest to the previous inside [lo, hi]."""

    def __init__(self, lo, hi):
        self.lo, self.hi = m(lo), m(hi)
        self.prev = None

    def __call__(self, sym, prefer=None):
        _, _, b = parse(sym)
        cand = [p for p in range(self.lo, self.hi + 1) if p % 12 == b]
        ref = m(prefer) if prefer is not None else (self.prev if self.prev is not None else (self.lo + self.hi) // 2)
        p = min(cand, key=lambda x: abs(x - ref))
        self.prev = p
        return p


def fit_range(track, lo, hi):
    """Move every note of a track by octaves into [lo, hi] (e.g. timpani onto their sampled drums)."""
    lo, hi = m(lo), m(hi)
    for n in track.notes:
        while n.pitch < lo:
            n.pitch += 12
        while n.pitch > hi:
            n.pitch -= 12


def chord_tones(sym, lo, hi):
    _, pcs, _ = parse(sym)
    return [p for p in range(m(lo), m(hi) + 1) if p % 12 in pcs]
