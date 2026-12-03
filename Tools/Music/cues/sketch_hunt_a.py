"""SKETCH Hunt A, "The Net Closes": a chase candidate with one hunter motif and a four-part arc
(not a game cue).

4/4, 144 bpm (bar 1.667 s), C minor; 42 bars, about 70 s.  Steady pulse throughout.

The hunter motif (one bar): G  C---  Db  C-   (eighth, dotted quarter, eighth, quarter: up a fourth,
then the semitone above and back: the net's knot).  Its answer bar: Eb  D  C--.
The ostinato is cut from the same cloth: C C C Db | C C G C in eighths with 3+3+2 accents.

  SPOTTED   bars 1-8    sparse and tense: basses' low C, a high G-Ab semitone in the violins, col legno
                        ticking from bar 3; the motif once in a muted horn (3-4), once in the cellos (7-8)
  CHASE     bars 9-24   the full pulse: cellos and basses spiccato ostinato, bass drum and frame drum on
                        3+3+2; the motif as call and answer: horns (9-10), trombones (11-12), horns on F
                        (13-14), trombones (15-16); cellos and basses take it (17-20); horns and trombones
                        on G, the dominant (21-24)
  CLOSING   bars 25-34  higher and denser: the violins carry the motif, one step higher every bar
                        (C D Eb F G Ab Bb B) over rising power chords in the brass; the upper strings join
                        the ostinato; then the semitone G-Ab alone, hammered, over a G pedal (33-34)
  ESCAPE    bars 35-42  the drums stop; the motif opens upward in C MAJOR (G C D E, then a broad
                        phrase in the violins), horns echo it, a held C major chord
"""
from score import Cue
import arrange as A

E8 = 0.5
MOTIF = [(-5, 0.5), (0, 1.5), (1, 0.5), (0, 1.0)]        # semitones from the root, qn (bar = 4 qn; 0.5 rest)
ANSWER = [(3, 1.0), (2, 1.0), (0, 2.0)]
HOOK = [(0, 0.5), (5, 1.5), (6, 0.5), (5, 1.0)]


def motif(tr, c, bar, root, answer=False, slur=True, accent=8, dyn=None):
    r = A.m(root)
    t = c.at(bar)
    for k, (iv, d) in enumerate(MOTIF):
        tr.note(r + iv, t, d - (0.05 if k == len(MOTIF) - 1 else 0.0), slur=slur and k < len(MOTIF) - 1,
                accent=accent if k == 1 else 0, dyn=dyn)
        t += d
    if answer:
        t = c.at(bar + 1)
        for k, (iv, d) in enumerate(ANSWER):
            tr.note(r + iv, t, d - (0.1 if k == len(ANSWER) - 1 else 0.0), slur=slur and k < len(ANSWER) - 1, dyn=dyn)
            t += d


