"""SKETCH Title C, "Adventure": a rhythmic, driving main-title candidate (not a game cue).

4/4, 128 bpm (bar 1.875 s), D Dorian, lifted a tone to E Dorian for the restatement; ends on a
bright E major chord after bVI - bVII.  38 bars, about 71 s.

The tune (16 bars, a a' b a''), a march-reel with a call at the head of every odd bar:
  a    D D A--- G F E | F D E--   | D D A--- B C A | G E A.   (half close)   hook: D D A (8 8 dotted q)
  a'   D D A--- G F E | F D E F   | G G D'-- C B G | A F D.   (full close, IV - i)
  b    C C F'-- E D C | B G C'--  | D D A'-- G F E | F D E.   (the call on C, then on D an octave up:
                                                                the peak A5; half close on bVI - V)
  a''  D D A--- G F E | F D E C   | F E D C#       | D-----   (perfect close through A major)

  bars 1-2    the ostinato alone (cellos and basses spiccato, 3+3+2 accents), then the frame drum
  bars 3-18   statement: HARDANGER-STYLE FIDDLE (D4-A5) over the ostinato, violas, horns' counter-line
  bars 19-20  link: the call in the low brass on C then D (bVI - bVII of E), timpani
  bars 21-36  restatement in E: FIDDLE + VIOLINS I in unison, horns' counter-line, trombones, tuba,
              violas spiccato, bass drum; the peak B5 at bar 31, the climax is the return at bar 33
  bars 37-38  the call twice as a fanfare over C - D, then a held E major chord
"""
from score import Cue
import arrange as A

THEME = '''L:1/8
K:Ddor
DD A3 GFE | F2 D2 E4 | DD A3 Bc A | G2 E2 A3 z | DD A3 GFE | F2 D2 E2 F2 | GG d3 cBG | A2 F2 D3 z |
cc f3 edc | B2 G2 c4 | dd a3 gfe | f2 d2 e3 z | DD A3 GFE | F2 D2 E2 C2 | F2 E2 D2 ^C2 | D8 |'''
CHORDS = 'Dm | Dm C | Dm Am | C Am | Dm | Dm C | G | Dm | F | G C | Dm | Bb A | Dm | Bb C | Dm:2 Asus4:1 A:1 | Dm'
# the horns' counter-line (qn), one bar per list, written for D; transposed +2 in the restatement
COUNTER = [[('F3', 4)], [('F3', 2), ('G3', 2)], [('A3', 2), ('C4', 2)], [('C4', 2), ('B3', 1), ('A3', 1)],
           [('A3', 4)], [('A3', 2), ('G3', 2)], [('B3', 2), ('D4', 2)], [('A3', 2), ('F3', 2)],
           [('A3', 2), ('C4', 2)], [('D4', 2), ('C4', 2)], [('F3', 2), ('A3', 2)], [('Bb3', 2), ('A3', 2)],
           [('A3', 4)], [('Bb3', 2), ('C4', 2)], [('F3', 2), ('E3', 2)], [('D3', 4)]]
HOOK = [(0, 0.5), (0, 0.5), (7, 1.5)]          # D D A: two eighths and a dotted quarter, a fifth up


