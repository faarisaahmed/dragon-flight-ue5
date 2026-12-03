"""SKETCH Title B, "Ballad": a wistful folk-ballad main-title candidate (not a game cue).

6/8, dotted quarter = 60 (bar 2.0 s), E minor (Aeolian, with a major V for the cadences).
36 bars, about 72 s.

The tune (16 bars, a a' b a''), a slow air in lilting dotted-quarter / quarter / eighth rhythm:
  a    E. G A | B. E' D | B A G A | B---   (half close on B)      hook: E. G A (dotted q, q, 8, rising)
  a'   E. G A | B. E' F#| G F# E F#| E'---  (full close an octave up)
  b    D'. F# G | A. E F# | G. E A | B'--- (the hook in sequence on D, the bVII, climbing to the peak B5)
  a''  B'. G A | B. E D  | A G F#.  | E---   (from the peak down to the low tonic, Am - B - Em)

  bars 1-2    harp alone
  bars 3-18   statement: LOW FLUTE (E4-B5) over harp and soft low strings; a solo cello answers in
              long notes under a' and a''
  bars 19-34  restatement: SOLO VIOLIN (vibrato) in the same register; cellos counter-melody, violas
              and violins II, horns from the b phrase, a soft frame-drum heartbeat, timpani at the
              peak; the climax is the a'' return (bar 31)
  bars 35-36  coda: the flute alone sings 3-2-1 (G F# E) over C - B - Em
"""
from score import Cue
import arrange as A

THEME = '''L:1/8
K:Em
(E3 G2 A | B3 e2 d | B2 A G2 A | B6) | (E3 G2 A | B3 e2 f | g2 f e2 f | e6) |
(d3 f2 g | a3 e2 f | g3 e2 a | b6) | (b3 g2 a | b3 e2 d | A2 G F3 | E6) |'''
CHORDS = 'Em | G | Em | B | Em | G | C Bsus4 | Em | D | Am | C | B | Em | G | Am B | Em'
COUNTER = [[('B3', 3)], [('B3', 1.5), ('D4', 1.5)], [('B3', 1.5), ('G3', 1.5)], [('F#3', 1), ('B3', 0.5), ('D#4', 1.5)],
           [('G3', 3)], [('D4', 1.5), ('B3', 1.5)], [('C4', 1.5), ('B3', 1.5)], [('G3', 1), ('A3', 0.5), ('B3', 1.5)],
           [('A3', 3)], [('C4', 1.5), ('A3', 1.5)], [('G3', 1.5), ('C4', 1.5)], [('D#4', 1), ('C#4', 0.5), ('B3', 1.5)],
           [('B3', 3)], [('D4', 1.5), ('B3', 1.5)], [('C4', 1.5), ('D#4', 1.5)], [('B3', 3)]]
# the solo cello's answer under the statement's a' and a'' (long notes)
ANSWER = {7: [('B3', 3)], 8: [('D4', 1.5), ('B3', 1.5)], 9: [('C4', 1.5), ('B3', 1.5)], 10: [('G3', 3)],
          15: [('G3', 3)], 16: [('B3', 1.5), ('D4', 1.5)], 17: [('C4', 1.5), ('D#4', 1.5)], 18: [('E4', 3)]}
HOOK = [(0, 1.5), (3, 1.0), (5, 0.5)]          # E. G A


