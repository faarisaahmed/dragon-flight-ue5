"""SKETCH Hunt B, "Riders on the Fell": a galloping chase candidate with one hunter motif and a
four-part arc (not a game cue).

6/8, dotted quarter = 96 (bar 1.25 s), D minor; 56 bars, about 70 s.  Steady gallop throughout.

The hunter motif (a bar and a half): A  F  D  Eb  D---   (quarter, eighth, quarter, eighth, dotted
quarter): a falling minor triad that catches on the flat second and falls back, in the gallop's own
long-short rhythm.  The ostinato gallops on the root (long-short, long-short), the fifth on the
second beat.

  SPOTTED   bars 1-12   sparse: a heartbeat frame drum, the basses' low D, a high A in the violins;
                        the motif three times, each a little nearer: solo cello (3), clarinet (6),
                        muted horn (9); a rope-snare and timpani crescendo (11-12)
  CHASE     bars 13-32  the gallop: cellos and basses spiccato, frame drum, bass drum; the motif in
                        horns (13) answered by trombones (15) on D, then on G (17, 19), on A, the
                        dominant (21-24, together); the violins take it an octave up (25-28, horns
                        answer at 27), then horns and trombones on Bb and A (29-32)
  CLOSING   bars 33-46  higher and denser: the violins carry the motif on a bass that climbs a
                        semitone every two bars (D Eb E F F# G), upper strings join the gallop, then the
                        motif's catch (Bb-A) hammered over an A pedal (45-46)
  ESCAPE    bars 47-56  the drums stop; the motif turned upward in D MAJOR (D F# A B A) in the horns,
                        then the violins, a cadence G - A - D, held D major chord
"""
from score import Cue
import arrange as A

E8 = 0.5
MOTIF = [(0, 1.0), (-4, 0.5), (-7, 1.0), (-6, 0.5), (-7, 1.5)]      # from the fifth of the chord down
HOOK = [(0, 1.0), (-4, 0.5), (-7, 1.0), (-6, 0.5), (-7, 1.5)]


def motif(tr, c, bar, top, slur=True, accent=8, dyn=None, minor=True):
    """The motif starting on `top` (the fifth of the chord it falls to)."""
    t0 = A.m(top)
    t = c.at(bar)
    for k, (iv, d) in enumerate(MOTIF):
        if not minor and k == 1:
            iv = -3                                    # major third below the fifth
        tr.note(t0 + iv, t, d - (0.1 if k == len(MOTIF) - 1 else 0.0), slur=slur and k < len(MOTIF) - 1,
                accent=accent if k in (0, 2) else 0, dyn=dyn)
        t += d


