"""Quick clay/texture contact sheet of any mesh files (Workbench): look.py -- out.jpg [--tex|--vcol] [--box x0,y0,z0,x1,y1,z1] [--views side,front,3q,back,top] [--size 640x480] a.glb ..."""
import sys,os,math,bpy
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
import studio as S
from mathutils import Vector
import numpy as np
a=[y for x in sys.argv[sys.argv.index('--')+1:] for y in (x.split('=',1) if x.startswith('--') else [x])]; tex='--tex' in a; vc='--vcol' in a; a=[x for x in a if x not in('--tex','--vcol')]
V={'side':(0,3),'side2':(180,3),'front':(90,3),'back':(-90,5),'3q':(50,12),'3q2':(130,12),'top':(0,89),'under':(0,-89)}
def opt(k,d):
    if k in a:
        i=a.index(k); v=a[i+1]; del a[i:i+2]; return v
    return d
views=opt('--views','side,front,3q,top').split(','); W,H=map(int,opt('--size','560x420').split('x')); box=opt('--box',''); out=a[0]
rows=[]
for f in a[1:]:
    S.reset(); sc=bpy.context.scene; objs=S.load(f); objs=[o for o in objs if o.type=='MESH']
    sc.render.engine='BLENDER_WORKBENCH'; sh=sc.display.shading; sh.light='STUDIO'; sh.color_type='VERTEX' if vc else 'TEXTURE' if tex else 'SINGLE'; sh.single_color=(.6,.6,.6); sh.show_cavity=True; sh.cavity_type='BOTH'; sh.show_shadows=False
    sc.display.render_aa='8'; sc.render.resolution_x,sc.render.resolution_y=W,H; sc.view_settings.view_transform='Standard'
    lo,hi=S.bounds(objs); print(f,tuple(round(v,3) for v in lo),tuple(round(v,3) for v in hi),sum(len(o.data.polygons) for o in objs),[tuple(i.size) for i in bpy.data.images])
    if box: b=[float(x) for x in box.split(',')]; lo,hi=Vector(b[:3]),Vector(b[3:])
    c=(lo+hi)/2; r=(hi-lo).length/2; row=[]
    for v in views:
        az,el=V[v]; cam=S.camera(c,r*20,az,el); cam.location=c+(cam.location-c); cam.data.type='ORTHO'
        cam.rotation_euler=(c-cam.location).to_track_quat('-Z','Y').to_euler(); 
        a_=math.radians(az);e_=math.radians(el);d=Vector((math.sin(a_)*math.cos(e_),-math.cos(a_)*math.cos(e_),math.sin(e_))); cam.location=c+d*r*20; cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        cam.data.ortho_scale=2*r*.92*max(1,(W/H)*.75); sc.render.filepath=os.path.abspath(out)+'.view.png'; bpy.ops.render.render(write_still=True)
        im=bpy.data.images.load(sc.render.filepath); px=np.array(im.pixels[:],dtype='f4').reshape(H,W,4)[::-1,:,:3]; bpy.data.images.remove(im); row.append(px)
    rows.append(np.concatenate(row,1))
A=np.concatenate(rows,0); im=bpy.data.images.new('o',A.shape[1],A.shape[0]); B=np.ones((*A.shape[:2],4),'f4'); B[...,:3]=A[::-1]; im.pixels=B.ravel(); im.filepath_raw=os.path.abspath(out); im.file_format='JPEG' if out.endswith('jpg') else 'PNG'; im.save(); os.remove(os.path.abspath(out)+'.view.png')
