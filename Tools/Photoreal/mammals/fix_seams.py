"""Clean texture borders: texels whose half-resolution colour sample fell outside the UV chart were left black; they take the colour of the nearest painted texel.  fix_seams.py bear cow bull pup ewe ram lamb hound"""
import os,sys,time,numpy as np
from scipy.ndimage import distance_transform_edt as EDT
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); import texbake as X
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(HERE))); C=os.path.join(ROOT,'Data/Photoreal/_cache/mammals'); OUT=os.path.join(ROOT,'Data/Photoreal/Animals')
for k in sys.argv[1:]:
    t=time.time(); p=os.path.join(OUT,'T_Elkhound_BaseColor.png') if k=='hound' else os.path.join(C,k+'_BC.jpg'); a=np.asarray(X.Image.open(p).convert('RGB'))[::-1].copy(); n=a.shape[0]; uv=np.load(os.path.join(C,k+'_low.npz'))['uv']; _,tid=X.raster(uv,np.zeros((len(uv),3,1),'f4'),n); ok=tid>=0; ok&=np.repeat(np.repeat(ok[::2,::2],2,0),2,1); ok[int(.94*n):]=False
    d,(i,j)=EDT(~ok,return_indices=True); m=(~ok)&(d<40); m[int(.94*n):]=False; b=a.copy(); b[m]=a[i[m],j[m]]; im=X.Image.fromarray(b[::-1]); im.save(p,**(dict(quality=94,subsampling=0) if p.endswith('jpg') else {})); print('DATA seams',k,int(m.sum()),'%.0fs'%(time.time()-t),flush=True)