def build():
    c = Cue('sk_title_b', bpm=60, meter='6/8', bars=36, category='soundtrack', act=1, loop=False, space='title',
            tags={'sketch', 'no_promo'}, title='Title B, Ballad', tail_s=4.0)
    c.shape_amp = True
    c.deliver = 'Title_B_ballad'
    c.analysis = {'lead': ['low flute (lead)', 'solo violin (lead)'], 'lead_stems': ['lead'], 'hook': HOOK, 'ride': (4.0, 6.0),
                  'key': ('E', 'minor'),
                  'balance': {'harp': -6, 'basses': -10, 'cellos (pad)': -12, 'solo cello (answer)': -7,
                              'cellos (counter)': -7, 'violas': -11, 'violins II': -12, 'horns': -11,
                              'frame drum (heartbeat)': -10, 'timpani roll': -12, 'timpani': -10}}
    c.section('intro', 1, 2)
    c.section('statement', 3, 16)
    c.section('restatement', 19, 16)
    c.section('coda', 35, 2)

    # ------------------------------------------------------------ lead
    fl = c.track('low flute (lead)', 'lowflute', 'sus', stem='lead', gain_db=11.0, humanize_ms=6,
                 params={'even': True, 'breath_db': -24.0,
                         # the VSCO flute's low register is 15 dB under its middle (E4 -32, B4 -17 LUFS-M);
                         # 'even' lifts it about 9 dB, these keys take the rest
                         'key_gain': {62: 6.0, 63: 6.0, 64: 6.0, 65: 6.0, 66: 6.0, 67: 3.0, 68: 3.0, 69: 3.0,
                                      70: 3.0}})
    fl.abc(THEME, start=c.at(3))
    fl.notes[-1].dur = 2.6
    fl.dyn([(c.at(3), 70), (c.at(6), 76), (c.at(7), 70), (c.at(10), 76), (c.at(11), 78), (c.at(14), 92),
            (c.at(15), 84), (c.at(18), 66)])
    fl.abc('L:1/8\nK:Em\n(g3 f3 | e6) |', start=c.at(35))
    fl.notes[-1].dur = 4.0
    fl.notes[-1].shape = 'fade:-10'
    fl.dyn([(c.at(35), 70), (c.at(36), 66)])

    vn = c.track('solo violin (lead)', 'vln_solo', 'sus', stem='lead', gain_db=10.0, humanize_ms=6,
                 params={'even': True})
    # the restatement's b phrase climbs a fourth past the statement's peak: B5 then E6 (bar 30)
    vn.abc(THEME.replace('g3 e2 a | b6)', 'g3 e2 a | b3 e\'3)'), start=c.at(19))
    vn.notes[-1].dur = 3.0
    vn.dyn([(c.at(19), 80), (c.at(22), 84), (c.at(23), 82), (c.at(26), 86), (c.at(27), 90), (c.at(30), 108),
            (c.at(31), 104), (c.at(33), 96), (c.at(34), 84)])

    # ------------------------------------------------------------ harmony
    allc = A.chart('Em | Em', 1, c) + A.chart(CHORDS, 3, c) + A.chart(CHORDS, 19, c) + A.chart('C B | Em', 35, c)

    hp = c.track('harp', 'harp', 'pluck', stem='acc', gain_db=-1.0, humanize_ms=5, vel_jitter=3.0)
    hb = A.Bass('E2', 'D#3')
    for s, d, sym in allc:
        tones = A.chord_tones(sym, 'B2', 'D#4')
        b = hb(sym)
        pat = [b] + tones[1:5] + [tones[2]] if len(tones) >= 5 else [b] + tones + tones[::-1]
        n8 = int(round(d / 0.5))
        for k in range(n8):
            if s >= c.at(36) and k > 0:
                break
            hp.note(pat[k % len(pat)], s + 0.5 * k, 1.5, accent=(8 if k == 0 else 3 if k == 3 else -3))
    for k, p in enumerate(['E2', 'B2', 'E3', 'G3', 'B3', 'E4']):
        hp.note(p, c.at(36), 6.0, dt=0.04 * k)
    hp.dyn([(0, 56), (c.at(3), 50), (c.at(11), 56), (c.at(15), 52), (c.at(19), 56), (c.at(27), 62), (c.at(31), 66),
            (c.at(35), 52)])

    cb = c.track('basses', 'cb', 'sus', stem='acc', humanize_ms=4)
    bb = A.Bass('E2', 'D#3')
    for s, d, sym in allc:
        if s >= c.at(3):
            cb.note(bb(sym), s, d - 0.08)
    cb.dyn([(c.at(3), 40), (c.at(11), 48), (c.at(15), 42), (c.at(19), 52), (c.at(27), 62), (c.at(31), 72),
            (c.at(35), 44)])

    # statement pad: soft cellos in the tenor register; restatement: violas
    vcp = c.track('cellos (pad)', 'vc', 'sus', stem='acc', gain_db=-3.0, humanize_ms=5)
    pv = A.Voicer('E3', 'C4', 2)
    for s, d, sym in A.chart(CHORDS, 3, c):
        vcp.note(pv(sym), s, d - 0.06)
    vcp.dyn([(c.at(3), 34), (c.at(11), 42), (c.at(15), 38), (c.at(18), 34)])
    vso = c.track('solo cello (answer)', 'vc_solo', 'sus', stem='acc', gain_db=-1.0, humanize_ms=6)
    for b_, items in ANSWER.items():
        t = c.at(b_)
        for p, d in items:
            vso.note(p, t, d, slur=True)
            t += d
    vso.dyn([(c.at(7), 46), (c.at(8), 54), (c.at(10), 44), (c.at(15), 48), (c.at(17), 56), (c.at(18), 44)])

    vcs = c.track('cellos (counter)', 'vc', 'sus', stem='acc', humanize_ms=6)
    for i, bar in enumerate(COUNTER):
        t = c.at(19 + i)
        for p, d in bar:
            vcs.note(p, t, d, slur=True)
            t += d
    vcs.notes[-1].slur = False
    vcs.note(['E3', 'B3'], c.at(35), 3.0)
    vcs.note(['E3', 'G3'], c.at(36), 4.0, shape='fade')
    vcs.dyn([(c.at(19), 54), (c.at(27), 60), (c.at(30), 74), (c.at(31), 76), (c.at(34), 62), (c.at(35), 48)])

    va = c.track('violas', 'vla', 'sus', stem='acc', gain_db=-3.0, humanize_ms=5)
    vav = A.Voicer('F#3', 'E4', 2)
    for s, d, sym in A.chart(CHORDS, 19, c) + A.chart('C B | Em', 35, c):
        va.note(vav(sym), s, d - 0.06)
    va.dyn([(c.at(19), 40), (c.at(27), 50), (c.at(31), 62), (c.at(35), 40)])
    v2 = c.track('violins II', 'vln2', 'sus', stem='acc', gain_db=-6.0, humanize_ms=5)
    v2v = A.Voicer('B3', 'E4', 2)
    for s, d, sym in A.chart(CHORDS, 19, c)[10:]:          # from the b phrase
        v2.note(v2v(sym), s, d - 0.06)
    v2.dyn([(c.at(27), 40), (c.at(30), 58), (c.at(31), 60), (c.at(34), 46)])

    hn = c.track('horns', 'hn', 'sus', stem='acc', gain_db=-12.0, humanize_ms=8)
    hv = A.Voicer('C#3', 'D4', 3)
    for s, d, sym in A.chart(CHORDS, 19, c)[10:]:
        hn.note(hv(sym), s, d - 0.1)
    hn.dyn([(c.at(27), 40), (c.at(30), 70), (c.at(31), 72), (c.at(34), 52)])

    fd = c.track('frame drum (heartbeat)', 'framedrum', 'hit', stem='acc', gain_db=2.0, humanize_ms=4, vel_jitter=3)
    for b_ in range(27, 35):
        fd.note(36, c.at(b_), 0.5, dyn=60 if b_ < 31 else 74)
        fd.note(36, c.at(b_, 1), 0.5, dyn=46 if b_ < 31 else 58)
    tp = c.track('timpani roll', 'timp', 'roll', stem='acc', gain_db=-8.0)
    tp.note('B2', c.at(29, 1), c.bars_qn(1.5), shape='swell')
    tp.dyn([(c.at(29), 40), (c.at(30, 1), 84)])
    th = c.track('timpani', 'timp', 'hit', stem='acc', gain_db=-6.0)
    th.note('E2', c.at(31), 1.5, dyn=86)
    th.note('E2', c.at(36), 1.5, dyn=54)

    for tr in c.tracks:                      # timpani onto the sampled drums (F#2-F#3 roots)
        if tr.inst == 'timp':
            A.fit_range(tr, 'F2', 'G3')
    c.allow([('lead', 'acc')])
    return c
