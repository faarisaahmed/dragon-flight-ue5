"""The pieces. Every wall is cut from one shared pile of lava (LAVA), whose contacts pass through the walls' ends at the same
heights, so any two walls stand side by side with their bands in line."""
import numpy as np
import torch

import rock as R
from geo import V, ss

PIECES = {}


def piece(f):
    PIECES[f.__name__] = f
    return f


# contact height, rock set, tone, mauve, tuff on top (m), panels
LAVA = [(12., "Jointed", .92, .1, 1.0, dict(width=(1.2, 4.), tall=(2., 7.), depth=.6, quiet=.4)),
        (26., "Sheet", 1.10, 0., .5, dict(width=(2.5, 8.), tall=(4., 12.), depth=.55, quiet=.85)),
        (40., "Block", .95, .3, 1.3, dict(width=(1., 3.4), tall=(1.2, 5.), depth=.6, quiet=.35)),
        (54., "Sheet", .98, .45, .8, dict(width=(2., 7.), tall=(3., 10.), depth=.6, quiet=.75)),
        (68., "Rib", 1.05, .05, .6, dict(width=(.9, 2.6), tall=(2., 8.), depth=.5, quiet=.5)),
        (80., "Jointed", 1., .2, 0., dict(width=(1.2, 4.), tall=(2., 7.), depth=.6, quiet=.4))]


def pile(top, back, tuff=1., swap=None):
    """Flows up to the contact at `top`. back: step back of each flow above the first."""
    out = []
    for i, (z, s, tone, mv, tf, pn) in enumerate(LAVA):
        s = (swap or {}).get(i, s)
        out.append(dict(set=s, top=z, tone=tone, mauve=mv, panels=pn, back=0. if i == 0 else back[i - 1]))
        if z >= top - .1:
            break
        if tf:
            out.append(dict(set="Tuff", kind="tuff", top=z, thick=tf * tuff, **{"in": back[i] + .45}))
    return out


def wall(b, W, top, back, gullies=(), seed=1, depth=20., h=.085, tris=1_750_000, look=None, crest=1.4, land=.12, cover=.6, face=(5., 13.), step=(.7, 2.8), lean=(-.01, .05), foot=1., sods=None, swap=None, green=.5, slope=(.4, .85), rise=2.6, jit=.5, foots=24):
    rng = np.random.default_rng(seed)
    fl = pile(top, back, swap=swap)
    m = R.wall_plan(W, depth, rng, gullies, face, step)
    rings, sh = R.stackup(m, fl, rng, back=depth, lean=lean, jit=jit)
    win = lambda x, y: 1 - ss(W / 2 - 9, W / 2 - 2, x.abs())

    def topfn(x, y, K):
        return top + land * y.clamp(min=0) + win(x, y) * crest * K.N.fbm(V(x * .055, y * .05, 4.4), 3, 72) * 2.4
    K = R.Rock(rings, sh, fl, seed, win=win, warp=(.45, .05), foot=foot, topfn=topfn)
    b.rock(K, (-W / 2 - 7, -10, -4.5), (W / 2 + 7, depth + 1.5, top + 8), h, tris, look or {})
    for k, q in enumerate(fl):
        if q.get("kind") == "tuff":
            continue
        last = k == len(fl) - 1
        b.sod(K, k, green=green, cover=cover if not last else 1., skirt=8. if last else 0., slope=slope, rise=rise, **((sods or {}).get(k, {})))
    if foots:
        blocks(b, W, foots, rng, look)
    return K


def blocks(b, W, n, rng, look, y=(-7., -.5), z=(-1.6, .2), size=(1.0, 3.6)):
    from make import rotm
    it = []
    for _ in range(n):
        s = size[0] + (size[1] - size[0]) * rng.random() ** 2.4
        k = rng.choice(list("ABCF"), p=[.36, .36, .16, .12])
        yy = rng.uniform(*y)
        it.append((k, 0, 12000 if s > 1.6 else 3000, (rng.uniform(-W / 2 + 2, W / 2 - 2), yy, rng.uniform(*z)), s, rotm(rng, .4), np.array([1, rng.uniform(.75, 1.1), rng.uniform(.7, 1.1)]), .12))
    b.stones(it, dict(look or {}, tide=True))


@piece
def cliff_wall_a(b, h, t):
    """54 m, the plain Vestmanna face with one deep gully."""
    wall(b, 56., 54., (1.4, .7, 1.9), [(-9., 4.6, 6.5)], seed=1, h=h or .085, tris=t or 1_700_000)
