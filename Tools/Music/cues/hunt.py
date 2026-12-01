"""HUNT, "The Tithe": the systemic chase cue (Act I palette) and its four stingers.

MUSIC.md 2.3 (the Tithe), 2.7 (Gestr against the Tithe), 4.6 (hunt stems), 5.4b (call windows).
144 bpm (quarter), 7/8 grouped 2+2+3, bar = 70,000 samples (1.458 s).  Centre C against Gestr's D.

Idea.  The Tithe hunts by method, not by force: a tally.  Every four-bar cycle of the rope
ostinato adds one accent (1, 2, 3, then 4 with the call cell C C Eb F), and the col legno
"rope" above it tightens the same way (2, 6, 10, then 14 sixteenths).  The hunters' horn pitches
C, Eb and F never transpose: the ground moves under them (C, F, Eb, C, G, C, Bb) so the same three
notes keep changing meaning.  Gestr's fiddle (D Dorian, his open strings D-A-E) keeps trying to
rise out of it and is never allowed to finish a phrase.  Nothing marches: two frame drums played
with the hands, wood and rope, horns that mostly breathe.

Stems (MUSIC.md 4.6; the frame drums sit in L2 so that Pin is where "the rhythm enters"):
  L0 bed     basses and divided cellos on the root and fifth, high harmonics; the Rise glide
  L1 pulse   the rope ostinato: basses pizz, cellos col legno, horsehair plucks on the tally accents
  L2 chase   two frame drums; Gestr *Hunted* (Hardanger fiddle, violins); call-motif quotes (violas)
  L3 weight  horns (muted / open), trombones + bass trombone (call motif, Drive form), tuba, timpani
  L4 rope    tightening col legno sixteenths (violas, violins II), crank-ratchet, horsehair scrapes

Stage -> stems:  Tension L0 (director -6 dB) | Shadow L0+L1 | Herd L0+L1+L3 | Pin L0+L1+L2 |
                 Close L0..L4 (director: L4 -6 dB) | Bind L0+L1+L3+L4 (the chase and Gestr choke off).

Readability (MUSIC.md 2.3, 5.4b): no brass sounds on eighths 5-7 of every even bar (call windows);
the score never plays a call in a horn timbre or at call tempo (horns only voice chords and swells;
the call motif is quoted augmented x2 in trombones and violas, never its first "Sighted" bar, whose
augmented length would equal the real 2.5 s call); the alarm pickup keeps C4 clear.
"""
from score import Cue, midi

BPM, METER = 144, '7/8'
E = 0.5            # an eighth, in quarter notes
X = 0.25           # a sixteenth
INTRO, LOOP, END = 1, 84, 4

# ------------------------------------------------------------------ form (loop bars, 1-based)
FORM = [
    # name, first bar, last bar, root, what happens
    ('A  Tally', 1, 16, 'C', 'rope ostinato establishes the additive tally; Gestr tries (9-10, 13), violas answer'),
    ('B  Haul', 17, 24, 'F', 'the ground rises a fourth; trombones take the call motif (Drive); Gestr tries again (21-22)'),
    ('C  Hood', 25, 32, 'Eb', 'the ground sinks to Eb; violas carry the call motif, muted horns, drums go muted'),
    ('D  Chase', 33, 48, 'C', 'first climax: open horns, Gestr with the violins (37-38), an octave up (41-42), cut off (43)'),
    ('E  Breath', 49, 56, 'G', 'the Rise glide C->G in the cellos; heartbeat drums; everything thins, then gathers'),
    ('F  Pursuit', 57, 72, 'C', 'second climax, densest: Gestr in three octaves (61-62, 65-66) choked by the trombones'),
    ('G  Turn', 73, 84, 'C/Bb', 'falling back: Gestr\'s first fifth alone (77-78); Bb (bVII) leads back to C at the seam'),
]
ENDING = ('Ending', 85, 88, 'C', 'the tally run backwards: 4, 3, 2, 1 notes, the pedal fades (Fallback tail)')

ROOT = {}
for _n, a, b, r, _w in FORM:
    for k in range(a, b + 1):
        ROOT[k] = r
for k in range(73, 85):
    ROOT[k] = 'C' if k <= 80 else 'Bb'
for k in range(85, 89):
    ROOT[k] = 'C'
ROOT[0] = 'C'

# bass octave of each root (basses pedal / pizz), and the horsehair octave
BASS = {'C': 'C2', 'F': 'F2', 'Eb': 'Eb2', 'G': 'G1', 'Bb': 'Bb1'}
PIZZ = {'C': 'C2', 'F': 'F2', 'Eb': 'Eb2', 'G': 'G2', 'Bb': 'Bb1'}
HAIR = {'C': 'C3', 'F': 'F2', 'Eb': 'Eb2', 'G': 'G2', 'Bb': 'Bb2'}
# divided cellos: (low voice, high voice)
CELLI = {'C': ('G2', 'C3'), 'F': ('C3', 'F3'), 'Eb': ('Bb2', 'Eb3'), 'G': ('G2', 'G3'), 'Bb': ('F2', 'Bb2')}

# intensity curve (0..1) by loop bar: the dynamic arc of the whole loop
ARC = [(0, .50), (1, .40), (8, .45), (16, .56), (17, .56), (24, .66), (25, .56), (32, .70), (33, .70), (40, .78),
       (41, .86), (44, .90), (46, .80), (48, .52), (49, .30), (54, .36), (56, .62), (57, .76), (64, .86), (65, .93),
       (68, .93), (72, .86), (73, .66), (80, .44), (81, .44), (84, .62), (85, .42), (88, .10)]


