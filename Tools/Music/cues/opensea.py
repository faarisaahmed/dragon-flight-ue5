"""mus_x_sea_day -- "Open Sea, Day" (free roam, Act I palette).

An adaptive exploration bed for open water more than 2 km from land
(MUSIC.md 4.7, family `mus_x_sea`, variant `day`).  72 bpm (dotted
quarter), 6/8, D Dorian.  One bar = 80,000 samples (1.667 s): the slow
rock of the Sea figure (MUSIC.md 2.5).

Loop body: 108 bars = 180.0 s, plus a 4-bar silence-friendly intro and a
4-bar ending with a natural tail.  Three cumulative intensity stems,
aligned to bars:

  L1  bed      -- basses + divided cellos drone (root and fifth), harp
                  "lapping" figures on stacked fifths, lyre strums, ocean
                  drum washes.  Complete on its own.
  L2  fragments -- the Sea figure in cellos, Gestr "wing" fragments and
                  lament phrases on the low wooden flute, violas/violins II
                  sul-tasto halo (pp) carrying the harmony.
  L3  flight   -- Hardanger-style fiddle: airborne fragments (A), a rising
                  sequence of "wings" (B), the full Gestr statement twice
                  (C; the second an octave up, violins I doubling below),
                  afterglow (D); open-string double stops; violin
                  harmonics halo; horns in open fifths; a second harp
                  running the Herring figure at half speed; light frame drum.

Form (loop bars; cue bar = loop bar + 4):
  A   1-24   Slack water   D pedal.  Sea arc colours (D5 Em/D C Am).
  B  25-48   The long swell C - G - Am - C (bVII-I into C).  Call and
                             answer: fiddle (L3) / flute (L2) / cellos.
  C  49-80   Gestr          Statement 1 (49-64), statement 2 an octave up
                             (65-80), cadencing on C so the next bar's D
                             is the arrival.  Gestr never ends on D.
  D  81-108  Wake           D - G - D - C - Am - C; thins to the halo;
                             the C at 105-108 makes the seam a bVII-I.

Rules honoured (checked by check.py): no F# anywhere (no D-F# before
11.07), Gestr tracks never end on D, lyre <= 7 pitch classes and <= 3
strings ringing, fiddle double stops always include an open string (A3 D4
A4 E5; kept in a separate 'fiddle drone' track so the legato line stays
clean), Act I palette (no choir, frame drum light), density <= 4 onsets/s.

Original material only: the motifs are the project's own (MUSIC.md 2.1,
2.5); no existing score is quoted or imitated.
"""
from score import Cue

I0 = 4            # intro bars
LOOP = 108        # loop body bars
END = 4           # ending bars
HDR = 'L:1/8\nK:Ddor\n'


