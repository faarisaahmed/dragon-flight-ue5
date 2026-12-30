"""Writes Data/Photoreal/Animals/MANIFEST_mammals.json from the exported files (system Python). FBX facts come from check.py: manifest.py <json {file name: check.py facts}>"""
import json,struct,os,sys,glob,re,io
from PIL import Image
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); D=os.path.join(ROOT,'Data/Photoreal/Animals')
SC={k:v for k,v in json.load(open(os.path.join(ROOT,'Tools/Photoreal/mammals/scans.json'))).items() if k in ('mouflon','goat','akita','seal_bcl','bear')}  # the models that are in shipped files
def credit(*k): return '; '.join('"%s" by %s, %s, %s'%(SC[q]['title'],SC[q]['maker'],SC[q]['page'],SC[q]['licence']) for q in k)
OWN=' Changed: re-posed, re-proportioned, partly re-sculpted, new mesh, UVs, eyes, claws, coat; no texture of the original is in the file, all textures are made here.'
SRC=dict(bear='Body: '+credit('bear')+'.'+OWN,seal='Body: '+credit('seal_bcl')+'.'+OWN,hound='Body: '+credit('akita')+'.'+OWN,sheep='Head: '+credit('mouflon')+'. Trunk, legs, hooves: '+credit('goat')+'.'+OWN)
FUR='Two slots. *_skin: opaque PBR. *_fur/_wool: alpha-MASKED (cut 0.35), two-sided, do NOT flip normals on back faces (normals point away from the body on purpose; in Unreal multiply the material normal by TwoSidedSign, or the undersides of the cards go dark at the nape and rump), OpenGL normals (flip green), roughness from ORM.G, no translucency needed. Nanite with masked materials, or Nanite off. AO in ORM.R.'
SK='Import LOD0/1/2 on one skeleton. Slot elkhound_outfit = M_PersonOutfit with T_Elkhound_*; NEW second slot elkhound_hair = masked two-sided material (alpha = T_Elkhound_Fur_BaseColor.A, cut 0.35) with T_Elkhound_Fur_*: ImportHound puts one opaque M_PersonOutfit instance on every slot today, so the hair cards would show as solid strips, and it reads LOD0 and LOD1 only. Fur tint must follow the coat tint. Albedo is now physical: raise the per-dog Tint from (.62,.62,.62)/(.72,.69,.64)/(.50,.50,.52) to about 1.0/1.08/0.85. The rest pose has a closed mouth; the jaw bone opens it (seen at 13, 24 and 26 degrees), palate, tongue and teeth are in the outfit slot. Hair normals must not be flipped on back faces: material normal times TwoSidedSign. Normal maps are OpenGL (flip green) and linear, not sRGB. LOD0 has 119 k triangles, about 81 k of them masked hair: use LOD1 from 4 m, LOD2 from 12 m.'
SH='New asset, no game code yet. Import like the hound: slot sheep_outfit (opaque, T_Sheep_<Kind>_*) and sheep_hair (masked .35, two-sided, normal times TwoSidedSign, T_Sheep_Fur_*). Bones carry the hound\'s names (tail_01, tail_02 only), so DragonHound\'s two-bone leg code can drive them.'
chk={}
if len(sys.argv)>1:
    chk=json.load(open(sys.argv[1]))
F={}
def glb(p):
    b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n]); bin_=b[28+n:]; pr=[q for m in j['meshes'] for q in m['primitives']]; tri=sum(j['accessors'][q['indices']]['count'] for q in pr)//3; lo=[min(j['accessors'][q['attributes']['POSITION']]['min'][k] for q in pr) for k in range(3)]; hi=[max(j['accessors'][q['attributes']['POSITION']]['max'][k] for q in pr) for k in range(3)]; im=[]
    for i in j['images']: v=j['bufferViews'][i['bufferView']]; o=v.get('byteOffset',0); s=Image.open(io.BytesIO(bin_[o:o+v['byteLength']])).size; im.append(f"{i.get('name')} {s[0]}x{s[1]}")
    return dict(tris=tri,size_m=[round(hi[0]-lo[0],3),round(hi[2]-lo[2],3),round(hi[1]-lo[1],3)],materials=[m['name']+(' (masked .35, two-sided)' if m.get('alphaMode')=='MASK' else '') for m in j['materials']],textures=im)
