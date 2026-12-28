"""Fleck test on the exported file: flat light (base colour times occlusion, no lamps). On a light coat no pixel should be darker than half the median.
fleck.py file.glb box ... ; box = az:el:x,y,z,half, a window that holds coat only"""
import sys, numpy as np, glb, rast
f = sys.argv[1]; s = rast.Scene(glb.load(f), None); worst = 0; n = 0 # the background is white and left out
for b in sys.argv[2:]:
    q = b.split(':'); c = [float(k) for k in q[2].split(',')]; im = np.asarray(s.shot(float(q[0]), float(q[1]), c[:3], c[3], 700, 2, 'flat', True, False), float)
    im = im / 255 if im.max() > 1.5 else im; L = rast.s2l(np.clip(im[..., :3], 0, 1)) @ [.2126, .7152, .0722]; L = L[L < .97]; assert len(L) > 50000, 'window misses the animal'; n += 1; m = np.median(L); d = (L < .5 * m).mean(); worst = max(worst, d); print('DATA %s %s median %.3f darkest 0.1%% %.3f share under half median %.3f%%' % (f.split('/')[-1], b, m, np.quantile(L, .001), 100 * d))
assert n == len(sys.argv) - 2 and n > 0, 'nothing measured'
print('DATA worst %.3f%%' % (100 * worst))
