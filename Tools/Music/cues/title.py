"""mus_title: MAIN TITLE "Gestr" (title flyover / main menu).

72 bpm, 3/4 (one bar = 2.5 s = 120,000 samples), D Dorian.  A 2-bar intro,
a 64-bar loop body (2:40) and a 2-bar ending.  Intro + one loop pass = 2:45.

The idea (MUSIC.md 1.1): a score of open fifths that waits for its third.
One folk voice over the sea grows into strings and a choir of the
islanders, then lifts off and leaves the harmony open.  There is no F#
anywhere (no major third over D), the Gestr statements never end on D, and
the choir's Grid lines contain no third at all.

Loop-relative bars (L1 = first bar of the loop body; cue bar = L + 2):

  intro   I1-I2    sea: ocean drum swell, basses D2 and cellos A2 enter
  A       L1-4     two far herd-horns answer a fifth apart (D4, then A4): the Grid seed
          L5-12    the Hardanger-style fiddle alone: Gestr, core statement (ends on E)
  B1      L13-20   low flute takes the theme; the fiddle drones open-string double
                   stops under it; the harp's rocking figure starts; cellos and
                   violas enter sul tasto at L17
  B2      L21-28   the build: the "wing" (rising fifths, falling glide) in sequence
                   on D, F, G, A; flute joins the fiddle in unison at L25; strings
                   climb p -> f; timpani roll; IV (G) -> D into C
  C1      L29-36   Gestr in violins I + violas; the men of the choir (T/B) sing Grid
                   phrases 1-2 in organum under it (3/2 hemiola against 3/4); the
                   fiddle descants above; horns enter at L33
  C2      L37-40   the choir alone in the foreground: Grid phrase 3 (altos join);
                   the fiddle answers each choir line with the wing
          L41-44   the wing compressed to one bar (D, F, G, A) over a rising choir;
                   timpani roll; bVII (C) -> D
  D       L45-52   climax (f, never ff): the fiddle soars with Gestr an octave up
                   (to A6), violins/violas carry it below, full SATB (T/B Grid,
                   S/A open-fifth "air"), horns, timpani; ends on E over D (open)
  E       L53-56   airborne: Gestr bars 5-6 in violin harmonics x2 augmented with
                   bowed psaltery, over an A Aeolian bed; the choir fades out
          L57-60   a far kulning call, then a second; wine glasses; bed A -> C
          L61-64   back to the D drone: the fiddle's wing alone, pp, held on the
                   open E: it rings into the loop's first bar
  ending  (2 bars) the wing an octave up, D-A-E harp roll, left open on E6

Stems (each with its own reverb; sum = mix):
  L0 sea drone (basses/cellos pedal, ocean drum) -- also the Saga-select bed
  L1 harmony and motion (harp, violins II, violas, cellos, horns, timpani,
     psaltery, wine glasses)
  L2 melody (fiddle, low flute, violins I, violas doubling, violin harmonics)
  L3 choir (Act III colour: the director may drop it for Act I/II saves)
  L4 far calls (herd-horns, kulning)
"""
import pitch as P
from score import Cue

INTRO = 2
LOOP = 64
END = 2

# Gestr, core statement (MUSIC.md 2.1), with bowing slurs
THEME = '''L:1/8
K:Ddor
D2 A2 (e2- | e3 f) (ed) | (c2 B)A G2 | A6 | A2 e2 (a2- | a2 g)e (dc) | (B2 A)G (EF | D2) E4 |'''
# the same, phrased as long section legato for the violins
THEME_LEGATO = '''L:1/8
K:Ddor
(D2 A2 e2- | e3 f ed) | (c2 BA) G2 | A6 | (A2 e2 a2- | a2 ge dc) | (B2 AG EF | D2) E4 |'''
# the wing in sequence on D, F, G, A (two bars each), each falling back by step
WINGS_2 = '''L:1/8
K:Ddor
D2 A2 (e2- | e2 d2) B2 | F2 c2 (g2- | g2 f2) d2 | G2 d2 (a2- | a2 g2) e2 | A2 e2 (b2- | b ag ec) A |'''
# the wing compressed to one bar each
WINGS_1 = '''L:1/8
K:Ddor
D2 A2 e2 | F2 c2 g2 | G2 d2 a2 | A2 e2 a2 |'''
# Gestr bars 5-6 augmented x2 (the 'airborne' form)
AIRBORNE = '''L:1/8
K:Ddor
A4 e2- | e2 a4- | a4 g2 | e2 d2 c2 |'''

