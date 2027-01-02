"""Studio pictures of an exported skinned FBX in game-like poses: shots.py -- file.fbx prefix(out) light shot[,shot...] [--res WxH] [--samples n] [--pose rest|trot|lie|bay|sniff|curl] 
shot: 3q side front ... or  close:x:y:z:dist:az:el[:lens]. The ORM map is wired as M_PersonOutfit does (FBX has no slot for it)."""
import sys,os,math,bpy,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]
import studio as S
from mathutils import Vector,Matrix,Quaternion
def wire(objs,folder):
    for m in {m for o in objs if o.type=='MESH' for m in o.data.materials if m}:
        nt=m.node_tree; b=nt.nodes['Principled BSDF']; b.inputs['Metallic'].default_value=0; b.inputs['Specular IOR Level'].default_value=.5
        bc=b.inputs['Base Color'].links[0].from_node.image.filepath; p=bpy.path.abspath(bc).replace('_BaseColor.png','_ORM.png')
        t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(p); t.image.colorspace_settings.name='Non-Color'; s=nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(t.outputs[0],s.inputs[0]); nt.links.new(s.outputs['Green'],b.inputs['Roughness'])
        if 'hair' in m.name:
            b.inputs['Specular IOR Level'].default_value=.2      # fur shades itself: a full 4 % of the sky on every hair turns a black muzzle grey (Unreal: Specular .2 on this slot)
            a=b.inputs['Alpha']; src=a.links[0].from_node if a.links else None; print('DATA alpha linked',bool(src),src and src.type)
            mt=nt.nodes.new('ShaderNodeMath'); mt.operation='GREATER_THAN'; mt.inputs[1].default_value=.35; im=b.inputs['Base Color'].links[0].from_node; nt.links.new(im.outputs['Alpha'],mt.inputs[0]); nt.links.new(mt.outputs[0],a)      # alpha clip .35, as M_PersonCard
def unflip():
    '''as the importer must do it: fur normals point off the body on both sides of a card (normal x TwoSidedSign)'''
    for mt in bpy.data.materials:
        if not mt.use_nodes or not ('wool' in mt.name or 'fur' in mt.name or 'hair' in mt.name): continue
        nt=mt.node_tree; b=nt.nodes.get('Principled BSDF'); N=b.inputs['Normal']; src=N.links[0].from_socket if N.links else nt.nodes.new('ShaderNodeNewGeometry').outputs['Normal']
        ge=nt.nodes.new('ShaderNodeNewGeometry'); ma=nt.nodes.new('ShaderNodeMath'); ma.operation='MULTIPLY_ADD'; ma.inputs[1].default_value=-2; ma.inputs[2].default_value=1; nt.links.new(ge.outputs['Backfacing'],ma.inputs[0]); v=nt.nodes.new('ShaderNodeVectorMath'); v.operation='SCALE'; nt.links.new(src,v.inputs[0]); nt.links.new(ma.outputs[0],v.inputs['Scale']); VM=lambda op: (lambda n:(setattr(n,'operation',op),n)[1])(nt.nodes.new('ShaderNodeVectorMath')); d=VM('DOT_PRODUCT'); nt.links.new(v.outputs[0],d.inputs[0]); nt.links.new(ge.outputs['Incoming'],d.inputs[1]); su=nt.nodes.new('ShaderNodeMath'); su.operation='SUBTRACT'; su.use_clamp=False; su.inputs[0].default_value=.12; nt.links.new(d.outputs['Value'],su.inputs[1]); mx=nt.nodes.new('ShaderNodeMath'); mx.operation='MAXIMUM'; mx.inputs[1].default_value=0; nt.links.new(su.outputs[0],mx.inputs[0]); sc=VM('SCALE'); nt.links.new(ge.outputs['Incoming'],sc.inputs[0]); nt.links.new(mx.outputs[0],sc.inputs['Scale']); ad=VM('ADD'); nt.links.new(v.outputs[0],ad.inputs[0]); nt.links.new(sc.outputs[0],ad.inputs[1]); no=VM('NORMALIZE'); nt.links.new(ad.outputs[0],no.inputs[0]); nt.links.new(no.outputs[0],N)   # a renderer clamps N.V; Cycles would paint it black