def arc(k):
    for (k0, v0), (k1, v1) in zip(ARC, ARC[1:]):
        if k0 <= k <= k1:
            return v0 + (v1 - v0) * (k - k0) / max(1e-9, k1 - k0)
    return ARC[-1][1]


def cyc(k):
    """Position (1..4) of loop bar k in the four-bar tally cycle."""
    return (k - 1) % 4 + 1


def semis(name, d):
    return midi(name) + d


# ------------------------------------------------------------------ Gestr fragments (MUSIC.md X:10), in sixteenths
G1 = [('D4', 2), ('A4', 2), ('E5', 4), ('E5', 2), ('F5', 1), ('E5', 1), ('D5', 2)]            # X:10 bar 1
G2 = [('D4', 2), ('A4', 2), ('E5', 4), ('D5', 1), ('C5', 1), ('B4', 1), ('A4', 1), ('G4', 2)]  # X:10 bar 2
G5 = [('A4', 2), ('E5', 2), ('A5', 4), ('G5', 1), ('E5', 1), ('D5', 1), ('C5', 1), ('A4', 2)]  # Gestr bar 5, diminished

# Tithe call motif, augmented x2, in eighths (None = rest).  The first call ("Sighted", one long C)
# is never quoted: x2 it would last exactly the real call's 2.5 s.
CALL_CONVERGE = [('C', 4), ('Eb', 4)]
CALL_DOWN = [('F', 4), ('Eb', 4), ('C', 6)]
CALL_AWAY = [('C', 6), ('Eb', 2), ('C', 6)]

BRASS = {'hn', 'hn1', 'tbn', 'btbn', 'tba', 'tpt'}


class Hunt:
    def __init__(self):
        self.c = Cue('mus_hunt', bpm=BPM, meter=METER, bars=INTRO + LOOP + END, category='hunt', act=1,
                     intro_bars=INTRO, ending_bars=END, title='The Tithe (hunt)',
                     notes='Adaptive chase, Act I palette. Stems by encounter stage: see module docstring.')

    def t(self, k, e=0.0):
        """qn of loop bar k (0 = the intro pickup bar), plus e eighths."""
        return self.c.at(k + INTRO) + e * E

    def window(self, k):
        """Horn-call window of loop bar k (eighths 4-6 of every even bar), in qn, or None."""
        if k % 2 == 0:
            return self.t(k, 4), self.t(k, 7)
        return None


def build():
    return [hunt_loop(), st_spotted(), st_net_loosed(), st_bound(), st_escaped()]


