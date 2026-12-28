import sys,os,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from lowpoly import *; from fur import S as ss
S.reset(); z=np.load(os.path.join(C,'hound_s1.npz')); V,F=z['v'],z['f']
def w(P):
    y=np.abs(P[:,1]); d=lambda c:np.linalg.norm(np.stack([P[:,0],y,P[:,2]],1)-c,axis=1); face=ss(.41,.45,P[:,0]); eye=1-ss(.012,.024,d((.4585,.0352,.617))); nose=1-ss(.014,.03,d((.545,0,.585))); lips=(1-ss(.004,.012,np.abs(P[:,2]-.555)))*ss(.43,.45,P[:,0]); paw=1-ss(.03,.05,P[:,2]); ear=ss(.655,.67,P[:,2])
    return np.clip(np.maximum.reduce([.35*face,eye,.8*nose,.7*lips,.45*paw,.35*ear,.22*(P[:,2]<.25),.25*((P[:,2]>.50)&(P[:,0]<-.1))]),0,1)
o=lowmesh(V,F,14000,w,detail=5.0); unwrap(o,[(lambda c:c[:,0]>.41,1.9),(lambda c:(c[:,0]>.33)&(c[:,2]>.6)&(c[:,0]<=.41),1.35)]); save(o,'hound'); bake(o,V,F,'hound')
bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.ops.export_scene.gltf(filepath=os.path.join(C,'hound_low.glb'),export_format='GLB',use_selection=True,export_materials='NONE')
