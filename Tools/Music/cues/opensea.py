"""mus_x_sea_day -- "Open Sea, Day" (free roam, Act I palette).

A visit for open water more than 2 km from land (MUSIC.md 4.7, family
`mus_x_sea`, variant `day`).  72 bpm (dotted quarter), 6/8, D Dorian.  One bar
= 80,000 samples (1.667 s), the slow rock of the Sea figure (MUSIC.md 2.5).

Revision 2 (after review).  The old version played Gestr's full core statement
twice in a stem that was off by default; MUSIC.md 4.7 asks for "Sea figure
only, Vc/Cb + ocean drum" at heart and 2.1 limits Act I free roam to Gestr
*fragments*.  This version is re-stemmed by role (MUSIC.md 5.3 Explore):

  L0  drone   -- basses + non-vibrato cellos on the ROOT of each harmony, the
                 Sea figure in the cello section (it *is* the drone while it
                 plays: the drone desks rest under it), ocean-drum washes.
                 Complete on its own ("Sea figure only").  Always on.
  L1  motion  -- the Herring figure at half speed in the clarsach harp, its
                 2+2+2 hemiola in the concert harp (a different instrument and
                 library), in short gestures with breathing space.  Dropped in a
                 silent glide (the director fades it over 1 beat).
  L2  melody  -- Gestr "wings" (bar 1 of the motif, transposed onto C, G, A,
                 often only the first fifth) and Gaelic lament falls, traded
                 between the low wooden flute and the Hardanger-style fiddle
                 (never together, never doubled).  Muted when Overcast; enters
                 8 bars into a visit (section A has no melody before bar 9).
  L3  colour  -- violin harmonics (now sounding at written pitch), a
                 non-vibrato sul-tasto cello halo in the tenor register, a horn
                 pair in open fifths and fourths (never D-A: those are the
                 islanders' horn pitches), a light frame drum in B and C only.
                 No lyre: the islanders' instrument has no place 2 km out, and
                 its only sample source was the same harp.  Weather/light
                 colour, never speed (flat-out flight only ducks the music).

Form (loop bars; cue bar = loop bar + 4).  Four self-contained 24-bar
sections.  Every section starts on D and ends on two bars of C, so any
successor is a bVII-I and the baked tails at a section seam are the same
harmony whichever section came before; no note crosses a section boundary.
  A  1-24  Slack water    D pedal; one flute wing (9), a fiddle wing on A (17).
  B 25-48  The long swell D - C - G - Am - C; wings on C (fiddle), echo (flute),
                          wing on G (fiddle), answer (flute).
  C 49-72  Wings          D - Em/D - D - F - G - Am - G - D - Am - C; the peak
                          (61-64: the wing on A at the top of the fiddle's range).
  D 73-96  Wake           D - G - D - Am - C; thins to the drone.
Successors: A->B|C, B->C|D, C->D|A, D->A|B.  An ending may follow any
section (one ending file per exit bar: 24, 48, 72, 96).

Rules honoured (checked here and by check.py): no F# anywhere; Gestr tracks
never end on D; no dominant-seventh V-I (no F sounds over a G harmony, no G
harmony resolves to C); no melody note doubled at the unison by any other
sustained voice; harps never strike the same pitch together; the Sea cellos
and the drone desks never hold the same pitch; no seconds or thirds below C3;
fiddle double stops always include an open string; density <= 4 onsets/s.

Original material only: the motifs are the project's own (MUSIC.md 2.1, 2.5);
no existing score is quoted or imitated.
"""
from score import Cue

I0 = 4            # intro bars
LOOP = 96         # loop body bars
END = 4           # ending bars
HDR = 'L:1/8\nK:Ddor\n'

# harmony per section: (bars, chord); chords are spelled without F# (D = D5/Dsus2)
SECTIONS = [
    ('A slack water', [(12, 'D'), (4, 'C'), (4, 'Am'), (2, 'Em/D'), (2, 'C')]),
    ('B long swell', [(4, 'D'), (8, 'C'), (8, 'G'), (2, 'Am'), (2, 'C')]),
    ('C wings', [(4, 'D'), (2, 'Em/D'), (2, 'D'), (2, 'F'), (2, 'G'), (4, 'Am'), (2, 'G'), (2, 'D'), (2, 'Am'),
                 (2, 'C')]),
    ('D wake', [(8, 'D'), (4, 'G'), (4, 'D'), (4, 'Am'), (4, 'C')]),
]
SUCC = {'A slack water': ['B long swell', 'C wings'], 'B long swell': ['C wings', 'D wake'],
        'C wings': ['D wake', 'A slack water'], 'D wake': ['A slack water', 'B long swell']}