# ====================================================================== the loop
def hunt_loop():
    H = Hunt()
    c, t = H.c, H.t
    for name, a, b, r, what in FORM + [ENDING]:
        c.section(name.split()[0] if name != 'Ending' else 'End', a + INTRO, b - a + 1)

    # ------------------------------------------------------------ L0 bed
    cbp = c.track('basses (pedal)', 'cb', 'sus', stem='L0')
    vlo = c.track('cellos div. low', 'vc', 'sus', stem='L0', gain_db=-3)
    vhi = c.track('cellos div. high', 'vc', 'sus', stem='L0', gain_db=-3)
    harm = c.track('violins II harmonics', 'vln2', 'harm', stem='L0', gain_db=-4)
    bed_dyn = [(t(k), 22 + 62 * arc(k)) for k in range(0, 89)]
    for tr in (cbp, vlo, vhi):
        tr.dyn(bed_dyn)
    harm.dyn([(t(k), 24 + 30 * arc(k)) for k in range(0, 89)])

    # pedal notes: re-bowed every four bars (or at a root change), a breath before each bow change
    spans = []
    k = 1
    while k <= 88:
        r = ROOT[k]
        j = k
        while j + 1 <= 88 and ROOT[j + 1] == r and (j + 1 - k) < 4 and not (j + 1 in (49, 57, 81, 85)):
            j += 1
        spans.append((k, j, r))
        k = j + 1
    for k0, k1, r in spans:
        dur = t(k1 + 1) - t(k0) - 0.2
        if k0 >= 85:
            continue
        cbp.note(BASS[r], t(k0), dur)
        lo, hi = CELLI[r]
        if k0 == 45:                       # the Rise: upper cellos glide C3 -> G3 (bars 47-48), into the G section
            vlo.note(lo, t(k0), dur)
            vhi.note(hi, t(45), t(47) - t(45) - 0.2)
            continue
        vlo.note(lo, t(k0), dur)
        vhi.note(hi, t(k0), dur)
    vhi.note('C3', t(47), t(49) - t(47), slur=True,
             pitch_curve=[(0.0, 0.0), (c.bars_qn(1.1), 0.0), (c.bars_qn(2.0), 700.0)])
    vhi.notes.sort(key=lambda n: n.start)
    # (the G section's first span note picks the line up legato on a real G3 sample)
    # ending: the pedal fades to nothing under the backwards tally
    cbp.note('C2', t(85), c.bars_qn(4) - 0.2, shape='fade')
    vlo.note('G2', t(85), c.bars_qn(3) - 0.2, shape='fade')
    vhi.note('C3', t(85), c.bars_qn(3.5) - 0.2, shape='fade')
    # high harmonics: only where the ground is strange (Hood, Breath) and in the Turn, under Gestr's fifth
    harm.note('Bb5', t(25), c.bars_qn(4) - 0.2)
    harm.note('Bb5', t(29), c.bars_qn(4) - 0.4)
    harm.note('D6', t(49), c.bars_qn(4) - 0.2)
    harm.note('D6', t(53), c.bars_qn(4) - 0.4)
    harm.note('A5', t(77), c.bars_qn(4) - 0.4, shape='swell')

    # ------------------------------------------------------------ L1 pulse: the rope ostinato
    pz = c.track('basses pizz (rope)', 'cb', 'pizz', stem='L1', humanize_ms=5)
    lg = c.track('cellos col legno (rope)', 'vc', 'legno', stem='L1', humanize_ms=5, gain_db=-2)
    hh = c.track('horsehair plucks (tally)', 'horsehair', 'pluck', stem='L1', humanize_ms=4, gain_db=-6)
    pick_b = c.track('alarm pickup: bass trombone', 'btbn', 'sus', stem='L1')
    pick_t = c.track('alarm pickup: trombones', 'tbn', 'sus', stem='L1', gain_db=-3)

    for k in range(1, 85):
        r = ROOT[k]
        cy = cyc(k)
        base = 30 + 46 * arc(k)
        thin = 49 <= k <= 54            # the Breath: half the ostinato
        pos = [0, 2, 4, 6]
        pitches = [PIZZ[r]] * 4
        if cy == 4:                     # the call cell: root, root, +3, +5 (C C Eb F)
            pitches = [PIZZ[r], PIZZ[r], semis(PIZZ[r], 3), semis(PIZZ[r], 5)]
        for i, (e, p) in enumerate(zip(pos, pitches)):
            if thin and e in (2, 6) and cy != 4:
                continue
            acc = i < cy                # additive accents: 1, 2, 3, 4 per cycle bar
            d = base + (20 if acc else 0)
            dur = 2 * E if e < 6 else E
            pz.note(p, t(k, e), dur + 0.25, dyn=min(118, d))
            lg.note(semis(p, 12), t(k, e), dur, dyn=min(115, d - 6 + (4 if acc else 0)))
            if acc:                     # the horsehair marks each notch of the tally
                hh.note(midi(HAIR[r]) + midi(p) - midi(PIZZ[r]), t(k, e), 0.6, dyn=min(115, d - 4))
        # a ghost on the 3-group in the two climaxes
        if (37 <= k <= 46 or 61 <= k <= 72) and cy in (2, 3):
            lg.note(semis(PIZZ[r], 12), t(k, 5), E, dyn=base - 12)
    # ending: the tally run backwards (4, 3, 2, 1 notes), no accents
    for k, n_ in zip(range(85, 89), (4, 3, 2, 1)):
        d = 30 + 46 * arc(k)
        for e in [0, 2, 4, 6][:n_] if n_ != 2 else [0, 4]:
            pz.note('C2', t(k, e), 2 * E + 0.25, dyn=d)
            lg.note('C3', t(k, e), 2 * E, dyn=d - 8)
    hh.note('C3', t(85), 0.6, dyn=50)
    # alarm pickup (intro bar, loop bar 0): basses haul up into bar 1; low brass swell on C (C4 kept clear),
    # silent from eighth 4 (bar 0 is an even bar: call window)
    for e, d in ((0, 70), (2, 74)):
        pz.note('C2', t(0, e), 2 * E, dyn=d, accent=15)
        lg.note('C3', t(0, e), 2 * E, dyn=d - 6)
    for i in range(6):
        pz.note('C2', t(0, 4) + i * X, X + 0.1, dyn=62 + 7 * i)
        lg.note('C3', t(0, 4) + i * X, X, dyn=56 + 7 * i)
    pick_b.note('C2', t(0), 4 * E - 0.25, dyn=80, shape='fp')
    pick_t.note('G2', t(0), 4 * E - 0.25, dyn=74, shape='fp')

    # ------------------------------------------------------------ L2 chase
    fds = c.track('frame drums (hands)', 'framedrum', 'hit', stem='L2', humanize_ms=6, vel_jitter=2.0, gain_db=21)
    fda = c.track('frame drum accents', 'framedrum', 'hit', stem='L2', humanize_ms=4, vel_jitter=2.0, gain_db=-1)
    fid = c.track('Hardanger fiddle (Gestr hunted)', 'hardanger', 'sus', stem='L2', params={'motifs': ('gestr',)})
    fdd = c.track('Hardanger fiddle (open-string drone)', 'hardanger', 'sus', stem='L2', gain_db=-6)
    v1 = c.track('violins I (Gestr)', 'vln1', 'sus', stem='L2', gain_db=1, params={'motifs': ('gestr',)})
    v2 = c.track('violins II (Gestr)', 'vln2', 'sus', stem='L2', gain_db=-1, params={'motifs': ('gestr',)})
    va = c.track('violas (call motif, augmented)', 'vla', 'sus', stem='L2')

    def fd_soft(k, key, e, d):
        fds.note(key, t(k, e), E, dyn=min(54, d))

    for k in range(1, 85):
        cy = cyc(k)
        s = arc(k)
        lv = 30 + 26 * s                 # soft-layer strokes stay below velocity 55 (layer switch at 64/65)
        if 1 <= k <= 8 or 81 <= k <= 83:
            pattern = 'light'
        elif 25 <= k <= 32:
            pattern = 'hood'
        elif 49 <= k <= 54:
            pattern = 'heart'
        else:
            pattern = 'basic'
        if pattern == 'light':
            fd_soft(k, 36, 0, lv)
            fd_soft(k, 37, 4, lv - 6)
        elif pattern == 'hood':
            fd_soft(k, 37, 0, lv)
            fd_soft(k, 41, 2, lv - 8)
            fd_soft(k, 37, 4, lv - 4)
            fd_soft(k, 41, 6, lv - 10)
        elif pattern == 'heart':
            fd_soft(k, 36, 0, lv)
            fd_soft(k, 37, 1, lv - 10)
        else:
            fd_soft(k, 36, 0, lv)
            fd_soft(k, 42, 2, lv - 2)
            fd_soft(k, 37, 4, lv - 4)
            fd_soft(k, 41, 5, lv - 14)
            fd_soft(k, 42, 6, lv - 6)
        tip = ((9 <= k <= 16 and cy == 4) or (17 <= k <= 24 and cy >= 3) or (33 <= k <= 48 and cy >= 2)
               or (55 <= k <= 56) or (57 <= k <= 72) or k == 84)
        if tip:                          # tipper sixteenths on the 3-group, swelling
            for i in range(6):
                key = 42 if i % 2 == 0 else 41
                fds.note(key, t(k, 4) + i * X, X, dyn=min(54, lv - 16 + 3 * i))
        # accents (hard layer): the head of each tally in the climaxes, never pounding
        if (33 <= k <= 47 or 57 <= k <= 72) and cy == 1:
            fda.note(36, t(k), E, dyn=80 + 10 * (s - 0.7))
        if 57 <= k <= 72 and cy == 3:
            fda.note(40, t(k, 4), E, dyn=80)
    for k, key, d in ((85, 36, 46), (86, 36, 40), (87, 37, 34)):
        fd_soft(k, key, 0, d)

    def frag(tr, k, frag_, shift=0, start16=0, cut=None, dyn=None, orn_last=(), slide_first=False):
        """Place a Gestr fragment (sixteenths) at loop bar k, slurred; cut after `cut` notes."""
        pos = t(k) + start16 * X
        items = frag_[:cut] if cut else frag_
        for i, (p, n16) in enumerate(items):
            last = i == len(items) - 1
            orn = tuple(orn_last) if last else (('slide',) if (i == 0 and slide_first) else ())
            tr.note(semis(p, shift), pos, n16 * X, dyn=dyn, slur=not last, orn=orn)
            pos += n16 * X
        return pos

    fid.dyn([(t(k), 40 + 58 * arc(k)) for k in range(0, 89)])
    fdd.dyn([(t(k), 30 + 50 * arc(k)) for k in range(0, 89)])
    v1.dyn([(t(k), 34 + 62 * arc(k)) for k in range(0, 89)])
    v2.dyn([(t(k), 34 + 60 * arc(k)) for k in range(0, 89)])
    va.dyn([(t(k), 34 + 60 * arc(k)) for k in range(0, 89)])

    # attempt 1 (A, over C): X:10 complete, then once more, choked after its first rise
    frag(fid, 9, G1, slide_first=True)
    fdd.note('A4', t(9, 2), 4 * X)                    # E5 over the open A string
    frag(fid, 10, G2)
    frag(fid, 13, G1, cut=3, orn_last=('cry',))
    # attempt 2 (B, over F): the wing (Gestr bar 5), then jerked late into a fifth that falls away
    frag(fid, 21, G5, slide_first=True)
    frag(fid, 22, [('D5', 2), ('A5', 4)], start16=2, orn_last=('cry',))
    # attempt 3 (D): with the violins, the wing again
    frag(fid, 37, G1, slide_first=True)
    fdd.note('A4', t(37, 2), 4 * X)
    frag(fid, 38, G5)
    frag(v1, 37, G1)
    frag(v1, 38, G5)
    # attempt 4 (D, the first climax): an octave up over the violins, then cut (bar 43), one fifth left (44)
    frag(fid, 41, G1, shift=12)
    frag(fid, 42, G2, shift=12)
    frag(v1, 41, G1)
    frag(v1, 42, G2)
    frag(fid, 44, [('D5', 2), ('A5', 6)], orn_last=('cry',))
    # attempt 5 (F, the second climax): three octaves deep
    frag(fid, 61, G5, shift=12, slide_first=True)
    frag(fid, 62, G2, shift=12)
    frag(v1, 61, G5)
    frag(v1, 62, G2)
    frag(v2, 61, G5, shift=-12)
    frag(v2, 62, G2)
    # attempt 6: the head again, choked on its high E
    frag(fid, 65, G1, shift=12)
    frag(fid, 66, [('D5', 2), ('A5', 2), ('E6', 4)], orn_last=('cry',))
    frag(v1, 65, G1)
    frag(v2, 65, G1)
    frag(v1, 66, [('D4', 2), ('A4', 2), ('E5', 4)])
    frag(v2, 66, [('D4', 2), ('A4', 2), ('E5', 4)])
    # attempt 7: alone, lower, tiring
    frag(fid, 69, G1)
    fdd.note('A4', t(69, 2), 4 * X)
    frag(fid, 70, [('D4', 2), ('A4', 2)])
    # attempt 8 (the Turn): only the first fifth, D then a long A (Gestr never lands on D)
    fid.note('D4', t(77), 4 * X, slur=True, orn=('slide',))
    fid.note('A4', t(77) + 4 * X, c.bars_qn(2) - 4 * X - 0.3, shape='fade')
    fdd.note('D4', t(77) + 4 * X, c.bars_qn(1.5) - 4 * X, shape='fade')   # D4-A4 double stop, both open strings

    # violas: the call motif augmented x2 (Converge / Down / Away), on the C string, fp per note
    def call(tr, k, cells, base_oct=3, shape='fp', cut_last=0.0):
        pos = t(k)
        pc = {'C': 'C', 'Eb': 'Eb', 'F': 'F'}
        for i, (p, n8) in enumerate(cells):
            if p is not None:
                dur = n8 * E - 0.12 - (cut_last if i == len(cells) - 1 else 0.0)
                tr.note(f'{pc[p]}{base_oct}', pos, dur, shape=shape)
            pos += n8 * E
        return pos

    call(va, 11, CALL_CONVERGE)
    call(va, 15, CALL_CONVERGE)
    call(va, 25, CALL_CONVERGE)
    call(va, 27, CALL_DOWN)
    call(va, 29, CALL_AWAY)
    va.note('C3', t(31), c.bars_qn(2) - 0.25, shape='swell')
    call(va, 53, CALL_DOWN)
    call(va, 55, CALL_AWAY)
    call(va, 63, CALL_CONVERGE)
    call(va, 67, CALL_DOWN)
    call(va, 79, CALL_CONVERGE, shape='fade')

    # ------------------------------------------------------------ L3 weight
    hn = c.track('horns a4', 'hn', 'mute', stem='L3', gain_db=-5)
    tb = c.track('trombones a2', 'tbn', 'sus', stem='L3', gain_db=9)
    bt = c.track('bass trombone', 'btbn', 'sus', stem='L3', gain_db=6)
    tu = c.track('tuba', 'tba', 'sus', stem='L3', gain_db=7)
    tp = c.track('timpani', 'timp', 'hit', stem='L3', gain_db=-1)
    for tr, lo, hi in ((hn, 30, 66), (tb, 34, 66), (bt, 30, 62), (tu, 26, 58)):
        tr.dyn([(t(k), lo + hi * arc(k)) for k in range(0, 89)])

    Q = ['C3', 'F3', 'Bb3']            # the Tithe's quartal stack (C-F-Bb-Eb)
    Q4 = Q + ['Eb4']

    def two_bar(k):
        """Length (qn) of a brass note from the top of odd bar k to just before the call window of bar k+1."""
        return t(k + 1, 4) - t(k) - 0.3

    def hchord(k, ps, art='mute', length=None, shape='swell', dyn=None):
        L = length if length is not None else two_bar(k)
        for p in ps:
            hn.note(p, t(k), L, art=art, shape=shape, dyn=dyn)

    def hstab(k, e, ps, d):
        for p in ps:
            hn.note(p, t(k, e), 0.75, art='stac', dyn=d)

    # A: muted horns breathe the quartal stack (never under Gestr's B natural, bars 10/42/62)
    for k in (1, 5, 11, 15):
        hchord(k, Q)
    # B: muted, rising into the Hood
    hchord(23, ['F3', 'Bb3', 'Eb4'])
    # C: muted open fifth on the new ground
    hchord(25, ['Eb3', 'Bb3'])
    hchord(29, ['Eb3', 'Bb3'], shape='fp')
    # D: open horns
    hchord(33, Q4, art='sus', shape='fp')
    for e in (0, 2, 4):
        hstab(35, e, Q, 80 + 3 * e)
    for e in (0, 2):
        hstab(36, e, Q, 88)
    hchord(37, ['C3', 'G3'], art='sus', shape='flat')
    hchord(39, Q4, art='sus', shape='swell')
    hn.note('C3', t(41), 7 * E - 0.2, art='sus')
    hn.note('G3', t(41), 7 * E - 0.2, art='sus')
    for e in (0, 2, 4):
        hstab(43, e, Q4, 94 + 2 * e)
    for p in ('C3', 'F3'):                       # no Bb under the fiddle's A5
        hn.note(p, t(44), 3.5 * E, art='sus', shape='fade')
    hchord(45, Q4, art='sus', shape='fp')
    hchord(47, Q4, art='sus', shape='fade')
    # E: horns silent (the Breath)
    # F: open horns, the second climax
    hchord(57, Q4, art='sus', shape='fp')
    for e in (0, 2, 4):
        hstab(59, e, Q, 88 + 2 * e)
    for e in (0, 2):
        hstab(60, e, Q, 94)
    hn.note('C3', t(61), 7 * E - 0.2, art='sus')
    hn.note('G3', t(61), 7 * E - 0.2, art='sus')
    hchord(63, Q4, art='sus', shape='swell')
    hn.note('C3', t(65), 7 * E - 0.2, art='sus')
    hn.note('G3', t(65), 7 * E - 0.2, art='sus')
    for e in (0, 2):
        hstab(66, e, Q, 96)
    hchord(67, Q4, art='sus', shape='fp')
    hchord(69, ['C3', 'G3'], art='sus', shape='flat')
    hchord(71, Q4, art='sus', shape='swell')
    # G: muted again, thinning; Bb (bVII) swells back toward the seam
    hchord(73, Q)
    hchord(75, Q, shape='fade')
    hchord(79, ['C3', 'G3'], shape='fade')
    hchord(81, ['Bb2', 'F3'])
    hchord(83, ['Bb2', 'F3'], shape='swell')
    hchord(85, ['C3', 'G3'], shape='fade')

    # trombones (a2) + bass trombone at the octave: the call motif, augmented x2 (the Drive form)
    def tcall(k, cells, cut_window=True):
        pos = t(k)
        for p, n8 in cells:
            if p is not None:
                end = pos + n8 * E - 0.15
                for kk in (k, k + 1):
                    w = H.window(kk)
                    if w and pos < w[1] and end > w[0] - 0.25:
                        end = w[0] - 0.25
                if end - pos > 0.2:
                    tb.note(f'{p}3', pos, end - pos, shape='fp')
                    bt.note(f'{p}2', pos, end - pos, shape='fp')
            pos += n8 * E

    tcall(17, CALL_CONVERGE)
    tcall(19, CALL_DOWN)
    tcall(21, [('C', 6), ('Eb', 2), (None, 1), ('C', 2)])
    tb.note('C3', t(23), two_bar(23), shape='swell')
    bt.note('F2', t(23), two_bar(23), shape='swell')
    # C: low fifth on Eb
    for k in (27, 31):
        tb.note('Bb2', t(k), two_bar(k), shape='messa')
        bt.note('Eb2', t(k), two_bar(k), shape='messa')
    # D: trombones hold the root under the horns, then the call at the top of the climax
    for k in (33, 37, 41):
        tb.note('G2', t(k), two_bar(k), shape='messa')
        bt.note('C2', t(k), two_bar(k), shape='messa')
    tcall(45, CALL_DOWN)
    tcall(47, CALL_AWAY)
    # E: one low breath on G, then nothing
    tu.note('G1', t(49), two_bar(49), shape='fade')
    # F
    tcall(57, CALL_CONVERGE)
    tcall(59, CALL_DOWN)
    tcall(67, CALL_AWAY)
    tcall(71, CALL_DOWN)
    # G: the call again, quieter, then Bb
    tcall(73, CALL_CONVERGE)
    tcall(75, CALL_DOWN)
    bt.note('Bb1', t(81), two_bar(81), shape='swell')
    bt.note('Bb1', t(83), two_bar(83), shape='swell')

    # tuba: the floor of the two climaxes, and the Bb approach
    for k in range(33, 48, 2):
        tu.note('C2', t(k), two_bar(k), shape='messa')
    for k in range(57, 72, 2):
        tu.note('C2', t(k), two_bar(k), shape='messa')
    tu.note('F2', t(23), two_bar(23), shape='swell')
    tu.note('Bb1', t(83), two_bar(83), shape='swell')

    # timpani: rolls into the section changes, hits on the tally cell in the climaxes
    def roll(k, p, d0, d1, e0=0, e1=7):
        tp.note(p, t(k, e0), (e1 - e0) * E, art='roll', dyn=d1 - 4, shape='swell')   # swell: d1-22 -> d1

    roll(16, 'C3', 50, 70)
    tp.note('F2', t(17), 2.0, dyn=78)
    roll(32, 'Eb3', 50, 75)
    tp.note('C3', t(33), 2.0, dyn=84)
    for e, p in ((0, 'C3'), (2, 'C3'), (4, 'Eb3'), (6, 'F3')):
        tp.note(p, t(40, e), 1.0, dyn=76 + 2 * e)
    tp.note('C3', t(43), 2.0, dyn=100)
    roll(55, 'G2', 40, 70, 0, 14)
    tp.note('C3', t(57), 2.0, dyn=92)
    for k in (64, 72):
        for e, p in ((0, 'C3'), (2, 'C3'), (4, 'Eb3'), (6, 'F3')):
            tp.note(p, t(k, e), 1.0, dyn=82 + 2 * e)
    roll(84, 'Bb2', 40, 66)
    tp.note('C3', t(1), 2.0, dyn=62)

    # ------------------------------------------------------------ L4 rope
    lv = c.track('violas col legno (tightening)', 'vla', 'legno', stem='L4', humanize_ms=4, gain_db=-9)
    lv2 = c.track('violins II col legno', 'vln2', 'legno', stem='L4', humanize_ms=4, gain_db=-11)
    rt = c.track('crank-ratchet', 'ratchet', 'hit', stem='L4', humanize_ms=3, gain_db=2)
    sc = c.track('horsehair scrapes', 'horsehair', 'scrape', stem='L4', gain_db=-6)
    for k in range(1, 85):
        cy = cyc(k)
        r = ROOT[k]
        s = arc(k)
        if 49 <= k <= 54:                # the Breath: only the crank, slowly
            if k % 2 == 1:
                rt.note(36, t(k), E, dyn=34 + 20 * s)
            continue
        first16 = {1: 12, 2: 8, 3: 4, 4: 0}[cy]       # tightening: 2, 6, 10, 14 sixteenths
        hood = r == 'Eb'
        for i in range(first16, 14):
            pitch = ('Eb4' if hood else 'C4') if i % 2 == 0 else ('Bb3' if hood else 'G3')
            d = 30 + 44 * s + 2.2 * (i - first16)
            lv.note(pitch, t(k) + i * X, X, dyn=min(112, d + (10 if i % 4 == 0 else 0)))
            if (33 <= k <= 48 or 57 <= k <= 72) and cy >= 3:
                lv2.note('C5' if i % 2 == 0 else 'G4', t(k) + i * X, X, dyn=min(108, d - 4))
        if cy in (2, 4):
            rt.note(36, t(k, 6), E, dyn=40 + 30 * s)
        if cy == 4 and (33 <= k <= 48 or 57 <= k <= 72):
            rt.note(37, t(k, 4), 2 * E, dyn=40 + 30 * s, damp=0.12)    # the crank, cut short
        if cy == 1:
            sc.note(HAIR[r] if r != 'C' else 'C3', t(k), 1.0, dyn=40 + 36 * s)
    rt.note(36, t(85, 6), E, dyn=36)

    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L3'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L2', 'L3', 'L4'),
             ('L0', 'L1', 'L3', 'L4')], default=('L0', 'L1', 'L2', 'L3', 'L4'))
    c.stem('L0', role='bed: Tension (-6 dB), every stage')
    c.stem('L1', role='pulse: rope ostinato, Shadow and up')
    c.stem('L2', role='chase: frame drums + Gestr hunted + violas, Pin and Close (drops at Bind)')
    c.stem('L3', role='weight: horns, trombones, tuba, timpani; Herd, Close, Bind')
    c.stem('L4', role='rope: tightening col legno + ratchet; Close (-6 dB), Bind (full)')
    verify(H)
    return c


