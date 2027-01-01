"""Exported animals as the scenes show them: pictures shrunk as scenes/kit.py does, the scenes' lens (1493 px focal length at 1920 px wide), eye height, light and distance.
bl.py place.py -- OUT.png [--tex 1024] [--light overcast|low|sun|dusk] [--fire] [--eye 1.9] [--samples 48] [--res 480x360] [--src DIR] spec...
spec: file[:pose[:dist[:az[:zoom]]]]  one picture per spec, OUT_<i>.png; file names in Animals or --src. zoom 2 = looked at with a longer lens; then x,y,z of a point to look at instead of the middle."""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import bpy, studio as S, shots as K
from mathutils import Matrix, Vector
A = os.path.join(S.ROOT, 'Data/Photoreal/Animals')


def shrink(n):
    for im in bpy.data.images:
        w, h = im.size
        if im.source in ('FILE', 'GENERATED') and max(w, h) > n and not im.filepath.endswith('.hdr') and 'polyhaven' not in im.filepath: im.alpha_mode = 'CHANNEL_PACKED'; im.scale(w * n // max(w, h), h * n // max(w, h))


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    def opt(k, d):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    tex = int(opt('--tex', '1024')); light = opt('--light', 'overcast'); eye = float(opt('--eye', '1.9')); smp = int(opt('--samples', '48')); res = tuple(map(int, opt('--res', '480x360').split('x'))); src = opt('--src', A); fire = '--fire' in a; a = [x for x in a if x != '--fire']; out = a[0][:-4]
    for i, sp in enumerate(a[1:]):
        q = sp.split(':') + [''] * 4; f, ps, d, az, zm = q[0], q[1], float(q[2] or 6), float(q[3] or 60), float(q[4] or 1); aim = [float(k) for k in q[5].split(',')] if len(q) > 5 and q[5] else None; S.reset(); S.cycles(res, smp).cycles.transparent_max_bounces = 48; p = os.path.join(src, f); p = p if os.path.exists(p) else os.path.join(A, f); objs = S.load(p); mesh = [o for o in objs if o.type == 'MESH']
        if f.endswith('.fbx'):
            K.wire(objs, os.path.dirname(p)); arm = [o for o in objs if o.type == 'ARMATURE'][0]; K.pose(arm, ps or 'rest'); bpy.context.view_layer.update()
        K.unflip(); shrink(tex); S.ground('turf'); S.world(light); lo, hi = S.bounds(mesh); c = Vector(aim) if aim else (lo + hi) / 2; el = math.degrees(math.asin(min(.9, max(.0, (eye - c.z) / d)))); S.camera(c, d, az, el, 1493 * 36 / 1920 * (1920 / res[0]) * zm)
        if fire:
            bpy.context.scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .30; l = bpy.data.lights.new('fire', 'POINT'); l.energy = 260; l.color = (1, .42, .12); l.shadow_soft_size = .3; o = bpy.data.objects.new('fire', l); o.location = (2.0, 1.1, .5); bpy.context.scene.collection.objects.link(o)
        S.render(f'{out}_{i}.png')
main()
