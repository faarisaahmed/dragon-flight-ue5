# Bakes T_GroundNoise: a tileable, LINEAR (import with SRGB off), zero-bias noise texture for the ground
# shader's breakup terms, replacing the aerial photographs it borrows today (sampled through sRGB, so
# their 'noise' comes back with mean 0.12 and is pinned to one end of every remap - FIX_Terrain.md F4).
#
#   python3 -I Staging/Terrain/make_ground_noise.py <out.png> [--size 1024] [--seed 7]
#
# Spectral synthesis (white noise shaped in the frequency domain) is periodic by construction, so every
# channel tiles seamlessly at any scale; each channel is normalised to mean 0.5, std 0.16.
#   R  macro fbm      (2..48 cycles/tile, power 1/f^3.2)   - nz   (sampled at 900 m: features 20-450 m)
#   G  mid fbm        (3..96 cycles/tile, power 1/f^2.8)   - nz2  (sampled at 230 m) and the moor mosaic
#   B  clump field    (band 10..40 cycles/tile)      - tussocks, clumps, grass-density modulation
#   A  warped fbm     (gently domain-warped, 2..64, power 1/f^2.6)         - edge breakup of mask boundaries, path wobble
import argparse
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--size', type=int, default=1024)
ap.add_argument('--seed', type=int, default=7)
a = ap.parse_args()
N = a.size
rng = np.random.default_rng(a.seed)
fy = np.fft.fftfreq(N)[:, None] * N
fx = np.fft.fftfreq(N)[None, :] * N
fr = np.hypot(fx, fy)

def spectral(lo, hi, beta, soft=0.25):
    w = rng.standard_normal((N, N))
    F = np.fft.fft2(w)
    amp = np.where(fr > 0, fr, 1.0) ** (-beta / 2.0)
    band = np.clip((fr - lo * (1 - soft)) / (lo * soft * 2 + 1e-9), 0, 1) * np.clip((hi * (1 + soft) - fr) / (hi * soft * 2 + 1e-9), 0, 1)
    out = np.real(np.fft.ifft2(F * amp * band))
    return (out - out.mean()) / (out.std() + 1e-12)

def norm(x):
    x = (x - x.mean()) / (x.std() + 1e-12)
    return np.clip(0.5 + 0.16 * x, 0.0, 1.0)

R = spectral(2, 48, 3.2)
G = spectral(3, 96, 2.8)
B = spectral(10, 40, 0.0)
B = np.sign(B) * np.abs(B) ** 0.8
base = spectral(2, 64, 2.6)
wx = spectral(1, 6, 2.0); wy = spectral(1, 6, 2.0)
# domain warp by resampling with periodic indices (keeps it tileable)
from scipy.ndimage import map_coordinates
jj, ii = np.mgrid[0:N, 0:N].astype(np.float64)
A = map_coordinates(base, [jj + wy * N * 0.012, ii + wx * N * 0.012], order=1, mode='grid-wrap')
img = np.dstack([norm(R), norm(G), norm(B), norm(A)])
Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(a.out)
print('wrote', a.out, N, 'x', N, 'channel means', img.reshape(-1, 4).mean(0).round(3), 'stds', img.reshape(-1, 4).std(0).round(3))