# Grid phrases 1-2 in organum (MUSIC.md 2.4 / 2.7): half-note events against 3/4
GRID_EVENTS = [(0, 2), (2, 2), (4, 2), (6, 4), (10, 2), (12, 2), (14, 2), (16, 2), (18, 6)]
GRID_T = ['D3', 'A3', 'G3', 'A3', 'E3', 'G3', 'A3', 'B3', 'A3']      # the Grid line
GRID_B = ['A2', 'E3', 'D3', 'E3', 'A2', 'D3', 'E3', 'E3', 'E3']      # fourth below (fifth under B; A2 doubles the cellos)
# Grid phrase 3: d c B | A G E
GRID3_EVENTS = [(0, 2), (2, 2), (4, 2), (6, 2), (8, 2), (10, 2)]
GRID3_A = ['D5', 'C5', 'B4', 'A4', 'G4', 'E4']
GRID3_T = ['D4', 'C4', 'B3', 'A3', 'G3', 'E3']
GRID3_B = ['A3', 'G3', 'E3', 'E3', 'D3', 'B2']

# harp rocking figures (six eighths per bar), one per harmony
HARP = {
    'D5': ['D3', 'A3', 'E4', 'A4', 'E4', 'A3'],
    'Dsus2': ['D3', 'A3', 'D4', 'E4', 'A4', 'E4'],
    'Em7/D': ['D3', 'B3', 'E4', 'G4', 'E4', 'B3'],
    'C': ['C3', 'G3', 'D4', 'E4', 'D4', 'G3'],
    'Am9': ['A2', 'E3', 'C4', 'B4', 'C4', 'E3'],
    'Am7': ['A2', 'E3', 'G3', 'C4', 'G3', 'E3'],
    'F': ['F2', 'C3', 'A3', 'G4', 'A3', 'C3'],
    'G': ['G2', 'D3', 'B3', 'A4', 'B3', 'D3'],
    'Em7/G': ['G2', 'D3', 'B3', 'E4', 'B3', 'D3'],
    'Grise': ['G2', 'D3', 'G3', 'A3', 'B3', 'D4'],
    'Em7': ['E2', 'B2', 'D3', 'G3', 'D3', 'B2'],
}
# rolled harp chords for the climax (low to high, 28 ms apart): root and fifth
# low, colours above the choir's tenors (nothing a second away from T/B)
HARP_ROLL = {
    'D5': ['D2', 'A2', 'A4', 'D5', 'E5'],
    'Em7/D': ['D2', 'G4', 'B4', 'E5'],
    'C': ['C3', 'G4', 'C5', 'E5'],
    'Am9': ['A2', 'E3', 'A4', 'C5', 'E5'],
    'Am7': ['A2', 'E3', 'G4', 'C5', 'E5'],
    'G': ['G2', 'B4', 'D5', 'G5'],
    'Dsus2': ['D2', 'A2', 'A4', 'E5', 'A5'],
}
THEME_HARM = ['D5', 'Em7/D', 'C', 'Am9', 'D5', 'F', 'G', 'Dsus2']        # B1 (the flute statement)
THEME_HARM_CHOIR = ['D5', 'Em7/D', 'C', 'Am9', 'D5', 'Am7', 'G', 'Dsus2']  # under the choir: Am7 for F
WINGS_HARM = ['D5', 'Em7/D', 'F', 'C', 'G', 'Em7/G', 'Am9', 'Grise']


