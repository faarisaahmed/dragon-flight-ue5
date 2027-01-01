"""Cached skin maps and card atlases -> T_*.png beside the FBX files.  ship_tex.py hound sheep_ewe sheep_ram sheep_lamb"""
import sys, os; from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C = os.path.join(ROOT, 'Data/Photoreal/_cache/mammals'); OUT = os.environ.get('PR_OUT') or os.path.join(ROOT, 'Data/Photoreal/Animals')
T = dict(hound=('T_Elkhound', 4096, 'hound_coat', 'T_Elkhound_Fur'), sheep_ewe=('T_Sheep_Ewe', 2048, 'fleece', 'T_Sheep_Fur'), sheep_ram=('T_Sheep_Ram', 2048, 'fleece', 'T_Sheep_Fur'), sheep_lamb=('T_Sheep_Lamb', 2048, 'fleece', 'T_Sheep_Fur'))
for k in sys.argv[1:]:
    n, s, f, g = T[k]
    for a, b in (('BC', 'BaseColor'), ('NRM', 'Normal'), ('ORM', 'ORM')):
        q = s // 2 if a == 'ORM' else s; im = Image.open(os.path.join(C, f'{k}_{a}.jpg')).convert('RGB'); im = im if im.size[0] == q else im.resize((q, q), Image.LANCZOS); im.save(os.path.join(OUT, f'{n}_{b}.png'), compress_level=9); Image.open(os.path.join(C, f'{f}_{b}.png')).save(os.path.join(OUT, f'{g}_{b}.png'), compress_level=9)
    print('DATA textures', n)
