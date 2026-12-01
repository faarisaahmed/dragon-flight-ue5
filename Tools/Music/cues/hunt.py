"""HUNT, "The Tithe": the systemic chase cue (Act I palette) and its four stingers.

MUSIC.md 2.3 (the Tithe), 2.7 (Gestr against the Tithe), 4.6 (hunt stems), 5.4b (call windows), 5.5 (stingers).
144 bpm (quarter), 7/8 grouped 2+2+3, bar = 70,000 samples (1.458 s).  Centre C against Gestr's D.

Idea.  The Tithe hunts by method, not by force: a tally.  Every four-bar cycle of the rope ostinato adds
one accent (1, 2, 3, then 4 with the call cell root-root-Eb-F), and the col legno "rope" above it tightens
across each whole section (2 sixteenths creaking at the end of the bar, growing back toward the 3-group's
head and then into the 2-groups, never onto a downbeat).  The call cell always ends on the Tithe's own Eb-F
whole step, whatever the ground (C, F, Eb, G, Bb): only the root moves, so the same notch keeps changing
meaning.  Gestr's fiddle (D Dorian, his open strings D-A-E) keeps trying to rise out of it, never more than
six bars apart, and is never allowed to finish a phrase.  Nothing marches: two frame drums played with the
hands, wood and rope, horns that mostly breathe.

Stems (MUSIC.md 4.6, read literally):
  L0 bed     basses and divided cellos (open fifths) on the root, high violins pp; the Rise glide
  L1 pulse   the rope ostinato (basses pizz, cellos col legno, horsehair), the frame drums by hand
             (3-group strokes and the tipper): Shadow and up all hear the Drive's "frame drum on the 3-group"
  L2 chase   frame-drum accents (hard layer); Gestr *Hunted* (Hardanger fiddle, violins); violas (call motif)
  L3 weight  trombones, bass trombone, tuba only: the call motif augmented (the Drive form, Herd = "Tbn only")
  L4 rope    col legno sixteenths (violins), crank-ratchet, horsehair scrapes, and the horns and timpani,
             which belong only to Close and Bind

Stage -> stems:  Tension L0 (director -6 dB) | Shadow L0+L1 | Herd L0+L1+L3 | Pin L0+L1+L2 |
                 Close L0..L4 (director: L4 -6 dB) | Bind L0+L1+L3+L4 (the chase and Gestr choke off).

Readability (MUSIC.md 2.3, 5.4b): brass and timpani are silent, release and ring included, on eighths 4-6
of every even bar (the call windows): every brass note ends WIN_MARGIN before the window in a shape that is
not climbing (messa, fade, fp_hold), timpani that would ring into a window are damped.  Horns never sound
in the diegetic call octave (C4-G4): they voice Bb2-Eb3-F3-Bb3 (the Tithe's stack, inverted under the call)
and C3-G3 under Gestr.  The call motif is quoted only augmented x2 in trombones and violas.

Sources: every col legno is VSCO spiccato (CC0) with SSO col legno 9 dB under, the bass trombone is VSCO,
the high violins are VSCO sustains; SSO survives only as buried layers, so the cue is tagged no_promo.
"""
from score import Cue, midi

BPM, METER = 144, '7/8'
E = 0.5            # an eighth, in quarter notes
X = 0.25           # a sixteenth
INTRO, LOOP, END = 1, 84, 4
WIN_MARGIN = 0.75  # qn of silence (release room) every brass note leaves before a call window
LOWMID = [('peak', 350, -3.5, 0.8)]   # MUSIC.md 9 low-mid check: L3/L4 brass dip