BASS = {'D': 'D2', 'Em/D': 'D2', 'C': 'C2', 'G': 'G1', 'Am': 'A1', 'F': 'F2'}
# non-vibrato cello desks (L0): the root (G, Am, F) or the fifth over a strong bass (D, C)
DRONE = {'D': ('A2',), 'Em/D': ('A2',), 'C': ('G2',), 'G': ('G2', 'D3'), 'Am': ('A2', 'E3'), 'F': ('C3',)}
# tenor halo (L3, sul tasto)
HALO = {'D': ('A3', 'E4'), 'Em/D': ('B3', 'E4'), 'C': ('G3', 'E4'), 'G': ('B3', 'D4'), 'Am': ('A3', 'C4'),
        'F': ('A3', 'C4')}

# harp cells per chord (ABC, L:1/8, one 6/8 bar each).  Roots at G3/A3/F3 or higher: the harps
# radiate their low strings mainly as the 3rd partial, so the roots belong to the basses.
RUN1 = {'D': 'D A d A d A', 'Em/D': 'E B e B e B', 'C': 'C G c G c G', 'Am': 'A, E A E A E',
        'G': 'G, D G D G D', 'F': 'F, C F C F C'}                    # Herring (MUSIC.md 2.5), half speed
RUN2 = {'D': 'e A d c A G', 'Em/D': 'g B e d B A', 'C': 'd G c B G E', 'Am': 'B E A G E D',
        'G': 'A D G E D B,', 'F': 'G C F E C A,'}                    # its answering half
RUN3 = {'D': 'A d e d A E', 'Em/D': 'B e g e B G', 'C': 'G c d c G E', 'Am': 'E A B A E C',
        'G': 'D G A G D B,', 'F': 'C F G F C A,'}                    # turning figure (rise and fall)
LILT = {'D': 'D2 A d2 A', 'Em/D': 'E2 B e2 B', 'C': 'C2 G c2 G', 'Am': 'A,2 E A2 E', 'G': 'G,2 D G2 D',
        'F': 'F,2 C F2 C'}
PICK = {'D': 'z3 D A d', 'Em/D': 'z3 E B e', 'C': 'z3 C G c', 'Am': 'z3 A, E A', 'G': 'z3 G, D G',
        'F': 'z3 F, C F'}
DOT = {'D': 'A3 d e A', 'Em/D': 'B3 e g e', 'C': 'G3 c d G', 'Am': 'E3 A B E', 'G': 'D3 G A D',
       'F': 'C3 F G C'}
RING = {'D': ['D4', 'A4'], 'Em/D': ['E4', 'B4'], 'C': ['C4', 'G4'], 'Am': ['E4', 'A4'], 'G': ['D4', 'G4'],
        'F': ['C4', 'F4']}
# hemiola (2+2+2 against 3+3), MUSIC.md 2.5 counter-layer, two bars per chord
HEMI = {'D': ('D2 A2 d2', 'A2 e2 c2'), 'Em/D': ('E2 B2 e2', 'B2 g2 d2'), 'C': ('C2 G2 c2', 'G2 d2 B2'),
        'Am': ('A,2 E2 A2', 'E2 B2 c2'), 'G': ('G,2 D2 G2', 'D2 A2 B2'), 'F': ('F,2 C2 F2', 'C2 G2 A2')}

# harp 1 (clarsach) gesture per bar, four bars per group.  Call and response with the melody: while
# a wing moves (bars 1 and 3 of its phrase) the harp rests; it answers in the held bars, lightly
# under the flute (whose register it shares), with the Herring runs under the high fiddle and in
# the gaps between phrases.
HARP1 = {
    1: 'z pick ring z  lilt z pick z  z lilt z dot  run1 ring run3 pick  z run1 z lilt  z z lilt z',
    25: 'run1 run2 lilt z  z run1 z lilt  z lilt z ring  z run1 z run3  z dot z ring  run1 run2 ring z',
    49: 'z lilt z dot  z run1 z run1  z lilt z dot  run1 run2 run1 run3  z z z lilt  z pick ring z',
    73: 'z lilt z z  z z pick z  z lilt z ring  run1 z lilt z  z dot z ring  z ring z z',
}
# harp 2 (concert) hemiola, in held bars and gaps: (loop bar, nbars); octave up in B and C
HARP2 = [(7, 2), (15, 1), (21, 2), (30, 1), (38, 1), (46, 2), (50, 1), (62, 2), (66, 1), (76, 1), (86, 2)]