def build():
    c = Cue('mus_title', bpm=72, meter='3/4', bars=INTRO + LOOP + END, intro_bars=INTRO, ending_bars=END,
            category='wonder', act=1, space='title', title='Gestr (Main Title)',
            tags={'title', 'front_end'},
            notes='Main title. Fiddle alone over the sea, grows to strings and choir, lifts off, ends open on E.')

    def B(L, beat=0.0):
        """qn position of loop-relative bar L (L <= 0 is the intro, L > 64 the ending)."""
        return c.at(L + INTRO, beat)

    def bars(n):
        return c.bars_qn(n)

    def notes_at(tr, qn, pitch=None):
        return [n for n in tr.notes if abs(n.start - qn) < 1e-6 and (pitch is None or n.pitch == pitch)]

    def orn(tr, L, beat, o, pitch=None):
        for n in notes_at(tr, B(L, beat), pitch):
            n.orn = tuple(n.orn) + (o,)

    gestr = {'motifs': ('gestr',)}

    # ================================================================ L0: the sea drone
    cb = c.track('basses (pedal)', 'cb', 'sus', stem='L0')
    vcd = c.track('cellos (drone)', 'vc', 'sus', stem='L0', gain_db=-2.0)
    ocean = c.track('ocean drum', 'oceandrum', 'wash', stem='L0', gain_db=-3.0)
    # intro: the drone comes up out of the sea
    cb.note('D2', B(-1), bars(2) + 0.3, shape='swell')
    vcd.note('A2', B(-1, 2), bars(3) + 0.3, shape='swell')            # rings to L3 (the loop's own A2 starts there)
    ocean.note(36, B(-1), bars(3) + 0.5)
    # A, B1 (L1-20): D2 pedal (4-bar bows), A2 drone staggered by two bars
    for L in (1, 5, 9, 13, 17):
        cb.note('D2', B(L), bars(4) + 0.3)
    for L in (3, 7, 11):
        vcd.note('A2', B(L), bars(4) + 0.3)
    vcd.note('A2', B(15), bars(4) - 0.2, shape='fade')                 # gone before the cellos' G2 at L19
    # B2-D (L21-52): the pedal alone under the moving cellos (no A2: it would rub the bass line)
    for L in (21, 25, 29, 33, 37, 41, 45):
        cb.note('D2', B(L), bars(4) + 0.3)
    cb.note('D2', B(49), bars(4) - 0.1)
    # E: A Aeolian bed, then C, then home to D for the loop seam
    cb.note('A1', B(53), bars(4) + 0.3)
    cb.note('A1', B(57), bars(2) - 0.1)
    cb.note('C2', B(59), bars(2) - 0.1)
    cb.note('D2', B(61), bars(4) + 0.3)                                # overlaps the next pass's L1 bow
    vcd.note('E2', B(53), bars(4) + 0.3, shape='swell')
    vcd.note('E2', B(57), bars(2) - 0.1)
    vcd.note('G2', B(59), bars(2) - 0.1)
    vcd.note('A2', B(61), bars(6) + 0.3)                               # rings through L1-L2 of the next pass
    # ending
    cb.note('D2', B(65), bars(2), shape='fade')
    cb.dyn([(B(-1), 'pp'), (B(5), 'pp'), (B(13), 'p'), (B(21), 'p'), (B(29), 'mp'), (B(45), 'mf'),
            (B(52), 'mp'), (B(53), 'p'), (B(61), 'pp'), (B(66), 'pp')])
    vcd.dyn([(B(-1), 'pp'), (B(13), 'p'), (B(20), 'pp'), (B(53), 'pp'), (B(57), 'p'), (B(61), 'pp')])
    # the sea: one swell every three bars (7.5 s, inside the 6-12 s swell of the ambience)
    for L in (2, 5, 8, 11, 14, 17, 20, 23):
        ocean.note(36, B(L), bars(3) + 0.5)
    for L in (56, 59, 62):
        ocean.note(36, B(L), bars(3) + 0.5)
    ocean.dyn([(B(-1), 'p'), (B(12), 'p'), (B(20), 'pp'), (B(25), 'ppp'), (B(56), 'pp'), (B(62), 'p'),
               (B(65), 'p')])

    # ================================================================ L4: far calls
    hw = c.track('herd-horn (west)', 'hn1', 'sus', stem='L4', pan=-0.55, depth=30.0, humanize_ms=0.0)
    he = c.track('herd-horn (east)', 'hn1', 'sus', stem='L4', pan=0.6, depth=45.0, humanize_ms=0.0)
    hw.note('D4', B(1), 4.5, dyn='mf', shape='messa')
    he.note('A4', B(2, 2), 4.5, dyn='mf', shape='messa')                # the answer, a fifth up, further off
    ku = c.track('kulning (far)', 'kulning', 'ah', stem='L4')
    # call: scoop into A5, hold, fall a fourth to E5; answer: G5 falling a fifth to C5
    ku.note('A5', B(57), 5.0, dyn='mf', pitch_curve=[(0, -200), (0.35, 0), (4.0, 0), (5.0, -500)])
    ku.note('G5', B(59, 1), 4.5, dyn='mp', art='oh', pitch_curve=[(0, -150), (0.3, 0), (3.4, 0), (4.5, -700)])

    # ================================================================ L2: melody
    fid = c.track('fiddle', 'hardanger', 'sus', stem='L2', params=dict(gestr))
    # A: Gestr, alone
    fid.abc(THEME, start=B(5))
    orn(fid, 5, 2, 'liten:77')            # liten from F onto the tied E
    orn(fid, 7, 0, 'mordent:74')          # mordent on the C
    orn(fid, 9, 2, 'slide')               # slide into the high A
    fid.note('D4', B(8), 3.0)             # open D under the held A (double stop)
    fid.note('A3', B(12, 1), 2.0)         # open A under the last E
    # B1: open-string double-stop drones under the flute (half + quarter: a lilt)
    pairs = [('D4', 'A4'), ('D4', 'B4'), ('C5', 'E5'), ('A4', 'E5'), ('D4', 'A4'), ('F4', 'A4'), ('D4', 'B4'),
             ('A4', 'E5')]
    for i, pr in enumerate(pairs):
        L = 13 + i
        if i % 2 == 0:
            fid.note(list(pr), B(L), 2.0, dyn=None)
            fid.note(list(pr), B(L, 2), 1.0, accent=-8.0)
        else:
            fid.note(list(pr), B(L), 3.0)
    # B2: the wing in sequence
    fid.abc(WINGS_2, start=B(21))
    orn(fid, 21, 2, 'liten:77')
    orn(fid, 23, 2, 'slide')
    orn(fid, 25, 2, 'liten:83')
    orn(fid, 27, 2, 'slide')
    # C1: descant above the violins (long notes, liten ornaments)
    fid.seq([('A5', 3), ('G5', 3), ('E5', 3), ('E5', 2), (None, 1)], B(29))
    fid.seq([('C6', 3), ('B5', 3), ('A5', 3)], B(34))
    orn(fid, 29, 0, 'liten:83')
    orn(fid, 34, 0, 'liten:86')
    # C2: answers to the choir: the wing over its held notes
    fid.seq([('D4', 1), ('A4', 1), ('E5', 4)], B(38, 1))          # rests from L40 beat 2: breath before the build
    orn(fid, 38, 1, 'slide')
    # C2: compressed wings
    fid.abc(WINGS_1, start=B(41))
    orn(fid, 43, 2, 'liten:83')
    # D: Gestr an octave up, over everything; the last E lifts into E
    fid.abc(THEME, start=B(45), octave=1)
    orn(fid, 45, 2, 'liten:89')
    orn(fid, 47, 0, 'mordent:86')
    orn(fid, 49, 2, 'slide')
    for n in notes_at(fid, B(52, 1)):
        n.dur = 2.0 + bars(1)               # hold the open E into the airborne section
    # E: the wing alone, pp, held on the open strings into the loop seam
    fid.abc('L:1/8\nK:Ddor\nD2 A2 e2- | e6 |', start=B(61))
    orn(fid, 61, 2, 'liten:77')
    fid.note('A4', B(63), bars(2) - 0.25, shape='fade')
    fid.note('E5', B(63), bars(2) - 0.25, shape='fade')
    # ending: the wing an octave up, left open on E6
    fid.abc('L:1/8\nK:Ddor\nD2 A2 e2- | e6 |', start=B(65), octave=1)
    for n in notes_at(fid, B(65, 2)):
        n.shape = 'fade'
    fid.dyn([(B(5), 'p'), (B(7), 'mp'), (B(9), 'mf'), (B(10), 'mf'), (B(12), 'p'),
             (B(13), 'p'), (B(20), 'p'),
             (B(21), 'mp'), (B(25), 'mf'), (B(27), 'f'), (B(28, 2), 'mf'),
             (B(29), 'mp'), (B(33), 'mf'), (B(36), 'mp'),
             (B(38), 'mp'), (B(40), 'mp'), (B(41), 'mf'), (B(44), 'f'),
             (B(45), 'f'), (B(49), 105), (B(51), 'f'), (B(52), 'mf'), (B(53), 'mp'), (B(54), 'p'),
             (B(61), 'pp'), (B(62), 'p'), (B(63), 'pp'), (B(65), 'pp'), (B(66), 'pp')])

    fl = c.track('low flute', 'lowflute', 'sus', stem='L2', params=dict(gestr, breath_db=-22.0))
    fl.abc(THEME, start=B(13))
    for n in notes_at(fl, B(16)):
        n.dur = 2.6                          # breath before phrase 2
    orn(fl, 16, 0, 'liten:71')               # a cut from B onto the held A
    orn(fl, 13, 2, 'liten:77')
    # B2: joins the fiddle in unison for the last two wings (no ornaments: heterophony)
    fl.abc('L:1/8\nK:Ddor\nG2 d2 (a2- | a2 g2) e2 | A2 e2 (b2- | b ag ec) A |', start=B(25))
    for n in notes_at(fl, B(26, 2)):
        n.dur = 0.7                          # breath
    # C2: doubles the last two compressed wings
    fl.abc('L:1/8\nK:Ddor\nG2 d2 a2 | A2 e2 a2 |', start=B(43))
    fl.dyn([(B(13), 'p'), (B(15), 'mp'), (B(17), 'mf'), (B(19), 'mp'), (B(20, 2), 'p'),
            (B(25), 'mp'), (B(27), 'mf'), (B(28, 2), 'mp'), (B(43), 'mf'), (B(44, 2), 'f')])

    v1 = c.track('violins I', 'vln1', 'sus', stem='L2', params=dict(gestr))
    v1.abc(THEME_LEGATO, start=B(29))
    v1.abc(WINGS_1, start=B(41))
    v1.abc(THEME_LEGATO, start=B(45))
    v1.dyn([(B(29), 'mp'), (B(31), 'mf'), (B(33), 'mf'), (B(34), 'f'), (B(36), 'mp'),
            (B(41), 'mp'), (B(44, 2), 'f'), (B(45), 'f'), (B(49), 105), (B(51), 'f'), (B(52, 2), 'mp')])
    vlm = c.track('violas (melody)', 'vla', 'sus', stem='L2', params=dict(gestr), gain_db=-3.0)
    vlm.abc(THEME_LEGATO, start=B(29))
    vlm.abc(THEME_LEGATO, start=B(45))
    vlm.dyn([(B(29), 'mp'), (B(33), 'mf'), (B(36), 'mp'), (B(45), 'f'), (B(49), 'f'), (B(52, 2), 'mp')])
    harm = c.track('violins (harmonics)', 'vln1', 'harm', stem='L2', params=dict(gestr))
    harm.abc(AIRBORNE, start=B(53), octave=1)
    harm.dyn([(B(53), 'p'), (B(55), 'mp'), (B(56, 2), 'p')])

    # ================================================================ L1: harmony and motion
    hp = c.track('harp', 'harp', 'pluck', stem='L1')
    seq = (THEME_HARM + WINGS_HARM + THEME_HARM_CHOIR)            # L13-36
    for i, h in enumerate(seq):
        L = 13 + i
        pat = HARP[h]
        if L == 20:
            pat = pat[:3]                                          # breathe before the build
        up = 12 if L >= 29 else 0                                  # C1: above the men's choir
        if L == 35:
            pat, up = ['D4', 'G4', 'B4', 'A5', 'B4', 'G4'], 0           # no G3 against the tenors' A3
        for k, p in enumerate(pat):
            hp.note(P.name_to_midi(p) + up, B(L) + 0.5 * k, 0.5)
    # C2: Grid phrase 3 (sparser: root-fifth-ninth on beat 1, two answers)
    for L, pat in ((37, ['D3', 'A3', 'E4']), (38, ['G2', 'D3', 'A4']), (39, ['A2', 'E3', 'B4']),
                   (40, ['E3', 'B3', 'E4'])):
        for k, p in enumerate(pat):
            hp.note(p, B(L, 1 if L == 40 else 0) + 0.5 * k, 0.5)     # L40: with the cellos' E3, after the choir's D3
    for L, h in ((41, 'D5'), (42, 'F'), (43, 'G'), (44, 'Am9')):
        for k, p in enumerate(HARP[h]):
            hp.note(p, B(L) + 0.5 * k, 0.5)
    # D: rolled chords on beat 1, a high answer on beat 3
    for i, h in enumerate(THEME_HARM_CHOIR):
        L = 45 + i
        for k, p in enumerate(HARP_ROLL[h]):
            hp.note(p, B(L), 3.0, dt=0.028 * k)
        if L < 52:
            hp.note({'D5': 'A4', 'Em7/D': 'B4', 'C': 'G4', 'Am9': 'A4', 'Am7': 'E5', 'G': 'D5'}[h], B(L, 2), 1.0)
    # E: sparse open fifths
    for L, ch in ((53, ['A2', 'E3', 'E4']), (55, ['E3', 'E4', 'B4']), (57, ['A3', 'E4', 'B4']),
                  (59, ['C3', 'G3', 'D4', 'E4']), (61, ['D3', 'A3', 'E4'])):
        for k, p in enumerate(ch):
            hp.note(p, B(L), 3.0, dt=0.05 * k)
    for k, p in enumerate(['D2', 'A2', 'E3', 'A3', 'E4']):
        hp.note(p, B(65), 3.0, dt=0.045 * k)
    hp.dyn([(B(13), 'p'), (B(17), 'mp'), (B(21), 'mp'), (B(27), 'mf'), (B(29), 'mf'), (B(36), 'mp'),
            (B(37), 'p'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'f'), (B(52), 'mf'), (B(53), 'p'), (B(61), 'pp'),
            (B(65), 'p')])

    vc = c.track('cellos', 'vc', 'sus', stem='L1')
    vc.seq([('D3', 3), ('F2', 3), ('G2', 3), ('D3', 3)], B(17))                       # B1, sul tasto
    vc.seq([('D3', 6), ('F2', 3), ('C3', 3), ('G2', 6), ('A2', 3), ('G2', 3)], B(21))   # B2
    vc.seq([('D2', 6), ('C3', 3), ('A2', 3), ('D2', 3), ('A2', 3), ('G2', 3), ('D2', 3)], B(29))  # C1
    vc.seq([('D3', 4), ('G2', 2), ('A2', 4), ('E3', 2)], B(37))                       # C2 (Grid phrase 3)
    vc.seq([('D3', 3), ('F2', 3), ('G2', 3), ('A2', 2), ('C3', 1)], B(41))            # C2 (wings)
    vc.seq([('D2', 6), ('C3', 3), ('A2', 3), ('D2', 3), ('A2', 3), ('G2', 3), ('D2', 3)], B(45))  # D
    vc.dyn([(B(17), 'pp'), (B(20), 'p'), (B(21), 'p'), (B(27), 'mf'), (B(28, 2), 'f'), (B(29), 'mf'),
            (B(36), 'mp'), (B(37), 'p'), (B(40), 'p'), (B(41), 'mp'), (B(44), 'f'), (B(45), 'f'), (B(52), 'mf'),
            (B(53), 'p')])

    vla = c.track('violas', 'vla', 'sus', stem='L1')
    vla.seq([('A3', 6), ('B3', 3), ('A3', 3)], B(17))
    vla.seq([('A3', 3), ('B3', 3), ('A3', 3), ('G3', 3), ('B3', 6), ('C4', 3), ('B3', 3)], B(21))
    vla.seq([('A3', 6), ('B3', 3), ('A3', 2), ('C4', 1)], B(41))
    vla.dyn([(B(17), 'pp'), (B(21), 'p'), (B(28, 2), 'mf'), (B(37), 'p'), (B(41), 'mp'), (B(44, 2), 'mf')])

    v2 = c.track('violins II', 'vln2', 'sus', stem='L1')
    v2.seq([('E4', 6), ('C4', 6), ('D4', 3), ('E4', 6), ('D4', 3)], B(21))            # B2
    v2.seq([('A4', 3), ('B4', 3), ('G4', 3), ('E4', 3), ('A4', 3), ('C5', 3), ('D5', 3), ('A4', 3)], B(29))  # C1
    v2.seq([('A4', 3), ('C5', 3), ('B4', 3), ('C5', 3)], B(41))
    v2.seq([('A4', 3), ('B4', 3), ('G4', 3), ('E4', 3), ('A4', 3), ('C5', 3), ('D5', 3), ('A4', 3)], B(45))  # D
    v2.dyn([(B(21), 'p'), (B(27), 'mf'), (B(29), 'mp'), (B(33), 'mf'), (B(36), 'mp'), (B(37), 'p'),
            (B(41), 'mp'), (B(44), 'mf'), (B(45), 'f'), (B(52), 'mp')])

    hn = c.track('horns', 'hn', 'sus', stem='L1')
    for L, pr in zip(range(33, 37), [('D4', 'A4'), ('E4', 'A4'), ('D4', 'G4'), ('D4', 'A4')]):
        hn.note(list(pr), B(L), 3.0)
    for L, pr in zip(range(45, 53), [('D4', 'A4'), ('D4', 'B4'), ('C4', 'G4'), ('E4', 'A4'), ('D4', 'A4'),
                                     ('E4', 'A4'), ('D4', 'G4'), ('D4', 'A4')]):
        hn.note(list(pr), B(L), 3.0)
    hn.dyn([(B(33), 'p'), (B(35), 'mp'), (B(36, 2), 'p'), (B(45), 'mf'), (B(49), 'f'), (B(51), 'mf'),
            (B(52, 2), 'p')])

    tr = c.track('timpani (roll)', 'timp', 'roll', stem='L1')
    th = c.track('timpani', 'timp', 'hit', stem='L1')
    tr.note('D2', B(27), bars(2) - 0.1, shape='swell')
    th.note('D2', B(29), 1.0, dyn='mp')
    tr.note('D2', B(43), bars(2) - 0.1, shape='swell')
    th.note('D2', B(45), 1.0, dyn='mf')
    tr.note('D2', B(48, 1), 2.0 - 0.1, shape='swell')
    th.note('D2', B(49), 1.0, dyn='mf')
    tr.dyn([(B(27), 'mp'), (B(43), 'mf'), (B(48), 'mf')])

    ps = c.track('bowed psaltery', 'psaltery', 'bow', stem='L1')
    ps.abc(AIRBORNE, start=B(53))
    ps.dyn([(B(53), 'pp'), (B(55), 'p'), (B(56, 2), 'pp')])
    wg = c.track('wine glasses', 'glasses', 'slow', stem='L1')
    wg.note('A5', B(57), bars(2) - 0.2)
    wg.note('D6', B(59), bars(2) - 0.2)
    wg.dyn([(B(57), 'pp'), (B(59), 'p'), (B(60, 2), 'pp')])

    # ================================================================ L3: choir (Grid; no thirds anywhere)
    grid = {'grid_p123': True}
    ct = c.track('choir tenors', 'choir_t', 'oo', stem='L3', params=dict(grid))
    cbs = c.track('choir basses', 'choir_b', 'oh', stem='L3', params=dict(grid))
    ca = c.track('choir altos', 'choir_a', 'oh', stem='L3', params=dict(grid))
    cs = c.track('choir sopranos', 'choir_s', 'ah', stem='L3', params=dict(grid))

    def bass_art(art):
        return 'oh' if art == 'oo' else art      # VocalSet bass 'oo' is ~40 c flat on A#2/B2

    def grid12(L, art):
        for k, ((off, d), pt, pb) in enumerate(zip(GRID_EVENTS, GRID_T, GRID_B)):
            slur = k not in (4, 8)
            dd = d - (0.3 if k == 4 else 0.0)                     # breath at the end of phrase 1
            ct.note(pt, B(L) + off, dd, art=art, slur=slur)
            cbs.note(pb, B(L) + off, dd, art=bass_art(art), slur=slur)

    grid12(29, 'oo')
    # C2: Grid phrase 3, altos join (an octave above the tenors)
    for k, ((off, d), pa, pt, pb) in enumerate(zip(GRID3_EVENTS, GRID3_A, GRID3_T, GRID3_B)):
        slur = k < 5
        ca.note(pa, B(37) + off, d, art='oo', slur=slur)
        ct.note(pt, B(37) + off, d, art='oo', slur=slur)
        cbs.note(pb, B(37) + off, d, art='oh', slur=slur)
    # C2: the choir rises under the compressed wings (open fifths and fourths)
    ct.seq([('A3', 3), ('C4', 3), ('D4', 3), ('E4', 3)], B(41), art='ah')
    cbs.seq([('D3', 3), ('C3', 3), ('D3', 3), ('E3', 3)], B(41), art='ah')
    ca.seq([('A4', 3), ('A4', 3), ('G4', 3), ('A4', 3)], B(41), art='ah')
    # D: Grid 1-2 in the men; altos and sopranos hold the open-fifth air above
    grid12(45, 'ah')
    ca.seq([('A4', 3), ('B4', 3), ('G4', 3), ('A4', 8.7), (None, 0.3), ('G4', 3), ('A4', 3)], B(45), art='ah')
    cs.seq([('E5', 5.8), (None, 0.2), ('E5', 5.8), (None, 0.2), ('E5', 6), ('D5', 3), ('E5', 3)], B(45), art='ah')
    # E: the men fade under the harmonics
    ct.note('A3', B(53), bars(3) + 1.5, art='oo', shape='fade')
    cbs.note('E3', B(53), bars(3) + 1.5, art='oh', shape='fade')
    ct.dyn([(B(29), 'p'), (B(31), 'mp'), (B(35), 'mp'), (B(36, 2), 'p'), (B(37), 'mp'), (B(39), 'mf'),
            (B(40, 2), 'mp'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'mf'), (B(49), 'f'), (B(52), 'mf'),
            (B(53), 'p'), (B(56), 'pp')])
    cbs.dyn(list(ct.dyn_points))
    ca.dyn([(B(37), 'mp'), (B(39), 'mf'), (B(40, 2), 'mp'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'mf'),
            (B(49), 'f'), (B(52, 2), 'mp')])
    cs.dyn([(B(45), 'mp'), (B(49), 'mf'), (B(51), 'mf'), (B(52, 2), 'p')])

    # ================================================================ stems and combinations
    c.stem('L0', role='sea drone: basses/cellos pedal, ocean drum (Saga select plays this alone)')
    c.stem('L1', role='harmony and motion: harp, violins II, violas, cellos, horns, timpani, psaltery, glasses')
    c.stem('L2', role='melody: Hardanger-style fiddle, low flute, violins I, violas, harmonics')
    c.stem('L3', role='choir (Grid in organum); Act III colour, droppable for Act I/II saves',
           condition='act>=3 or new_saga_title')
    c.stem('L4', role='far calls: herd-horns D/A, kulning')
    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L2', 'L4'), ('L0', 'L1', 'L2', 'L3', 'L4')],
            default=('L0', 'L1', 'L2', 'L3', 'L4'))
    return c
