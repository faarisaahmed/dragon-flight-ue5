"""Clay orthographic views with a labelled metric grid, for reading landmarks:  grid.py -- out.png view(side|front|top|under|back) x0 x1 y0 y1 step file
side: +X right, Z up seen from -Y ; front: seen from +X, +Y right... ; needs a mesh facing +X. Writes out.png + out.png.json; grid_draw.py adds labels."""
import sys,os,json,bpy,math
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
import studio as S
from mathutils import Vector,Matrix
a=sys.argv[sys.argv.index('--')+1:]
f=a[0]; S.reset(); objs=S.load(f); sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'; sh=sc.display.shading; sh.light='STUDIO'; sh.color_type='TEXTURE' if os.environ.get('TEX') else 'SINGLE'; sh.single_color=(.62,.62,.62); sh.show_cavity=True; sh.cavity_type='BOTH'; sc.display.render_aa='8'; sc.view_settings.view_transform='Standard'
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera=cam; cam.data.type='ORTHO'; cam.data.clip_end=1e5
R={'side':(Vector((1,0,0)),Vector((0,0,1))),'side2':(Vector((-1,0,0)),Vector((0,0,1))),'front':(Vector((0,1,0)),Vector((0,0,1))),'back':(Vector((0,-1,0)),Vector((0,0,1))),'top':(Vector((1,0,0)),Vector((0,1,0))),'under':(Vector((1,0,0)),Vector((0,-1,0)))}
for spec in a[1:]:
    out,v,x0,x1,y0,y1,st=spec.split(','); x0,x1,y0,y1,st=map(float,(x0,x1,y0,y1,st)); r,u=R[v]; n=r.cross(u)
    c=r*(x0+x1)/2*1+u*(y0+y1)/2; 
    M=Matrix((r,u,n)).transposed().to_4x4(); M.translation=c+n*500; cam.matrix_world=M; cam.data.clip_start=0.01
    W=1100; H=int(W*(y1-y0)/(x1-x0)); sc.render.resolution_x,sc.render.resolution_y=W,H; cam.data.ortho_scale=(x1-x0) if W>=H else (y1-y0)
    sc.render.filepath=os.path.abspath(out); bpy.ops.render.render(write_still=True); json.dump(dict(x0=x0,x1=x1,y0=y0,y1=y1,st=st,v=v,f=os.path.basename(f)),open(out+'.json','w'))
