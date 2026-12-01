"""Pipeline smoke-test cue (not game music): exercises the built voices,
sections, brass, percussion and the Act III space on a linear (non-loop)
cue.  Grid phrases 1-2 (no thirds) in the line-out choir over low strings."""
from score import Cue

GRID_12 = '''L:1/4
K:D
D2 A2 =G2 | A4 E2 | =G2 A2 B2 | A6 |]'''


def build():
    c = Cue('mus_demo_ensemble', bpm=60, meter='3/2', bars=6, category='linear', act=3, loop=False,
            tags={'test'}, title='Ensemble demo')
    # line-out: the leader (one tenor) sings, the choir answers a beat later
    lead = c.track('leader', 'choir_t', 'ah', stem='L2', params={'grid_p123': True})
    lead.abc(GRID_12, bar=1, octave=-1, slur_all=True)
    lead.dyn([(0, 'mp'), (c.at(4), 'mf'), (c.at(5), 'p')])
    for name, inst, octv in (('sopranos', 'choir_s', 0), ('altos', 'choir_a', 0), ('basses', 'choir_b', -1)):
        t = c.track(name, inst, 'oh', stem='L3', params={'grid_p123': True})
        t.abc(GRID_12, start=c.at(1, 0.5), octave=octv, slur_all=True)
        t.dyn([(0, 'p'), (c.at(4), 'mf'), (c.at(6), 'pp')])
    # altos a fourth above the sopranos' line, folded down a fifth where it would leave the range
    for n_ in c.tracks[2].notes:
        n_.pitch += 5 if n_.pitch + 5 <= 74 else -7
    vc = c.track('cellos', 'vc', 'sus', stem='L0')
    vc.note(['D2', 'A2'], 0, c.bars_qn(5.5), dyn='p', shape='swell')
    cb = c.track('double basses', 'cb', 'sus', stem='L0')
    cb.note('D2', 0, c.bars_qn(5.5), dyn='p')
    hn = c.track('horns', 'hn', 'sus', stem='L1')
    hn.note(['D3', 'A3'], c.at(3), c.bars_qn(2), dyn='mp', shape='swell')
    tp = c.track('timpani', 'timp', 'roll', stem='L1')
    tp.note('D2', c.at(4), c.bars_qn(1), dyn='p', shape='swell')
    tp2 = c.track('timpani hit', 'timp', 'hit', stem='L1')
    tp2.note('D2', c.at(5), 1, dyn='mf')
    ku = c.track('far call', 'kulning', 'ah', stem='L4')
    ku.note('A5', c.at(2, 1), 4, dyn='mf', pitch_curve=[(0, -250), (0.4, 0), (3.4, 0), (4.0, -500)])
    fd = c.track('frame drum', 'framedrum', 'hit', stem='L1')
    for b in range(1, 6):
        fd.note(36, c.at(b), 1, dyn='mp')
        fd.note(41, c.at(b, 1.5), 0.5, dyn='p')
    return c