def build():
    c = Cue('sk_hunt_b', bpm=96, meter='6/8', bars=56, category='soundtrack', act=1, loop=False, space='hall',
            tags={'sketch', 'no_promo'}, title='Hunt B, Riders on the Fell', tail_s=4.0)
    c.shape_amp = True
    c.deliver = 'Hunt_B_riders'
    lead = ['solo cello (motif)', 'clarinet (motif)', 'muted horn (motif)', 'horns (motif)', 'trombones (motif)',
            'violins I (motif)']
    c.analysis = {'lead': lead, 'lead_stems': ['lead'], 'hook': HOOK, 'ride': (4.0, 6.0),
                  'key': [(1, 'D', 'minor'), (47, 'D', 'major')],
                  'balance': {'cellos (gallop)': -6.5, 'basses (gallop)': -7.5, 'violas (gallop, closing)': -8.5,
                              'frame drum': -7.5, 'bass drum': -7.5, 'timpani': -8.5, 'timpani roll': -10,
                              'suspended cymbal': -10, 'rope snare (roll)': -9, 'horns (power chords)': -8,
                              'tuba (roots)': -10, 'basses (low D)': -8, 'violins (high A)': -14,
                              'strings (escape chords)': -8, 'cellos + basses (escape)': -8}}
    for nm, b, n in (('SPOTTED', 1, 12), ('CHASE', 13, 20), ('CLOSING IN', 33, 14), ('ESCAPE', 47, 10)):
        c.section(nm, b, n)

    # ------------------------------------------------------------ the motif carriers
    vso = c.track('solo cello (motif)', 'vc_solo', 'sus', stem='lead', gain_db=6.0, humanize_ms=4)
    motif(vso, c, 3, 'A3')
    vso.dyn([(c.at(3), 70)])
    cl = c.track('clarinet (motif)', 'cl', 'sus', stem='lead', gain_db=4.0, humanize_ms=4)
    motif(cl, c, 6, 'A3')
    cl.dyn([(c.at(6), 76)])
    mh = c.track('muted horn (motif)', 'hn1', 'mute', stem='lead', gain_db=5.0, humanize_ms=4)
    motif(mh, c, 9, 'A4')
    mh.dyn([(c.at(9), 84)])
    hn = c.track('horns (motif)', 'hn', 'sus', stem='lead', gain_db=-2.0, humanize_ms=5)
    tb = c.track('trombones (motif)', 'tbn', 'sus', stem='lead', gain_db=3.0, humanize_ms=5)
    for b_, top in ((13, 'A3'), (17, 'D4'), (21, 'E3'), (23, 'E3'), (27, 'A3'), (29, 'D4'), (31, 'E3')):
        motif(hn, c, b_, top)
    for b_, top in ((15, 'A3'), (19, 'D4'), (21, 'E3'), (23, 'E3'), (29, 'D4'), (31, 'E3')):
        motif(tb, c, b_, top)
    hn.dyn([(c.at(13), 96), (c.at(21), 106), (c.at(25), 96), (c.at(29), 108), (c.at(32), 112)])
    tb.dyn([(c.at(15), 96), (c.at(21), 104), (c.at(29), 108), (c.at(32), 112)])
    vn = c.track('violins I (motif)', 'vln1', 'sus', stem='lead', gain_db=12.0, humanize_ms=4)
    motif(vn, c, 25, 'A5')
    # closing: on a bass that climbs a semitone every two bars
    for i, top in enumerate(['A4', 'Bb4', 'B4', 'C5', 'C#5', 'D5']):
        motif(vn, c, 33 + 2 * i, top, accent=10)
    for k in range(12):                                # 45-46: the catch, hammered: Bb-A
        vn.note('Bb5' if k % 2 == 0 else 'A5', c.at(45) + k * E8, E8, accent=10 if k % 3 == 0 else 0)
    # escape: the violins sing the freed motif, then the cadence
    vn.abc('''L:1/8
K:D
d2 f a2 b | a6 | g3 f3 | e3 c3 | d6- | d6- | d6 |''', start=c.at(49))
    vn.notes[-1].shape = 'fade:-30'
    vn.dyn([(c.at(25), 96), (c.at(33), 96), (c.at(41), 108), (c.at(45), 104), (c.at(46, 1.5), 124),
            (c.at(49), 108), (c.at(51), 98), (c.at(53), 86), (c.at(56), 60)])
    # escape: horns state the motif turned upward in D major (D F# A B A)
    he = c.track('horns (escape)', 'hn', 'sus', stem='lead', gain_db=-2.0, humanize_ms=5)
    he.abc('L:1/8\nK:D\n(D,2 F, A,2 B, | A,6) |', start=c.at(47))
    he.dyn([(c.at(47), 104)])
    c.analysis['lead'].append('horns (escape)')

    # ------------------------------------------------------------ SPOTTED bed
    cbt = c.track('basses (low D)', 'cb', 'trem', stem='bed')
    cbt.note('D2', c.at(1), c.bars_qn(6) - 0.1, shape='swell')
    cbt.note('D2', c.at(7), c.bars_qn(6) - 0.1, shape='swell')
    cbt.dyn([(c.at(1), 42), (c.at(12), 74)])
    hv = c.track('violins (high A)', 'vln2', 'sus_solo_layer', stem='bed', gain_db=-8.0,
                 params={'eq': [('lpf', 7000, 0.7)]})
    hv.note('A5', c.at(1), c.bars_qn(12) - 0.2, shape='swell')
    hv.dyn([(c.at(1), 26), (c.at(12), 52)])
    sn = c.track('rope snare (roll)', 'snare_rope', 'hit', stem='drums', gain_db=-6.0, humanize_ms=2)
    n32 = 0.25
    for k in range(int(c.bars_qn(2) / n32)):
        sn.note(37, c.at(11) + k * n32, n32, dyn=36 + int(60 * k / (c.bars_qn(2) / n32)))

    # ------------------------------------------------------------ the gallop
    roots = {}
    # chase: i - VI - iv - bII - V, then i - VI - iv - V (two bars each)
    for b0, r in ((13, 'D'), (15, 'Bb'), (17, 'G'), (19, 'Eb'), (21, 'A'), (23, 'A'), (25, 'D'), (27, 'Bb'),
                  (29, 'G'), (31, 'A')):
        roots[b0] = roots[b0 + 1] = r
    for i, r in enumerate(['D', 'Eb', 'E', 'F', 'F#', 'G']):
        roots[33 + 2 * i] = roots[34 + 2 * i] = r
    roots[45] = roots[46] = 'A'
    vco = c.track('cellos (gallop)', 'vc', 'spic', stem='pulse', humanize_ms=2, vel_jitter=3)
    cbo = c.track('basses (gallop)', 'cb', 'spic', stem='pulse', gain_db=1.0, humanize_ms=2, vel_jitter=3)
    vao = c.track('violas (gallop, closing)', 'vla', 'spic', stem='pulse', gain_db=-3.0, humanize_ms=2, vel_jitter=3)
    for b in range(13, 47):
        r = A.m(roots[b] + '3')
        r = r - 12 if r > A.m('F#3') else r
        # long-short, long-short: root, root, fifth, root
        for pos, iv, d, acc in ((0, 0, 0.9, 12), (2, 0, 0.42, 0), (3, 7, 0.9, 8), (5, 0, 0.42, 0)):
            t = c.at(b) + pos * E8
            vco.note(r + iv, t, d, accent=acc)
            if b >= 33:
                vao.note(r + 12 + iv, t, d, accent=acc)
        cbo.note(r - 12, c.at(b), 0.9, accent=8)
        cbo.note(r - 12 if b < 33 else r - 5, c.at(b, 1), 0.9, accent=4)
    vco.dyn([(c.at(13), 80), (c.at(25), 84), (c.at(33), 88), (c.at(45), 100), (c.at(46, 1.5), 110)])
    cbo.dyn(list(vco.dyn_points))
    vao.dyn([(c.at(33), 72), (c.at(45), 94)])

    fd = c.track('frame drum', 'framedrum', 'hit', stem='drums', gain_db=4.0, humanize_ms=2, vel_jitter=4)
    bd = c.track('bass drum', 'bd', 'hit', stem='drums', gain_db=3.0, humanize_ms=2, vel_jitter=3)
    for b in range(1, 13):                           # heartbeat
        fd.note(36, c.at(b), E8, dyn=56 + 2 * b)
        if b >= 7:
            fd.note(36, c.at(b) + E8, E8, dyn=44 + 2 * b)
    for b in range(13, 47):
        for pos in range(6):
            t = c.at(b) + pos * E8
            if pos in (0, 3):
                fd.note(36, t, E8, dyn=82 if pos == 0 else 74)
            elif pos in (2, 5) or b >= 33:
                fd.note(41 if pos % 2 else 40, t, E8, dyn=56 + (8 if b >= 33 else 0))
        bd.note(36, c.at(b), 1.0, dyn=86 if b < 33 else 94)
        if b >= 21:
            bd.note(36, c.at(b, 1), 1.0, dyn=72 if b < 33 else 84)
    for k in range(6):                               # fill into the escape
        fd.note(40 + k % 2, c.at(46, 1) + k * 0.25, 0.25, dyn=70 + 6 * k)
    tp = c.track('timpani', 'timp', 'hit', stem='drums', gain_db=0.0, humanize_ms=2)
    for b in range(13, 45, 2):
        tp.note(roots[b] + ('2' if roots[b] in ('A', 'Bb', 'G', 'F#', 'F', 'E', 'Eb') else '2'), c.at(b), 1.0, dyn=90)
    tp.note('D3', c.at(47), 2.0, dyn=106)
    tpr = c.track('timpani roll', 'timp', 'roll', stem='drums', gain_db=-4.0)
    tpr.note('A2', c.at(11), c.bars_qn(2), shape='swell')
    tpr.note('A2', c.at(45), c.bars_qn(2), shape='swell')
    tpr.note('D2', c.at(53), c.bars_qn(4), shape='fade')
    tpr.dyn([(c.at(11), 44), (c.at(13), 88), (c.at(45), 60), (c.at(47), 112), (c.at(53), 50)])
    cy = c.track('suspended cymbal', 'suscym', 'hit', stem='drums', gain_db=-4.0)
    cy.note(36, c.at(33), 4.0, dyn=78)
    cy.note(36, c.at(47), 6.0, dyn=98)
    bd.note(36, c.at(47), 3.0, dyn=112)

    # ------------------------------------------------------------ harmony: brass power chords, closing; escape
    pw = c.track('horns (power chords)', 'hn', 'sus', stem='brass', gain_db=-10.0, humanize_ms=6)
    lowb = c.track('tuba (roots)', 'tba', 'sus', stem='brass', gain_db=-3.0, humanize_ms=6)
    for i in range(7):
        b = 33 + 2 * i
        r = A.m(roots[b] + '3')
        r = r - 12 if r > A.m('E3') else r
        pw.note([r + 12, r + 19 if r + 19 <= 62 else r + 7], c.at(b), c.bars_qn(2) - 0.15)
        lowb.note(r - 12 if r - 12 >= A.m('F1') else r, c.at(b), c.bars_qn(2) - 0.15)
    pw.dyn([(c.at(33), 70), (c.at(45), 86), (c.at(46, 1.5), 104)])
    lowb.dyn([(c.at(33), 74), (c.at(45), 90), (c.at(46, 1.5), 106)])

    esc = A.chart('D | D | D | D | G | A | D | D | D | D', 47, c)
    st = c.track('strings (escape chords)', 'vla', 'sus', stem='bed', gain_db=-2.0, humanize_ms=5)
    sv = A.Voicer('F#3', 'A4', 3)
    vcb = c.track('cellos + basses (escape)', 'cb', 'sus', stem='bed', humanize_ms=5)
    hb = A.Bass('D2', 'C#3')
    hv2 = A.Voicer('C#3', 'D4', 3)
    for s, d, sym in esc:
        st.note(sv(sym), s, d - 0.06)
        vcb.note(hb(sym), s, d - 0.06)
        if s >= c.at(49):
            pw.note(hv2(sym), s, d - 0.08)
    pw.dyn([(c.at(49), 84), (c.at(53), 64), (c.at(56), 44)])
    st.dyn([(c.at(47), 86), (c.at(51), 74), (c.at(53), 62), (c.at(56), 44)])
    vcb.dyn([(c.at(47), 90), (c.at(51), 76), (c.at(53), 62), (c.at(56), 44)])
    for tr in (st, vcb, pw):
        tail = [n for n in tr.notes if n.start >= c.at(53) - 1e-6]
        keep_start = min((n.start for n in tail), default=None)
        if keep_start is None:
            continue
        tr.notes[:] = [n for n in tr.notes if n.start < c.at(53) - 1e-6 or abs(n.start - keep_start) < 1e-6]
        for n in tr.notes:
            if abs(n.start - keep_start) < 1e-6:
                n.dur = c.bars_qn(4) + 1.0
                n.shape = 'fade:-30'

    for tr in c.tracks:                      # timpani onto the sampled drums (F#2-F#3 roots)
        if tr.inst == 'timp':
            A.fit_range(tr, 'F2', 'G3')
    c.allow([tuple(sorted({'lead', 'bed', 'pulse', 'drums', 'brass'}))])
    return c
