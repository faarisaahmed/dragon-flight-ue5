"""Hillshades of today's heightmap (reference for the new one)."""
import sys, os, numpy as np
from PIL import Image
import common as C
H=C.read_r16(os.path.join(C.OLD,'Heightmap_8129.r16'))
out=sys.argv[1]
Image.fromarray(C.shade(H[::4,::4],C.CELL*4)).save(out+'/old_all.png')
for n,(x,z,r) in {'vardey':(0,-5850,5000),'lundr':(4230,6962,3000)}.items():
    c=C.crop(H,x,z,r); Image.fromarray(C.shade(c,C.CELL)).resize((1100,1100)).save(f'{out}/old_{n}.png')
