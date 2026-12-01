import sys, numpy as np
from PIL import Image
def load(p): return np.asarray(Image.open(p).convert('RGB')).astype(np.int16)
a, b = load(sys.argv[1]), load(sys.argv[2])
if a.shape != b.shape: print('SHAPE', a.shape, b.shape); sys.exit(2)
d = np.abs(a - b)
px = (d.max(axis=2) > 0)
big = (d.max(axis=2) > 24)
# crude SSIM-ish: mean abs diff and fraction changed
print(f"{sys.argv[2].split('/')[-1]:40s} identical={not px.any()} changed={px.mean()*100:6.2f}% big(>24)={big.mean()*100:6.2f}% meanAbs={d.mean():.3f} max={d.max()}")