# ------------------------------------------------------------------ form (loop bars, 1-based)
FORM = [
    # name, first bar, last bar, root, what happens
    ('A  Tally', 1, 16, 'C', 'rope ostinato establishes the additive tally; Gestr glances (5), tries (11-12, 15)'),
    ('B  Haul', 17, 24, 'F', 'the ground rises a fourth; trombones take the call motif (Drive); the wing (21-22)'),
    ('C  Hood', 25, 32, 'Eb', 'the ground sinks to Eb; Gestr hooded, low (27-28); violas carry the call motif'),
    ('D  Chase', 33, 48, 'C', 'first climax, horns lead: Gestr with violins (35-36), an octave up (39-40), cut (43-44)'),
    ('E  Breath', 49, 56, 'G', 'Rise glide into G; heartbeat drums; Gestr airborne, high and slow (51-52)'),
    ('F  Pursuit', 57, 72, 'C', 'second climax, trombones lead and the horns answer late (65); Gestr in three octaves'),
    ('G  Turn', 73, 84, 'C/Bb', 'the tally burns back (73-80); Gestr\'s first fifth alone (77-78), once more over Bb (81)'),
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
# divided cellos, open fifths only (no fourths in the low register): (low voice, high voice)
CELLI = {'C': ('C3', 'G3'), 'F': ('F2', 'C3'), 'Eb': ('Eb2', 'Bb2'), 'G': ('G2', 'D3'), 'Bb': ('Bb2', 'F3')}

# intensity curve (0..1) by loop bar: the dynamic arc of the whole loop (the second climax goes further)
ARC = [(0, .50), (1, .40), (8, .45), (16, .56), (17, .56), (24, .66), (25, .56), (32, .70), (33, .70), (40, .78),
       (41, .84), (44, .88), (46, .78), (48, .52), (49, .30), (54, .36), (56, .62), (57, .74), (64, .88), (65, .96),
       (68, 1.0), (72, .90), (73, .66), (80, .44), (81, .44), (84, .62), (85, .50), (88, .25)]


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


def cell(base):
    """The tally's fourth bar on any ground: root, root, then the Tithe's own Eb-F whole step, taken as the
    nearest Eb at or above the root (so no transposed, foreign pitches: no Gb, Ab, Db)."""
    b = midi(base)
    eb = b + (3 - b) % 12
    return [b, b, eb, eb + 2]


# the rope (L4): how many col legno sixteenths per bar, ramping across whole sections
ROPE_RAMP = [(1, 16, 2, 8), (17, 24, 4, 10), (25, 32, 2, 6), (33, 44, 4, 10), (45, 48, 10, 10),
             (57, 68, 6, 10), (69, 72, 10, 10), (73, 80, 8, 2), (81, 84, 2, 5)]
# fill order: the end of the bar first (the haul into the next downbeat), back through the 3-group,
# then the off-beat creaks of the two 2-groups.  Sixteenths 0, 1, 4, 5 (the 2-group heads) never tick.
ROPE_SLOTS = [13, 12, 11, 10, 9, 8, 7, 3, 6, 2]


def rope_n(k):
    if not 1 <= k <= 84 or 49 <= k <= 56:
        return 0
    for a, b, n0, n1 in ROPE_RAMP:
        if a <= k <= b:
            n = int(round(n0 + (n1 - n0) * (k - a) / max(1, b - a)))
            if cyc(k) == 4 and n1 >= n0:
                n += 1                   # the notch
            return max(0, min(10, n))
    return 0


# ------------------------------------------------------------------ Gestr fragments (MUSIC.md X:10), in sixteenths
# X:10 bar 1 ("D2A2 e4 e2fe d2") with its last note turned to E: Gestr never stands on D at a bar line
G1 = [('D4', 2), ('A4', 2), ('E5', 4), ('E5', 2), ('F5', 1), ('E5', 1), ('D5', 1), ('E5', 1)]
G1_ORN = {2: ('liten',)}                      # an upper grace from F onto the long E (MUSIC.md 2.1)
G2 = [('D4', 2), ('A4', 2), ('E5', 4), ('D5', 1), ('C5', 1), ('B4', 1), ('A4', 1), ('G4', 2)]  # X:10 bar 2
G2_ORN = {2: ('liten',)}
G5 = [('A4', 2), ('E5', 2), ('A5', 4), ('G5', 1), ('E5', 1), ('D5', 1), ('C5', 1), ('A4', 2)]  # Gestr bar 5, diminished
HEAD = [('D4', 2), ('A4', 2), ('E5', 4)]
# the Hooded form (MUSIC.md 2.1): E becomes Eb, low and slow (in eighths)
HOOD = [('D4', 2), ('A4', 2), ('Eb5', 3), ('Eb5', 2), ('D5', 1), ('C5', 1), ('Bb4', 3)]
# the Airborne form: Gestr bars 5-6, slow, high and soft (in eighths)
AIR = [('A4', 2), ('E5', 2), ('A5', 3), ('A5', 2), ('G5', 1), ('E5', 1), ('D5', 1), ('C5', 2)]

# Tithe call motif, augmented x2, in eighths (None = rest).  The first call ("Sighted", one long C)
# is never quoted: x2 it would last exactly the real call's 2.5 s.
CALL_CONVERGE = [('C', 4), ('Eb', 4)]
CALL_DOWN = [('F', 4), ('Eb', 4), ('C', 6)]
CALL_AWAY = [('C', 6), ('Eb', 2), ('C', 6)]

BRASS = {'hn', 'hn1', 'tbn', 'btbn', 'btbn_v', 'tba', 'tpt'}
WINDOW_INSTS = BRASS | {'timp'}
SHAPES_OK = (None, 'messa', 'fade', 'fp_hold', 'flat')   # brass/timpani shapes that do not end on a peak

# horns: the Tithe's stack kept below the diegetic call octave (C4-G4), on sampled roots (VSCO: Bb2, D3, F3, A3)
QH4 = ['Bb2', 'Eb3', 'F3', 'Bb3']
QH3 = ['Eb3', 'F3', 'Bb3']
QM = ['Bb2', 'Eb3', 'F3']          # muted (VSCO mute roots Bb2, Eb3, F3: no stretch)
FIFTH = ['C3', 'G3']               # under Gestr: C-G-D-A-E, all fifths


class Hunt:
    def __init__(self):
        self.c = Cue('mus_hunt', bpm=BPM, meter=METER, bars=INTRO + LOOP + END, category='hunt', act=1,
                     intro_bars=INTRO, ending_bars=END, title='The Tithe (hunt)', tags=('no_promo',),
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
    cbp = c.track('basses (pedal)', 'cb', 'sus', stem='L0', gain_db=2)
    vlo = c.track('cellos div. low', 'vc', 'sus', stem='L0', gain_db=0, params={'eq': [('peak', 320, -2.0, 0.9)]})
    vhi = c.track('cellos div. high', 'vc', 'sus', stem='L0', gain_db=0, params={'eq': [('peak', 320, -2.0, 0.9)]})
    # the "harmonics" colour from VSCO high sustains at pp (MUSIC.md 6.2), not SSO harmonics
    hv = c.track('violins II high (pp, harmonic colour)', 'vln2', 'sus_solo_layer', stem='L0', gain_db=-6,
                 params={'eq': [('lpf', 7500, 0.7)]})
    bed_dyn = [(t(k), 28 + 60 * arc(k)) for k in range(0, 89)]
    for tr in (cbp, vlo, vhi):
        tr.dyn(bed_dyn)
    hv.dyn([(t(k), 18 + 24 * arc(k)) for k in range(0, 89)])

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
        vhi.note(hi, t(k0), dur)
        if k0 == 45:
            continue                       # the Rise (below)
        vlo.note(lo, t(k0), dur)
    # the Rise (bars 45-48): the low cellos hold C3, then glide up to G3 and meet the high cellos in unison,
    # as a chain of slurred notes (C3-D3-Eb3-F3-G3), each bending only from the previous pitch (<= 2 semitones)
    vlo.note('C3', t(45), t(48) - t(45), slur=True)
    gl = 0.625
    prev = midi('C3')
    chain = ['D3', 'Eb3', 'F3', 'G3']
    for i, p in enumerate(chain):
        last = i == len(chain) - 1
        st = t(48) + i * gl
        dur = (t(49) - 0.2 - st) if last else gl
        iv = midi(p) - prev
        curve = [(0.0, -100.0 * iv), (gl, 0.0)] + ([(dur, 0.0)] if last else [])
        vlo.note(p, st, dur, slur=not last, pitch_curve=curve)
        prev = midi(p)
    vlo.notes.sort(key=lambda n: n.start)
    # ending: the pedal fades to nothing under the backwards tally
    cbp.note('C2', t(85), c.bars_qn(4) - 0.2, shape='fade')
    vlo.note('C3', t(85), c.bars_qn(3) - 0.2, shape='fade')
    vhi.note('G3', t(85), c.bars_qn(3.5) - 0.2, shape='fade')
    # high colour: only where the ground is strange (Hood, Breath) and in the Turn, under Gestr's fifth
    hv.note('Bb5', t(25), c.bars_qn(4) - 0.2)
    hv.note('Bb5', t(29), c.bars_qn(4) - 0.4)
    hv.note('D6', t(49), c.bars_qn(4) - 0.2)
    hv.note('D6', t(53), c.bars_qn(4) - 0.4)
    hv.note('A5', t(77), c.bars_qn(4) - 0.4, shape='messa')

    # ------------------------------------------------------------ L1 pulse: the rope ostinato and the hand drums
    pz = c.track('basses pizz (rope)', 'cb', 'pizz', stem='L1', humanize_ms=5)
    lg = c.track('cellos col legno (rope)', 'vc', 'legno_v', stem='L1', humanize_ms=5, gain_db=-2,
                 params={'eq': [('hpf', 110), ('peak', 300, -3.0, 0.9)]})
    hh = c.track('horsehair plucks (tally)', 'horsehair', 'pluck', stem='L1', humanize_ms=4, gain_db=-6)
    pick_b = c.track('alarm pickup: bass trombone', 'btbn_v', 'sus', stem='L1')
    pick_t = c.track('alarm pickup: trombones', 'tbn', 'sus', stem='L1', gain_db=-3)

    for k in range(1, 85):
        r = ROOT[k]
        cy = cyc(k)
        b8 = (k - 1) // 8                # eight-bar variation blocks
        base = 30 + 46 * arc(k)
        thin = 49 <= k <= 54            # the Breath: half the ostinato
        pos = [0, 2, 4, 6]
        pitches = cell(PIZZ[r]) if cy == 4 else [midi(PIZZ[r])] * 4
        hair = cell(HAIR[r]) if cy == 4 else [midi(HAIR[r])] * 4
        if 73 <= k <= 80:               # "Burned": the tally loses one accent per bar (4, 3, 2, 1)
            n_acc = 5 - cy
        else:
            n_acc = cy                  # the tally: 1, 2, 3, 4 accents
        if b8 in (5, 8):                # displaced: the notches counted from the other end of the bar
            accs = set(range(4 - n_acc, 4))
        else:
            accs = set(range(n_acc))
        swap = b8 == 2                  # the Haul: pizz up an octave off the accents, col legno down to the root
        hood = b8 == 3                  # the Hood: pizz only on the accents
        for i, (e, p) in enumerate(zip(pos, pitches)):
            if thin and e in (2, 6) and cy != 4:
                continue
            acc = i in accs
            d = base + ((8 if (e == 4 and (37 <= k <= 46 or 57 <= k <= 72)) else 16) if acc else 0)   # the drum's tipper head takes the 3-group accent in the climaxes
            dur = 2 * E if e < 6 else E
            hitch = b8 in (1, 7) and cy == 4 and e == 6
            if not (hood and not acc):
                pp_ = p + 12 if (swap and not acc) else p
                pz.note(pp_, t(k, e), (X if hitch else dur + 0.25), dyn=min(118, d))
            lgp = p if (swap and p >= midi('C2')) else p + 12
            lg.note(lgp, t(k, e), dur, dyn=min(115, d - 6 + (4 if acc else 0)))
            if acc:                     # the horsehair marks each notch of the tally
                hh.note(hair[i], t(k, e), 0.6, dyn=min(115, d - 4))
            if hitch:                   # a hitch: the root snatched a sixteenth before the downbeat
                pz.note(PIZZ[r], t(k, 6.5), X + 0.2, dyn=min(118, base + 6))
        # a ghost on the 3-group: in the variation blocks and the two climaxes
        if (b8 in (1, 7) or 37 <= k <= 46 or 61 <= k <= 72) and cy in (2, 3) and not thin:
            lg.note(semis(PIZZ[r], 12), t(k, 5), E, dyn=base - 12)
        # a soft horsehair scrape opens every eight-bar block
        if k % 8 == 1 and not thin:
            hh.note(HAIR[r], t(k), 1.0, art='softscrape', dyn=34 + 30 * arc(k))
    # ending: the tally run backwards (4, 3, 2, 1 notes), no accents
    for k, n_ in zip(range(85, 89), (4, 3, 2, 1)):
        d = 30 + 46 * arc(k)
        for e in [0, 2, 4, 6][:n_] if n_ != 2 else [0, 4]:
            pz.note('C2', t(k, e), 2 * E + 0.25, dyn=d)
            lg.note('C3', t(k, e), 2 * E, dyn=d - 8)
    hh.note('C3', t(85), 0.6, dyn=50)
    # alarm pickup (intro bar, loop bar 0): basses haul up into bar 1; low brass on C and G (C4 kept clear),
    # gone well before eighth 4 (bar 0 is an even bar: call window)
    for e, d in ((0, 70), (2, 74)):
        pz.note('C2', t(0, e), 2 * E, dyn=d, accent=15)
        lg.note('C3', t(0, e), 2 * E, dyn=d - 6)
    for i in range(6):
        pz.note('C2', t(0, 4) + i * X, X + 0.1, dyn=62 + 7 * i)
        lg.note('C3', t(0, 4) + i * X, X, dyn=56 + 7 * i)
    pick_b.note('C2', t(0), 4 * E - WIN_MARGIN, dyn=80, shape='fp_hold')
    pick_t.note('G2', t(0), 4 * E - WIN_MARGIN, dyn=74, shape='fp_hold')

    # frame drums (hands), L1: the 3-group stroke and the tipper.  Large drum 36 open / 37 muted, small drum
    # 40 open / 41 muted (all with two round robins); the one-sample key 42 is not used.  Soft layer only
    # (velocity < 55): one track per drum voice so each sits at its own level.
    fdL = c.track('frame drum, large (hands)', 'framedrum', 'hit', stem='L1', humanize_ms=6, vel_jitter=2.0,
                  gain_db=21)
    fd40 = c.track('frame drum, small open (hands)', 'framedrum', 'hit', stem='L1', humanize_ms=6, vel_jitter=2.0,
                   gain_db=26)
    fd41 = c.track('frame drum, small muted (hands, tipper)', 'framedrum', 'hit', stem='L1', humanize_ms=5,
                   vel_jitter=2.0, gain_db=25)
    fda = c.track('frame drum accents', 'framedrum', 'hit', stem='L2', humanize_ms=4, vel_jitter=2.0, gain_db=-1)

    def fd(k, key, e, d, dur=E):
        tr = fdL if key in (36, 37) else (fd40 if key == 40 else fd41)
        tr.note(key, t(k, 0) + e * E, dur, dyn=max(8, min(54, d)))

    for k in range(1, 85):
        cy = cyc(k)
        s = arc(k)
        lv = 30 + 26 * s                 # soft-layer strokes stay below velocity 55 (layer switch at 64/65)
        busy = rope_n(k) >= 10           # the rope fills the bar: no downbeat stroke under it
        if 1 <= k <= 8 or 81 <= k <= 83:
            pattern = 'light'
        elif 25 <= k <= 32:
            pattern = 'hood'
        elif 49 <= k <= 54:
            pattern = 'heart'
        else:
            pattern = 'basic'
        tip = ((9 <= k <= 16 and cy == 4) or (17 <= k <= 24 and cy >= 3) or (33 <= k <= 48 and cy >= 2)
               or (55 <= k <= 56) or (57 <= k <= 72) or k == 84)
        strokes = []
        if pattern == 'light':
            if cy == 1:
                strokes.append((36, 0, lv - 4))
            strokes.append((37, 4, lv - 2))
        elif pattern == 'hood':
            if cy in (1, 3):
                strokes.append((37, 0, lv))
            strokes += [(41, 2, lv - 10), (37, 4, lv - 4), (41, 6, lv - 10)]
        elif pattern == 'heart':
            strokes += [(36, 0, lv), (37, 1, lv - 10)]
        else:
            accent = (33 <= k <= 47 or 57 <= k <= 72) and cy == 1    # the hard-layer accent takes this stroke
            if cy in (1, 3) and not busy and not accent:
                strokes.append((36, 0, lv - 2))
            strokes += [(41, 2, lv - 10), (36, 4, lv), (40, 5, lv - 12), (41, 6, lv - 8)]
        if tip:                          # the tipper replaces the 3-group strokes: no doubled strokes
            strokes = [x for x in strokes if x[1] < 4]
        for key, e, d in strokes:
            fd(k, key, e, d)
        if tip:                          # tipper sixteenths on the 3-group, swelling: head stroke, then 41/40
            for i in range(6):
                key = 36 if i == 0 else (41 if i % 2 else 40)
                fd(k, key, 4 + i * 0.5, lv - (10 if i == 0 else 15 - i), dur=X)
        # accents (hard layer, L2): the head of each tally in the climaxes, never pounding
        if (33 <= k <= 47 or 57 <= k <= 72) and cy == 1 and not busy:
            fda.note(36, t(k), E, dyn=80 + 10 * (s - 0.7))
        if 57 <= k <= 72 and cy == 3:
            fda.note(40, t(k, 4), E, dyn=80)
    for k, key, d in ((85, 36, 46), (86, 36, 40), (87, 37, 34)):
        fd(k, key, 0, d)

    # ------------------------------------------------------------ L2 chase: Gestr hunted, violas
    sym = ['D4', 'E4', 'A4']             # no B4 string here: its halo would ring into the horns' Bb
    fid = c.track('Hardanger fiddle (Gestr hunted)', 'hardanger', 'sus', stem='L2',
                  params={'motifs': ('gestr',), 'sympathetic': sym})
    fdd = c.track('Hardanger fiddle (open-string drone)', 'hardanger', 'sus', stem='L2', gain_db=-6,
                  params={'sympathetic': sym})
    v1 = c.track('violins I (Gestr)', 'vln1', 'sus', stem='L2', gain_db=1, params={'motifs': ('gestr',)})
    v2 = c.track('violins II (Gestr)', 'vln2', 'sus', stem='L2', gain_db=-1, params={'motifs': ('gestr',)})
    va = c.track('violas (call motif, augmented)', 'vla', 'sus', stem='L2')

    def frag(tr, k, items, shift=0, start16=0, cut=None, dyn=None, orn=None, slide_first=False, cry_last=False,
             art=None, unit=X):
        """Place a Gestr fragment at loop bar k (lengths in `unit`), slurred except into a repeated pitch
        (the re-struck note keeps its attack) and into a grace-note (liten) note; cut after `cut` notes."""
        pos = t(k) + start16 * X
        items = items[:cut] if cut else items
        orn = orn or {}
        for i, (p, n_) in enumerate(items):
            last = i == len(items) - 1
            pm = semis(p, shift)
            o = list(orn.get(i, ()))
            if i == 0 and slide_first:
                o.append('slide')
            if last and cry_last:
                o.append('cry')
            o = [f'liten:{pm + 1}' if x == 'liten' else x for x in o]     # E's Dorian upper neighbour is F
            slur = (not last) and semis(items[i + 1][0], shift) != pm and 'liten' not in orn.get(i + 1, ())
            kw = dict(dyn=dyn, slur=slur, orn=tuple(o))
            if art:
                kw['art'] = art
            tr.note(pm, pos, n_ * unit, **kw)
            pos += n_ * unit
        return pos

    def frag_long(tr, k, items, shift=0, min16=4, cut=None):
        """Section doubling of a fragment: only its long notes (no flams against the soloist's sixteenths)."""
        pos = t(k)
        items = items[:cut] if cut else items
        for p, n16 in items:
            if n16 >= min16:
                tr.note(semis(p, shift), pos, n16 * X)
            pos += n16 * X

    fid.dyn([(t(k), 40 + 58 * arc(k)) for k in range(0, 89)])
    fdd.dyn([(t(k), 30 + 50 * arc(k)) for k in range(0, 89)])
    v1.dyn([(t(k), 34 + 62 * arc(k)) for k in range(0, 89)])
    v2.dyn([(t(k), 34 + 60 * arc(k)) for k in range(0, 89)])
    va.dyn([(t(k), 34 + 60 * arc(k)) for k in range(0, 89)])

    # A (over C).  A glance: only the first fifth, late in the bar
    frag(fid, 5, [('D4', 2), ('A4', 4)], start16=8, slide_first=True, cry_last=True, dyn=44)
    # attempt 1: X:10 complete, its second bar over the call cell (bar 12: E then Eb, B over Eb)
    frag(fid, 11, G1, slide_first=True, orn=G1_ORN)
    fdd.note('A4', t(11, 2), 4 * X)                     # E5 over the open A string
    frag(fid, 12, G2, orn=G2_ORN)
    frag(fid, 15, HEAD, cry_last=True)                  # once more, choked after its first rise
    # B (over F): the wing (Gestr bar 5), then jerked late into a fifth that falls away
    frag(fid, 21, G5, slide_first=True)
    frag(fid, 22, [('D5', 2), ('A5', 4)], start16=2, cry_last=True)
    # C (over Eb): hooded, low on the G string, slow: D-A-Eb, falling to Bb
    frag(fid, 27, HOOD, unit=E, art='sulG', slide_first=True, cry_last=True)
    # D (first climax): with the violins (long notes only), then an octave up over them, then cut
    frag(fid, 35, G1, slide_first=True, orn=G1_ORN)
    fdd.note('A4', t(35, 2), 4 * X)
    frag(fid, 36, G5)
    frag_long(v1, 35, G1)
    frag_long(v1, 36, G5)
    frag(fid, 39, G1, shift=12)
    frag(fid, 40, G2, shift=12)
    frag(v1, 39, G1, orn=G1_ORN)
    frag(v1, 40, G2)
    frag(fid, 43, HEAD, shift=12, cry_last=True)        # cut off by the horn stabs
    frag(fid, 44, [('D5', 2), ('A5', 6)], cry_last=True)
    # E (the Breath, over G): airborne, slow, high and soft; a mordent on the G
    frag(fid, 51, AIR, unit=E, dyn=46, orn={4: ('mordent',)})
    # F (second climax): three octaves deep
    frag(fid, 59, G5, shift=12, slide_first=True)
    frag(v1, 59, G5)
    frag(fid, 60, HEAD, shift=12, cry_last=True)
    frag(v1, 60, HEAD)
    frag(fid, 63, G1, shift=12, orn=G1_ORN)
    frag(fid, 64, G2, shift=12)
    frag(v1, 63, G1)
    frag(v1, 64, G2)
    frag_long(v2, 63, G1, shift=-12)
    frag_long(v2, 64, G2, shift=-12)
    frag(fid, 67, G5, shift=12)
    frag(v1, 67, G5)
    frag(v2, 67, G5, shift=-12)
    frag(fid, 68, HEAD, shift=12, cry_last=True)        # choked on its high E
    frag(v1, 68, HEAD)
    frag_long(v2, 68, HEAD, shift=-12)
    # alone, lower, tiring
    frag(fid, 71, HEAD, cry_last=True, dyn=70)
    fdd.note('A4', t(71, 2), 4 * X, dyn=50)
    # G (the Turn): only the first fifth, D then a long A
    fid.note('D4', t(77), 4 * X, slur=True, orn=('slide',))
    fid.note('A4', t(77) + 4 * X, c.bars_qn(2) - 4 * X - 0.3, shape='fade')
    fdd.note('D4', t(77) + 4 * X, c.bars_qn(1.5) - 4 * X, shape='fade')   # D4-A4 double stop, both open strings
    # over Bb, one last try before the seam: the head, its E a tritone over the ground, falling off
    frag(fid, 81, HEAD, start16=6, cry_last=True, dyn=56)

    # violas: the call motif augmented x2 (Converge / Down / Away) on the C string; fp that stays down
    def call(tr, k, cells, base_oct=3, shape='fp_hold'):
        pos = t(k)
        for i, (p, n8) in enumerate(cells):
            if p is not None:
                tr.note(f'{p}{base_oct}', pos, n8 * E - 0.12, shape=shape)
            pos += n8 * E
        return pos

    call(va, 9, CALL_CONVERGE)
    call(va, 13, CALL_DOWN)
    call(va, 25, CALL_CONVERGE)
    call(va, 29, CALL_DOWN)
    va.note('C3', t(31), c.bars_qn(2) - 0.25, shape='messa')
    call(va, 53, CALL_DOWN)
    call(va, 55, CALL_AWAY)
    call(va, 79, CALL_CONVERGE, shape='fade')

    # ------------------------------------------------------------ L3 weight: trombones, bass trombone, tuba
    tb = c.track('trombones a2', 'tbn', 'sus', stem='L3', gain_db=8, params={'eq': LOWMID})
    bt = c.track('bass trombone', 'btbn_v', 'sus', stem='L3', gain_db=6, params={'eq': LOWMID})
    tu = c.track('tuba', 'tba', 'sus', stem='L3', gain_db=6, params={'eq': LOWMID})
    for tr, lo, hi in ((tb, 36, 56), (bt, 32, 54), (tu, 28, 52)):
        tr.dyn([(t(k), lo + hi * arc(k)) for k in range(0, 89)])

    def two_bar(k):
        """Length (qn) of a brass note from the top of odd bar k to WIN_MARGIN before the call window of k+1."""
        return t(k + 1, 4) - t(k) - WIN_MARGIN

    def tcall(k, cells):
        """Trombones (a2) + bass trombone at the octave: the call motif, augmented x2 (the Drive form);
        any note reaching a call window is cut WIN_MARGIN before it."""
        pos = t(k)
        for p, n8 in cells:
            if p is not None:
                end = pos + n8 * E - 0.15
                for kk in (k, k + 1, k + 2):
                    w = H.window(kk)
                    if w and pos < w[1] and end > w[0] - WIN_MARGIN:
                        end = w[0] - WIN_MARGIN
                if end - pos > 0.2:
                    tb.note(f'{p}3', pos, end - pos, shape='fp_hold')
                    bt.note(f'{p}2', pos, end - pos, shape='fp_hold')
            pos += n8 * E

    def hold(k, p_tb, p_bt, shape='messa'):
        tb.note(p_tb, t(k), two_bar(k), shape=shape)
        bt.note(p_bt, t(k), two_bar(k), shape=shape)

    # A: the Drive, quietly (Herd hears trombones from the start)
    tcall(3, CALL_CONVERGE)
    tcall(7, CALL_DOWN)
    # B
    tcall(17, CALL_CONVERGE)
    tcall(19, CALL_DOWN)
    tcall(21, [('C', 6), ('Eb', 2), (None, 1), ('C', 2)])
    hold(23, 'C3', 'F2')
    tu.note('F2', t(23), two_bar(23), shape='messa')
    # C: low fifth on Eb
    for k in (27, 31):
        hold(k, 'Bb2', 'Eb2')
    # D (first climax: the horns lead; trombones hold the root, then the call at its top)
    for k in (33, 35, 37, 39, 41):
        hold(k, 'G2', 'C2')
    tcall(45, CALL_DOWN)
    tcall(47, CALL_AWAY)
    for k in (33, 37, 41, 45):
        tu.note('C2', t(k), two_bar(k), shape='messa')
    # E: one low breath on G, then nothing
    tu.note('G1', t(49), two_bar(49), shape='fade')
    # F (second climax: the trombones lead with the call, every two bars; the horns answer late, from 65)
    tcall(57, CALL_CONVERGE)
    tcall(59, CALL_DOWN)
    tcall(61, CALL_AWAY)
    tcall(63, CALL_CONVERGE)
    hold(65, 'G2', 'C2', shape='fade')      # under the horns' answer: the floor gives way, no low-end pile-up
    tcall(67, CALL_DOWN)
    hold(69, 'G2', 'C2', shape='fade')
    tcall(71, CALL_DOWN)
    for k in (57, 61, 65):
        tu.note('C2', t(k), two_bar(k), shape='messa')
    # G: the call again, quieter, then Bb
    tcall(73, CALL_CONVERGE)
    tcall(75, CALL_DOWN)
    bt.note('Bb1', t(81), two_bar(81), shape='messa')
    bt.note('Bb1', t(83), two_bar(83), shape='messa')
    tu.note('Bb1', t(83), two_bar(83), shape='messa')

    # ------------------------------------------------------------ L4 rope: horns, timpani, col legno, ratchet
    # four solo horns (VSCO only, one player per track); chords of 3-4 notes one horn per pitch,
    # two-note chords a2 (horns 1+3 above, 2+4 below)
    HN = [c.track(f'horn {i + 1}', 'hn1', 'mute', stem='L4', gain_db=0, humanize_ms=6 + i, detune_cents=4,
                  params={'eq': LOWMID}) for i in range(4)]
    HS = [c.track(f'horn {i + 1} (stabs)', 'hn1', 'stac', stem='L4', gain_db=-9, humanize_ms=4 + i,
                  detune_cents=4, params={'eq': LOWMID}) for i in range(4)]
    for tr in HN:
        tr.dyn([(t(k), 30 + 66 * arc(k)) for k in range(0, 89)])

    def voices(ps):
        ps = sorted(ps, key=midi, reverse=True)           # top first
        if len(ps) >= 3:
            order = [0, 2, 1, 3]                           # horn 1 top, horn 3, horn 2, horn 4 bottom
            return [(p, [order[i]]) for i, p in enumerate(ps[:4])]
        return [(ps[0], [0, 2]), (ps[1], [1, 3])]

    def hchord(k, ps, art='mute', length=None, shape='messa', dyn=None, e=0.0):
        L = length if length is not None else two_bar(k) - e * E
        for p, idx in voices(ps):
            for i in idx:
                HN[i].note(p, t(k, e), L, art=art, shape=shape, dyn=dyn)

    def hstab(k, e, ps, d):
        for p, idx in voices(ps):
            for i in idx:
                HS[i].note(p, t(k, e), 0.6, dyn=d)

    # A: muted horns breathe the Tithe's stack (no Bb under Gestr's B natural at bar 12)
    for k in (1, 5, 15):
        hchord(k, QM)
    hchord(11, ['Eb3', 'F3'])
    # B: muted, rising into the Hood
    hchord(23, QM)
    # C: muted open fifth on the new ground, then the stack
    hchord(25, ['Bb2', 'Eb3'])
    hchord(29, QM, shape='fp_hold')
    # D (first climax): open horns lead
    hchord(33, QH4, art='sus', shape='fp_hold')
    for e in (0, 2, 4):
        hstab(35, e, QH3, 76 + 3 * e)
    hstab(36, 0, QH3, 84)
    hstab(36, 1, QH3, 80)
    hchord(37, QH4, art='sus', shape='messa')
    hchord(39, FIFTH, art='sus', shape='messa')       # under Gestr's G1/G2 (B natural at 40): no Bb
    hchord(41, QH4, art='sus', shape='fp_hold')
    for e in (0, 2, 4):
        hstab(43, e, QH4, 90 + 2 * e)
    hchord(44, ['C3', 'F3'], art='sus', shape='fade', length=2.5 * E)
    hchord(45, QH4, art='sus', shape='fp_hold')
    hchord(47, QH4, art='sus', shape='fade')
    # E: horns silent (the Breath)
    # F (second climax): the horns hold back, then answer the trombones' calls from 65
    for e in (0, 2):
        hstab(65, e, QH3, 88)
    hchord(65, QH4, art='sus', shape='fp_hold', e=4)
    hchord(67, QH4, art='sus', shape='messa')
    for e in (0, 2, 4):
        hstab(69, e, QH4, 92 + e)
    hstab(70, 0, QH3, 90)
    hchord(71, FIFTH, art='sus', shape='fade')
    # G: muted again, thinning; Bb (bVII) toward the seam
    hchord(73, QM)
    hchord(75, QM, shape='fade')
    hchord(79, ['Bb2', 'F3'], shape='fade')
    hchord(81, ['Bb2', 'F3'])
    hchord(83, ['Bb2', 'F3'])
    hchord(85, FIFTH, art='sus', shape='fade')

    # timpani: rolls into the section changes (finishing on a damped downbeat hit before the window),
    # hits on the tally cell in odd bars, every hit that could ring into a window damped
    tp = c.track('timpani', 'timp', 'hit', stem='L4', gain_db=-1)

    def roll(k, p, e0, e1, d):
        tp.note(p, t(k, e0), (e1 - e0) * E, art='roll', dyn=d, shape='swell')   # odd bar: no window

    def hit(k, e, p, d, dur=1.0, damp=None):
        tp.note(p, t(k, e), dur, dyn=d, damp=damp)

    def tcell(k, d0):
        for e, p, dmp in ((0, 'C3', 1.2), (2, 'C3', 1.2), (4, 'Eb3', 0.9), (6, 'F3', 0.5)):
            hit(k, e, p, d0 + 2 * e, damp=dmp)

    roll(15, 'C3', 2, 7, 66)
    hit(16, 0, 'C3', 70, dur=0.75, damp=0.4)
    hit(17, 0, 'F2', 78, dur=1.5, damp=0.8)
    roll(31, 'Eb3', 2, 7, 70)
    hit(32, 0, 'Eb3', 74, dur=0.75, damp=0.4)
    hit(33, 0, 'C3', 84, dur=1.5, damp=0.9)
    tcell(39, 76)
    hit(43, 0, 'C3', 92, dur=2.0, damp=0.9)
    roll(55, 'G2', 0, 7, 70)
    hit(56, 0, 'G2', 74, dur=0.75, damp=0.4)
    hit(57, 0, 'C3', 92, dur=1.5, damp=0.9)
    tcell(63, 82)
    hit(65, 0, 'C3', 90, dur=1.5, damp=0.9)
    tcell(71, 80)
    roll(83, 'Bb2', 2, 7, 62)
    hit(84, 0, 'Bb2', 64, dur=0.75, damp=0.4)
    hit(1, 0, 'C3', 62, dur=1.5, damp=1.0)

    # the rope: violins II col legno, an octave above the old viola line (out of the low mids); violins I
    # join on the 3-group in the climaxes
    lv = c.track('violins II col legno (rope)', 'vln2', 'legno_v', stem='L4', humanize_ms=4, gain_db=-4,
                 params={'eq': [('hpf', 250), ('peak', 3200, 2.0, 1.0)]})
    lv1 = c.track('violins I col legno (rope, climaxes)', 'vln1', 'legno_v', stem='L4', humanize_ms=4, gain_db=-7,
                  params={'eq': [('hpf', 300), ('peak', 3200, 2.0, 1.0)]})
    rt = c.track('crank-ratchet', 'ratchet', 'hit', stem='L4', humanize_ms=3, gain_db=2)
    sc = c.track('horsehair scrapes', 'horsehair', 'scrape', stem='L4', gain_db=-6)
    for k in range(1, 85):
        cy = cyc(k)
        r = ROOT[k]
        s = arc(k)
        if 49 <= k <= 54:                # the Breath: only the crank, slowly (odd bars, on the downbeat)
            if k % 2 == 1:
                rt.note(36, t(k), E, dyn=34 + 20 * s)
            continue
        n = rope_n(k)
        hood = r == 'Eb'
        hi, lo = ('Eb5', 'Bb4') if hood else ('C5', 'G4')
        slots = sorted(ROPE_SLOTS[:n])
        climax = (33 <= k <= 48 or 57 <= k <= 72) and cy >= 3
        for rank, i in enumerate(slots):
            d = 32 + 30 * s + 1.5 * rank + (8 if i in (8, 12) else 0)
            lv.note(hi if i % 2 == 0 else lo, t(k) + i * X, X, dyn=min(74, d))
            if climax and i >= 8:
                lv1.note('C6' if i % 2 == 0 else 'G5', t(k) + i * X, X, dyn=min(72, d - 2))
        if cy in (1, 3) and n >= 6:      # the crank on the 3-group tail of odd bars (outside the call windows)
            rt.note(36, t(k, 6), E, dyn=40 + 30 * s)
        if cy == 3 and (33 <= k <= 48 or 57 <= k <= 72):
            rt.note(37, t(k, 4.5), 1.5 * E, dyn=40 + 30 * s, damp=0.12)    # the crank, cut short (off the stroke)
        if k % 8 == 1:
            sc.note(HAIR[r], t(k), 1.0, dyn=40 + 36 * s)
    rt.note(36, t(85, 6), E, dyn=36)

    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L3'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L2', 'L3', 'L4'),
             ('L0', 'L1', 'L3', 'L4')], default=('L0', 'L1', 'L2', 'L3', 'L4'))
    c.stem('L0', role='bed: Tension (-6 dB), every stage')
    c.stem('L1', role='pulse: rope ostinato + hand frame drums (3-group, tipper); Shadow and up')
    c.stem('L2', role='chase: Gestr hunted, violas, frame-drum accents; Pin and Close (drops at Bind)')
    c.stem('L3', role='weight: trombones, bass trombone, tuba (the Drive); Herd, Close, Bind')
    c.stem('L4', role='rope: col legno, ratchet, scrapes, horns, timpani; Close (-6 dB), Bind (full)')
    verify(H)
    return c