def verify(H):
    """Score-level rules the generic checker does not know about.  Raises on violation."""
    c = H.c
    errs = []
    for tr in c.tracks:
        if tr.inst not in BRASS or tr.name.startswith('alarm pickup'):
            continue
        for n in tr.notes:
            a, b = n.start, n.start + n.dur
            k0 = int((a - c.at(INTRO + 1)) // float(c.bar_qn)) + 1
            for k in range(max(0, k0 - 1), k0 + 4):
                w = H.window(k)
                if w and a < w[1] and b > w[0] - 0.2:
                    errs.append(f'{tr.name}: {n.pitch} at qn {a:.2f} sounds in the call window of bar {k}')
    # horns never play a line on the call pitches (an imitation of a call): every horn onset is a chord
    hon = {}
    for tr in c.tracks:
        if tr.inst == 'hn':
            for n in tr.notes:
                hon.setdefault(round(n.start, 3), []).append(n.pitch)
    for at_, ps in hon.items():
        if len(ps) < 2:
            errs.append(f'horns: single note {ps} at qn {at_}: horns only voice chords in this cue')
    # no B natural against Bb (cross-relation with Gestr's Dorian sixth)
    bn = [(n.start, n.start + n.dur) for tr in c.tracks for n in tr.notes if n.pitch % 12 == 11]
    for tr in c.tracks:
        for n in tr.notes:
            if n.pitch % 12 == 10 and tr.inst not in ('ratchet', 'framedrum'):
                for a, b in bn:
                    if min(b, n.start + n.dur) - max(a, n.start) > 0.05:
                        errs.append(f'{tr.name}: Bb at qn {n.start:.2f} against a B natural')
                        break
    if errs:
        raise ValueError('mus_hunt score rules:\n  ' + '\n  '.join(errs[:20]))


# ====================================================================== stingers
def _st(id_, bars, title):
    c = Cue(id_, bpm=BPM, meter=METER, bars=bars, category='stinger', act=1, loop=False, title=title)
    return c


def st_spotted():
    """'Sighted': answers the diegetic horn (one long C4) without imitating it.  The low strings
    and horns take a breath in under it on the Tithe's quartal stack (below C4) and stop dead on
    the next downbeat; the rope ticks.  quantise: beat."""
    c = _st('mus_st_spotted', 2, 'Spotted (Sighted horn)')
    e = lambda b, x=0.0: c.at(b) + x * E
    cb = c.track('basses', 'cb', 'sus', stem='L0')
    vc = c.track('cellos', 'vc', 'sus', stem='L0', gain_db=-3)
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    hn = c.track('horns a4', 'hn', 'sus', stem='L1')
    lg = c.track('violas col legno', 'vla', 'legno', stem='L2', humanize_ms=3)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L2', vel_jitter=2.0)
    fs = c.track('frame drum (hands)', 'framedrum', 'hit', stem='L2', vel_jitter=2.0, gain_db=15)
    tp = c.track('timpani', 'timp', 'hit', stem='L2', gain_db=-3)
    cb.note('C2', e(1), 7 * E + 0.1, dyn=72, shape='fp')
    vc.note('G2', e(1), 7 * E + 0.1, dyn=66, shape='fp')
    vc.note('C3', e(1), 7 * E + 0.1, dyn=66, shape='fp')
    for p in ('C3', 'F3', 'Bb3'):
        hn.note(p, e(1, 0.5), 6.5 * E, dyn=70, shape='swell')
    for p in ('C3', 'F3', 'Bb3'):
        hn.note(p, e(2), 0.9, art='stac', dyn=100)
    pz.note('C2', e(2), 1.5, dyn=100)
    for i in range(6):
        lg.note('C4' if i % 2 == 0 else 'G3', e(1, 4) + i * X, X, dyn=46 + 8 * i)
    lg.note('C4', e(2), 0.5, dyn=100)
    fd.note(36, e(1), E, dyn=82)
    fd.note(36, e(2), E, dyn=92)
    for i in range(6):
        fs.note(42 if i % 2 == 0 else 41, e(1, 4) + i * X, X, dyn=30 + 4 * i)
    tp.note('C3', e(2), 2.0, dyn=96)
    c.allow([('L0', 'L1', 'L2')])
    return c


def st_net_loosed():
    """A net is loosed (springald or throw-net): the crank lets go and the net blooms, a quartal
    fan of pizzicati spreading upward, then a thin tremolo cluster hanging in the air."""
    c = _st('mus_st_netloosed', 2, 'Net loosed')
    e = lambda b, x=0.0: c.at(b) + x * E
    rt = c.track('crank-ratchet', 'ratchet', 'hit', stem='L0', gain_db=-4)
    fan_cb = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    fan_vc = c.track('cellos pizz', 'vc', 'pizz', stem='L0')
    fan_va = c.track('violas pizz', 'vla', 'pizz', stem='L0')
    fan_vn = c.track('violins II pizz', 'vln2', 'pizz', stem='L0')
    tr1 = c.track('violins I tremolo', 'vln1', 'trem', stem='L1', gain_db=-4)
    tr2 = c.track('violins II tremolo', 'vln2', 'trem', stem='L1', gain_db=-4)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L1', vel_jitter=2.0)
    rt.note(37, e(1), 0.5, dyn=90, damp=0.08)
    fd.note(40, e(1), E, dyn=84)
    fan = [(fan_cb, 'C2'), (fan_vc, 'F2'), (fan_vc, 'Bb2'), (fan_va, 'Eb3'), (fan_va, 'Ab3'), (fan_vn, 'C4'),
           (fan_vn, 'F4'), (fan_vn, 'Bb4')]
    for i, (tr, p) in enumerate(fan):
        tr.note(p, e(1) + 0.12 + i * X * 0.75, 1.5, dyn=100 - 4 * i)
    for tr, ps in ((tr1, ('F5', 'G5')), (tr2, ('Eb5',))):
        for p in ps:
            tr.note(p, e(1, 3), 7 * E, dyn=72, shape='fp')
    c.allow([('L0', 'L1')])
    return c


def st_bound():
    """Bound ('Down'): one strike, the crank winding faster and faster, then the choke: the call's
    own pitches C-Eb-F as a low cluster (the Hood form, MUSIC.md 2.3) dying away.  No melody."""
    c = _st('mus_st_bound', 3, 'Bound')
    e = lambda b, x=0.0: c.at(b) + x * E
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    lgc = c.track('cellos col legno', 'vc', 'legno', stem='L0')
    lgv = c.track('violas col legno', 'vla', 'legno', stem='L0', humanize_ms=2)
    hn = c.track('horsehair nail', 'horsehair', 'nail', stem='L0', gain_db=-4)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L0', vel_jitter=2.0)
    tp = c.track('timpani', 'timp', 'hit', stem='L0', gain_db=-3)
    rt = c.track('crank-ratchet', 'ratchet', 'hit', stem='L1', humanize_ms=0, gain_db=-6)
    cbs = c.track('basses (cluster)', 'cb', 'sus', stem='L1')
    vcs = c.track('cellos div. (cluster)', 'vc', 'sus', stem='L1', gain_db=-3)
    hm = c.track('horns muted', 'hn', 'mute', stem='L1', gain_db=-4)
    pz.note('C2', e(1), 1.5, dyn=108)
    lgc.note('C3', e(1), 0.5, dyn=106)
    lgv.note('C4', e(1), 0.5, dyn=104)
    hn.note('C3', e(1), 0.5, dyn=96)
    fd.note(36, e(1), E, dyn=92)
    tp.note('C3', e(1), 2.0, dyn=96)
    # the crank accelerates (gaps shrink from an eighth to a 32nd)
    t_ = e(1, 1)
    gap = 0.5
    while t_ < e(2) - 0.05:
        rt.note(36, t_, 0.2, dyn=min(100, 58 + 40 * (t_ - e(1)) / 3.5))
        t_ += gap
        gap = max(0.125, gap * 0.8)
    for i in range(6):
        lgv.note('Eb4' if i % 2 else 'C4', e(1, 4) + i * X, X, dyn=60 + 7 * i)
    # the choke: C2 / Eb2 / F2, sforzando then fading out
    cbs.note('C2', e(2), 11 * E, dyn=88)
    cbs.dyn([(e(2), 88), (e(2) + 0.3, 60), (e(3, 5), 24)])
    for p in ('Eb2', 'F2'):
        vcs.note(p, e(2), 11 * E, dyn=88)
    vcs.dyn([(e(2), 88), (e(2) + 0.3, 58), (e(3, 5), 22)])
    for p in ('C3', 'G3'):
        hm.note(p, e(2), 8 * E, dyn=70, shape='fade')
    c.allow([('L0', 'L1')])
    return c


def st_escaped():
    """Escaped / 'Away': the rope's last C, then the ground rises a whole step from the Tithe's C to
    Gestr's D: an open fifth D-A in the low strings and the fiddle's two open strings, which climb to
    E, his first wing (D-A-E).  Ends on E: he does not land."""
    c = _st('mus_st_escaped', 3, 'Escaped')
    e = lambda b, x=0.0: c.at(b) + x * E
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    lg = c.track('cellos col legno', 'vc', 'legno', stem='L0')
    cb = c.track('basses', 'cb', 'sus', stem='L0')
    vc = c.track('cellos div.', 'vc', 'sus', stem='L0', gain_db=-3)
    fid = c.track('Hardanger fiddle', 'hardanger', 'sus', stem='L1', params={'motifs': ('gestr',)})
    fdd = c.track('Hardanger fiddle (open D)', 'hardanger', 'sus', stem='L1', gain_db=-5)
    hm = c.track('violins I harmonic', 'vln1', 'harm', stem='L1', gain_db=-6)
    pz.note('C2', e(1), 1.5, dyn=70)
    lg.note('C3', e(1), 0.5, dyn=64)
    cb.note('D2', e(1, 3), 15 * E)
    cb.dyn([(e(1, 3), 40), (e(2, 3), 72), (e(3, 6), 30)])
    for p in ('A2', 'D3'):
        vc.note(p, e(1, 3), 15 * E)
    vc.dyn([(e(1, 3), 40), (e(2, 3), 70), (e(3, 6), 28)])
    fdd.note('D4', e(2), 11 * E, dyn=58, shape='fade')
    fid.note('A4', e(2), 4 * E, dyn=62, slur=True, orn=('slide',))
    fid.note('E5', e(2, 4), 9 * E, dyn=70, shape='messa')
    hm.note('A5', e(2, 4), 9 * E, dyn=40, shape='swell')
    c.allow([('L0', 'L1')])
    return c
