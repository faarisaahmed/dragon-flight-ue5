"""SKETCH Title A, "Soaring": a warm, singable main-title candidate (not a game cue).

3/4, 96 bpm (bar 1.875 s), D major with a Mixolydian close (C - G - D).  37 bars, about 70 s.

The tune (16 bars, a a' b a''), one voice at a time:
  a    D E F# | A  G | F# E D | E  (half close on A)       hook: long-short-long step up (D. E F#)
  a'   D E F# | B  A | G F# E | D  (full close)            the B is the first characterful leap (a 4th)
  b    A B C# | D C# | B C# D | E  (hook in sequence, rising to the peak E, half close on A)
  a''  D C# B | A F# | G F# E | D  (the hook turned downward, perfect cadence G - A - D)

  bars 1-2    harp alone, rolling eighths on D; the cello's pickup
  bars 3-18   statement: SOLO CELLO (high register, A3-E5) over harp, soft violas and basses
  bars 19-34  restatement: VIOLINS I an octave up (A4-E6); cellos take a counter-melody that moves
              when the tune holds; horns, violins II, violas; trombones, tuba and timpani from the
              b phrase; the climax is the return (bar 31) after the peak E6 (bar 30)
  bars 35-37  coda: the solo cello again, the hook over C and G (bVII - IV), home on a D chord
"""
from score import Cue
import arrange as A

THEME = '''L:1/8
K:D
(D3 E F2 | A4 G2 | F3 E D2 | E4) z A, | (D3 E F2 | B4 A2 | G3 F E2 | D4) z F | (A3 B c2 | d4 c2 | B3 c d2 | e6) |
(d3 c B2 | A4 F2 | G3 F E2 | D6) |'''
CHORDS = 'D | F#m | Bm | A | D | G | Em:2 A:1 | D | F#m | Bm | G | A | Bm | D/A | G:2 A:1 | D'
# the cellos' counter-melody under the restatement (qn), one bar per list
COUNTER = [[('F#3', 2), ('A3', 1)], [('C#4', 3)], [('D4', 2), ('B3', 1)], [('C#4', 1), ('B3', 1), ('A3', 1)],
           [('A3', 3)], [('B3', 2), ('D4', 1)], [('E4', 2), ('C#4', 1)], [('D4', 1), ('E4', 1), ('F#4', 1)],
           [('C#4', 3)], [('D4', 2), ('B3', 1)], [('B3', 2), ('D4', 1)], [('C#4', 1), ('D4', 1), ('E4', 1)],
           [('F#4', 3)], [('F#4', 1), ('E4', 1), ('D4', 1)], [('D4', 2), ('C#4', 1)], [('D4', 3)]]
HOOK = [(0, 1.5), (2, 0.5), (4, 1.0)]          # D. E F#: dotted quarter, eighth, quarter, rising by step