class Rig:
    def __init__(s,arm): s.a=arm; s.R={b.name:arm.matrix_world@b.head_local for b in arm.data.bones}; s.T={b.name:arm.matrix_world@b.tail_local for b in arm.data.bones}; s.mw=arm.matrix_world.copy()
    def head(s,n): return s.mw@s.a.pose.bones[n].head
    def rot(s,n,q):
        """rotate bone n (and its children) about its own head by world rotation q"""
        bpy.context.view_layer.update(); pb=s.a.pose.bones[n]; M=s.mw@pb.matrix; h=M.translation.copy(); pb.matrix=s.mw.inverted()@(Matrix.Translation(h)@q.to_matrix().to_4x4()@Matrix.Translation(-h)@M); bpy.context.view_layer.update()
    def pitch(s,n,deg): s.rot(n,Quaternion((0,1,0),math.radians(deg)))       # + = nose down
    def yaw(s,n,deg): s.rot(n,Quaternion((0,0,1),math.radians(deg)))
    def aim(s,n,child,target): h=s.head(n); c=s.head(child) if isinstance(child,str) else child; s.rot(n,(c-h).rotation_difference(Vector(target)-h))
    def move(s,n,d): bpy.context.view_layer.update(); pb=s.a.pose.bones[n]; M=s.mw@pb.matrix; pb.matrix=s.mw.inverted()@(Matrix.Translation(Vector(d))@M); bpy.context.view_layer.update()
    def foot_rest(s,n,extra=0):
        """give bone n its rest world orientation (plus a pitch)"""
        bpy.context.view_layer.update(); pb=s.a.pose.bones[n]; h=(s.mw@pb.matrix).translation.copy(); R=(s.mw@s.a.data.bones[n].matrix_local).to_quaternion(); q=Quaternion((0,1,0),math.radians(extra))@R; pb.matrix=s.mw.inverted()@(Matrix.Translation(h)@q.to_matrix().to_4x4()@Matrix.Diagonal((s.mw@pb.matrix).to_scale()).to_4x4()); bpy.context.view_layer.update()
    def leg(s,hind,sd,fx,fz):
        """the game's two-bone IK: the fetlock goes to its rest place + stride"""
        U,Lw,Ft,To=(('thigh','shin','foot','toe_h') if hind else ('upperarm','forearm','hand','toe_f')); U,Lw,Ft,To=[k+'_'+sd for k in (U,Lw,Ft,To)]
        hock=s.R[To]+Vector((fx,0,fz))-(s.R[To]-s.R[Ft]); A,B,C=s.head(U),s.head(Lw),s.head(Ft); la,lb=(B-A).length,(C-B).length; d=hock-A; D=min(max(d.length,abs(la-lb)+.01),(la+lb)*.999); u=d.normalized(); X=(la*la-lb*lb+D*D)/(2*D); H=math.sqrt(max(0,la*la-X*X)); pole=Vector((1 if hind else -1,0,0)); pole=(pole-u*pole.dot(u)).normalized(); Bn=A+u*X+pole*H; hk=A+u*D
        s.aim(U,Lw,Bn); s.aim(Lw,Ft,hk); s.foot_rest(Ft,(-18 if hind else 25)*min(1,max(0,fz/.1)))
