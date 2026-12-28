"""Top-down shaded relief of all the islands, before and after, same light.   python3 archipelago.py"""
import os
import numpy as np
from PIL import Image
import common as C
for d, n in ((C.OLD, "before"), (C.OUT, "after")):
    h = ((np.fromfile(os.path.join(d, "Heightmap_4033.r16"), "<u2").astype(np.float32) - 32768) / 32).reshape(4033, 4033)
    im = Image.fromarray(C.shade(h, 45000.0 / 4032))
    im.save(os.path.join(C.ROOT, "Data/Photoreal/_review/terrain", f"archipelago_{n}.jpg"), quality=90)
    im.crop((1000, 1000, 3000, 3000)).resize((1000, 1000)).save(os.path.join(C.ROOT, "Data/Photoreal/_review/terrain", f"archipelago_{n}_centre.jpg"), quality=90)