def build():
    c = Cue('sk_title_a', bpm=96, meter='3/4', bars=37, category='soundtrack', act=1, loop=False, space='title',
            tags={'sketch', 'no_promo'}, title='Title A, Soaring', tail_s=4.0)
    c.shape_amp = True
    c.deliver = 'Title_A_soaring'
    c.analysis = {'lead': ['solo cello (lead)', 'violins I (lead)', 'solo violin (lead)'], 'lead_stems': ['lead'], 'hook': HOOK, 'ride': (4.0, 6.0),
                  'key': ('D', 'major'),
                  'balance': {'harp': -6, 'violas': -11, 'cellos (counter)': -7, 'violins II': -11, 'basses': -10,
                              'horns': -10, 'trombones': -11, 'tuba': -13, 'timpani': -9, 'timpani roll': -12,
                              'suspended cymbal': -12, 'bass drum': -10}}
    c.section('intro', 1, 2)
    c.section('statement', 3, 16)
    c.section('restatement', 19, 16)
    c.section('coda', 35, 3)

    # ------------------------------------------------------------ lead
    vc1 = c.track('solo cello (lead)', 'vc_solo', 'sus', stem='lead', gain_db=8.0, humanize_ms=6)
    vc1.note('A3', c.at(2, 2.5), 0.5, slur=True)                       # pickup
    vc1.abc(THEME, start=c.at(3))
    vc1.notes[-1].dur = 2.5                                            # breathe before the violins' pickup
    vc1.dyn([(c.at(2, 2), 66), (c.at(4), 74), (c.at(6), 70), (c.at(8), 76), (c.at(10), 72), (c.at(11), 78),
             (c.at(14), 92), (c.at(15), 84), (c.at(17), 76), (c.at(18, 2), 62)])
    # the restatement: the violins I section with the leader (solo violin) on the line; the section's
    # samples have a 30 dB hole from D#6 up (VSCO ensemble), so it takes the E6 an octave down there
    vn = c.track('violins I (lead)', 'vln1', 'sus', stem='lead', gain_db=8.0, humanize_ms=5)
    vs = c.track('solo violin (lead)', 'vln_solo', 'sus', stem='lead', gain_db=4.0, humanize_ms=4,
                 params={'even': True})
    for tr in (vn, vs):
        tr.note('A4', c.at(18, 2.5), 0.5, slur=True)
        tr.abc(THEME, start=c.at(19), octave=1)
        tr.notes[-1].dur = 3.0
    for n in vn.notes:
        if n.pitch > 86:
            n.pitch -= 12
    vn.dyn([(c.at(18, 2), 78), (c.at(19), 84), (c.at(22), 82), (c.at(23), 88), (c.at(26), 86), (c.at(27), 92),
            (c.at(30), 112), (c.at(31), 110), (c.at(33), 104), (c.at(34, 2), 96)])
    vs.dyn(list(vn.dyn_points))
    # coda: the cello, the hook over C and G, home on D
    vc1.abc('L:1/8\nK:D\n(=c3 d e2 | B4 =c2 | d6) |', start=c.at(35))
    vc1.notes[-1].dur = 4.5
    vc1.notes[-1].shape = 'fade:-12'
    vc1.dyn([(c.at(35), 74), (c.at(36), 72), (c.at(37), 64)])

    # ------------------------------------------------------------ harmony
    ch = A.chart(CHORDS, 3, c) + A.chart(CHORDS, 19, c)
    intro = A.chart('D | D', 1, c)
    coda = A.chart('C | G | D', 35, c)
    allc = intro + ch + coda

    hp = c.track('harp', 'harp', 'pluck', stem='acc', gain_db=-1.0, humanize_ms=4, vel_jitter=3.0)
    bass_h = A.Bass('D2', 'C#3')
    for s, d, sym in allc:
        tones = A.chord_tones(sym, 'D3', 'C#4')
        b = bass_h(sym)
        n8 = int(round(d / 0.5))
        pat = [b] + [tones[i % len(tones)] for i in (0, 1, 2, 3, 2)]
        # descend from the top of the figure on the way back
        if len(tones) >= 4:
            pat = [b, tones[0], tones[1], tones[2], tones[3], tones[2]]
        for k in range(n8):
            if s >= c.at(37) and k > 0:
                break
            acc = 8 if k == 0 else (-3 if k % 2 else 0)
            hp.note(pat[k % 6], s + 0.5 * k, 1.0, accent=acc)
    for k, p in enumerate(['D2', 'A2', 'D3', 'F#3', 'A3', 'D4', 'F#4', 'A4']):
        hp.note(p, c.at(37), 6.0, dt=0.035 * k)
    hp.dyn([(0, 54), (c.at(3), 50), (c.at(11), 56), (c.at(15), 52), (c.at(19), 58), (c.at(27), 64), (c.at(31), 70),
            (c.at(35), 54), (c.at(37), 58)])

    cb = c.track('basses', 'cb', 'sus', stem='acc', gain_db=0.0, humanize_ms=4)
    bass = A.Bass('D2', 'C#3')
    for s, d, sym in allc:
        if s < c.at(3):
            continue
        cb.note(bass(sym), s, d - 0.08)
    cb.dyn([(c.at(3), 44), (c.at(11), 52), (c.at(15), 46), (c.at(19), 56), (c.at(27), 66), (c.at(31), 80),
            (c.at(35), 54), (c.at(37), 50)])

    va = c.track('violas', 'vla', 'sus', stem='acc', gain_db=-2.0, humanize_ms=5)
    vv = A.Voicer('C#3', 'D4', 3, top='A3')
    for s, d, sym in allc:
        if s < c.at(3):
            continue
        va.note(vv(sym), s, d - 0.06)
    va.dyn([(c.at(3), 36), (c.at(11), 44), (c.at(15), 40), (c.at(19), 50), (c.at(27), 58), (c.at(31), 68),
            (c.at(35), 46), (c.at(37), 44)])

    # restatement: cellos' counter-melody
    vcs = c.track('cellos (counter)', 'vc', 'sus', stem='acc', gain_db=-1.0, humanize_ms=6)
    for i, bar in enumerate(COUNTER):
        t = c.at(19 + i)
        for k, (p, d) in enumerate(bar):
            vcs.note(p, t, d, slur=True)
            t += d
    vcs.notes[-1].slur = False
    vcs.note(['D3', 'A3'], c.at(37), 4.0, shape='fade')
    vcs.dyn([(c.at(19), 60), (c.at(26), 66), (c.at(27), 70), (c.at(30), 82), (c.at(31), 86), (c.at(34), 76),
             (c.at(37), 52)])

    v2 = c.track('violins II', 'vln2', 'sus', stem='acc', gain_db=-3.0, humanize_ms=5)
    v2v = A.Voicer('D4', 'C#5', 2, top='A4')
    for s, d, sym in A.chart(CHORDS, 19, c):
        v2.note(v2v(sym), s, d - 0.06)
    v2.note(['D5', 'F#5', 'A5'], c.at(37), 4.5, shape='fade')
    v2.dyn([(c.at(19), 44), (c.at(27), 56), (c.at(30), 70), (c.at(31), 74), (c.at(34), 64), (c.at(37), 46)])

    hn = c.track('horns', 'hn', 'sus', stem='acc', gain_db=-10.0, humanize_ms=8)
    hv = A.Voicer('C#3', 'D4', 3)
    for s, d, sym in A.chart(CHORDS, 19, c) + coda:
        hn.note(hv(sym), s, d - 0.1)
    hn.dyn([(c.at(19), 46), (c.at(23), 52), (c.at(27), 62), (c.at(30), 84), (c.at(31), 92), (c.at(34), 80),
            (c.at(35), 54), (c.at(37), 46)])

    tb = c.track('trombones', 'tbn', 'sus', stem='acc', gain_db=-5.0, humanize_ms=8)
    tu = c.track('tuba', 'tba', 'sus', stem='acc', gain_db=-3.0, humanize_ms=8)
    tbv = A.Voicer('A2', 'F3', 2)
    tub = A.Bass('F#1', 'E2')
    for s, d, sym in A.chart(CHORDS, 19, c)[10:]:          # from the b phrase (bar 27)
        tb.note(tbv(sym), s, d - 0.12)
        tu.note(tub(sym), s, d - 0.12)
    for tr in (tb, tu):
        tr.dyn([(c.at(27), 50), (c.at(30), 82), (c.at(31), 90), (c.at(34), 78)])

    tp = c.track('timpani', 'timp', 'hit', stem='acc', gain_db=0.0, humanize_ms=3)
    tr_ = c.track('timpani roll', 'timp', 'roll', stem='acc', gain_db=-6.0)
    tr_.note('A2', c.at(18, 1), 2.0, shape='swell')
    for b_, p, v in ((19, 'D3', 70), (23, 'D3', 66), (27, 'F#2', 74), (31, 'B2', 96), (33, 'D3', 84), (34, 'A2', 80),
                     (34.6667, 'D3', 90)):
        tp.note(p, c.at(int(b_), (b_ % 1) * 3), 1.0, dyn=v)
    tr_.note('A2', c.at(29), c.bars_qn(2), shape='swell')
    tr_.note('D3', c.at(37), 4.0, shape='fade')
    tr_.dyn([(c.at(18), 50), (c.at(29), 60), (c.at(30, 2), 92), (c.at(37), 46)])

    cy = c.track('suspended cymbal', 'suscym', 'hit', stem='acc', gain_db=-5.0)
    cy.note(36, c.at(31), 4.0, dyn=82)
    bd = c.track('bass drum', 'bd', 'hit', stem='acc', gain_db=0.0)
    bd.note(36, c.at(31), 2.0, dyn=84)

    for tr in c.tracks:                      # timpani onto the sampled drums (F#2-F#3 roots)
        if tr.inst == 'timp':
            A.fit_range(tr, 'F2', 'G3')
    c.allow([('lead', 'acc')])
    return c