def pose(arm,name):
    r=Rig(arm)
    if name=='trot':
        # the game's gait at 3.6 m/s: diagonal pairs, sweep V*duty/freq (<= .5 m)
        ph=.32; V=3.4; sweep=min(.5,V*.5/2.6)*.8; r.move('pelvis',(0,0,.006))
        for k,(h,sd,off) in enumerate(((0,'l',0.),(0,'r',.5),(1,'l',.5),(1,'r',0.))):
            u=(ph-off)%1
            if u<.5: x,zz=sweep*(.5-u/.5),0
            else: t=(u-.5)/.5; x=-.5*sweep+sweep*(t*t*(3-2*t)); zz=.075*math.sin(math.pi*t)
            r.leg(h,sd,x,zz)
        r.pitch('neck_01',6); r.pitch('head',-3); r.yaw('tail_01',5)
    elif name=='bay':
        r.move('pelvis',(0,0,-.02)); r.pitch('pelvis',2.5); r.pitch('neck_01',-14.3); r.pitch('neck_02',-11.7); r.pitch('head',-32); r.pitch('jaw',24)
        for h,sd in ((0,'l'),(0,'r'),(1,'l'),(1,'r')): r.leg(h,sd,0,0)
    elif name.startswith('jaw'): r.pitch('jaw',float(name[3:]))
    elif name=='curl':
        for n,(p,y) in dict(tail_01=(0,3)).items(): r.pitch(n,p); r.yaw(n,y) # the closed curl is built into the rest pose
    elif name=='sniff':
        r.pitch('neck_01',13); r.pitch('neck_02',11); r.pitch('head',26)
        for h,sd in ((0,'l'),(0,'r'),(1,'l'),(1,'r')): r.leg(h,sd,0,0)
    elif name=='lie':
        r.move('pelvis',(0,0,-.262)); r.pitch('pelvis',-3)
        for sd,y,dx in (('l',1,0),('r',-1,-.035)):
            U=r.head('upperarm_'+sd); r.aim('scapula_'+sd,'upperarm_'+sd,(U.x-.01,U.y+.012*y,U.z+.012)); U=r.head('upperarm_'+sd); r.aim('upperarm_'+sd,'forearm_'+sd,(U.x-.075,U.y+.02*y,.040)); E=r.head('forearm_'+sd); r.aim('forearm_'+sd,'hand_'+sd,(E.x+.2+dx,E.y-.012*y,.022)); Hn=r.head('hand_'+sd); r.aim('hand_'+sd,'toe_f_'+sd,(Hn.x+.1,Hn.y,.013)); r.aim('toe_f_'+sd,r.mw@arm.pose.bones['toe_f_'+sd].tail,(Hn.x+.3,Hn.y,.008))
            Hp=r.head('thigh_'+sd); r.aim('thigh_'+sd,'shin_'+sd,(Hp.x+.150,Hp.y+.040*y,.118)); K=r.head('shin_'+sd); r.aim('shin_'+sd,'foot_'+sd,(K.x-.150,K.y+.014*y,.030)); F=r.head('foot_'+sd); r.aim('foot_'+sd,'toe_h_'+sd,(F.x+.1,F.y+.01*y,.016)); To=r.head('toe_h_'+sd); r.aim('toe_h_'+sd,r.mw@arm.pose.bones['toe_h_'+sd].tail,(To.x+.1,To.y,.006))
        r.pitch('neck_01',-4); r.yaw('neck_02',12); r.yaw('head',18); r.pitch('head',4)
def main():
    a=sys.argv[sys.argv.index('--')+1:]
    def opt(k,d):
        if k in a: i=a.index(k); v=a[i+1]; del a[i:i+2]; return v
        return d
    tb=int(opt('--tb','24')); res=tuple(map(int,opt('--res','1000x700').split('x'))); smp=int(opt('--samples','40')); poses=opt('--pose','rest').split(','); gr=opt('--ground','turf'); f,out,lights,shots=a[:4]
    S.reset(); sc=S.cycles(res,smp); sc.cycles.transparent_max_bounces=tb; sc.cycles.device=os.environ.get('DEV','GPU'); objs=S.load(f); wire(objs,os.path.dirname(f)); unflip(); arm=[o for o in objs if o.type=='ARMATURE'][0]; g=None
    for ps in poses:
        for pb in arm.pose.bones: pb.matrix_basis=Matrix()
        bpy.context.view_layer.update(); pose(arm,ps); lo,hi=S.bounds([o for o in objs if o.type=='MESH']); print('DATA pose',ps,'z',round(lo.z,3),round(hi.z,3))
        if g is None: g=S.ground(gr)
        for L in lights.split(','):
            S.world(L)
            for i,s in enumerate(shots.split(',')):
                if s.startswith('close:'):
                    v=[float(q) for q in s[6:].split(':')]; S.camera(v[:3],v[3],v[4],v[5],v[6] if len(v)>6 else 85)
                else: S.frame([o for o in objs if o.type=='MESH'],s,60)
                S.render(f'{out}_{ps}_{L}_{s if not s.startswith("close") else "c%d"%i}.png')
if __name__=='__main__': main()
