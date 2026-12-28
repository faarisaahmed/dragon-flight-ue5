"""Pictures of the exported pieces with their plants, on the sea or on turf, in the studio's light.
bl.py review.py -- [--res WxH] [--samples n] [--light sun] [--turn deg] [--tex 4096] [--noplants] [--out dir] [--tag t] piece[,x,y,z,turn[,scale]]+piece... :: ex,ey,ez>tx,ty,tz>lens [...]
A piece's own .glb already looks right in plain studio.py; this adds what the game adds: the plants of <piece>.plants.json as instances,
wet rock shining (COLOR_0 alpha), and water."""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plants"))
sys.path.insert(0, os.path.join(HERE, ".."))
import studio as S  # noqa: E402
import view as PV  # noqa: E402  (plants/view.py: the plants' own material rules)

KIT = os.path.join(S.ROOT, "Data/Photoreal/Cliffs")
_lib, _pl = {}, {}


def wet(m):
    """Roughness and colour from COLOR_0: alpha 1 = dry, 0 = wet."""
    if m.get("cliff"):
        return
    m["cliff"] = 1
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    l = b.inputs["Roughness"].links
    if not l:
        return
    src = l[0].from_socket
    va = nt.nodes.new("ShaderNodeVertexColor")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = .38, 1.
    mu = nt.nodes.new("ShaderNodeMath")
    mu.operation = "MULTIPLY"
    nt.links.new(va.outputs["Alpha"], mr.inputs["Value"])
    nt.links.new(src, mu.inputs[0]); nt.links.new(mr.outputs["Result"], mu.inputs[1]); nt.links.new(mu.outputs[0], b.inputs["Roughness"])


def get(name):
    if name not in _lib:
        ob = [o for o in S.load(os.path.join(KIT, name + ".glb")) if o.type == "MESH"]
        me = []
        for o in ob:
            for m in o.data.materials:
                wet(m)
            me.append((o.data, o.matrix_world.copy()))
            bpy.data.objects.remove(o)
        _lib[name] = me
    return _lib[name]


def plant(n):
    if n not in _pl:
        o = [x for x in PV.load(os.path.join(PV.PLANTS, n + ".glb")) if x.type == "MESH"][0]
        _pl[n] = o.data
        bpy.data.objects.remove(o)
    return _pl[n]


def put(name, x=0, y=0, z=0, turn=0, sc=1, plants=True, near=None, col=None):
    col = col or bpy.context.scene.collection
    M = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(sc, 4)
    out = []
    for me, m in get(name):
        o = bpy.data.objects.new(name, me)
        o.matrix_world = M @ m
        col.objects.link(o)
        out.append(o)
    f = os.path.join(KIT, name + ".plants.json")
    if plants and os.path.exists(f):
        for n, L in json.load(open(f))["plants"].items():
            me = plant(n)
            for px, py, pz, yaw, s, nx, ny, nz in L:
                p = M @ Vector((px, py, pz))
                if near and min((p - c).length for c in near) > (45 if "drift" in n else 90):
                    continue
                o = bpy.data.objects.new(n, me)
                q = Vector((0, 0, 1)).rotation_difference(Vector((nx, ny, nz))).to_matrix().to_4x4()
                o.matrix_world = M @ Matrix.Translation((px, py, pz)) @ q @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Scale(s, 4)
                col.objects.link(o)
    return out


def sea(x=0., y=-60., foam=True):
    import assembly as A
    return A.sea()


def cam(e, t, lens):
    v = Vector(e) - Vector(t)
    S.camera(t, v.length, math.degrees(math.atan2(v.x, -v.y)), math.degrees(math.asin(v.z / v.length)), lens)
    bpy.context.scene.camera.location = e


def main():
    a = sys.argv[sys.argv.index("--") + 1:]

    def opt(k, d):
        if k in a:
            i = a.index(k)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return d
    res = tuple(map(int, opt("--res", "1280x800").split("x")))
    n, light, turn, tex, out, tag = int(opt("--samples", "48")), opt("--light", "sun"), opt("--turn", None), opt("--tex", "4096"), opt("--out", os.path.join(S.ROOT, "Data/Photoreal/_review/cliffs")), opt("--tag", "")
    ground = opt("--ground", "sea")
    pl = "--noplants" not in a
    human = "--human" in a
    a = [q for q in a if not q.startswith("--")]
    jobs, cur = [], None
    for q in a:
        if ">" in q:
            cur[1].append(q)
        elif q != "::":
            cur = (q, [])
            jobs.append(cur)
    for spec, cams in jobs:
        S.reset()
        _lib.clear(); _pl.clear()
        S.cycles(res, n)
        sc = bpy.context.scene
        sc.render.use_simplify = True
        sc.cycles.texture_limit_render = tex
        C = [[list(map(float, w.split(","))) for w in c.split(">")] for c in cams]
        for p in spec.split("+"):
            w = p.split(",")
            put(w[0], *map(float, w[1:]), plants=pl, near=[Vector(c[0]) for c in C])
        if human:
            h = S.load(os.path.join(S.ROOT, "Data", "People", "islander_oldman_LOD1.glb"))
            for o in h:
                if not o.parent:
                    o.location = tuple(map(float, os.environ.get("HUMAN", "0,-3,0").split(",")))
        sea() if ground == "sea" else S.ground(ground)
        nm = spec.split(",")[0].split("+")[0]
        for l in light.split(","):
            S.world(l, None if turn is None else float(turn))
            for i, c in enumerate(C):
                cam(c[0], c[1], c[2][0])
                S.render(f"{out}/{nm}{tag}_{l}_{i}.png")


if __name__ == "__main__":
    main()
