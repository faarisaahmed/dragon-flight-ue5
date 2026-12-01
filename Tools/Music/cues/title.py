"""mus_title: MAIN TITLE "Gestr" (title flyover / main menu), and its Act II variant.

MUSIC.md 4.1: "HF solo over Vc/Cb drone; Hp; far herd-horns D and A every 32
bars", three variants by the save's latest act (I: solo fiddle; II: Phrygian,
low strings and breath; III: fiddle over line-out choir humming Grid phrase 1).
New Saga uses I.

  mus_title       Acts I and III.  The default combination L0+L1+L2+L4 is the
                  Act I / New Saga chamber cue (fiddle, low flute, harp, bowed
                  psaltery, non-vibrato cellos, basses, far herd-horns, kulning).
                  Act III adds L3 (the choir humming Grid phrase 1, line-out)
                  and L5 (non-vibrato violin halos, horns, violin harmonics).
  mus_title_act2  Act II variant (separate cue, same tempo and bar grid): Gestr
                  in D Phrygian, low in the cellos, breath of the low flute.

72 bpm, 3/4 (one bar = 2.5 s = 120,000 samples), D Dorian.  A gentle springar
lean inside every bar (MUSIC.md 1.4; bar lines never move).  No F# anywhere,
Gestr never ends on D, Grid phrase 1 has no third.  Note shapes (fade, swell,
messa) are real amplitude envelopes in this cue (cue.shape_amp).

mus_title, loop-relative bars (L1 = first loop bar; cue bar = L + 2):

  intro  I1-I2   the sea: ocean drum, basses D2 and cellos A2 swell up
  A      L1-4    two far herd-horns answer each other: D4, then A3 further off
         L5-12   the fiddle alone: Gestr, core statement (ends on E)
  B1     L13-16  the low flute takes Gestr bars 1-4 (the fiddle drones A3/D4 below)
         L17-20  the fiddle answers with bars 5-8, the cadence turned to end on A;
                 harp rocking from L13 (metric accents, breaths), cellos at L17
  B2     L21-28  the wing in sequence on D, F, G, A; the flute joins at L25
  C1     L29-36  strain B: a new tune from Gestr's glide over C-Am-D-G (the flat
                 side), harp in quarters; the herd-horns again at L33 (32 bars on)
  C2     L37-40  the flute sings the glide in augmentation, the fiddle answers once
                 [III: the tenors lead Grid phrase 1, humming]
         L41-44  the wing compressed to one bar (D, F, G, A)
                 [III: the people answer phrase 1, men in unison]
  D      L45-53  Gestr an octave up over the flute's lower octave; bars 5-8
                 reharmonised over Grid's bass (G-A-C, then A) with bar 7
                 stretched to two bars; ends on E
                 [III: phrase 1 hummed in augmentation, altos join; violin halos, horns]
  E      L54-57  airborne: Gestr bars 5-6 x2 on bowed psaltery over A Aeolian
                 [III: doubled an octave up in violin harmonics]
         L58-60  two far kulning calls, wine glasses; bed A -> C
         L61-64  home to the D drone: the fiddle's wing alone, then A4+E5 held,
                 fading across the loop seam
  ending (2 bars) the wing on the low flute, D-A-E harp roll, left open on E6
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
THEME_1_4 = '''L:1/8
K:Ddor
D2 A2 (e2- | e3 f) (ed) | (c2 B)A G2 | A6 |'''
# bars 5-8 as the fiddle's answer to the flute: the cadence turned to end on A (the fifth)
ANSWER_5_8 = '''L:1/8
K:Ddor
A2 e2 (a2- | a2 g)e (dc) | (B2 A)G (EG | A6) |'''
# the climax form: bars 5-8 with bar 7 stretched to two bars (9 bars in all)
THEME_D = '''L:1/8
K:Ddor
D2 A2 (e2- | e3 f) (ed) | (c2 B)A G2 | A6 | A2 e2 (a2- | a2 g)e (dc) | (B4 A2 | G2) (E2 F2) | D2 E4 |'''
# strain B: the glide (bar 3) grown into an answering tune on the flat side; ends on A
STRAIN_B = '''L:1/8
K:Ddor
c2 g2 (a2- | a3 g) e2 | (d2 A2) c2- | (c2 B)A G2 | G2 d2 (e2- | e2 g2) (fe) | (d2 c)B (AG) | A6 |'''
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

# Grid phrase 1 (MUSIC.md 2.4): half notes against 3/4 (3/2 hemiola), and x1.5 for the climax
GRID1 = [('D3', 2), ('A3', 2), ('G3', 2), ('A3', 4), ('E3', 2)]
GRID1_D = [('D3', 3), ('A3', 3), ('G3', 3), ('A3', 6), ('E3', 3), ('A3', 6), ('D3', 3)]

# harp rocking figures (six eighths), voiced under the melody (tops at E4-G4)
HARP = {
    'D5': ['D3', 'A3', 'E4', 'A3', 'D4', 'A3'],
    'Em7/D': ['D3', 'B3', 'E4', 'B3', 'G3', 'B3'],
    'C': ['C3', 'G3', 'D4', 'G3', 'E4', 'G3'],
    'Am9': ['A2', 'E3', 'B3', 'E3', 'C4', 'E3'],
    'Am': ['A2', 'E3', 'C4', 'E3', 'A3', 'C4'],
    'Am7': ['A2', 'E3', 'G3', 'E3', 'C4', 'E3'],
    'F/A': ['A2', 'F3', 'C4', 'F3', 'A3', 'C4'],
    'F': ['F3', 'C4', 'G4', 'C4', 'A3', 'C4'],
    'G': ['G2', 'D3', 'A3', 'D3', 'B3', 'D3'],
    'Em7/G': ['G2', 'D3', 'B3', 'D3', 'E4', 'D3'],
    'Grise': ['G2', 'D3', 'G3', 'A3', 'B3', 'D4'],
    'Dsus2': ['D3', 'A3', 'E4', 'A3', 'D4', 'A3'],
    'A5': ['A2', 'E3', 'B3', 'E3', 'A3', 'E3'],
}
# metric weighting of a six-eighth figure (velocity offsets): strong 1, lighter 2 and 3, weak off-beats
HARP_ACCENT = [10, -4, 3, -5, 1, -6]
B1_HARM = ['D5', 'Em7/D', 'C', 'Am9', 'D5', 'F/A', 'G', 'A5']           # L13-20
B2_HARM = ['D5', 'Em7/D', 'F', 'C', 'G', 'Em7/G', 'Am9', 'Grise']       # L21-28
C1_HARM = ['C', 'Am7', 'Dsus2', 'G', 'Em7/G', 'C', 'G', 'A5']           # L29-36 (strain B)
# D: rolled chords, thinned to root, fifth and one colour above (L45-53)
D_ROLL = [['D2', 'A2', 'A3'], ['E3', 'A3', 'E4'], ['G2', 'D3', 'G3'], ['A2', 'E3', 'C4'], ['G2', 'D3', 'A3'],
          ['A2', 'E3', 'C4'], ['A2', 'E3', 'A3'], ['A2', 'E3', 'C4'], ['D2', 'A2', 'D3', 'A3']]

SUL_TASTO = [('lpf', 2500), ('peak', 3000, -4.0, 1.0)]
PSALTERY_EQ = [('hshelf', 6000, -6.0), ('lpf', 9000)]


def rebow(tr, max_qn=3.2):
    """Split notes longer than max_qn into slurred bows of the same pitch.  The Iowa violin slices
    and the bowed psaltery samples last about 2.5 s; held past that, the sampler's sustain swings by
    +-7 dB.  A fade over the whole note becomes consecutive 'ramp' segments of the same curve."""
    import math as _m
    out = []
    for n in tr.notes:
        if n.dur <= max_qn + 1e-9:
            out.append(n)
            continue
        k = int(_m.ceil(n.dur / max_qn))
        depth = None
        if n.shape and n.shape.startswith('fade'):
            depth = abs(float(n.shape.split(':')[1])) if ':' in n.shape else 40.0
        for i in range(k):
            q = type(n)(**{f: getattr(n, f) for f in n.__dataclass_fields__})
            q.start = n.start + i * n.dur / k
            q.dur = n.dur / k
            q.slur = True if i < k - 1 else n.slur
            q.orn = n.orn if i == 0 else ()
            q.pitch_curve = n.pitch_curve if i == 0 else None
            if depth is not None:
                c0 = -depth * 0.5 * (1 - _m.cos(_m.pi * i / k))
                c1 = -depth * 0.5 * (1 - _m.cos(_m.pi * (i + 1) / k))
                q.shape = f'ramp:{c0:.2f}:{c1:.2f}'
            elif n.shape in ('messa', 'swell'):
                q.shape = None
            out.append(q)
    tr.notes[:] = out
CHOIR_EQ = [('peak', 3000, -4.0, 1.0), ('lpf', 7000)]


def _helpers(c):
    def B(L, beat=0.0):
        """qn position of loop-relative bar L (L <= 0 is the intro, L > 64 the ending)."""
        return c.at(L + INTRO, beat)

    def bars(n):
        return c.bars_qn(n)

    def notes_at(tr, qn, pitch=None):
        return [n for n in tr.notes if abs(n.start - qn) < 1e-6 and (pitch is None or n.pitch == pitch)]

    def orn(tr, L, beat, o, pitch=None):
        hit = notes_at(tr, B(L, beat), pitch)
        if not hit:
            raise ValueError(f'{tr.name}: no note at L{L} beat {beat} for ornament {o}')
        for n in hit:
            n.orn = tuple(n.orn) + (o,)

    return B, bars, notes_at, orn


def build_title():
    c = Cue('mus_title', bpm=72, meter='3/4', bars=INTRO + LOOP + END, intro_bars=INTRO, ending_bars=END,
            category='wonder', act=1, space='title', title='Gestr (Main Title)',
            tags={'title', 'front_end', 'no_promo'}, lean=[0.355, 0.335, 0.31],
            notes='Main title, Acts I and III (New Saga plays the Act I combination). Fiddle alone over the sea; '
                  'flute and fiddle trade the tune; strain B; the wing; ends open on E.')
    c.shape_amp = True
    B, bars, notes_at, orn = _helpers(c)
    gestr = {'motifs': ('gestr',)}

    # ================================================================ L0: the sea drone
    cb = c.track('basses (pedal)', 'cb', 'sus', stem='L0', params={'copy_detune_scale': 0.4})
    vcd = c.track('cellos (drone)', 'vc_nv', 'sus', stem='L0', gain_db=-2.0,
                  params={'eq': SUL_TASTO, 'copy_detune_scale': 0.5})
    ocean = c.track('ocean drum', 'oceandrum', 'wash', stem='L0', gain_db=-3.0)
    # intro: the drone comes up out of the sea
    cb.note('D2', B(-1), bars(2) + 0.3, shape='swell')
    vcd.note('A2', B(-1, 2), bars(1) + 1.3, shape='swell')
    ocean.note(36, B(-1), bars(3) + 0.5)
    # A, B1 (L1-20): D2 pedal in 4-bar bows; the A2 drone staggered by two bars
    for L in (1, 5, 9, 13, 17, 21, 25, 29, 33, 37, 41, 45):
        cb.note('D2', B(L), bars(4) + 0.3)
    cb.note('D2', B(49), bars(5) - 0.1)
    vcd.note('A2', B(1), bars(2) + 0.3)
    for L in (3, 7, 11):
        vcd.note('A2', B(L), bars(4) + 0.3)
    vcd.note('A2', B(15), bars(4) - 0.2, shape='fade')                # gone before the cellos' G2 at L19
    # E: A Aeolian bed, then C, then home to D (the L61 bows overlap the next pass's L1 bows)
    cb.note('A1', B(54), bars(5) - 0.1)
    cb.note('C2', B(59), bars(2) - 0.1)
    cb.note('D2', B(61), bars(4) + 0.3)
    vcd.note('E2', B(54), bars(5) - 0.1, shape='swell')
    vcd.note('G2', B(59), bars(2) - 0.1)
    vcd.note('A2', B(61), bars(4) + 0.3)
    # ending: the drone fades for real, past the last bar line
    cb.note('D2', B(65), bars(3), shape='fade')
    vcd.note('A2', B(65), bars(3), shape='fade')
    cb.dyn([(B(-1), 'pp'), (B(5), 'pp'), (B(13), 'p'), (B(21), 'p'), (B(29), 'p'), (B(41), 'mp'), (B(45), 'mf'),
            (B(52), 'mp'), (B(54), 'p'), (B(61), 'pp'), (B(67), 'pp')])
    vcd.dyn([(B(-1), 'pp'), (B(13), 'p'), (B(20), 'pp'), (B(54), 'pp'), (B(58), 'p'), (B(61), 'pp'), (B(67), 'pp')])
    # the sea: one swell every three bars; the last swell of the pass overlaps the next pass's first
    for L in (2, 5, 8, 11, 14, 17, 20, 23):
        ocean.note(36, B(L), bars(3) + 0.5)
    for L in (57, 60, 63):
        ocean.note(36, B(L), bars(3) + 0.5)
    ocean.dyn([(B(-1), 'p'), (B(12), 'p'), (B(20), 'pp'), (B(25), 'ppp'), (B(57), 'pp'), (B(63), 'p'),
               (B(66), 'p')])

    # ================================================================ L4: far calls
    # Herd-horns D and A every 32 bars (L1, L33).  Both on the solo horn map within 2 semitones of a
    # sampled root (D4: C4 +2; A3: a root); the answer is the A below, from further off.  The west
    # horn speaks on beat 2, so its attack pre-roll never crosses the loop seam.
    hw = c.track('herd-horn (west)', 'hn1', 'sus', stem='L4', pan=-0.55, depth=30.0, humanize_ms=0.0)
    he = c.track('herd-horn (east)', 'hn1', 'sus', stem='L4', pan=0.6, depth=45.0, humanize_ms=0.0, gain_db=-2.0)
    for L in (1, 33):
        hw.note('D4', B(L, 1), 4.5, dyn='mf', shape='messa')
        he.note('A3', B(L + 1, 2), 4.5, dyn='mp', shape='messa')
    # kulning: a call across a valley (far, -15 dB), each fall a slur to a sung note, glide <= 2.1 st
    ku = c.track('kulning (call)', 'kulning', 'oh', stem='L4', gain_db=-15.0, pan=-0.35)
    ku.note('A5', B(57, 2), 3.0, dyn='mf', slur=True, pitch_curve=[(0, -150), (0.3, 0)])
    ku.note('G5', B(58, 2), 1.0, dyn='mf', slur=True, orn=('glide',))
    ku.note('E5', B(59), 2.5, dyn='mf', orn=('glide',), shape='fade:-15')
    ka = c.track('kulning (answer)', 'kulning', 'oh', stem='L4', gain_db=-17.0, pan=0.45, depth=55.0)
    ka.note('G5', B(60), 1.5, dyn='mp', slur=True, pitch_curve=[(0, -120), (0.3, 0)])
    ka.note('E5', B(60, 1.5), 1.0, dyn='mp', slur=True, orn=('glide',))
    ka.note('D5', B(60, 2.5), 2.5, dyn='mp', orn=('glide',), shape='fade:-15')

    # ================================================================ L2: melody
    fid = c.track('fiddle', 'hardanger', 'sus_clean', stem='L2',
                  params=dict(gestr, even=True, sympathetic_cap_db=-9.0), gain_db=3.0)
    # A: Gestr, alone
    fid.abc(THEME, start=B(5))
    orn(fid, 5, 2, 'liten:77')            # liten from F onto the tied E
    orn(fid, 7, 0, 'mordent:74')          # mordent on the C
    orn(fid, 9, 2, 'slide')               # slide into the high A
    fid.note('D4', B(8), 3.0, dyn='pp', shape='flat')      # open D under the held A (double stop)
    fid.note('A3', B(12, 1), 2.0, dyn='pp', shape='flat')  # open A under the last E
    # B1 (L13-16): open-string drones under the flute, never above it, never on its notes
    for L, pr in ((13, ['A3']), (14, ['A3', 'D4']), (15, ['A3']), (16, ['A3', 'D4'])):
        if len(pr) == 1:
            fid.note(pr[0], B(L), 2.0, dyn=26, shape='flat')
            fid.note(pr[0], B(L, 2), 1.0, dyn=22, shape='flat')
        else:
            fid.note(pr[0], B(L), 3.0, dyn=24, shape='flat')
            fid.note(pr[1], B(L), 3.0, dyn=28, shape='flat')
    # B1 (L17-20): the answer, bars 5-8, ending on A
    fid.abc(ANSWER_5_8, start=B(17))
    orn(fid, 17, 2, 'slide')
    orn(fid, 18, 2, 'mordent:76')
    # B2: the wing in sequence
    fid.abc(WINGS_2, start=B(21))
    orn(fid, 21, 2, 'liten:77')
    orn(fid, 23, 2, 'slide')
    orn(fid, 25, 2, 'liten:83')
    orn(fid, 27, 2, 'slide')
    # C1: strain B
    fid.abc(STRAIN_B, start=B(29))
    orn(fid, 29, 2, 'liten:83')
    orn(fid, 31, 2, 'mordent:74')
    orn(fid, 33, 2, 'slide')
    # C2: one answer to the flute's glide (the wing that steps instead of leaping), then a breath
    fid.seq([('C5', 1), ('G5', 1), ('A5', 4)], B(38, 1))
    orn(fid, 38, 2, 'liten:81')
    fid.abc(WINGS_1, start=B(41))
    orn(fid, 43, 2, 'liten:83')
    # D: Gestr an octave up, bars 5-8 reharmonised and bar 7 stretched; the last E held into E
    fid.abc(THEME_D, start=B(45), octave=1)
    orn(fid, 45, 2, 'liten:89')
    orn(fid, 47, 0, 'mordent:86')
    orn(fid, 49, 2, 'slide')
    orn(fid, 51, 0, 'liten:85')
    for n in notes_at(fid, B(53, 1)):
        n.dur = 2.0 + bars(1)
        n.shape = 'fade:-20'                 # re-bowed below (rebow)
    # L61-64: the wing alone, then the open A+E held, fading across the loop seam (to -18 dB at L2)
    fid.abc('L:1/8\nK:Ddor\nD2 A2 e2- | e6 |', start=B(61))
    orn(fid, 61, 2, 'liten:77')
    fid.note('A4', B(63), bars(2) + 0.3, dyn=26, shape='fade:-15')
    fid.note('E5', B(63), bars(2) + 0.3, dyn=32, shape='fade:-15')
    rebow(fid)
    fid.dyn([(B(5), 'p'), (B(7), 'mp'), (B(9), 'mf'), (B(10), 'mf'), (B(12), 'p'),
             (B(17), 'mp'), (B(18), 'mf'), (B(20), 'mp'),
             (B(21), 'mp'), (B(25), 'mf'), (B(27), 'f'), (B(28, 2), 'mf'),
             (B(29), 'mf'), (B(30), 'mf'), (B(33), 'mf'), (B(34), 'f'), (B(36), 'mp'),
             (B(38), 'mp'), (B(40), 'mp'), (B(41), 'mf'), (B(44), 'f'),
             (B(45), 'f'), (B(49), 100), (B(51), 'f'), (B(53), 'mf'), (B(54), 'mp'), (B(55), 'p'),
             (B(61), 'pp'), (B(62), 'p'), (B(63), 'pp'), (B(66), 'pp')])

    fl = c.track('low flute', 'lowflute', 'sus', stem='L2', params=dict(gestr, even=True, breath_db=-22.0),
                 gain_db=2.0)
    # B1: bars 1-4 (the call); the fiddle answers with 5-8
    fl.abc(THEME_1_4, start=B(13))
    orn(fl, 13, 2, 'liten:77')
    orn(fl, 16, 0, 'liten:71')               # a cut from B onto the held A
    # B2: joins the fiddle in unison for the last two wings (no ornaments: heterophony)
    fl.abc('L:1/8\nK:Ddor\nG2 d2 (a2- | a2 g2) e2 | A2 e2 (b2- | b ag ec) A |', start=B(25))
    for n in notes_at(fl, B(26, 2)):
        n.dur = 0.7                          # breath
    # C2: the glide in augmentation (Gestr bar 3, slowed), answered once by the fiddle
    fl.seq([('E5', 3), ('D5', 1.5), ('C5', 1.5), ('B4', 3), ('A4', 1.5), ('G4', 1.5)], B(37), slur=True)
    fl.notes[-1].slur = False
    # C2: doubles the last two compressed wings
    fl.abc('L:1/8\nK:Ddor\nG2 d2 a2 | A2 e2 a2 |', start=B(43))
    # D: bars 1-4 an octave below the fiddle (heterophony; the fiddle ornaments, the flute does not)
    fl.abc(THEME_1_4, start=B(45))
    for n in notes_at(fl, B(48)):
        n.dur = 2.6
    # E: the airborne line in unison with the psaltery (the flute gives it a fundamental)
    fl.abc(AIRBORNE, start=B(54))
    # ending: the wing from beat 2 (an attack on the ending's downbeat would lose its pre-roll to the
    # loop file), left open on E6
    fl.seq([('D5', 1), ('A5', 1)], B(65, 1), slur=True)
    fl.note('E6', B(66), bars(1) + 3.0, shape='fade')
    fl.dyn([(B(13), 'p'), (B(14), 'mp'), (B(15), 'mf'), (B(16), 'mp'),
            (B(25), 'mp'), (B(27), 'mf'), (B(28, 2), 'mp'),
            (B(37), 'mf'), (B(38), 'f'), (B(39, 2), 'mf'), (B(40, 2), 'mp'), (B(43), 'mf'), (B(44, 2), 'f'),
            (B(45), 'mf'), (B(48), 'mf'), (B(54), 'p'), (B(56), 'mp'), (B(57, 2), 'p'), (B(65), 'p'), (B(66), 'p')])

    ps = c.track('bowed psaltery', 'psaltery', 'bow', stem='L2', gain_db=1.0, params={'even': True, 'eq': PSALTERY_EQ})
    ps.abc(AIRBORNE, start=B(54))
    rebow(ps, 2.2)
    ps.dyn([(B(54), 'p'), (B(56), 'mp'), (B(57, 2), 'p')])

    # ================================================================ L1: harmony and motion
    hp = c.track('harp', 'harp', 'pluck', stem='L1', gain_db=-3.0, vel_jitter=3.0)

    def rock(L, h, mode='rock'):
        pat = HARP[h]
        for k, p in enumerate(pat):
            if mode == 'quarters' and k % 2:
                continue
            if mode == 'breathe' and k in (3, 5):
                continue
            if mode == 'half' and k >= 3:
                continue
            hp.note(p, B(L) + 0.5 * k, 1.0 if mode == 'quarters' else 0.5, accent=HARP_ACCENT[k] / 1.5)

    for i, h in enumerate(B1_HARM + B2_HARM):
        L = 13 + i
        mode = 'half' if L == 20 else ('breathe' if i % 4 == 3 else 'rock')
        rock(L, h, mode)
    for i, h in enumerate(C1_HARM):                                   # strain B: quarters, room for the tune
        rock(29 + i, h, 'quarters')
    # C2: root-fifth-ninth on beat 1 (L40: after the choir's E)
    for L, pat in ((37, ['D3', 'A3', 'E4']), (38, ['G2', 'D3', 'A3']), (39, ['A2', 'E3', 'E4']),
                   (40, ['E3', 'B3', 'E4'])):
        for k, p in enumerate(pat):
            hp.note(p, B(L, 1 if L == 40 else 0) + 0.5 * k, 0.5, accent=HARP_ACCENT[k] / 1.5)
    for L, h in ((41, 'D5'), (42, 'Am'), (43, 'G'), (44, 'Am9')):
        rock(L, h, 'breathe' if L == 44 else 'rock')
    for i, ch in enumerate(D_ROLL):
        for k, p in enumerate(ch):
            hp.note(p, B(45 + i), 3.0, dt=0.03 * k)
    # E: sparse open fifths
    for L, ch in ((54, ['A2', 'E3', 'E4']), (56, ['E3', 'A3', 'E4']), (58, ['A2', 'E3', 'B3']),
                  (59, ['C3', 'G3', 'D4', 'E4']), (61, ['D3', 'A3']), (63, ['D3', 'A3'])):
        for k, p in enumerate(ch):
            hp.note(p, B(L), 3.0, dt=0.05 * k)
    for k, p in enumerate(['D2', 'A2', 'E3', 'A3', 'E4']):
        hp.note(p, B(65), 3.0, dt=0.045 * k)
    hp.dyn([(B(13), 'p'), (B(17), 'mp'), (B(21), 'mp'), (B(27), 'mf'), (B(29), 'mp'), (B(36), 'mp'),
            (B(37), 'pp'), (B(40, 2), 'p'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'mf'), (B(52), 'mp'), (B(54), 'p'), (B(61), 'pp'),
            (B(65), 'p')])

    vc = c.track('cellos', 'vc_nv', 'sus', stem='L1', params={'eq': SUL_TASTO})     # sul tasto, non-vibrato
    vc.seq([('D3', 3), ('A2', 3), ('G2', 3), ('A2', 3)], B(17))                     # B1 answer (F/A at L18)
    vc.seq([('D3', 6), ('F3', 3), ('C3', 3), ('G2', 6), ('A2', 3), ('G2', 3)], B(21))   # B2
    vc.seq([('C3', 3), ('A2', 3), ('D3', 3), ('G2', 3), ('E3', 3), ('C3', 3), ('G2', 3), ('A2', 3)], B(29))  # C1
    vc.seq([('D3', 4), ('G2', 2), ('A2', 4), ('E3', 2)], B(37))                     # C2: Grid's bass in hemiola
    vc.seq([('D3', 3), ('A2', 3), ('G2', 3), ('A2', 2), ('C3', 1)], B(41))          # C2: wings
    # D: rising against the falling tune (D-E-G-A), then Grid's bass G-A under bars 5-6, A under the stretch
    vc.seq([('D3', 3), ('E3', 3), ('G3', 3), ('A3', 3), ('G2', 2), ('A2', 2), ('C3', 2), ('A2', 6), ('D3', 3)],
           B(45))
    vc.dyn([(B(17), 'pp'), (B(20), 'p'), (B(21), 'p'), (B(27), 'mf'), (B(28, 2), 'mf'), (B(29), 'mp'),
            (B(36), 'mp'), (B(37), 'p'), (B(40), 'p'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'mf'), (B(52), 'mp'),
            (B(54), 'p')])

    wg = c.track('wine glasses', 'glasses', 'slow', stem='L1')
    wg.note('E5', B(58), bars(2) - 0.2)
    wg.note('D6', B(60), bars(2) - 0.2, shape='fade')
    wg.dyn([(B(58), 'pp'), (B(60), 'p'), (B(61, 2), 'pp')])

    # ================================================================ L3: choir (Act III; Grid phrase 1 only)
    grid = {'grid_p123': True, 'even': True, 'eq': CHOIR_EQ}
    ct = c.track('choir tenors', 'choir_t', 'oo', stem='L3', params=dict(grid), gain_db=-8.0)
    cbs = c.track('choir basses', 'choir_b', 'oo', stem='L3', params=dict(grid), gain_db=-9.0)
    ca = c.track('choir altos', 'choir_a', 'oo', stem='L3', params=dict(grid), gain_db=-10.0)

    def line(tr, items, start, octave=0, dt=0.0, orn_first=()):
        t = start
        for k, (p, d) in enumerate(items):
            tr.note(P.name_to_midi(p) + 12 * octave, t, d - (0.25 if k == len(items) - 1 else 0.0),
                    slur=k < len(items) - 1, dt=dt, orn=orn_first if k == 0 else ())
            t += d

    # C2: the tenors lead (line-out), the men answer in unison, each a little apart in time
    line(ct, GRID1, B(37))
    line(ct, GRID1, B(41), orn_first=('slide',))
    line(cbs, GRID1, B(41), dt=0.05)
    # D: phrase 1 in augmentation; the altos join an octave up
    line(ct, GRID1_D, B(45))
    line(cbs, GRID1_D, B(45), dt=0.04)
    line(ca, GRID1_D, B(45), octave=1, dt=0.07, orn_first=('slide',))
    # E: the open A/E hum fades under the psaltery
    ct.note('A3', B(54), bars(3), shape='fade')
    cbs.note('E3', B(54), bars(3), shape='fade', dt=0.05)
    ct.dyn([(B(37), 'p'), (B(39), 'mp'), (B(40, 2), 'p'), (B(41), 'mp'), (B(44), 'mf'), (B(45), 'mp'),
            (B(49), 'mp'), (B(52), 'p'), (B(54), 'p')])
    cbs.dyn(list(ct.dyn_points))
    ca.dyn([(B(45), 'p'), (B(49), 'p'), (B(52), 'pp')])

    # ================================================================ L5: Act III strings and horns
    ha = c.track('violins (halo, upper)', 'vln_nv', 'sus', stem='L5', gain_db=-7.0,
                 params={'even': True, 'eq': SUL_TASTO})
    hb = c.track('violins (halo, lower)', 'vln_nv', 'sus', stem='L5', gain_db=-8.0,
                 params={'even': True, 'eq': SUL_TASTO})
    ha.seq([('E6', 12), ('D6', 6), ('E6', 6)], B(29))
    ha.seq([('E5', 11), ('D5', 12), ('E5', 3)], B(45, 1))
    hb.seq([('A4', 6), ('G4', 3), ('A4', 15), ('A4', 3)], B(45))
    for tr in (ha, hb):
        tr.notes[-1].shape = 'fade'
        tr.notes[-1].dur += bars(1)
        for n in tr.notes[:-1]:
            n.slur = True
        rebow(tr)
    ha.dyn([(B(29), 'pp'), (B(33), 'p'), (B(36), 'pp'), (B(45), 'p'), (B(49), 'mp'), (B(53), 'p')])
    hb.dyn([(B(45), 'p'), (B(49), 'mp'), (B(53), 'p')])
    hn = c.track('horns', 'hn', 'sus', stem='L5', gain_db=-9.0)
    # C1: enter only after the herd-horns' pair has sounded (L35), on its own pitches, then rest
    for L, pr in ((35, ('D4',)), (36, ('A3',)),
                  (45, ('G3', 'D4')), (46, ('A3', 'C4')), (47, ('G3', 'D4')), (48, ('A3', 'C4')),
                  (49, ('A3', 'C4')), (50, ('G3', 'C4')), (51, ('A3',)), (52, ('A3', 'C4'))):
        hn.note(list(pr), B(L), 3.0)
    hn.dyn([(B(33), 'p'), (B(35), 'mp'), (B(36, 2), 'p'), (B(45), 'mp'), (B(49), 'mf'), (B(51), 'mp'),
            (B(52, 2), 'p')])
    harm = c.track('violins (harmonics)', 'vln1', 'harm', stem='L5', gain_db=-3.0,
                   params={'even': True, 'eq': [('hpf', 600)]})
    harm.abc(AIRBORNE, start=B(54), octave=1)
    harm.dyn([(B(54), 'p'), (B(56), 'mp'), (B(57, 2), 'p')])

    # ================================================================ stems and combinations
    c.stem('L0', role='sea drone: basses pedal, non-vibrato cellos drone, ocean drum (Saga select plays this alone)')
    c.stem('L1', role='harmony and motion: harp, non-vibrato cellos (sul tasto), wine glasses')
    c.stem('L2', role='melody: Hardanger-style fiddle, low flute, bowed psaltery')
    c.stem('L3', role='choir humming Grid phrase 1, line-out (Act III only)', condition='act>=3')
    c.stem('L4', role='far calls: herd-horns D and A (L1, L33), kulning')
    c.stem('L5', role='Act III strings and horns: non-vibrato violin halos, horns, violin harmonics',
           condition='act>=3')
    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L2', 'L4'),
             ('L0', 'L1', 'L2', 'L3', 'L4'), ('L0', 'L1', 'L2', 'L3', 'L4', 'L5')],
            default=('L0', 'L1', 'L2', 'L4'))
    return c


# ==================================================================== Act II variant
# Gestr hooded (MUSIC.md 2.1): E becomes Eb throughout, played low in the cellos, slow
THEME_PHR = '''L:1/8
K:Dphr
D2 A2 (e2- | e3 f) (ed) | (c2 B)A G2 | A6 | A2 e2 (a2- | a2 g)e (dc) | (B2 A)G (EF | D2) E4 |'''
# bars 5-8 in augmentation (x2): eight bars
PHR_5_8_AUG = '''L:1/8
K:Dphr
A4 e4 (a4- | a4 g2) e2 (d2 c2) | (B4 A2) G2 (E2 F2 | D4) E8 |'''


def build_act2():
    c = Cue('mus_title_act2', bpm=72, meter='3/4', bars=2 + 32 + 2, intro_bars=2, ending_bars=2,
            category='wonder', act=2, space='title', title='Gestr (Main Title, Act II)',
            tags={'title', 'front_end', 'no_promo'},
            notes='Act II title variant: D Phrygian, Gestr low in non-vibrato cellos, breath of the low flute, '
                  'the sea drone. Ends open on Eb.')
    c.shape_amp = True
    c.variant = {'of': 'mus_title', 'condition': 'latest_act==2 and not new_saga_title'}
    B_, bars, notes_at, orn = _helpers(c)

    def B(L, beat=0.0):
        return c.at(L + 2, beat)

    gestr = {'motifs': ('gestr',)}
    cb = c.track('basses (pedal)', 'cb', 'sus', stem='L0', params={'copy_detune_scale': 0.4}, gain_db=-3.0)
    vcd = c.track('cellos (drone)', 'vc_nv', 'sus', stem='L0', gain_db=-3.0,
                  params={'eq': SUL_TASTO, 'copy_detune_scale': 0.5})
    ocean = c.track('ocean drum', 'oceandrum', 'wash', stem='L0', gain_db=-4.0)
    cb.note('D2', B(-1), bars(2) + 0.3, shape='swell')
    vcd.note('D3', B(-1, 2), bars(1) + 1.3, shape='swell')
    ocean.note(36, B(-1), bars(3) + 0.5)
    # a D-only drone: an A2 fifth would rub every Bb and Eb colour above it
    for L in range(1, 33, 4):
        cb.note('D2', B(L), bars(4) + 0.3)
    vcd.note('D3', B(1), bars(2) + 0.3)
    for L in (3, 7, 11, 15, 19, 23, 27):
        vcd.note('D3', B(L), bars(4) + 0.3)
    vcd.note('D3', B(31), bars(2) + 0.3)
    cb.note('D2', B(33), bars(3), shape='fade')
    vcd.note('D3', B(33), bars(3), shape='fade')
    cb.dyn([(B(-1), 'pp'), (B(5), 'p'), (B(21), 'mp'), (B(29), 'p'), (B(35), 'pp')])
    vcd.dyn([(B(-1), 'pp'), (B(5), 'pp'), (B(21), 'p'), (B(29), 'pp')])
    for L in (2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32):
        ocean.note(36, B(L), bars(3) + 0.5)
    ocean.dyn([(B(-1), 'p'), (B(10), 'pp'), (B(26), 'pp'), (B(32), 'p')])

    hw = c.track('herd-horn (west)', 'hn1', 'sus', stem='L4', pan=-0.55, depth=40.0, humanize_ms=0.0, gain_db=-3.0)
    he = c.track('herd-horn (east)', 'hn1', 'sus', stem='L4', pan=0.6, depth=55.0, humanize_ms=0.0, gain_db=-5.0)
    hw.note('D4', B(1, 1), 4.5, dyn='mp', shape='messa')
    he.note('A3', B(2, 2), 4.5, dyn='p', shape='messa')

    # L2: the cellos carry Gestr, hooded, in the tenor; the flute breathes fragments of the wing
    mel = c.track('cellos (Gestr)', 'vc_nv', 'sus', stem='L2', params=dict(gestr, even=True, eq=[('lpf', 3500)]),
                  gain_db=2.0)
    mel.abc(THEME_PHR, start=B(5), octave=-1)
    orn(mel, 9, 2, 'slide')
    mel.abc(PHR_5_8_AUG, start=B(21), octave=-1)
    mel.dyn([(B(5), 'p'), (B(9), 'mp'), (B(11), 'p'), (B(21), 'mp'), (B(25), 'mf'), (B(27), 'mp'), (B(29), 'p')])
    fl = c.track('low flute (breath)', 'lowflute', 'sus', stem='L2',
                 params=dict(even=True, breath_db=-15.0, breath_band=(800, 6000)), gain_db=2.0)
    fl.seq([('D4', 1), ('A4', 1), ('D#5', 4)], B(13, 1), slur=True)
    fl.notes[-1].shape = 'fade'
    fl.notes[-1].slur = False
    fl.seq([('C5', 3), ('A#4', 3), ('A4', 6)], B(16), slur=True)
    fl.notes[-1].shape = 'fade'
    fl.notes[-1].slur = False
    fl.seq([('D4', 1), ('A4', 1), ('D#5', 7)], B(30, 1), slur=True)
    fl.notes[-1].shape = 'fade'
    fl.notes[-1].slur = False
    fl.dyn([(B(13), 'p'), (B(17), 'pp'), (B(30), 'pp')])

    # L1: low strings and a sparse harp (Phrygian colours over the D pedal: Eb, Cm/D, Bb/D)
    # (the Iowa viola map has 15-25 dB jumps between slices: a tenor cello desk instead)
    vla = c.track('cellos (tenor pad, sul tasto)', 'vc_nv', 'sus', stem='L1', gain_db=-4.0,
                  params={'eq': SUL_TASTO, 'even': True})
    vla.seq([('A3', 6), ('A#3', 6), ('G3', 6), ('A3', 6)], B(13))
    vla.notes[-1].shape = 'fade'
    vla.dyn([(B(13), 'pp'), (B(17), 'p'), (B(20), 'pp')])
    hp = c.track('harp', 'harp', 'pluck', stem='L1', gain_db=-6.0, vel_jitter=3.0)
    for L, ch in ((13, ['D2', 'A2', 'D#3']), (15, ['G2', 'D3', 'A#3']), (17, ['D2', 'A2', 'G3']),
                  (19, ['G3', 'C4', 'D#4']), (21, ['D2', 'A2', 'D#3']), (25, ['A#2', 'F3', 'C4']),
                  (29, ['D2', 'A2', 'D#3']), (33, ['D2', 'A2', 'D#3', 'A3'])):
        for k, p in enumerate(ch):
            hp.note(p, B(L), 3.0, dt=0.06 * k)
    hp.dyn([(B(13), 'p'), (B(29), 'pp')])
    # ending: the cellos' wing, left open on Eb
    end = c.track('cellos (ending)', 'vc_nv', 'sus', stem='L2', params=dict(gestr, eq=[('lpf', 3500)]))
    end.seq([('D3', 1), ('A3', 1), ('D#4', 4)], B(33), slur=True)
    end.notes[-1].shape = 'fade'
    end.notes[-1].slur = False
    end.notes[-1].dur += bars(1)
    end.dyn([(B(33), 'p')])

    c.stem('L0', role='sea drone: basses pedal, non-vibrato cellos drone, ocean drum')
    c.stem('L1', role='low strings and sparse harp (Phrygian colours)')
    c.stem('L2', role='melody: Gestr hooded in the cellos, low flute breath')
    c.stem('L4', role='far herd-horns D and A')
    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L2'), ('L0', 'L1', 'L2', 'L4')],
            default=('L0', 'L1', 'L2', 'L4'))
    return c


def build():
    return [build_title(), build_act2()]