def build():
    c = Cue('mus_x_sea_day', bpm=72, meter='6/8', bars=I0 + LOOP + END, category='explore', act=1,
            intro_bars=I0, ending_bars=END, title='Open Sea, Day', tags={'explore', 'sea', 'day'},
            notes='Free roam, open sea (>2 km from land), Act I day variant.  L1 bed, L2 fragments, '
                  'L3 high-speed flight.')
    c.stem('L1', role='bed: drone, harp and lyre figures, ocean drum', default=True,
           condition='visit start; always on while the cue plays')
    c.stem('L2', role='fragments: Sea figure (cellos), Gestr wings (low flute), string halo', default=True,
           condition='after 8 bars of L1')
    c.stem('L3', role='flight: fiddle Gestr statements, harmonics, horns, harp run, frame drum', default=False,
           condition='high-speed flight (flat out / long dives); drop on glide or hover')

    def lb(b, beat=0.0):
        """qn of loop bar b (1-based); bars <= 0 are intro bars, > LOOP the ending."""
        return c.at(b + I0, beat)

    def bars(n):
        return c.bars_qn(n)

    def put(tr, b, text, nbars=None, **kw):
        """ABC fragment (L:1/8, D Dorian) at loop bar b; checks the bar arithmetic."""
        n0 = len(tr.notes)
        tr.abc(HDR + text, start=lb(b), key='Ddor', **kw)
        if nbars is None:
            nbars = text.count('|') + (0 if text.rstrip().endswith('|') else 1)
        end = max((x.start + x.dur for x in tr.notes[n0:]), default=lb(b))
        assert end <= lb(b) + bars(nbars) + 1e-6, f'{tr.name} @ {b}: fragment longer than {nbars} bars'
        return tr.notes[n0:]

    def first(notes, pitch):
        for x in notes:
            if x.pitch == pitch:
                return x
        raise KeyError(pitch)

    def unslur_before(notes, target):
        """Break the slur into `target` so its ornament (liten) is played."""
        i = notes.index(target)
        if i > 0:
            notes[i - 1].slur = False

    # ================================================================ harmony map
    # bass root per loop bar (cb), fifth above in divided cellos
    BASS = {}

    def span(b0, n, root):
        for b in range(b0, b0 + n):
            BASS[b] = root
    span(1, 24, 'D2')
    span(25, 8, 'C2'); span(33, 8, 'G1'); span(41, 4, 'A1'); span(45, 4, 'C2')
    for base in (49, 65):
        span(base, 4, 'D2'); span(base + 4, 2, 'C2'); span(base + 6, 2, 'A1'); span(base + 8, 2, 'D2')
        span(base + 10, 2, 'F2'); span(base + 12, 2, 'G1'); span(base + 14, 2, 'D2')
    span(79, 2, 'C2')
    span(81, 8, 'D2'); span(89, 4, 'G1'); span(93, 4, 'D2'); span(97, 4, 'C2'); span(101, 4, 'A1'); span(105, 4, 'C2')
    assert sorted(BASS) == list(range(1, LOOP + 1))

    # colour chord per loop bar (what the harps and pads spell above the bass)
    CH = {}

    def ch(b0, n, name):
        for b in range(b0, b0 + n):
            CH[b] = name
    ch(1, 4, 'D'); ch(5, 2, 'Em'); ch(7, 2, 'D')
    ch(9, 1, 'D'); ch(10, 1, 'Em'); ch(11, 1, 'C'); ch(12, 1, 'Am')
    ch(13, 2, 'C'); ch(15, 2, 'Am'); ch(17, 2, 'D'); ch(19, 2, 'Em'); ch(21, 2, 'C'); ch(23, 2, 'Am')
    ch(25, 8, 'C'); ch(33, 8, 'G'); ch(41, 4, 'Am'); ch(45, 4, 'C')
    for base in (49, 65):
        ch(base, 2, 'D'); ch(base + 2, 2, 'Em'); ch(base + 4, 2, 'C'); ch(base + 6, 2, 'Am')
        ch(base + 8, 2, 'D'); ch(base + 10, 2, 'F'); ch(base + 12, 2, 'G'); ch(base + 14, 2, 'D')
    ch(79, 2, 'C')
    ch(81, 8, 'D'); ch(89, 4, 'G'); ch(93, 4, 'D'); ch(97, 4, 'C'); ch(101, 4, 'Am'); ch(105, 4, 'C')
    assert sorted(CH) == list(range(1, LOOP + 1))

    FIFTH = {'D2': 'A2', 'C2': 'G2', 'G1': 'D2', 'A1': 'E2', 'F2': 'C3'}

    # ================================================================ L1: the bed
    # --- basses: the root, pp, long bows (one bow per harmony, <= 4 bars), slurred so
    #     every bow change is a legato re-take; the C at 105-108 slurs across the seam.
    cb = c.track('basses drone', 'cb', 'sus', stem='L1', humanize_ms=6)
    runs = []
    b = 1
    while b <= LOOP:
        r = BASS[b]
        n = 1
        while b + n <= LOOP and BASS[b + n] == r and n < 4:
            n += 1
        runs.append((b, n, r))
        b += n
    for b0, n, r in runs:
        cb.note(r, lb(b0), bars(n), slur=True)
    cb.dyn([(lb(-3), 'pp'), (lb(25), 'pp'), (lb(45), 32), (lb(49), 36), (lb(73), 40), (lb(81), 32),
            (lb(97), 'pp'), (lb(LOOP + 1), 'pp'), (lb(LOOP + 4), 14)])
    # --- divided cellos: the fifth above, bowing staggered by two bars against the basses
    #     inside the long D pedals so the two never change bow together.
    vcd = c.track('cellos drone (div.)', 'vc', 'sus', stem='L1', humanize_ms=6)
    vruns = []
    for b0, n, r in runs:
        vruns.append((b0, n, FIFTH[r]))
    # restagger the A section (1-24) and the start of D (81-88)
    vruns = [v for v in vruns if not (1 <= v[0] <= 24 or 81 <= v[0] <= 88)]
    vruns += [(1, 2, 'A2'), (3, 4, 'A2'), (7, 4, 'A2'), (11, 4, 'A2'), (15, 4, 'A2'), (19, 4, 'A2'), (23, 2, 'A2'),
              (81, 2, 'A2'), (83, 4, 'A2'), (87, 2, 'A2')]
    vruns.sort()
    assert sum(n for _, n, _ in vruns) == LOOP
    for b0, n, p in vruns:
        vcd.note(p, lb(b0), bars(n), slur=True)
    vcd.dyn([(lb(-3), 'pp'), (lb(45), 33), (lb(49), 36), (lb(73), 40), (lb(81), 32), (lb(97), 'pp'),
             (lb(LOOP + 1), 'pp'), (lb(LOOP + 4), 14)])

    # --- harp: lapping figures on stacked fifths, one gesture per two bars at most
    hp = c.track('harp', 'harp', 'pluck', stem='L1', humanize_ms=7)
    HARP = [
        # A: slack water
        (1, 'D,2 A, E3 | z6'), (5, 'E,2 B, E3 | z6'), (7, 'z6 | z3 A,3'), (9, 'D,2 A, E2 A | d6'),
        (13, 'C,2 G, D3 | E6'), (15, 'A,,2 E, B,3 | z6'), (17, 'D,3 A,3 | E6'), (19, 'E,2 B, E2 G | z6'),
        (21, 'C,2 G, E2 G | c6'), (23, 'A,,2 E, A,3 | z3 G,3'),
        # B: the long swell
        (25, 'C,2 G, D3 | E6'), (29, 'C,2 G, E2 G | d6'), (33, 'G,,2 D, A,3 | B,6'), (37, 'G,,2 D, B,2 D | A6'),
        (41, 'A,,2 E, A,3 | E6'), (43, 'A,,2 E, C2 E | G6'), (45, 'C,2 G, D3 | E6'), (47, 'C,2 G, E2 G | A6'),
        # C: under statement 1, one arpeggio per harmony
        (49, 'D,2 A, E3 | z6'), (51, 'E,2 B, E3 | z6'), (53, 'C,2 G, E3 | z6'), (55, 'A,,2 E, B,3 | z6'),
        (57, 'D,2 A, E2 A | z6'), (59, 'F,,2 C, A,3 | z6'), (61, 'G,,2 D, B,3 | z6'), (63, 'D,2 A, E3 | z6'),
        # C: under statement 2, the arpeggio answered an octave up
        (65, 'D,2 A, E2 A | d6'), (67, 'E,2 B, E2 G | G6'), (69, 'C,2 G, E2 G | c6'), (71, 'A,,2 E, C2 E | A6'),
        (73, 'D,2 A, E2 A | e6'), (75, 'F,,2 C, A,2 C | F6'), (77, 'G,,2 D, B,2 D | G6'), (79, 'C,2 G, E2 G | c6'),
        # D: wake
        (81, 'D,2 A, E3 | z6'), (85, 'A,,2 E, B,3 | z6'), (89, 'G,,2 D, A,3 | B,6'), (93, 'D,3 A,3 | A6'),
        (97, 'C,2 G, D3 | E6'), (101, 'A,,2 E, B,3 | z6'), (105, 'C,2 G, D3 | z6'), (107, 'z6 | z3 A,3'),
    ]
    for b0, t in HARP:
        put(hp, b0, t)
    hp.dyn([(lb(-3), 'p'), (lb(24), 'p'), (lb(25), 52), (lb(49), 55), (lb(73), 60), (lb(81), 50),
            (lb(97), 'p'), (lb(LOOP + 4), 'p')])

    # --- lyre: two-string strums in the harp's empty bars (6 pitch classes: D E G A B C)
    ly = c.track('lyre', 'lyre', 'pluck', stem='L1', humanize_ms=5)
    LYRE = [(3, ('A3', 'E4')), (11, ('G3', 'E4')), (27, ('G3', 'D4')), (31, ('C4', 'G4')), (35, ('G3', 'D4')),
            (39, ('D4', 'G4')), (54, ('G3', 'E4')), (56, ('A3', 'E4')), (60, ('C4', 'A4')), (64, ('A3', 'E4')),
            (83, ('A3', 'E4')), (87, ('D4', 'A4')), (91, ('G3', 'D4')), (95, ('A3', 'E4')), (99, ('G3', 'E4')),
            (103, ('A3', 'E4'))]
    for b0, ps in LYRE:
        for k, p in enumerate(ps):          # strummed upward, 18 ms per string
            ly.note(p, lb(b0), 3.0, dyn='p', dt=0.018 * k)

    # --- ocean drum: one long wash every 8 bars, the swell under everything
    od = c.track('ocean drum', 'oceandrum', 'wash', stem='L1', humanize_ms=0)
    for b0 in range(1, LOOP, 8):
        od.note(36, lb(b0), bars(3), dyn=26 if b0 not in (49, 65, 73) else 30)

    # ================================================================ L2: fragments
    # --- cellos: the Sea figure (MUSIC.md 2.5), original speed and in augmentation
    vc = c.track('cellos (Sea)', 'vc', 'sus', stem='L2', humanize_ms=8)
    SEA = [
        (9, 'A,,3 D,3 | E,6 | D,3 C,3 | A,,6'),
        (17, 'A,,6 | D,6 | E,6- | E,6 | D,6 | C,6 | A,,6- | A,,6'),
        (25, 'G,,3 C,3 | D,6 | C,3 A,,3 | G,,6'),                 # on C (lower neighbour A, not B)
        (33, 'D,3 G,3 | A,6 | G,3 E,3 | D,6'),                    # on G (lower neighbour E, not F)
        (41, 'E,3 A,3 | B,6 | A,3 G,3 | E,6'),                    # on A
        (49, 'A,,6 | D,6 | E,6- | E,6 | D,6 | C,6 | A,,6- | A,,6'),   # under statement 1, augmented
        (57, 'A,,6 | D,6 | C,6 | A,,6 | B,,6 | D,6 | E,6- | E,6'),
        (65, 'A,,6 | D,6 | E,6- | E,6 | D,6 | C,6 | A,,6- | A,,6'),
        (73, 'A,,6 | D,6 | C,6 | A,,6 | B,,6 | D,6 | G,,6 | E,6'),
        (81, 'A,,3 D,3 | E,6 | D,3 C,3 | A,,6'),
        (97, 'G,,3 C,3 | D,6 | C,3 A,,3 | G,,6'),
        (101, 'E,3 A,3 | B,6 | A,3 G,3 | E,6'),
    ]
    for b0, t in SEA:
        put(vc, b0, t, slur_all=True)
    # each Sea arc breathes: p, swelling to mp on its second bar, back to p
    vpts = []
    for b0, t in SEA:
        n = t.count('|') + 1
        top = 62 if b0 in (49, 65, 73) else 56
        vpts += [(lb(b0), 'p'), (lb(b0 + max(1, n // 4)), top), (lb(b0 + n) - 0.75, 40)]
    vc.dyn(vpts)

    # --- low wooden flute: Gestr wings and lament falls (enters after 8 bars of the bed)
    fl = c.track('low flute (wings)', 'lowflute', 'sus', stem='L2', params={'motifs': ('gestr',)},
                 humanize_ms=10)
    w1 = put(fl, 13, 'D3 A3 | e6- | e6 | z6', slur_all=True)
    e = first(w1, 76); e.orn = ('liten:79',); unslur_before(w1, e); e.shape = 'messa'
    w2 = put(fl, 21, 'A3 e3 | d6 | c3 A3 | B6', slur_all=True)
    w2[-1].orn = ('cry',)
    w3 = put(fl, 29, 'G3 d3 | e6- | e3 d2 c | A6', slur_all=True)      # echo of the fiddle's wing on C
    w3[-1].orn = ('cry',)
    w4 = put(fl, 37, 'D3 A3 | B6- | B3 A2 G | E6', slur_all=True)      # echo of the wing on G
    w4[-1].orn = ('cry',)
    # statement 2: the flute's plain skeleton under the fiddle (heterophony, MUSIC.md 1.3)
    sk = put(fl, 65, 'D3 A3 | e6- | e6 | d6 | c6 | G6 | A6- | A3 z3 | A3 e3 | a6- | a6 | d3 c3 | B3 G3 | '
                     'E3 F3 | D3 E3- | E6', slur_all=True)
    w5 = put(fl, 85, 'A3 e3 | d6 | c3 A3 | E6', slur_all=True)       # lament fall after the statement
    w5[-1].orn = ('cry',)
    w6 = put(fl, 97, 'G3 d3 | a6- | a3 z3 | z6', slur_all=True)      # a last wing, far and high
    first(w6, 81).orn = ('slide',)
    fl.dyn([(lb(13), 'p'), (lb(14), 58), (lb(16), 'p'), (lb(21), 'p'), (lb(22), 55), (lb(24), 42),
            (lb(29), 'p'), (lb(30), 55), (lb(32), 40), (lb(37), 'p'), (lb(38), 55), (lb(40), 40),
            (lb(65), 'p'), (lb(73), 58), (lb(75), 55), (lb(80), 40),
            (lb(85), 50), (lb(86), 56), (lb(88), 38), (lb(97), 'p'), (lb(98), 52), (lb(100), 36),
            (lb(LOOP + 2), 'p'), (lb(LOOP + 3), 52), (lb(LOOP + 4), 36)])

    # --- string halo: violas and violins II, pp, sul tasto (soft dynamics darken them);
    #     the E4 ninth is the common tone that holds the sea's colours together
    vla = c.track('violas (halo)', 'vla', 'sus', stem='L2', humanize_ms=6)
    VLA = [(1, 4, 'A3'), (5, 2, 'G3'), (7, 2, 'A3'), (9, 1, 'A3'), (10, 2, 'G3'), (12, 1, 'A3'), (13, 2, 'G3'),
           (15, 2, 'A3'), (17, 2, 'A3'), (19, 2, 'G3'), (21, 2, 'G3'), (23, 2, 'A3'),
           (25, 4, 'G3'), (29, 4, 'G3'), (33, 4, 'B3'), (37, 4, 'A3'), (41, 4, 'A3'), (45, 4, 'G3')]
    for base in (49, 65):
        VLA += [(base, 2, 'A3'), (base + 2, 2, 'G3'), (base + 4, 2, 'G3'), (base + 6, 2, 'A3'), (base + 8, 2, 'A3'),
                (base + 10, 2, 'A3'), (base + 12, 2, 'A3')]
        VLA += [(base + 14, 2, 'A3' if base == 49 else 'G3')]
    VLA += [(81, 4, 'A3'), (85, 4, 'A3'), (89, 4, 'B3'), (93, 4, 'A3'), (97, 4, 'G3'), (101, 4, 'A3'), (105, 4, 'G3')]
    VL2 = [(1, 4, 'E4'), (5, 2, 'B3'), (7, 2, 'E4'), (9, 4, 'E4'), (13, 4, 'E4'), (17, 2, 'D4'), (19, 2, 'B3'),
           (21, 2, 'C4'), (23, 2, 'E4'),
           (25, 4, 'C4'), (29, 4, 'D4'), (33, 4, 'D4'), (37, 4, 'D4'), (41, 4, 'E4'), (45, 4, 'E4'),
           (49, 4, 'E4'), (53, 4, 'E4'), (57, 2, 'D4'), (59, 2, 'C4'), (61, 2, 'D4'), (63, 2, 'E4'),
           (65, 4, 'E4'), (69, 4, 'E4'), (73, 2, 'D4'), (75, 2, 'C4'), (77, 2, 'D4'), (79, 2, 'E4'),
           (81, 4, 'E4'), (85, 4, 'E4'), (89, 4, 'D4'), (93, 4, 'E4'), (97, 4, 'E4'), (101, 4, 'E4'), (105, 4, 'E4')]
    v2 = c.track('violins II (halo)', 'vln2', 'sus', stem='L2', humanize_ms=6)
    for tr, lst in ((vla, VLA), (v2, VL2)):
        assert sum(n for _, n, _ in lst) == LOOP, tr.name
        for b0, n, p in lst:
            tr.note(p, lb(b0), bars(n), slur=True)
        tr.dyn([(lb(-1), 26), (lb(1), 'pp'), (lb(25), 33), (lb(49), 36), (lb(73), 42), (lb(81), 33),
                (lb(97), 'pp'), (lb(LOOP + 1), 'pp'), (lb(LOOP + 3), 16)])

    # ================================================================ L3: flight
    fid = c.track('fiddle (Gestr)', 'hardanger', 'sus', stem='L3', humanize_ms=9,
                  params={'motifs': ('gestr',), 'sympathetic': ['D4', 'E4', 'A4', 'B4'], 'sympathetic_db': -13})
    # A: airborne -- Gestr bars 5-6 drawn out high, then a fall and a lift to C6
    a1 = put(fid, 9, 'A3 e3 | a6- | a6 | g3 e3 | a6 | g3 a3 | b6- | b6', slur_all=True)
    first(a1, 81).orn = ('slide',)
    a2 = put(fid, 17, 'a3 e3 | d6 | e3 g3 | b6 | c\'3 b3 | a3 g3 | a6 | a3 z3', slur_all=True)
    # B: the wings open in sequence: on C (G-D-A), on G (D-A-E), on A (E-B-E), then the fall to A4
    b1 = put(fid, 25, 'G3 d3 | a6- | a3 g2 e | g6', slur_all=True)
    b2 = put(fid, 33, 'd3 a3 | e\'6- | e\'3 d\'2 b | d\'6', slur_all=True)
    first(b2, 88).orn = ('liten:89',); unslur_before(b2, first(b2, 88))
    b3 = put(fid, 41, 'e3 b3 | e\'6- | e\'3 d\'2 c\' | b6 | a3 g3 | e6 | d3 c3 | A6', slur_all=True)
    first(b3, 84).orn = ('mordent:86',)
    # C: statement 1 (MUSIC.md 2.1, re-barred into 6/8: each 3/4 bar becomes two bars)
    s1 = put(fid, 49, 'D3 A3 | e6- | e6 | f2 e d3 | c3 B2 A | G6 | A6- | A3 z3 | '
                      'A3 e3 | a6- | a3 g2 e | d3 c3 | B3 A2 G | E3 F3 | D3 E3- | E6', slur_all=True)
    e1 = first(s1, 76); e1.orn = ('liten:77',); unslur_before(s1, e1)
    first(s1, 72).orn = ('mordent:74',)
    first(s1, 81).orn = ('slide',)
    s1[-1].slur = False                 # statement 2 starts with a fresh bow
    # statement 2, an octave up; cadences D-E over C, the E held into the wake
    s2 = put(fid, 65, 'd3 a3 | e\'6- | e\'6 | f\'2 e\' d\'3 | c\'3 b2 a | g6 | a6- | a3 z3 | '
                      'a3 e\'3 | a\'6- | a\'3 g\'2 e\' | d\'3 c\'3 | b3 a2 g | e3 f3 | d3 e3- | e6- | e6- | e3 z3',
             slur_all=True)
    e2 = first(s2, 88); e2.orn = ('liten:89',); unslur_before(s2, e2)
    first(s2, 84).orn = ('mordent:86',)
    first(s2, 93).orn = ('slide',)
    # D: afterglow over G, settling on the open A
    d1 = put(fid, 89, 'B3 d3 | e6 | d3 B3 | A6- | A6- | A3 z3', slur_all=True)
    d1[-1].orn = ('cry',)
    fid.dyn([(lb(9), 'p'), (lb(10), 60), (lb(12), 52), (lb(16), 60), (lb(20), 66), (lb(21), 70), (lb(24), 50),
             (lb(25), 55), (lb(26), 66), (lb(28), 55), (lb(33), 60), (lb(34), 72), (lb(36), 60),
             (lb(41), 64), (lb(42), 76), (lb(45), 64), (lb(48), 52),
             (lb(49), 55), (lb(50), 66), (lb(52), 62), (lb(56), 55), (lb(57), 62), (lb(58), 76), (lb(60), 68),
             (lb(64), 55),
             (lb(65), 64), (lb(66), 78), (lb(68), 72), (lb(72), 66), (lb(73), 76), (lb(74), 92), (lb(76), 80),
             (lb(79), 66), (lb(82), 45),
             (lb(89), 50), (lb(90), 58), (lb(94), 36),
             (lb(LOOP + 1), 48), (lb(LOOP + 4), 30)])

    # open-string drones under the long notes (Hardanger double stops: each one an open string
    # adjacent to the string of the melody note)
    fdr = c.track('fiddle drone (open strings)', 'hardanger', 'sus', stem='L3', humanize_ms=6,
                  params={'sympathetic': ['D4', 'E4', 'A4', 'B4'], 'sympathetic_db': -15})
    for b0, n, p in ((10, 2, 'A4'), (23, 1.5, 'A4'), (26, 1, 'A4'), (34, 1, 'A4'), (42, 1, 'A4'), (50, 2, 'A4'),
                     (55, 1.5, 'D4'), (58, 1, 'A4'), (66, 2, 'A4'), (80, 2.5, 'A4'), (92, 2.5, 'D4')):
        fdr.note(p, lb(b0), bars(n))
    fdr.note('A3', lb(63, 1), bars(1.5))
    fdr.dyn([(lb(1), 40), (lb(65), 46), (lb(80), 40), (lb(LOOP + 4), 30)])

    # violins I: harmonics halo where the fiddle is silent (A5 + E6 sit over every chord of A and D),
    # long-note counter in B, the statement doubled an octave below the fiddle in statement 2
    v1h = c.track('violins I (harmonics)', 'vln1', 'harm', stem='L3', humanize_ms=5)
    for b0 in (1, 5, 89, 93, 97, 101, 105):
        v1h.note(['A5', 'E6'], lb(b0), bars(4), slur=True)
    for b0, n, p in ((49, 4, 'E6'), (53, 4, 'E6'), (57, 2, 'E6'), (59, 2, 'C6'), (61, 4, 'E6')):
        v1h.note(p, lb(b0), bars(n))
    v1h.dyn([(lb(-3), 20), (lb(1), 30), (lb(8), 28), (lb(49), 28), (lb(64), 26), (lb(89), 26), (lb(108), 30),
             (lb(LOOP + 4), 12)])
    v1 = c.track('violins I', 'vln1', 'sus', stem='L3', humanize_ms=8)
    v1.note('G5', lb(29), bars(4), slur=False)
    v1.note('B5', lb(37), bars(4), slur=False)
    put(v1, 65, 'D3 A3 | e6- | e6 | f2 e d3 | c3 B2 A | G6 | A6- | A3 z3 | '
                'A3 e3 | a6- | a3 g2 e | d3 c3 | B3 A2 G | E3 F3 | D3 E3- | E6', slur_all=True)
    v1.dyn([(lb(29), 'pp'), (lb(31), 40), (lb(33), 'pp'), (lb(37), 'pp'), (lb(39), 40), (lb(41), 'pp'),
            (lb(65), 'p'), (lb(66), 55), (lb(72), 52), (lb(74), 70), (lb(76), 60), (lb(80), 42)])

    # horns (a4): open fifths, never a call, never a fanfare; they lean in with the B swell and the
    # statements and leave at the wake
    hn = c.track('horns', 'hn', 'sus', stem='L3', humanize_ms=8)
    HN = [(17, 4, ('D3', 'A3')), (21, 4, ('D3', 'A3')), (25, 4, ('C3', 'G3')), (29, 4, ('C3', 'G3')),
          (33, 4, ('G2', 'D3')), (37, 4, ('G2', 'D3')), (41, 4, ('A2', 'E3')), (45, 4, ('C3', 'G3'))]
    for base in (49, 65):
        HN += [(base, 4, ('D3', 'A3')), (base + 4, 2, ('C3', 'G3')), (base + 6, 2, ('A2', 'E3')),
               (base + 8, 2, ('D3', 'A3')), (base + 10, 2, ('F2', 'C3')), (base + 12, 2, ('G2', 'D3'))]
        HN += [(base + 14, 2, ('A2', 'E3') if base == 49 else ('C3', 'G3'))]
    HN += [(81, 4, ('D3', 'A3'))]
    for b0, n, ps in HN:
        hn.note(list(ps), lb(b0), bars(n) - 0.25)      # a breath before each re-entry
    hn.dyn([(lb(17), 22), (lb(24), 30), (lb(33), 34), (lb(41), 42), (lb(45), 44), (lb(48), 58),
            (lb(49), 50), (lb(56), 44), (lb(58), 52), (lb(64), 44),
            (lb(65), 52), (lb(72), 50), (lb(74), 66), (lb(76), 58), (lb(80), 48), (lb(81), 40), (lb(85), 18)])

    # second harp: the Herring figure (MUSIC.md 2.5) at half speed -- the water passing under him.
    # Lilting quarter-eighth in A and D, running eighths in B and C.
    hr = c.track('harp 2 (Herring run)', 'harp', 'pluck', stem='L3', humanize_ms=5, pan=0.45)
    RUN = {'D': ('D A d A d A', 'e A d c A G'), 'Em': ('E B e B e B', 'g B e d B A'),
           'C': ('C G c G c G', 'd G c B G E'), 'Am': ('A, E A E A E', 'B E A G E D'),
           'G': ('G, D G D G D', 'A D G E D B,'), 'F': ('F, C F C F C', 'G C F E C A,')}
    LILT = {'D': 'D2 A d2 A', 'Em': 'E2 B e2 B', 'C': 'C2 G c2 G', 'Am': 'A,2 E A2 E', 'G': 'G,2 D G2 D',
            'F': 'F,2 C F2 C'}
    for b in range(1, LOOP + 1):
        name = CH[b]
        running = 25 <= b <= 80
        if running:
            first_of_pair = (b == 25 or CH[b - 1] != name or (b - 25) % 2 == 0)
            txt = RUN[name][0 if first_of_pair else 1]
        else:
            txt = LILT[name]
        put(hr, b, txt, nbars=1)
    hr.dyn([(lb(1), 38), (lb(24), 42), (lb(25), 44), (lb(48), 52), (lb(49), 48), (lb(64), 50), (lb(65), 52),
            (lb(74), 60), (lb(80), 50), (lb(81), 42), (lb(108), 38)])

    # frame drum: the light hand, from the G of the swell to the wake (never massed)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L3', humanize_ms=6)
    for b in range(33, 89):
        loud = 66 <= b <= 78
        fd.note(36 if b in (49, 65) else 38, lb(b), 1.5, dyn=(62 if b in (49, 65) else (52 if loud else 44)))
        fd.note(41, lb(b, 1), 1.0, dyn=(40 if loud else 32))
        if b % 2 == 0:
            fd.note(42, lb(b) + 2.5, 0.5, dyn=26)

    # ================================================================ intro (4 bars, from silence)
    cb.note('D2', lb(-3), bars(4), slur=True, shape='swell')
    vcd.note('A2', lb(-2), bars(3), slur=True, shape='swell')
    od.note(36, lb(-3), bars(3), dyn=22, shape='swell')
    put(hp, -3, 'z6 | z3 E3 | z6 | z3 A,3')
    vla.note('A3', lb(-1), bars(2), slur=True, shape='swell')
    v2.note('E4', lb(-1), bars(2), slur=True, shape='swell')
    v1h.note(['A5', 'E6'], lb(-3), bars(4), slur=True, shape='swell')

    # ================================================================ ending (4 bars + tail)
    E1 = LOOP + 1
    cb.note('D2', lb(E1), bars(3), shape='fade')
    vcd.note('A2', lb(E1), bars(3), shape='fade')
    od.note(36, lb(E1), bars(3), dyn=24, shape='fade')
    put(hp, E1, 'D,2 A, E3 | z6 | z6 | z6')
    hp.note(['A4', 'E5'], lb(E1 + 2), 3.0, dyn='p', dt=0.0)
    for k, p in enumerate(('D3', 'A3')):
        ly.note(p, lb(E1 + 1), 3.0, dyn=40, dt=0.02 * k)
    vla.note('A3', lb(E1), bars(2.5), shape='fade')
    v2.note('E4', lb(E1), bars(2.5), shape='fade')
    put(fl, E1 + 1, 'D3 A3 | e6- | e6', slur_all=True)         # the last wing: rests on E, never D
    fid.note('E5', lb(E1), bars(2.5), shape='fade')            # open E and open A
    fdr.note('A4', lb(E1), bars(2.5), shape='fade')
    v1h.note(['A5', 'E6'], lb(E1), bars(3), shape='fade')

    # ================================================================ adaptive metadata
    c.allow([('L1',), ('L1', 'L2'), ('L1', 'L2', 'L3')], default=('L1', 'L2'))
    c.section('A slack water', I0 + 1, 24, ['B long swell'])
    c.section('B long swell', I0 + 25, 24, ['C gestr'])
    c.section('C gestr', I0 + 49, 32, ['D wake'])
    c.section('D wake', I0 + 81, 28, ['A slack water'])
    return c
