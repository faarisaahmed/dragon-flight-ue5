import sys,json
from PIL import Image,ImageDraw
for p in sys.argv[1:]:
    j=json.load(open(p+'.json')); im=Image.open(p).convert('RGB'); D=ImageDraw.Draw(im); W,H=im.size; x0,x1,y0,y1,s=j['x0'],j['x1'],j['y0'],j['y1'],j['st']
    import math
    k=math.ceil(x0/s-1e-6)
    while k*s<=x1: x=(k*s-x0)/(x1-x0)*W; D.line((x,0,x,H),fill=(255,200,0) if k%5==0 else (90,90,150)); D.text((x+2,2),f'{k*s:.3g}',fill='yellow'); k+=1
    k=math.ceil(y0/s-1e-6)
    while k*s<=y1: y=H-(k*s-y0)/(y1-y0)*H; D.line((0,y,W,y),fill=(255,200,0) if k%5==0 else (90,90,150)); D.text((2,y-11),f'{k*s:.3g}',fill='yellow'); k+=1
    D.text((W//2,H-14),j['f']+' '+j['v'],fill='white'); im.save(p)
