"""Writes Data/Photoreal/Animals/MANIFEST_mammals.json from the exported files (system Python). FBX facts come from check.py's output: manifest.py <check log>"""
import json,struct,os,sys,glob,re,io
from PIL import Image
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); D=os.path.join(ROOT,'Data/Photoreal/Animals')
WOLF='Body base: "Lobo / Wolf" by Huargenn, https://sketchfab.com/3d-models/06b7d22bc6fe418aa794928c343005d6, CC-BY 4.0; warped and re-sculpted'; BEAR='Body base: "Sculpting Shack - Bear" by Pat Crandley, https://sketchfab.com/3d-models/9501ebf9f3f54176a7d2863b6f912be7, CC-BY 4.0; warped and re-sculpted'; MOUF='Face shape read from a mouflon head scan by Marek Simonik (heges), https://sketchfab.com/3d-models/93c8d898046e4f03839dff06a7272af0, CC-BY 4.0; ears, horns, body made here'; OWN='Made here (sculpted from scratch from reference photographs)'
FUR='Two slots. *_skin: opaque PBR. *_fur/_wool: alpha-MASKED (cut 0.35), two-sided, do NOT flip normals on back faces (normals point away from the body on purpose), OpenGL normals (flip green), roughness from ORM.G, no translucency needed. Nanite with masked materials, or Nanite off. AO in ORM.R.'
SK='Import LOD0/1/2 on one skeleton. Slot elkhound_outfit = M_PersonOutfit with T_Elkhound_*; NEW second slot elkhound_hair = M_PersonCard-style masked two-sided material (alpha = T_Elkhound_Fur_BaseColor.A, cut 0.35) with T_Elkhound_Fur_*: ImportHound creates one slot today. Fur tint must follow the coat tint. Albedo is now physical: raise the per-dog Tint from (.62,.62,.62)/(.72,.69,.64)/(.50,.50,.52) to about 1.0/1.08/0.85.'
SH='New asset, no game code yet. Import like the hound: slot sheep_outfit (opaque, T_Sheep_<Kind>_*) and sheep_hair (masked .35, two-sided, T_Sheep_Fur_*). Bones carry the hound\'s names (tail_01, tail_02 only), so DragonHound\'s two-bone leg code can drive them.'
chk={}
if len(sys.argv)>1:
    t=open(sys.argv[1]).read()
    for m in re.finditer(r'^\{.*?^\}|^\{.*\}$',t,re.S|re.M):
        try: j=json.loads(m.group(0)); chk[os.path.basename(j['file'])]=j
        except Exception: pass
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
    elif n in chk: c=chk[n]; e.update(tris=c['tris'],size_m=[round(b-a,3) for a,b in zip(c['min'],c['max'])],materials=c['materials'],textures=c['textures'],bones=len(c['bones']))
    e['MB']=round(os.path.getsize(p)/1e6,1)
    if n.startswith('SK_Elk'): l=n[-5]; e['replaces']=f'Data/Hound/SK_Elkhound_LOD{l}.fbx' if l in '01' else 'new (LOD2)'; e['importer']=SK; e['source']=WOLF
    elif n=='white_bear.glb': e['replaces']='Data/Hunt/white_bear.glb'; e['importer']=FUR+' Stands mid-stride with its head turned left; same origin, facing and length.'; e['source']=BEAR
    elif n=='seal_pup.glb': e['replaces']='Data/Hunt/seal_pup.glb'; e['importer']=FUR; e['source']=OWN
    elif n.startswith('grey_seal'): e['replaces']='new'; e['importer']=FUR+' Belly is pressed about 1 cm into the ground plane: place on flat rock, sand or turf.'; e['source']=OWN
    else: e['replaces']='new'; e['importer']=SH if n.startswith('SK_') else FUR; e['source']=MOUF
    F[n]=e
json.dump(dict(domain='mammals',frame='Metres, facing +X, left +Y, Z up in Blender (glTF Y up), origin on the ground under the middle; the hound keeps the 33 bones and rest positions of Tools/Hound/hound_stats.json.',rebuild='Tools/Photoreal/mammals: *_body.py -> fauna.py low / hound_low.py -> fauna_tex.py / hound_tex.py -> fauna.py build / hound_build.py / sheep_build.py (downloaded bases: prep_base.py, sheep_head.py)',textures=dict(elkhound='T_Elkhound_{BaseColor,Normal,ORM}.png 4096, T_Elkhound_Fur_{BaseColor RGBA,Normal,ORM}.png 2048x4096',sheep='T_Sheep_{Ewe,Ram,Lamb}_{BaseColor,Normal,ORM}.png 2048, T_Sheep_Fur_* 2048x4096',statics='embedded'),credits=[WOLF,BEAR,MOUF],files=F),open(os.path.join(D,'MANIFEST_mammals.json'),'w'),indent=1); print(len(F),'files')