for p in sorted(glob.glob(D+'/*.glb')+glob.glob(D+'/SK_*.fbx')):
    n=os.path.basename(p)
    if not n.startswith(('white_bear','seal_pup','grey_seal','sheep_','SK_Elkhound','SK_Sheep')): continue
    e=dict(replaces=None)
    if n.endswith('.glb'): e.update(glb(p))
    elif n in chk: c=chk[n]; e.update(tris=c['tris'],size_m=[round(b-a,3) for a,b in zip(c['min'],c['max'])],materials=c['materials'],textures=sorted({x.replace('.png.001','.png').replace('.png.002','.png') for x in c['textures']}),bones=c['bones'])
    e['MB']=round(os.path.getsize(p)/1e6,1)
    if n.startswith('SK_Elk'): l=n[-5]; e['replaces']=f'Data/Hound/SK_Elkhound_LOD{l}.fbx' if l in '01' else 'new (LOD2)'; e['importer']=SK; e['source']=SRC['hound']
    elif n=='white_bear.glb': e['replaces']='Data/Hunt/white_bear.glb'; e['importer']=FUR+' Stands in mid-stride with its head turned a little left; same origin and facing. 0.98 m wide (old 0.86) and 1.34 m high (old 1.46): remake any fitted collision.'; e['source']=SRC['bear']
    elif n=='seal_pup.glb': e['replaces']='Data/Hunt/seal_pup.glb'; e['importer']=FUR+' Lies with its head low: 0.27 m high against 0.41 m in the old file, 1.08 m long against 1.17 m; same origin and facing.'; e['source']=SRC['seal']
    elif n.startswith('grey_seal'): e['replaces']='new'; e['importer']=FUR+' The belly rests on the ground plane: place on flat rock, sand or turf.'; e['source']=SRC['seal']
    else: e['replaces']='new'; e['importer']=SH if n.startswith('SK_') else FUR; e['source']=SRC['sheep']
    F[n]=e
json.dump(dict(domain='mammals',frame='Metres, facing +X, left +Y, Z up in Blender (glTF Y up), origin on the ground under the middle; the hound keeps the 33 bones and rest positions of Tools/Hound/hound_stats.json.',rebuild='Tools/Photoreal/mammals, Python 3.13 with requirements.txt, each through Tools/Photoreal/bl.py --cmd: scans.py for the models of scans.json; sheep.py atlas, then sheep.py <ewe|ram|lamb> skin stand graze lie lods; hound.py atlas skin lods; seal.py atlas, then seal.py <cow_a|cow_b|bull_a|bull_b|pup> skin glb; bear.py atlas skin glb; then ship_tex.py and bl.py --cpu fbx_out.py -- hound sheep_ewe sheep_ram sheep_lamb; then check.py and manifest.py. The scripts of round one (*_make, *_build, *_fur, *_shape ...) are no longer used for these files',tail='the closed curl is built into the rest pose: add no extra curl rotation, only wag',textures=dict(elkhound='T_Elkhound_{BaseColor,Normal}.png 4096, _ORM 2048; T_Elkhound_Fur_{BaseColor RGBA,Normal}.png 2048x4096 (32 rows of 8 cells), _ORM 512x1024',sheep='T_Sheep_{Ewe,Ram,Lamb}_{BaseColor,Normal}.png 2048, _ORM 1024; T_Sheep_Fur_{BaseColor RGBA,Normal}.png 2048x4096, _ORM 512x1024',statics='embedded'),credits=[credit(k) for k in SC],files=F),open(os.path.join(D,'MANIFEST_mammals.json'),'w'),indent=1); print(len(F),'files')