def build():
    c = Cue('sk_title_c', bpm=128, meter='4/4', bars=38, category='soundtrack', act=1, loop=False, space='title',
            tags={'sketch', 'no_promo'}, title='Title C, Adventure', tail_s=3.5)
    c.shape_amp = True
    c.deliver = 'Title_C_adventure'
    c.analysis = {'lead': ['fiddle (lead)', 'violins I (lead, unison)'], 'lead_stems': ['lead'], 'hook': HOOK, 'ride': (4.0, 6.0),
                  'key': [(1, 'D', 'dorian'), (19, 'E', 'dorian')],
                  'balance': {'cellos (ostinato)': -7, 'basses (ostinato)': -8, 'violas (ostinato, restatement)': -10,
                              'frame drum': -9, 'bass drum': -9, 'timpani': -9, 'timpani roll': -12,
                              'horns (counter-line)': -8, 'trombones': -9, 'tuba': -11, 'violas (pad)': -12,
                              'suspended cymbal': -11, 'strings (final chord)': -8, 'basses (final)': -8,
                              'cellos (final)': -8}}
    c.section('intro', 1, 2)
    c.section('statement', 3, 16)
    c.section('link', 19, 2)
    c.section('restatement (E)', 21, 16)
    c.section('ending', 37, 2)

    # ------------------------------------------------------------ lead
    fid = c.track('fiddle (lead)', 'hardanger', 'sus_clean', stem='lead', gain_db=10.0, humanize_ms=5,
                  params={'even': True, 'sympathetic': ['D4', 'A4', 'E5'], 'sympathetic_db': -18,
                          'sympathetic_cap_db': -12.0})
    fid.abc(THEME, start=c.at(3))
    fid.abc(THEME, start=c.at(21), transpose=2)
    ending = 'L:1/8\nK:Edor\nEE B2 FF c2 | e8 |'      # a third over the brass's C-C-G then D-D-A
    fid.abc(ending, start=c.at(37))
    fid.notes[-1].dur = 3.5
    for n in fid.notes:
        if n.dur >= 1.5:
            n.accent = 6.0                        # the long note of the call leans
    fid.dyn([(c.at(3), 86), (c.at(10), 88), (c.at(11), 92), (c.at(14), 98), (c.at(15), 92), (c.at(18), 84),
             (c.at(21), 94), (c.at(29), 98), (c.at(31), 110), (c.at(33), 108), (c.at(36), 100), (c.at(37), 108)])
    vn = c.track('violins I (lead, unison)', 'vln1', 'sus', stem='lead', gain_db=-1.0, humanize_ms=6)
    vn.abc(THEME, start=c.at(21), transpose=2)
    vn.abc(ending, start=c.at(37))
    vn.notes[-1].dur = 3.5
    vn.dyn([(c.at(21), 76), (c.at(29), 84), (c.at(31), 100), (c.at(33), 98), (c.at(36), 92), (c.at(37), 100)])

    # ------------------------------------------------------------ harmony
    stat = A.chart(CHORDS, 3, c)
    rest = A.chart(CHORDS, 21, c, transpose=2)
    link = A.chart('C | D', 19, c)
    intro = A.chart('Dm | Dm', 1, c)
    allc = intro + stat + link + rest

    # the ostinato: cellos spiccato eighths (root, fifth on 4 and 7), basses on the 3+3+2 accents
    vc = c.track('cellos (ostinato)', 'vc', 'spic', stem='acc', gain_db=1.0, humanize_ms=3, vel_jitter=3)
    cb = c.track('basses (ostinato)', 'cb', 'spic', stem='acc', gain_db=1.0, humanize_ms=3, vel_jitter=3)
    va = c.track('violas (ostinato, restatement)', 'vla', 'spic', stem='acc', gain_db=-3.0, humanize_ms=3,
                 vel_jitter=3)
    rb = A.Bass('C3', 'B3')
    bb = A.Bass('C2', 'B2')
    for s, d, sym in allc:
        r = rb(sym, prefer='E3')
        f5 = r + 7
        b = bb(sym, prefer='D2')
        for k in range(int(round(d / 0.5))):
            pos = int(round((s % 4.0) / 0.5)) + k          # eighth index inside the bar
            accent = 12 if pos in (0, 3, 6) else 0
            p = f5 if pos in (3, 6) else r
            vc.note(p, s + 0.5 * k, 0.45, accent=accent)
            if pos in (0, 3, 6):
                cb.note(b, s + 0.5 * k, 0.6, accent=6)
            if s >= c.at(21):
                va.note(p + 12 if p + 12 <= 64 else p, s + 0.5 * k, 0.45, accent=accent)
    vc.dyn([(0, 62), (c.at(3), 66), (c.at(11), 72), (c.at(15), 68), (c.at(19), 74), (c.at(21), 78), (c.at(29), 84),
            (c.at(33), 90), (c.at(36), 86)])
    cb.dyn(list(vc.dyn_points))
    va.dyn([(c.at(21), 64), (c.at(29), 72), (c.at(33), 80)])

    fd = c.track('frame drum', 'framedrum', 'hit', stem='acc', gain_db=4.0, humanize_ms=3, vel_jitter=4)
    for b_ in range(2, 37):
        for k in range(8):
            if k in (0, 3, 6):
                fd.note(36, c.at(b_) + 0.5 * k, 0.5, dyn=78 if k == 0 else 70)
            elif b_ >= 11 or k in (2, 7):
                fd.note(41 if k % 2 else 40, c.at(b_) + 0.5 * k, 0.5, dyn=48 + (6 if k == 7 else 0))
    fd.dyn([(0, 70)])

    pad = c.track('violas (pad)', 'vla', 'sus', stem='acc', gain_db=-4.0, humanize_ms=5)
    pv = A.Voicer('C3', 'C4', 2)
    for s, d, sym in stat:
        pad.note(pv(sym), s, d - 0.08)
    pad.dyn([(c.at(3), 44), (c.at(11), 52), (c.at(15), 48)])

    hn = c.track('horns (counter-line)', 'hn', 'sus', stem='acc', gain_db=-5.0, humanize_ms=7)
    for start, shift in ((3, 0), (21, 2)):
        for i, bar in enumerate(COUNTER):
            if start == 3 and i < 4:
                continue                                  # the statement's first phrase: fiddle alone
            t = c.at(start + i)
            for p, d in bar:
                q = A.m(p) + shift
                if q > A.m('D4'):                         # keep the horns under their C4-D4 samples
                    q = A.m('A3') if i == 6 else A.m('C#4')
                hn.note(q, t, d - 0.05, slur=True)
                t += d
    hn.dyn([(c.at(7), 52), (c.at(11), 58), (c.at(15), 56), (c.at(18), 50), (c.at(21), 66), (c.at(29), 74),
            (c.at(33), 84), (c.at(36), 80)])

    # link and ending: the call in the low brass (trombones, tuba), then chords in the restatement
    tb = c.track('trombones', 'tbn', 'sus', stem='acc', gain_db=-1.0, humanize_ms=6)
    tu = c.track('tuba', 'tba', 'sus', stem='acc', gain_db=-2.0, humanize_ms=6)
    for b_, root in ((19, 'C'), (20, 'D')):
        r3, r2 = A.m(root + '3'), A.m(root + '2')
        for k, (iv, d) in enumerate(((0, 0.5), (0, 0.5), (7, 1.5), (0, 0.5), (0, 0.5), (7, 0.5))):
            t = c.at(b_) + sum(x[1] for x in ((0, 0.5), (0, 0.5), (7, 1.5), (0, 0.5), (0, 0.5), (7, 0.5))[:k])
            tb.note([r3 + iv - 12 if r3 + iv > 65 else r3 + iv], t, d * 0.9, accent=8 if iv == 7 else 0)
            tu.note(r2 + iv - 12 if r2 + iv > 52 else r2 + iv, t, d * 0.9)
    tbv = A.Voicer('A2', 'F3', 2)
    tub = A.Bass('F1', 'E2')
    for s, d, sym in rest[11:]:                          # from the b phrase's third bar
        tb.note(tbv(sym), s, min(d, 2.0) - 0.1)
        tu.note(tub(sym), s, min(d, 2.0) - 0.1)
    # ending fanfare: the call twice over C and D, then E major
    for sym, t0 in (('C', c.at(37)), ('D', c.at(37, 2))):
        r3 = A.m(sym + '3')
        for iv, dt, d in ((0, 0, 0.45), (0, 0.5, 0.45), (7, 1.0, 0.9)):
            tb.note(r3 + iv - (12 if r3 + iv > 62 else 0), t0 + dt, d, accent=8)
            tu.note(A.m(sym + '2'), t0 + dt, d)
    tb.note(['E3', 'G#3', 'B3'], c.at(38), 3.5, shape='fade:-18')
    tu.note('E2', c.at(38), 3.5, shape='fade:-18')
    tb.dyn([(c.at(19), 84), (c.at(20, 3), 92), (c.at(21), 64), (c.at(31), 78), (c.at(33), 90), (c.at(37), 100)])
    tu.dyn(list(tb.dyn_points))
    hn.note(['E3', 'G#3', 'B3'], c.at(38), 3.5, shape='fade:-18', dyn=96)

    strings_end = c.track('strings (final chord)', 'vln2', 'sus', stem='acc', gain_db=-3.0)
    strings_end.note(['E4', 'G#4', 'B4'], c.at(38), 3.8, shape='fade:-24', dyn=92)
    cb_end = c.track('basses (final)', 'cb', 'sus', stem='acc', gain_db=0.0)
    cb_end.note('E2', c.at(38), 3.8, shape='fade:-24', dyn=96)
    vc_end = c.track('cellos (final)', 'vc', 'sus', stem='acc', gain_db=-2.0)
    vc_end.note(['E3', 'B3'], c.at(38), 3.8, shape='fade:-24', dyn=92)

    tp = c.track('timpani', 'timp', 'hit', stem='acc', gain_db=1.0, humanize_ms=3)
    for b_, p in ((19, 'C3'), (20, 'D3'), (21, 'E2'), (25, 'E2'), (29, 'C3'), (31, 'E2'), (32, 'B2'), (33, 'E2'),
                  (35, 'C3'), (36, 'B2')):
        tp.note(p, c.at(b_), 1.0, dyn=88 if b_ >= 29 else 78)
    for t0, p in ((c.at(37), 'C3'), (c.at(37, 0.5), 'C3'), (c.at(37, 1), 'C3'), (c.at(37, 2), 'D3'),
                  (c.at(37, 2.5), 'D3'), (c.at(37, 3), 'D3'), (c.at(38), 'E2')):
        tp.note(p, t0, 0.5, dyn=96)
    tr_ = c.track('timpani roll', 'timp', 'roll', stem='acc', gain_db=-6.0)
    tr_.note('E2', c.at(38, 0.5), 3.0, shape='fade')
    tr_.note('B2', c.at(32), 4.0, shape='swell')
    tr_.dyn([(c.at(32), 50), (c.at(33), 90), (c.at(38), 80)])

    bd = c.track('bass drum', 'bd', 'hit', stem='acc', gain_db=4.0, humanize_ms=2)
    for b_ in range(21, 37):
        bd.note(36, c.at(b_), 1.0, dyn=80 if b_ < 33 else 92)
        if b_ >= 29:
            bd.note(36, c.at(b_, 1.5), 1.0, dyn=66 if b_ < 33 else 78)
    bd.note(36, c.at(38), 2.0, dyn=100)
    cy = c.track('suspended cymbal', 'suscym', 'hit', stem='acc', gain_db=-4.0)
    cy.note(36, c.at(33), 4.0, dyn=84)
    cy.note(36, c.at(38), 4.0, dyn=90)

    for tr in c.tracks:                      # timpani onto the sampled drums (F#2-F#3 roots)
        if tr.inst == 'timp':
            A.fit_range(tr, 'F2', 'G3')
    c.allow([('lead', 'acc')])
    return c
