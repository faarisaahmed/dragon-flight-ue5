"""Is there a grid in the picture? python3 airfft.py picture.png <metres that the picture's width covers> ...
Prints, for steps of 0.5, 1, 2, 4 and 8 m along both axes, how far the spectrum stands above its neighbourhood (mean over the harmonics' cell / local median).
Noise alone gives up to about 10; a grid that the eye finds gives 40 and more."""
import sys
import numpy as np
from PIL import Image


def peaks(f, W):
    a = np.asarray(Image.open(f).convert("RGB"), np.float64).mean(-1)
    s = min(a.shape); y, x = (a.shape[0] - s) // 2, (a.shape[1] - s) // 2
    m = W * s / a.shape[1]
    a = a[y:y + s, x:x + s]; a = a - a.mean()
    w = np.hanning(s); p = np.abs(np.fft.fftshift(np.fft.fft2(a * w[:, None] * w[None]))) ** 2
    c = s // 2
    out = {}
    for st in (.5, 1, 2, 4, 8):
        k = m / st
        if k > s * .45 or k < 3:
            continue
        r = 0
        for u, v in ((k, 0), (0, k), (k, k), (k, -k)):
            i, j = int(round(c + v)), int(round(c + u))
            if max(i, j) + 8 >= s:
                continue
            q = p[i - 1:i + 2, j - 1:j + 2].max()
            n = p[i - 8:i + 9, j - 8:j + 9]
            r = max(r, q / np.median(n))
        out[st] = round(float(r), 1)
    return out


if __name__ == "__main__":
    for i in range(1, len(sys.argv), 2):
        print(sys.argv[i].split("/")[-1], peaks(sys.argv[i], float(sys.argv[i + 1])))