def build():
    c = Cue('sk_hunt_a', bpm=144, meter='4/4', bars=42, category='soundtrack', act=1, loop=False, space='hall',
            tags={'sketch', 'no_promo'}, title='Hunt A, The Net Closes', tail_s=4.0)
    c.shape_amp = True
    c.deliver = 'Hunt_A_net_closes'
    lead = ['muted horn (motif)', 'cellos (motif)', 'horns (motif)', 'trombones (motif)', 'violins I (motif)']
    c.analysis = {'lead': lead, 'lead_stems': ['lead'], 'hook': HOOK, 'ride': (4.0, 6.0),
                  'key': [(1, 'C', 'minor'), (35, 'C', 'major')],
                  'balance': {'cellos (ostinato)': -6.5, 'basses (ostinato)': -7.5, 'violas (ostinato, closing)': -8.5,
                              'violins II (ostinato, closing)': -9.5, 'bass drum (taiko-like)': -6.5, 'frame drum': -8.5,
                              'timpani': -8.5, 'timpani roll': -10, 'suspended cymbal': -10,
                              'horns (power chords)': -8, 'bass trombone + tuba (roots)': -10, 'basses (low C)': -8,
                              'violins (high semitone)': -14, 'violins II col legno (tick)': -10,
                              'strings (escape chords)': -8, 'cellos + basses (escape)': -8, 'solo cello (echo)': -6}}
    for nm, b, n in (('SPOTTED', 1, 8), ('CHASE', 9, 16), ('CLOSING IN', 25, 10), ('ESCAPE', 35, 8)):
        c.section(nm, b, n)

    # ------------------------------------------------------------ the motif carriers (lead)
    mh = c.track('muted horn (motif)', 'hn1', 'mute', stem='lead', gain_db=4.0, humanize_ms=4)
    motif(mh, c, 3, 'C4', answer=True)
    mh.dyn([(c.at(3), 70), (c.at(5), 64)])
    vcm = c.track('cellos (motif)', 'vc', 'sus', stem='lead', gain_db=4.0, humanize_ms=4)
    motif(vcm, c, 7, 'C3', answer=True)
    vcm.dyn([(c.at(7), 80), (c.at(9), 74)])
    hn = c.track('horns (motif)', 'hn', 'sus', stem='lead', gain_db=-1.0, humanize_ms=5)
    motif(hn, c, 9, 'C4', answer=True)
    motif(hn, c, 13, 'F3', answer=True)
    motif(hn, c, 17, 'C4', answer=True)           # 17-20: horns and trombones together, converging
    motif(hn, c, 19, 'Eb3', answer=True)
    motif(hn, c, 21, 'G3', answer=True)
    motif(hn, c, 23, 'G3', answer=False)
    hn.dyn([(c.at(9), 96), (c.at(13), 100), (c.at(17), 104), (c.at(21), 108), (c.at(24), 112)])
    tb = c.track('trombones (motif)', 'tbn', 'sus', stem='lead', gain_db=3.0, humanize_ms=5)
    motif(tb, c, 11, 'C4', answer=True)
    motif(tb, c, 15, 'C4', answer=True)
    motif(tb, c, 17, 'C4', answer=True)
    motif(tb, c, 19, 'Eb3', answer=True)
    motif(tb, c, 21, 'G3', answer=True)
    motif(tb, c, 23, 'G3', answer=False)
    tb.dyn([(c.at(11), 96), (c.at(15), 100), (c.at(17), 100), (c.at(21), 108), (c.at(24), 112)])
    vn = c.track('violins I (motif)', 'vln1', 'sus', stem='lead', gain_db=12.0, humanize_ms=4)
    for i, root in enumerate(['C5', 'D5', 'Eb5', 'F5', 'G5', 'Ab5', 'Bb5', 'B5']):
        motif(vn, c, 25 + i, root, accent=10)
    # 33-34: the knot alone, hammered: G-Ab in eighths, rising in dynamics
    for k in range(16):
        vn.note('Ab5' if k % 2 else 'G5', c.at(33) + k * E8, E8, accent=10 if k % 4 == 0 else 0)
    # ESCAPE: the motif opened in C major, then a broad answer
    vn.abc('''L:1/8
K:C
G1 c3 d1 e2 z1 | g6 f2 | e3 d1 c2 d2 | e8 |''', start=c.at(35))
    vn.abc('''L:1/8
K:C
c3 d1 e2 g2 | f6 d2 | c8 |''', start=c.at(39))
    vn.notes[-1].dur = 7.0
    vn.notes[-1].shape = 'fade:-30'
    vn.dyn([(c.at(25), 92), (c.at(29), 104), (c.at(32), 112), (c.at(33), 100), (c.at(34, 3), 122),
            (c.at(35), 112), (c.at(37), 100), (c.at(39), 88), (c.at(41), 72)])

    # ------------------------------------------------------------ SPOTTED: sparse bed
    cbt = c.track('basses (low C)', 'cb', 'trem', stem='bed', gain_db=0.0)
    cbt.note('C2', c.at(1), c.bars_qn(4) - 0.1, shape='swell')
    cbt.note('C2', c.at(5), c.bars_qn(4) - 0.1, shape='swell')
    cbt.dyn([(c.at(1), 44), (c.at(8), 70)])
    hv = c.track('violins (high semitone)', 'vln2', 'trem', stem='bed', gain_db=-8.0)
    hv.note(['G5', 'Ab5'], c.at(1), c.bars_qn(8) - 0.2, shape='swell')
    hv.dyn([(c.at(1), 30), (c.at(8), 56)])
    lg = c.track('violins II col legno (tick)', 'vln2', 'legno_v', stem='bed', gain_db=-4.0, humanize_ms=2,
                 params={'eq': [('hpf', 300)]})
    for b in range(3, 9):
        for k in range(8 if b >= 7 else 4):
            step = E8 if b >= 7 else 1.0
            lg.note('C5', c.at(b) + k * step, 0.25, dyn=52 + (10 if k % (4 if b >= 7 else 2) == 0 else 0))

    # ------------------------------------------------------------ the pulse: ostinato (bars 9-34) and drums
    chords = {}
    for b in range(9, 17):
        chords[b] = 'C'
    chords.update({11: 'Ab', 12: 'Ab', 13: 'F', 14: 'F'})      # C - Ab - F - C under the call and answer
    for b in range(17, 21):
        chords[b] = 'C' if b in (17, 18) else 'Eb'
    for b in range(21, 25):
        chords[b] = 'G'
    for i, r in enumerate(['C', 'D', 'Eb', 'F', 'G', 'Ab', 'Bb', 'B']):
        chords[25 + i] = r
    chords[33] = chords[34] = 'G'
    OST = [0, 0, 0, 'n', 0, 0, -5, 0]          # C C C Db C C G C: 'n' = the next note up in C Phrygian-minor
    SCALE = [0, 1, 3, 5, 7, 8, 10]              # C Db Eb F G Ab Bb

    def nb(r):
        pc = r % 12
        up = min(((x - pc) % 12 or 12) for x in SCALE)
        return up
    ACC = (0, 3, 6)
    vco = c.track('cellos (ostinato)', 'vc', 'spic', stem='pulse', gain_db=0.0, humanize_ms=2, vel_jitter=3)
    cbo = c.track('basses (ostinato)', 'cb', 'spic', stem='pulse', gain_db=1.0, humanize_ms=2, vel_jitter=3)
    upo = c.track('violas (ostinato, closing)', 'vla', 'spic', stem='pulse', gain_db=-3.0, humanize_ms=2,
                  vel_jitter=3)
    up2 = c.track('violins II (ostinato, closing)', 'vln2', 'spic', stem='pulse', gain_db=-5.0, humanize_ms=2,
                  vel_jitter=3)
    for b in range(9, 35):
        r = chords[b]
        r3 = A.m(r + '3')
        if r3 > A.m('F#3'):
            r3 -= 12
        for k, iv in enumerate(OST):
            iv = nb(r3) if iv == 'n' else iv
            t = c.at(b) + k * E8
            acc = 12 if k in ACC else 0
            vco.note(r3 + iv, t, 0.42, accent=acc)
            if k in ACC:
                cbo.note(r3 - 12 + (0 if k != 6 else 0), t, 0.6, accent=6)
            if b >= 25:
                upo.note(r3 + 12 + iv, t, 0.4, accent=acc)
                if b >= 29:
                    up2.note(r3 + 24 + iv, t, 0.4, accent=acc)
    vco.dyn([(c.at(9), 78), (c.at(17), 84), (c.at(25), 90), (c.at(33), 100), (c.at(34, 3), 108)])
    cbo.dyn(list(vco.dyn_points))
    upo.dyn([(c.at(25), 70), (c.at(33), 92)])
    up2.dyn([(c.at(29), 70), (c.at(33), 92)])

    bd = c.track('bass drum (taiko-like)', 'bd', 'hit', stem='drums', gain_db=4.0, humanize_ms=2, vel_jitter=3)
    fd = c.track('frame drum', 'framedrum', 'hit', stem='drums', gain_db=3.0, humanize_ms=2, vel_jitter=4)
    for b in range(1, 9):
        fd.note(36, c.at(b), E8, dyn=60 + 2 * b)
        if b >= 5:
            fd.note(36, c.at(b, 2), E8, dyn=54 + 2 * b)
    for b in range(9, 35):
        for k in range(8):
            t = c.at(b) + k * E8
            if k in ACC:
                bd.note(36, t, 1.0, dyn=(84 if k == 0 else 74) + (8 if b >= 25 else 0))
                fd.note(36, t, E8, dyn=80)
            else:
                fd.note(41 if k % 2 else 40, t, E8, dyn=54 + (10 if b >= 25 else 0))
        if b >= 29:                                  # closing: the bass drum on beat 3 as well
            bd.note(36, c.at(b, 2), 1.0, dyn=80)
    for k in range(4):                               # 34: a fill of sixteenths into the escape
        fd.note(40 + k % 2, c.at(34, 3) + k * 0.25, 0.25, dyn=70 + 8 * k)
    tp = c.track('timpani', 'timp', 'hit', stem='drums', gain_db=-3.0, humanize_ms=2)
    tp.note('C2', c.at(1), 1.0, dyn=74)
    tp.note('C2', c.at(5), 1.0, dyn=78)
    for b in range(9, 33, 2):
        p = {'C': 'C2', 'F': 'F2', 'Eb': 'Eb2', 'G': 'G2', 'D': 'D2', 'Ab': 'Ab2', 'Bb': 'Bb2', 'B': 'B2'}[chords[b]]
        tp.note(p, c.at(b), 1.0, dyn=88)
    tp.note('C3', c.at(35), 2.0, dyn=104)
    tpr = c.track('timpani roll', 'timp', 'roll', stem='drums', gain_db=-5.0)
    tpr.note('G2', c.at(8), c.bars_qn(1), shape='swell')
    tpr.note('G2', c.at(33), c.bars_qn(2), shape='swell')
    tpr.note('C2', c.at(41), c.bars_qn(2), shape='fade')
    tpr.dyn([(c.at(8), 50), (c.at(9), 86), (c.at(33), 60), (c.at(35), 110), (c.at(41), 50)])
    cy = c.track('suspended cymbal', 'suscym', 'hit', stem='drums', gain_db=-8.0)
    cy.note(36, c.at(25), 4.0, dyn=76)
    cy.note(36, c.at(35), 6.0, dyn=96)
    bd.note(36, c.at(35), 3.0, dyn=110)

    # ------------------------------------------------------------ harmony under the motif
    hold = c.track('horns (power chords)', 'hn', 'sus', stem='brass', gain_db=-9.0, humanize_ms=6)
    tbh = c.track('bass trombone + tuba (roots)', 'tba', 'sus', stem='brass', gain_db=-4.0, humanize_ms=6)
    for i in range(8):                            # closing in: power chords that climb with the motif
        b = 25 + i
        r = A.m(chords[b] + '3')
        r = r - 12 if r > A.m('E3') else r
        hold.note([r + 12, r + 19 if r + 19 <= 62 else r + 7], c.at(b), 3.7)
        tbh.note(r - 12 if r - 12 >= A.m('F1') else r, c.at(b), 3.7)
    hold.note(['G3', 'D4'], c.at(33), 7.7, shape='swell')
    tbh.note('G1', c.at(33), 7.7, shape='swell')
    hold.dyn([(c.at(17), 74), (c.at(21), 70), (c.at(25), 74), (c.at(33), 80), (c.at(34, 3), 104)])
    tbh.dyn([(c.at(25), 76), (c.at(33), 80), (c.at(34, 3), 104)])

    # ESCAPE: C major, broad strings and horns, no drums after the arrival
    esc = A.chart('C | C F | Am G | C | F | Fm G | C | C', 35, c)
    hv2 = A.Voicer('C3', 'D4', 3)
    hb = A.Bass('C2', 'B2')
    st = c.track('strings (escape chords)', 'vla', 'sus', stem='bed', gain_db=-2.0, humanize_ms=5)
    sv = A.Voicer('E3', 'G4', 3)
    vce = c.track('cellos + basses (escape)', 'cb', 'sus', stem='bed', gain_db=0.0, humanize_ms=5)
    for s, d, sym in esc:
        hold.note(hv2(sym), s, d - 0.1)
        st.note(sv(sym), s, d - 0.08)
        vce.note(hb(sym), s, d - 0.08)
    hold.dyn([(c.at(35), 96), (c.at(37), 76), (c.at(39), 66), (c.at(41), 56), (c.at(42, 3), 40)])
    st.dyn([(c.at(35), 84), (c.at(37), 70), (c.at(39), 62), (c.at(41), 54)])
    vce.dyn([(c.at(35), 90), (c.at(37), 74), (c.at(39), 64), (c.at(41), 54)])
    for tr in (hold, st, vce):
        last = [n for n in tr.notes if n.start >= c.at(41) - 1e-6]
        for n in last:
            n.dur = c.bars_qn(2) + 1.0
            n.shape = 'fade:-30'
        tr.notes[:] = [n for n in tr.notes if not (c.at(42) - 1e-6 <= n.start)]
    # the solo cello echoes the opened motif under the violins' answer (bar 39)
    mh2 = c.track('solo cello (echo)', 'vc_solo', 'sus', stem='brass', gain_db=-2.0, humanize_ms=4)
    for k, (p, d) in enumerate((('G3', 0.5), ('C4', 1.5), ('D4', 0.5), ('E4', 1.5))):
        mh2.note(p, c.at(39) + sum(x[1] for x in (('G3', 0.5), ('C4', 1.5), ('D4', 0.5), ('E4', 1.5))[:k]), d,
                 slur=k < 3)
    mh2.dyn([(c.at(39), 66)])

    for tr in c.tracks:                      # timpani onto the sampled drums (F#2-F#3 roots)
        if tr.inst == 'timp':
            A.fit_range(tr, 'F2', 'G3')
    c.allow([tuple(sorted({'lead', 'bed', 'pulse', 'drums', 'brass'}))])
    return c