def build():
    c = Cue('mus_x_sea_day', bpm=72, meter='6/8', bars=I0 + LOOP + END, category='explore', act=1,
            intro_bars=I0, ending_bars=END, title='Open Sea, Day', tags={'explore', 'sea', 'day'},
            notes='Free roam, open sea (>2 km from land), Act I day variant.  L0 drone + Sea figure + ocean '
                  'drum, L1 Herring motion, L2 Gestr wings, L3 colour.')
    c.stem('L0', role='drone: basses + non-vibrato cellos on the root, Sea figure (cellos), ocean drum',
           default=True, condition='visit start; always on while the cue plays (MUSIC.md 4.7: Sea figure, Vc/Cb, '
                                   'ocean drum)')
    c.stem('L1', role='motion: Herring figure (clarsach harp) and its hemiola (concert harp)', default=True,
           condition='powered flight; fades over 1 beat in a silent glide, back at the next bar with wingbeats')
    c.stem('L2', role='melody: Gestr wings and lament falls (low flute, Hardanger fiddle)', default=True,
           condition='added 8 bars into the visit; muted when Overcast')
    c.stem('L3', role='colour: violin harmonics, sul-tasto cello halo, horn pair, light frame drum', default=False,
           condition='Clear/Fair daylight (colour only; never tied to speed: flat out only ducks)')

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
    CH, SEC = {}, []
    b = 1
    for name, plan in SECTIONS:
        b0 = b
        for n, chord in plan:
            for k in range(n):
                CH[b + k] = chord
            b += n
        SEC.append((name, b0, b - b0))
    assert sorted(CH) == list(range(1, LOOP + 1)) and all(n == 24 for _, _, n in SEC)
    for name, b0, n in SEC:
        assert CH[b0] == 'D' and CH[b0 + n - 1] == 'C' and CH[b0 + n - 2] == 'C', name

    def runs_of(key_fn, b0=1, b1=LOOP, maxlen=4):
        """Consecutive bars with the same key_fn(chord), split at `maxlen` bars and at section starts."""
        out = []
        b = b0
        starts = {s for _, s, _ in SEC}
        while b <= b1:
            v = key_fn(CH[b])
            n = 1
            while b + n <= b1 and key_fn(CH[b + n]) == v and n < maxlen and (b + n) not in starts:
                n += 1
            out.append((b, n, v))
            b += n
        return out

    # ================================================================ L0: drone, Sea, ocean drum
    # --- basses: the root, one bow per harmony (<= 4 bars), each bow a legato re-take.  The roots'
    #     samples sustain at very different levels at the same dynamic (perform.render_single, dyn 32,
    #     RMS 1.2-2.8 s: G1 -36.6, D2 -32.9, F2 -30.7, A1 -25.6, C2 -25.6 dBFS), so each root is
    #     levelled to about -29 dBFS; a low shelf restores the weight under 80 Hz.
    cb = c.track('basses', 'cb', 'sus', stem='L0', humanize_ms=6,
                 params={'key_gain': {31: 7.5, 33: -3.5, 36: -3.5, 38: 1.5, 41: 1.5}, 'eq': [('lshelf', 85, 2.0)]})
    for b0, n, r in runs_of(lambda ch: BASS[ch]):
        cb.note(r, lb(b0), bars(n) - (0.25 if (b0 + n - 1) % 24 == 0 else 0.0), slur=(b0 + n - 1) % 24 != 0)
    cb.dyn([(lb(-3), 'pp'), (lb(25), 33), (lb(49), 38), (lb(57), 44), (lb(61), 50), (lb(65), 44), (lb(67), 38), (lb(73), 32), (lb(85), 28),
            (lb(96), 30), (lb(LOOP + 1), 'pp'), (lb(LOOP + 4), 14)])

    # --- cellos: the Sea figure (MUSIC.md 2.5), never verbatim twice; the arc, its augmentation,
    #     transpositions on C, G and A, a rising counterline into the peak.  Each entry is
    #     self-contained inside one 4-bar phrase or 8-bar span.
    # (a narrow dip at E4: the section's A2 radiates its 3rd partial far above the fundamental, and
    # over the A2-D3 rocking that one partial was carrying most of the stem's energy)
    vc = c.track('cellos (Sea)', 'vc', 'sus', stem='L0', humanize_ms=8,
                 params={'eq': [('peak', 330, -4.0, 3.0), ('peak', 250, -1.5, 0.9)]})
    SEA = [
        (1, 'A,,3 D,3 | E,6 | D,3 C,3 | A,,6'),                     # A: the arc on D
        (5, 'A,,3 D,3 | E,3 G,3 | A,6- | A,3 z3'),                  #    the swell lifts to A3
        (13, 'G,,3 C,3 | D,6 | C,3 A,,3 | G,,6'),                   #    on C (lower neighbour A)
        (17, 'E,3 A,3 | B,6 | A,3 G,3 | E,6'),                      #    on A
        (25, 'A,,6 | D,6 | E,6- | E,6 | D,6 | C,6 | G,,6- | G,,3 z3'),   # B: augmented, D -> C
        (37, 'D,3 G,3 | A,6 | G,3 E,3 | D,6'),                      #    on G (lower neighbour E)
        (41, 'B,,3 D,3 | E,6 | D,3 B,,3 | A,,6'),                   #    falls to A under the G
        (53, 'B,,3 E,3 | G,6 | E,3 D,3 | A,,6'),                    # C: counterline over Em/D, D
        (57, 'C,3 F,3 | A,6 | D,3 G,3 | B,6'),                      #    rising: F, G
        (61, 'A,6 | E,6 | A,3 B,3 | C6'),                           #    the peak, on A, up to C4
        (65, 'B,3 A,3 | G,6 | A,,3 D,3 | E,6'),                     #    G -> D, rests on E (the ninth)
        (73, 'A,,3 D,3 | E,3 D,3 | C,6 | A,,6'),                    # D: the arc recalled, turning
        (81, 'D,6 | B,,6 | A,,3 B,,3 | G,,6'),                      #    on G
        (89, 'A,3 E,3 | B,6 | A,3 E,3 | A,,6'),                     #    on A, falling to the open A
    ]
    for b0, t in SEA:
        put(vc, b0, t, slur_all=True)
    vpts = []
    for b0, t in SEA:
        n = t.count('|') + 1
        top = {61: 74, 57: 66, 65: 64, 89: 48}.get(b0, 54 if b0 < 25 or b0 >= 73 else 58)
        vpts += [(lb(b0), 'p'), (lb(b0 + max(1, n // 4)), top), (lb(b0 + n) - 0.75, 40)]
    vc.dyn(vpts)
    sea_bars = set()
    for b0, t in SEA:
        sea_bars |= set(range(b0, b0 + t.count('|') + 1))

    # --- non-vibrato cello desks: the drone, resting wherever the Sea figure plays (the Sea is the
    #     drone then, and the two are not the same section doubling itself)
    vcd = c.track('cellos drone (non-vib)', 'vc_nv', 'sus', stem='L0', humanize_ms=6, params={'even': True})

    def drone_key(ch):
        return DRONE[ch]
    for b0, n, ps in runs_of(drone_key):
        bs = [x for x in range(b0, b0 + n) if x not in sea_bars]
        # contiguous free spans inside the run
        spans = []
        for x in bs:
            if spans and spans[-1][1] == x - 1:
                spans[-1][1] = x
            else:
                spans.append([x, x])
        for s0, s1 in spans:
            vcd.note(list(ps), lb(s0), bars(s1 - s0 + 1) - 0.25, shape='swell' if s1 == s0 else None)
    vcd.dyn([(lb(-3), 'pp'), (lb(25), 34), (lb(49), 38), (lb(61), 44), (lb(73), 34), (lb(LOOP + 1), 'pp'),
             (lb(LOOP + 4), 14)])

    # --- ocean drum: long washes, uneven spacing and length (the swell, not a metronome)
    od = c.track('ocean drum', 'oceandrum', 'wash', stem='L0', humanize_ms=0)
    for b0, n, d in ((1, 3, 26), (11, 4, 24), (19, 3, 28), (25, 4, 26), (35, 3, 30), (43, 4, 28), (49, 3, 30),
                     (57, 4, 32), (63, 3, 34), (69, 3, 28), (73, 4, 26), (83, 3, 24), (91, 4, 22)):
        od.note(36, lb(b0), bars(n), dyn=d)

    # ================================================================ L1: motion
    # a gentle low-mid dip on both harps: their bodies otherwise pile into 200-500 Hz with the cellos
    hp = c.track('harp (Herring)', 'harp', 'pluck', stem='L1', humanize_ms=7, vel_jitter=3.0, gain_db=-2.0,
                 params={'eq': [('peak', 300, -3.0, 0.8)]})
    CELLS = {'run1': RUN1, 'run2': RUN2, 'run3': RUN3, 'lilt': LILT, 'pick': PICK, 'dot': DOT}
    for s0, line in HARP1.items():
        toks = line.split()
        assert len(toks) == 24, s0
        for k, tok in enumerate(toks):
            b = s0 + k
            ch = CH[b]
            if tok == 'z':
                continue
            if tok == 'ring':
                hp.note(RING[ch], lb(b), bars(1), dt=0.0)
                hp.notes[-1].dt = 0.022          # a rolled dyad, low to high
                continue
            ns = put(hp, b, CELLS[tok][ch], nbars=1)
            # 6/8 metric stress: the bar's first eighth leans, the second dotted-quarter beat less
            for x in ns:
                pos = round((x.start - lb(b)) * 2)          # eighth index in the bar
                x.accent = 9.0 if pos == 0 else (5.0 if pos == 3 else 0.0)
    hp.dyn([(lb(-3), 'p'), (lb(24), 'p'), (lb(25), 48), (lb(48), 48), (lb(49), 48), (lb(60), 52), (lb(61), 58),
            (lb(64), 56), (lb(65), 50), (lb(72), 46), (lb(73), 44), (lb(96), 'p'), (lb(LOOP + 4), 'p')])

    hr = c.track('harp 2 (hemiola)', 'harp', 'concert', stem='L1', humanize_ms=5, pan=0.45, vel_jitter=3.0,
                 gain_db=-2.0, params={'eq': [('peak', 300, -3.0, 0.8)]})
    for b0, n in HARP2:
        for k in range(n):
            b = b0 + k
            ch = CH[b]
            cell = HEMI[ch][k % 2]
            octave = 1 if 25 <= b <= 72 else 0
            ns = put(hr, b, cell, nbars=1, octave=octave)
            for x in ns:
                if x.pitch > 84:                 # the harp stops at C6: fold the top back down
                    x.pitch -= 12
                pos = round((x.start - lb(b)) * 2)
                x.accent = 6.0 if pos == 0 else 3.0      # 2+2+2: three even leans against the 3+3
    hr.dyn([(lb(1), 40), (lb(24), 42), (lb(25), 44), (lb(48), 46), (lb(49), 46), (lb(61), 52), (lb(65), 46),
            (lb(73), 40), (lb(96), 38)])

    # ================================================================ L2: melody (fragments)
    fl = c.track('low flute (wings)', 'lowflute', 'sus', stem='L2', humanize_ms=10,
                 params={'motifs': ('gestr',), 'even': True, 'breath_db': -34.0, 'breath_band': (1500, 6000)})
    fid = c.track('fiddle (wings)', 'hardanger', 'sus_clean', stem='L2', humanize_ms=9,
                  params={'motifs': ('gestr',), 'sympathetic': ['D4', 'E4', 'A4', 'B4'], 'sympathetic_db': -13})
    fdr = c.track('fiddle drone (open strings)', 'hardanger', 'sus_clean', stem='L2', humanize_ms=6,
                  params={'sympathetic': ['D4', 'E4', 'A4', 'B4'], 'sympathetic_db': -15})

    # A: the first wing (the first fifth, the hang on the ninth, the fall to A), then the wing on A
    w = put(fl, 9, 'D3 A3 | e6- | e3 d2 c | A6', slur_all=True)
    e = first(w, 76); e.orn = ('liten:77',); unslur_before(w, e)
    w[-1].orn = ('cry',)
    w = put(fid, 17, 'e3 b3 | e\'6- | e\'3 d\'2 b | a6', slur_all=True)
    first(w, 88).orn = ('slide',)
    fdr.note('A4', lb(18), bars(1) - 0.25)               # open A under the held E6
    # B: wing on C (fiddle), its echo (flute), wing on G (fiddle), the flute's answer
    w = put(fid, 29, 'G3 d3 | a6- | a3 g2 e | g6', slur_all=True)
    first(w, 81).orn = ('slide',)
    fdr.note('D4', lb(30), bars(1) - 0.25)
    w = put(fl, 33, 'G3 c3 | d6- | d3 c2 A | G6', slur_all=True)
    w[-1].orn = ('cry',)
    w = put(fid, 37, 'd3 a3 | e\'6- | e\'3 d\'2 c\' | b6', slur_all=True)
    e = first(w, 88); e.orn = ('liten:89',); unslur_before(w, e)
    first(w, 84).orn = ('mordent:86',)
    fdr.note('A4', lb(38), bars(1) - 0.25)
    w = put(fl, 41, 'B3 A2 G | E6 | G3 A3 | B6', slur_all=True)
    # C: wing (flute), the answer rising (fiddle), the swell through F and G (flute), the peak (fiddle)
    w = put(fl, 49, 'D3 A3 | e6- | e6- | e3 z3', slur_all=True)
    e = first(w, 76); e.orn = ('liten:77',); unslur_before(w, e)
    w = put(fid, 53, 'a3 e3 | b6- | b3 a2 g | e6', slur_all=True)
    fdr.note('E5', lb(54), bars(1) - 0.25)               # open E under B5
    w = put(fl, 57, 'A3 d3 | f6 | g3 a3 | b6', slur_all=True)     # D5 not C5: C3/F3 Sea partials mask C5
    w = put(fid, 61, 'e3 b3 | e\'6- | e\'3 d\'2 c\' | b3 a3', slur_all=True)
    e = first(w, 88); e.orn = ('liten:89',); unslur_before(w, e)
    first(w, 84).orn = ('mordent:86',)
    fdr.note('A4', lb(62), bars(1) - 0.25)
    w = put(fl, 65, 'g3 e3 | d6 | A3 d3 | e6', slur_all=True)
    w[-1].orn = ('cry',)
    w = put(fl, 69, 'e3 c3 | A6', slur_all=True)
    w[-1].orn = ('cry',)
    # D: the wake: a long fall that hangs on the ninth (fiddle), an afterglow over G (flute),
    #    a last low wing on A (fiddle)
    w = put(fid, 73, 'A3 e3 | a6- | a3 g2 e | d3 e3- | e6- | e3 z3', slur_all=True)
    first(w, 81).orn = ('slide',)
    fdr.note('A4', lb(74), bars(1) - 0.25)
    w = put(fl, 81, 'B3 d3 | e6 | d3 B3 | A6', slur_all=True)
    w[-1].orn = ('cry',)
    w = put(fid, 89, 'E3 A3 | B6- | B3 A2 G | E6', slur_all=True)
    w[-1].orn = ('cry',)

    fl.dyn([(lb(9), 'p'), (lb(10), 56), (lb(12), 44),
            (lb(33), 'p'), (lb(34), 56), (lb(36), 44), (lb(41), 48), (lb(42), 56), (lb(44), 44),
            (lb(49), 50), (lb(50), 62), (lb(52), 48), (lb(57), 54), (lb(59), 66), (lb(60), 70), (lb(65), 64),
            (lb(66), 58), (lb(68), 46), (lb(69), 48), (lb(70), 40),
            (lb(81), 'p'), (lb(82), 52), (lb(84), 40),
            (lb(LOOP + 1), 44), (lb(LOOP + 2), 52), (lb(LOOP + 4), 36)])
    fid.dyn([(lb(17), 50), (lb(18), 60), (lb(20), 48),
             (lb(29), 52), (lb(30), 62), (lb(32), 50), (lb(37), 56), (lb(38), 68), (lb(40), 56),
             (lb(53), 58), (lb(54), 68), (lb(56), 58), (lb(61), 66), (lb(62), 84), (lb(63), 78), (lb(64), 66),
             (lb(73), 44), (lb(74), 52), (lb(76), 44), (lb(78), 36),
             (lb(89), 36), (lb(90), 42), (lb(92), 30), (lb(LOOP + 1), 44), (lb(LOOP + 4), 30)])
    fdr.dyn([(lb(1), 38), (lb(61), 44), (lb(73), 36), (lb(LOOP + 4), 30)])

    # ================================================================ L3: colour
    # violin harmonics (A5+E6 over D and A, G5+D6 over C and G), only where the fiddle is silent
    v1h = c.track('violins I (harmonics)', 'vln1', 'harm', stem='L3', humanize_ms=5, gain_db=-2.0)
    for b0, n, ps in ((1, 8, ('A5', 'E6')), (13, 4, ('G5', 'D6')), (21, 2, ('B5', 'E6')), (25, 4, ('A5', 'E6')),
                      (45, 2, ('A5', 'E6')), (49, 4, ('A5', 'E6')), (69, 2, ('A5', 'E6')), (81, 4, ('G5', 'D6')),
                      (85, 4, ('A5', 'E6')), (93, 3, ('G5', 'D6'))):
        v1h.note(list(ps), lb(b0), bars(n) - 0.25)
    v1h.dyn([(lb(-3), 20), (lb(1), 32), (lb(8), 28), (lb(49), 32), (lb(96), 28), (lb(LOOP + 4), 12)])

    # tenor halo: non-vibrato cellos sul tasto (darkened), phrases with breathing rests
    hal = c.track('cellos halo (sul tasto, non-vib)', 'vc_nv', 'sus', stem='L3', humanize_ms=6, gain_db=-4.0,
                  params={'even': True, 'eq': [('hshelf', 2000, -6.0), ('peak', 900, -2.0, 0.9)]})
    for b0, n, v in runs_of(lambda ch: HALO[ch], maxlen=4):
        if b0 % 8 in (5, 6) and n >= 2:           # every other 4-bar phrase breathes for a bar
            hal.note(list(v), lb(b0 + 1), bars(n - 1) - 0.25)
        else:
            hal.note(list(v), lb(b0), bars(n) - 0.25)
    hal.dyn([(lb(-1), 22), (lb(1), 'pp'), (lb(25), 33), (lb(49), 36), (lb(61), 42), (lb(73), 33),
             (lb(LOOP + 1), 'pp'), (lb(LOOP + 3), 16)])

    # horn pair: open fifths and fourths in the middle register (never D-A), only where no melody
    # plays, voiced on the horn samples' roots (VSCO has none between C4 and D5); the halo rests
    # while they hold
    hn = c.track('horns', 'hn', 'sus', stem='L3', humanize_ms=8)
    HN = ((13, 4, ('G3', 'C4')), (45, 2, ('E3', 'A3')), (47, 2, ('G3', 'C4')), (69, 2, ('E3', 'A3')),
          (71, 2, ('G3', 'C4')), (81, 4, ('G3', 'D4')))
    for b0, n, ps in HN:
        hn.note(list(ps), lb(b0), bars(n) - 0.4)
    hal.notes = [x for x in hal.notes
                 if not any(lb(b0) - 1e-6 <= x.start < lb(b0 + n) - 1e-6 or
                            x.start < lb(b0) < x.start + x.dur - 1e-6 for b0, n, _ in HN)]
    hn.dyn([(lb(13), 26), (lb(15), 34), (lb(17), 24), (lb(45), 30), (lb(47), 38), (lb(49), 28),
            (lb(69), 34), (lb(71), 40), (lb(73), 30), (lb(81), 26), (lb(83), 32), (lb(85), 22)])

    # frame drum: the light hand in B (under G) and C (the swell and the peak); never every bar
    # at the same weight: muted large drum (37, two samples x two layers), open (36) at phrase
    # starts, small-drum tipper pickups (40/41).  Key 38 (one sample) is not used.
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L3', humanize_ms=6, vel_jitter=3.0)
    # the small drum's samples sit 12-14 dB under the large drum's at the same dynamic: own track, +6 dB,
    # so the tipper ghosts land ~8 dB under the main strokes instead of vanishing
    fds = c.track('frame drum (small, tipper)', 'framedrum', 'hit', stem='L3', humanize_ms=5, vel_jitter=3.0,
                  gain_db=6.0)
    PAT = {
        'a': [(0, 37, 40), (1.0, 41, 34)],
        'b': [(0, 37, 38), (1.0, 41, 32), (1.25, 40, 30)],
        'c': [(0, 36, 44), (1.0, 41, 34)],
        'd': [(0.0, 41, 30), (0.5, 37, 36), (1.0, 41, 32)],
        'e': [(1.0, 37, 36), (1.25, 41, 30), (1.5, 40, 32)],
    }
    for b, p in ((37, 'c'), (39, 'a'), (41, 'b'), (43, 'e'),
                 (57, 'c'), (59, 'b'), (61, 'c'), (62, 'd'), (63, 'a'), (65, 'b'), (67, 'e')):
        boost = 6 if 61 <= b <= 64 else 0
        for beat, key, d in PAT[p]:
            (fds if key >= 40 else fd).note(key, lb(b, beat), 0.5, dyn=d + boost)

    # ================================================================ intro (4 bars, from silence)
    cb.note('D2', lb(-3), bars(4), slur=True, shape='swell')
    vcd.note('A2', lb(-2), bars(3) - 0.25, shape='swell')
    od.note(36, lb(-3), bars(3), dyn=22, shape='swell')
    put(hp, -3, 'z6 | z3 E3 | z6 | z3 A3')
    hal.note(['A3', 'E4'], lb(-1), bars(2) - 0.25, shape='swell')
    v1h.note(['A5', 'E6'], lb(-3), bars(4) - 0.25, shape='swell')

    # ================================================================ ending (4 bars + tail)
    E1 = LOOP + 1
    cb.note('D2', lb(E1), bars(3), shape='fade')
    vcd.note('A2', lb(E1), bars(3), shape='fade')
    od.note(36, lb(E1), bars(3), dyn=24, shape='fade')
    put(hp, E1, 'D2 A e3 | z6 | z6 | z6')
    hp.note(['A4', 'E5'], lb(E1 + 2), 3.0, dyn='p')
    hal.note(['A3', 'E4'], lb(E1), bars(2.5), shape='fade')
    wl = put(fl, E1 + 1, 'D3 A3 | e6- | e3 z3', slur_all=True)  # the last wing: rests on E, never D
    wl[-1].shape = 'fade'
    v1h.note(['A5', 'E6'], lb(E1), bars(3), shape='fade')

    # ================================================================ craft checks (fail the build)
    _verify(c, CH, SEC, lb, [fl, fid], hp, hr, vc, vcd)

    # ================================================================ adaptive metadata
    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L2'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L3'), ('L0', 'L2', 'L3'),
             ('L0', 'L1', 'L2', 'L3')], default=('L0', 'L1', 'L2'))
    for name, b0, n in SEC:
        c.section(name, I0 + b0, n, SUCC[name])
    c.ending_after = [b0 + n - 1 for _, b0, n in SEC]
    return c


def _verify(c, CH, SEC, lb, melody, hp, hr, vc, vcd):
    """Score-level rules the review asked for; any failure stops the build."""
    import instruments as I
    bar = c.bars_qn(1)
    loop0, loop1 = lb(1), lb(LOOP + 1)
    errs = []
    # 1) nothing crosses a section boundary (intro/ending excepted)
    bounds = [(lb(b0), lb(b0 + n)) for _, b0, n in SEC]
    for tr in c.tracks:
        for x in tr.notes:
            if loop0 - 1e-6 <= x.start < loop1 - 1e-6:
                s0, s1 = next((a, b_) for a, b_ in bounds if a - 1e-6 <= x.start < b_ - 1e-6)
                if x.start + x.dur > s1 + 1e-6:
                    errs.append(f'{tr.name}: note at qn {x.start} crosses the section boundary at {s1}')

    def chord_at(q):
        b = int((q - loop0) // bar) + 1
        return CH.get(b)
    sustained = [tr for tr in c.tracks if I.get(tr.inst).family != 'perc' and tr not in (hp, hr)]
    # 2) no melody note doubled at the unison by another sustained voice
    for m in melody:
        for x in m.notes:
            for tr in sustained:
                if tr is m or tr.name.startswith('fiddle drone'):
                    continue
                for y in tr.notes:
                    ov = min(x.start + x.dur, y.start + y.dur) - max(x.start, y.start)
                    if y.pitch == x.pitch and ov > 0.25:
                        errs.append(f'unison: {m.name} {x.pitch} with {tr.name} at qn {max(x.start, y.start):.2f}')
    # 3) the two harps never strike the same pitch together
    for x in hp.notes:
        for y in hr.notes:
            if x.pitch == y.pitch and abs(x.start - y.start) < 0.1:
                errs.append(f'harps strike {x.pitch} together at qn {x.start:.2f}')
    # 4) Sea cellos and the drone desks never hold the same pitch
    for x in vc.notes:
        for y in vcd.notes:
            if x.pitch == y.pitch and min(x.start + x.dur, y.start + y.dur) - max(x.start, y.start) > 0.1:
                errs.append(f'Sea/drone unison {x.pitch} at qn {x.start:.2f}')
    # 5) no dominant-seventh V-I: no F sounding in a G harmony; no G harmony moving straight to C
    for tr in c.tracks:
        if I.get(tr.inst).family == 'perc':
            continue
        for x in tr.notes:
            if x.pitch % 12 == 6:
                errs.append(f'{tr.name}: F# at qn {x.start}')
            if x.pitch % 12 == 5 and loop0 <= x.start < loop1:
                q = x.start
                while q < x.start + x.dur - 1e-6:
                    if chord_at(q) == 'G':
                        errs.append(f'{tr.name}: F over G at qn {q:.2f}')
                        break
                    q += 0.5
    for b in range(1, LOOP):
        if CH[b] == 'G' and CH[b + 1] == 'C':
            errs.append(f'G -> C (V-I) at loop bar {b}')
    # 6) no seconds or thirds below C3 (48)
    low = [(x.start, x.start + x.dur, x.pitch, tr.name) for tr in sustained for x in tr.notes if x.pitch < 48]
    for i, (a0, a1, p, n1) in enumerate(low):
        for b0, b1, q, n2 in low[i + 1:]:
            if p != q and abs(p - q) < 5 and min(a1, b1) - max(a0, b0) > 0.25:
                errs.append(f'low close interval {p}/{q} ({n1}, {n2}) at qn {max(a0, b0):.2f}')
    if errs:
        raise AssertionError('opensea craft checks failed:\n  ' + '\n  '.join(errs[:40]))
