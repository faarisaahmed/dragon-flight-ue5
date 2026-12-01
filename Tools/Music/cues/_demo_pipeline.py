"""Pipeline smoke-test cue (not game music): Gestr core statement on the
Hardanger-style fiddle over a cello/bass drone with harp, Act I space."""
from score import Cue

GESTR = '''L:1/8
K:Ddor
D2 A2 e2- | e3 f ed | c2 BA G2 | A6 |
A2 e2 a2- | a2 ge dc | B2 AG EF | D2 E4 |]'''


def build():
    c = Cue('mus_demo_pipeline', bpm=72, meter='3/4', bars=10, category='explore', act=1, intro_bars=1,
            ending_bars=1, title='Pipeline demo', tags={'test'})
    fid = c.track('fiddle', 'hardanger', 'sus', stem='L2')
    fid.abc(GESTR, bar=2, slur_all=True)
    fid.notes[2].orn = ('liten:77',)
    fid.notes[6].orn = ('mordent:74',)
    fid.notes[12].orn = ('slide',)
    fid.dyn([(c.at(2), 'mp'), (c.at(5), 'mf'), (c.at(7), 'f'), (c.at(10), 'mp')])
    vc = c.track('drone', 'vc', 'sus', stem='L0')
    vc.note(['D2', 'A2'], c.at(1), c.bars_qn(9) - 0.2, dyn='pp')
    cb = c.track('basses', 'cb', 'sus', stem='L0')
    cb.note('D2', c.at(2), c.bars_qn(8) - 0.2, dyn='p')
    hp = c.track('harp', 'harp', 'pluck', stem='L1')
    for b in range(2, 10):
        hp.seq([('D3', 1), ('A3', 1), ('E4', 1)], c.at(b), dyn='mp')
    hp2 = c.track('harp end', 'harp', 'pluck', stem='L1')
    hp2.note(['D3', 'A3', 'E4'], c.at(10), 3, dyn='mp')
    vc.note(['D2', 'A2'], c.at(10), 2.8, dyn='pp')
    c.allow([('L0',), ('L0', 'L1'), ('L0', 'L1', 'L2')], default=('L0', 'L1', 'L2'))
    return c