def _sounding_end(c, tr, n):
    """Score time (qn) at which a brass/timpani note has finished sounding, release and ring included."""
    art = n.art or tr.art
    if tr.inst == 'timp' and art == 'hit':
        ring_s = (c.qn_to_s(n.dur) + n.damp) if n.damp is not None else 1.6
        return n.start + ring_s * float(c.bpm_q) / 60.0
    return n.start + n.dur + WIN_MARGIN - 1e-6


def verify(H):
    """Score-level rules the generic checker does not know about.  Raises on violation."""
    c = H.c
    errs = []
    t = H.t
    wins = [(k, H.window(k)) for k in range(0, INTRO + LOOP + END) if H.window(k)]
    # 1) call windows: every brass and timpani note anywhere, and everything in L3, is silent in the window
    #    (release / ring included) and never ends on a dynamic peak
    for tr in c.tracks:
        if not (tr.inst in WINDOW_INSTS or tr.stem == 'L3'):
            continue
        for n in tr.notes:
            a, b = n.start, _sounding_end(c, tr, n)
            for k, (w0, w1) in wins:
                if a < w1 and b > w0:
                    errs.append(f'{tr.name}: {n.pitch} at qn {a:.2f} sounds in the call window of bar {k - INTRO}')
            if (n.art or tr.art) != 'roll' and n.shape not in SHAPES_OK:
                errs.append(f'{tr.name}: shape {n.shape!r} at qn {a:.2f} ends on a peak')
    # 2) horns only voice chords (never a line on the call pitches), and stay out of the call octave C4-G4
    hon = {}
    for tr in c.tracks:
        if tr.inst in ('hn', 'hn1'):
            for n in tr.notes:
                hon.setdefault(round(n.start, 3), []).append(n.pitch)
                if midi('C4') <= n.pitch <= midi('G4'):
                    errs.append(f'{tr.name}: {n.pitch} at qn {n.start:.2f} is in the diegetic call octave')
    for at_, ps in hon.items():
        if len(set(ps)) < 2:
            errs.append(f'horns: single pitch {ps} at qn {at_}: horns only voice chords in this cue')
    # 3) no B natural against Bb (cross-relation with Gestr's Dorian sixth)
    bn = [(n.start, n.start + n.dur) for tr in c.tracks for n in tr.notes if n.pitch % 12 == 11]
    for tr in c.tracks:
        for n in tr.notes:
            if n.pitch % 12 == 10 and tr.inst not in ('ratchet', 'framedrum'):
                for a, b in bn:
                    if min(b, n.start + n.dur) - max(a, n.start) > 0.05:
                        errs.append(f'{tr.name}: Bb at qn {n.start:.2f} against a B natural')
                        break
    # 4) the ostinato only uses its roots and the Tithe's Eb-F (no transposed call cells)
    allowed = {0, 3, 5, 7, 10}
    for tr in c.tracks:
        if tr.name.startswith(('basses pizz', 'cellos col legno', 'horsehair plucks')):
            bad = sorted({n.pitch % 12 for n in tr.notes} - allowed)
            if bad:
                errs.append(f'{tr.name}: foreign pitch classes {bad} in the ostinato')
    # 5) Gestr reachable from any stage change: no gap longer than 8 bars (loop wraps)
    bar_qn = float(c.bar_qn)
    gb = sorted({int((n.start - t(1)) // bar_qn) + 1 for tr in c.tracks if tr.inst == 'hardanger'
                 for n in tr.notes if t(1) <= n.start < t(LOOP + 1)})
    gaps = [b2 - b1 - 1 for b1, b2 in zip(gb, gb[1:])] + [gb[0] + LOOP - gb[-1] - 1]
    if max(gaps) > 8:
        errs.append(f'Gestr silent for {max(gaps)} bars in a row (max 8)')
    # 6) frame drums: never the same key twice at once, never the one-sample key 42
    seen = {}
    for tr in c.tracks:
        if tr.inst == 'framedrum':
            for n in tr.notes:
                kkey = (round(n.start, 3), n.pitch)
                if kkey in seen:
                    errs.append(f'frame drum key {n.pitch} doubled at qn {n.start:.2f}')
                seen[kkey] = 1
                if n.pitch == 42:
                    errs.append(f'{tr.name}: key 42 (single sample) at qn {n.start:.2f}')
    # 7) L4 rope never ticks on a 2-group head (no "16ths + downbeat" grid)
    for tr in c.tracks:
        if tr.inst in ('vln1', 'vln2') and tr.art == 'legno_v':
            for n in tr.notes:
                pos16 = round(((n.start - t(1)) % bar_qn) / X)
                if pos16 in (0, 1, 4, 5) and n.start >= t(1):
                    errs.append(f'{tr.name}: col legno on sixteenth {pos16} at qn {n.start:.2f}')
    if errs:
        raise ValueError('mus_hunt score rules:\n  ' + '\n  '.join(errs[:30]))


# ====================================================================== stingers
def _st(id_, bars, title, tail_s):
    """Stingers are <= 6 s with their tail (MUSIC.md 5.5): tail_s caps the render after the last bar."""
    return Cue(id_, bpm=BPM, meter=METER, bars=bars, category='stinger', act=1, loop=False, title=title,
               tail_s=tail_s, tags=('no_promo',))


def st_spotted():
    """'Sighted': answers the diegetic horn (one long C4) without imitating it or sitting on it.  Low strings
    and trombones breathe in under it on the Tithe's stack (Bb2-F3: no C in the brass, so nothing of the
    brass spectrum lands on C4) and stop dead on the next downbeat; the rope ticks.  quantise: beat."""
    c = _st('mus_st_spotted', 2, 'Spotted (Sighted horn)', 3.0)
    e = lambda b, x=0.0: c.at(b) + x * E
    cb = c.track('basses', 'cb', 'sus', stem='L0')
    vc = c.track('cellos', 'vc', 'sus', stem='L0', gain_db=-3)
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    tb = c.track('trombones a2', 'tbn', 'sus', stem='L1', gain_db=6)
    tbs = c.track('trombones a2 (stab)', 'tbn', 'stac', stem='L1', gain_db=-2)
    lg = c.track('violins II col legno', 'vln2', 'legno_v', stem='L2', humanize_ms=3, gain_db=-2,
                 params={'eq': [('hpf', 250)]})
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L2', vel_jitter=2.0)
    fs = c.track('frame drum (hands)', 'framedrum', 'hit', stem='L2', vel_jitter=2.0, gain_db=28)
    tp = c.track('timpani', 'timp', 'hit', stem='L2', gain_db=-3)
    cb.note('C2', e(1), 7 * E + 0.1, dyn=72, shape='fp_hold')
    vc.note('C3', e(1), 7 * E + 0.1, dyn=66, shape='fp_hold')
    vc.note('G3', e(1), 7 * E + 0.1, dyn=60, shape='fp_hold')
    for p in ('Bb2', 'F3'):
        tb.note(p, e(1, 0.5), 6.5 * E - 0.1, dyn=72, shape='swell')
        tbs.note(p, e(2), 0.5, dyn=100)
    pz.note('C2', e(2), 1.0, dyn=100, damp=0.5)
    for i in range(6):
        lg.note('C5' if i % 2 == 0 else 'G4', e(1, 4) + i * X, X, dyn=40 + 5 * i)
    lg.note('C5', e(2), 0.5, dyn=76)
    fd.note(36, e(1), E, dyn=82)
    fd.note(36, e(2), E, dyn=92, damp=0.8)
    for i in range(6):
        fs.note(41 if i % 2 == 0 else 40, e(1, 4) + i * X, X, dyn=30 + 4 * i)
    tp.note('C3', e(2), 1.0, dyn=96, damp=1.0)
    c.allow([('L0', 'L1', 'L2')])
    return c


def st_net_loosed():
    """A net is loosed (springald or throw-net): the crank lets go and the net blooms, a quartal
    fan of pizzicati spreading upward, then a thin tremolo cluster hanging in the air."""
    c = _st('mus_st_netloosed', 2, 'Net loosed', 3.0)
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
            tr.note(p, e(1, 3), 7 * E, dyn=72, shape='fp_hold')
    c.allow([('L0', 'L1')])
    return c


def st_bound():
    """Bound ('Down'): one strike, the crank winding faster and faster, then the choke: the call's
    own pitches as a low cluster (the Hood form, MUSIC.md 2.3: C-Eb-F) dying away.  No melody.
    The strike is kept moderate so the held cluster, not one transient, sets the level."""
    c = _st('mus_st_bound', 3, 'Bound', 1.6)
    e = lambda b, x=0.0: c.at(b) + x * E
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    lgc = c.track('cellos col legno', 'vc', 'legno_v', stem='L0', params={'eq': [('hpf', 110)]})
    lgv = c.track('violas col legno', 'vla', 'legno_v', stem='L0', humanize_ms=2, params={'eq': [('hpf', 200)]})
    hn = c.track('horsehair nail', 'horsehair', 'nail', stem='L0', gain_db=-6)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L0', vel_jitter=2.0)
    tp = c.track('timpani', 'timp', 'hit', stem='L0', gain_db=-6)
    rt = c.track('crank-ratchet', 'ratchet', 'hit', stem='L1', humanize_ms=0, gain_db=-6)
    cbs = c.track('basses (cluster)', 'cb', 'sus', stem='L1', gain_db=9)
    vcs = c.track('cellos div. (cluster)', 'vc', 'sus', stem='L1', gain_db=6)
    hm = [c.track(f'horn {i + 1} muted', 'hn1', 'mute', stem='L1', gain_db=4, humanize_ms=5 + i) for i in range(2)]
    pz.note('C2', e(1), 1.5, dyn=88)
    lgc.note('C3', e(1), 0.5, dyn=80)
    lgv.note('C4', e(1), 0.5, dyn=78)
    hn.note('C3', e(1), 0.5, dyn=80)
    fd.note(36, e(1), E, dyn=74)
    tp.note('C3', e(1), 1.5, dyn=80, damp=1.2)
    # the crank accelerates (gaps shrink from an eighth to a 32nd)
    t_ = e(1, 1)
    gap = 0.5
    while t_ < e(2) - 0.05:
        rt.note(36, t_, 0.2, dyn=min(100, 58 + 40 * (t_ - e(1)) / 3.5))
        t_ += gap
        gap = max(0.125, gap * 0.8)
    for i in range(6):
        lgv.note('Eb4' if i % 2 else 'C4', e(1, 4) + i * X, X, dyn=60 + 7 * i)
    # the choke: C2 / Eb2 / F2 in the low strings, Eb3-F3 in two muted horns, sforzando then fading out
    cbs.note('C2', e(2), 11 * E, dyn=96)
    cbs.dyn([(e(2), 96), (e(2) + 0.3, 72), (e(3, 2), 52), (e(3, 6), 20)])
    for p in ('Eb2', 'F2'):
        vcs.note(p, e(2), 11 * E, dyn=96)
    vcs.dyn([(e(2), 96), (e(2) + 0.3, 70), (e(3, 2), 50), (e(3, 6), 18)])
    for h, p in zip(hm, ('F3', 'Eb3')):
        h.note(p, e(2), 8 * E, dyn=80, shape='fade')
    c.allow([('L0', 'L1')])
    return c


def st_escaped():
    """Escaped / 'Away': the rope's last C, then the ground falls a third to A: a bare fifth A-E in the low
    strings and the fiddle's two open strings A-E (Gestr's upper wing).  Ends on the bare A-E: he does not
    land, and the Tithe's Rise answered a step higher (C-G -> D-A, the Released form) stays for Ch X."""
    c = _st('mus_st_escaped', 3, 'Escaped', 1.6)
    e = lambda b, x=0.0: c.at(b) + x * E
    pz = c.track('basses pizz', 'cb', 'pizz', stem='L0')
    lg = c.track('cellos col legno', 'vc', 'legno_v', stem='L0', params={'eq': [('hpf', 110)]})
    cb = c.track('basses', 'cb', 'sus', stem='L0')
    vc = c.track('cellos div.', 'vc', 'sus', stem='L0', gain_db=-3)
    fid = c.track('Hardanger fiddle', 'hardanger', 'sus', stem='L1',
                  params={'motifs': ('gestr',), 'sympathetic': ['D4', 'E4', 'A4']})
    fdd = c.track('Hardanger fiddle (open A)', 'hardanger', 'sus', stem='L1', gain_db=-5,
                  params={'sympathetic': ['D4', 'E4', 'A4']})
    hv = c.track('violins I high (pp)', 'vln1', 'sus_solo_layer', stem='L1', gain_db=-8,
                 params={'eq': [('lpf', 7500, 0.7)]})
    pz.note('C2', e(1), 1.5, dyn=70)
    lg.note('C3', e(1), 0.5, dyn=64)
    cb.note('A1', e(1, 3), 15 * E)
    cb.dyn([(e(1, 3), 40), (e(2, 3), 72), (e(3, 2), 46), (e(3, 6), 22)])
    for p in ('A2', 'E3'):
        vc.note(p, e(1, 3), 15 * E)
    vc.dyn([(e(1, 3), 40), (e(2, 3), 70), (e(3, 2), 44), (e(3, 6), 20)])
    fid.note('A4', e(2), 4 * E - 0.1, dyn=62, orn=('slide',))      # re-bowed: the grace needs an attack
    fid.note('E5', e(2, 4), 9 * E, dyn=70, shape='messa', orn=('liten:77',))
    fdd.note('A4', e(2, 4), 9 * E, dyn=56, shape='fade')       # A4-E5: both open strings
    hv.note('A5', e(2, 4), 9 * E, dyn=36, shape='messa')
    c.allow([('L0', 'L1')])
    return c
