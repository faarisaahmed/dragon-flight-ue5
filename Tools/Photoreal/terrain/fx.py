"""One formula, two ways to work it out: as Cycles nodes (review pictures) or as numpy arrays (relief of the ground, plant colours, checks).

    c = Nodes(t, bpy) | Arrays()          c.X(value) wraps; + - * / work; c.ramp (smoothstep), c.mix, c.tex ... below. Scalars and colours mix freely."""
import os

import numpy as np

_IMG = {}
WINDOW = {}        # path -> (image, u0, v0, width, height): a full-size piece of a big map round the camera, for the nodes (view.sharp)


def load(path):
    """an image as it is stored, top row first; inside Blender through Blender, whose Python has no PIL"""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        a = np.asarray(Image.open(path))
        return a.astype(np.uint16) if a.dtype == np.int32 else a
    except ImportError:
        import bpy
        im = bpy.data.images.load(path, check_existing=False); im.colorspace_settings.name = "Non-Color"; im.alpha_mode = "CHANNEL_PACKED"
        w, h = im.size; a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4)[::-1]
        deep = im.is_float or im.depth >= 48 or path.endswith("_disp.png"); bpy.data.images.remove(im)
        k = 65535 if deep else 255
        return np.ascontiguousarray((a[..., :1] if path.endswith("_disp.png") else a) * k + .5).astype(np.uint16 if deep else np.uint8)


class X:
    __slots__ = ("c", "v", "vec")

    def __init__(s, c, v, vec=False):
        s.c, s.v, s.vec = c, v, vec

    def __add__(a, b): return a.c.op("ADD", a, b)
    def __radd__(a, b): return a.c.op("ADD", b, a)
    def __sub__(a, b): return a.c.op("SUBTRACT", a, b)
    def __rsub__(a, b): return a.c.op("SUBTRACT", b, a)
    def __mul__(a, b): return a.c.op("MULTIPLY", a, b)
    def __rmul__(a, b): return a.c.op("MULTIPLY", b, a)
    def __truediv__(a, b): return a.c.op("DIVIDE", a, b)
    def __neg__(a): return a.c.op("SUBTRACT", 0.0, a)
    def __rtruediv__(a, b): return a.c.op("DIVIDE", b, a)


class Common:
    def max(s, a, b): return s.op("MAXIMUM", a, b)
    def min(s, a, b): return s.op("MINIMUM", a, b)
    def pow(s, a, b): return s.op("POWER", a, b)
    def abs(s, a): return s.one("ABSOLUTE", a)
    def sqrt(s, a): return s.one("SQRT", a)
    def floor(s, a): return s.one("FLOOR", a)
    def frac(s, a): return s.one("FRACT", a)
    def sat(s, a): return s.max(s.min(a, 1.0), 0.0)
    def lum(s, a): return s.dot(a, (.21, .72, .07))


class Arrays(Common):
    nodes = False

    def X(s, v, vec=False):
        return v if isinstance(v, X) else X(s, np.asarray(v, np.float32), vec or isinstance(v, tuple))

    def pair(s, a, b):
        a, b = s.X(a), s.X(b); vec = a.vec or b.vec
        f = lambda q: q.v if q.vec or not vec or q.v.ndim == 0 else q.v[..., None]  # noqa: E731
        return f(a), f(b), vec

    def op(s, k, a, b):
        p, q, vec = s.pair(a, b)
        f = dict(ADD=np.add, SUBTRACT=np.subtract, MULTIPLY=np.multiply, DIVIDE=np.divide, MAXIMUM=np.maximum, MINIMUM=np.minimum, POWER=np.power)[k]
        return X(s, f(p, q), vec)

    def one(s, k, a):
        a = s.X(a)
        return X(s, dict(ABSOLUTE=np.abs, SQRT=np.sqrt, FLOOR=np.floor, FRACT=lambda q: q - np.floor(q))[k](a.v), a.vec)

    def dot(s, a, b): return X(s, s.X(a).v @ np.array(b, np.float32))

    def ramp(s, v, lo, hi):
        t = np.clip((s.X(v).v - lo) / (hi - lo), 0, 1); return X(s, t * t * (3 - 2 * t))

    def mix(s, f, a, b):
        return s.X(a) + (s.X(b) - s.X(a)) * s.X(f)

    def tex(s, path, u, v, srgb=False, clamp=False):
        """-> (colour, r, g, b, a); repeats, bilinear; v upwards as in Blender"""
        if path not in _IMG:
            a = load(path)
            _IMG[path] = a[..., None] if a.ndim == 2 else a
        a = _IMG[path]; h, w, n = a.shape; k = 65535. if a.dtype == np.uint16 else 255.
        U, V = np.broadcast_arrays(s.X(u).v, s.X(v).v)
        i, j = U.astype(np.float64) * w - .5, (1 - V.astype(np.float64)) * h - .5
        i0, j0 = np.floor(i).astype(np.int64), np.floor(j).astype(np.int64); fi, fj = (i - i0).astype(np.float32)[..., None], (j - j0).astype(np.float32)[..., None]
        ix = (lambda q, m: np.clip(q, 0, m - 1)) if clamp else (lambda q, m: q % m)

        def at(dj, di):
            q = a[ix(j0 + dj, h), ix(i0 + di, w)].astype(np.float32) / k
            return np.where(q <= .04045, q / 12.92, ((q + .055) / 1.055) ** 2.4) if srgb else q
        o = (at(0, 0) * (1 - fi) + at(0, 1) * fi) * (1 - fj) + (at(1, 0) * (1 - fi) + at(1, 1) * fi) * fj
        col = o[..., :3] if n >= 3 else np.repeat(o[..., :1], 3, -1)
        return (X(s, col, True), *(X(s, col[..., q]) for q in range(3)), X(s, o[..., 3] if n > 3 else np.ones(U.shape, np.float32)))

    def col(s, x, y, z): return X(s, np.stack(np.broadcast_arrays(s.X(x).v, s.X(y).v, s.X(z).v), -1), True)


class Lazy(tuple):
    pass


class Nodes(Common):
    nodes = True

    def __init__(s, t, bpy):
        s.t, s.bpy = t, bpy

    def X(s, v, vec=False):
        return v if isinstance(v, X) else X(s, v, vec or isinstance(v, tuple))

    def put(s, sock, q):
        q = s.X(q)
        if isinstance(q.v, (int, float)):
            if sock.type == "VECTOR":
                sock.default_value = (q.v,) * 3
            elif sock.type == "RGBA":
                sock.default_value = (q.v, q.v, q.v, 1)
            else:
                sock.default_value = q.v
        elif isinstance(q.v, tuple):
            sock.default_value = q.v if sock.type == "VECTOR" else (*q.v, 1)
        else:
            s.t.link(q.v, sock)

    def op(s, k, a, b):
        a, b = s.X(a), s.X(b); num = lambda q: isinstance(q.v, (int, float))  # noqa: E731
        if num(a) and num(b):
            return X(s, dict(ADD=lambda: a.v + b.v, SUBTRACT=lambda: a.v - b.v, MULTIPLY=lambda: a.v * b.v, DIVIDE=lambda: a.v / b.v, MAXIMUM=lambda: max(a.v, b.v), MINIMUM=lambda: min(a.v, b.v), POWER=lambda: a.v ** b.v)[k]())
        if a.vec or b.vec:
            o = s.t.new("ShaderNodeVectorMath", operation=k); s.put(o.inputs[0], a); s.put(o.inputs[1], b)
            return X(s, o.outputs[0], True)
        o = s.t.new("ShaderNodeMath", operation=k); s.put(o.inputs[0], a); s.put(o.inputs[1], b)
        return X(s, o.outputs[0])

    def one(s, k, a):
        o = s.t.new("ShaderNodeMath", operation=k); s.put(o.inputs[0], a); return X(s, o.outputs[0])

    def dot(s, a, b):
        o = s.t.new("ShaderNodeVectorMath", operation="DOT_PRODUCT"); s.put(o.inputs[0], a); s.put(o.inputs[1], b); return X(s, o.outputs["Value"])

    def ramp(s, v, lo, hi):
        o = s.t.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        if lo > hi:                                                              # falls: smoothstep in Blender wants its ends in order
            o.inputs["From Min"].default_value, o.inputs["From Max"].default_value, o.inputs["To Min"].default_value, o.inputs["To Max"].default_value = hi, lo, 1, 0
        else:
            o.inputs["From Min"].default_value, o.inputs["From Max"].default_value = lo, hi
        s.put(o.inputs["Value"], v); return X(s, o.outputs[0])

    def mix(s, f, a, b):
        a, b = s.X(a), s.X(b); vec = a.vec or b.vec
        o = s.t.new("ShaderNodeMix", data_type="RGBA" if vec else "FLOAT")
        I = [i for i in o.inputs if i.type == ("RGBA" if vec else "VALUE") and i.name in "AB"]
        s.put(o.inputs[0], f); s.put(I[0], a); s.put(I[1], b)
        return X(s, [q for q in o.outputs if q.type == ("RGBA" if vec else "VALUE")][0], vec)

    def tex(s, path, u, v, srgb=False, clamp=False):
        """a map with a WINDOW is read from that piece where it reaches: a texture limit of the render (TEX) would halve the coded distances of Lines_8192 away, and with them every stream and track"""
        if not isinstance(path, str) or path not in WINDOW:
            return s.pic(path, u, v, srgb, clamp)
        im, u0, v0, w, h = WINDOW[path]; u, v = s.X(u), s.X(v); p, q = (u - u0) / w, (v - v0) / h
        f = s.ramp(s.max(s.abs(p - .5), s.abs(q - .5)), .495, .485); far, near, got = s.pic(path, u, v, srgb, clamp), s.pic(im, p, q, srgb, True), {}

        class T:
            def __getitem__(_, k):
                if k not in got:
                    got[k] = s.mix(f, far[k], near[k])
                return got[k]
        return T()

    def pic(s, path, u, v, srgb=False, clamp=False):
        o = s.t.new("ShaderNodeTexImage"); o.image = s.bpy.data.images.load(path, check_existing=True) if isinstance(path, str) else path
        if not srgb:
            o.image.colorspace_settings.name = "Non-Color"
        o.image.alpha_mode = "CHANNEL_PACKED"
        if clamp:
            o.extension = "EXTEND"
        s.t.link(s.col(u, v, 0.0).v, o.inputs["Vector"])
        sp = []

        class T:
            def __getitem__(q, k):
                if k == 0:
                    return X(s, o.outputs["Color"], True)
                if k == 4:
                    return X(s, o.outputs["Alpha"])
                if not sp:
                    n = s.t.new("ShaderNodeSeparateColor"); s.t.link(o.outputs["Color"], n.inputs[0]); sp.append(n)
                return X(s, sp[0].outputs[k - 1])
        return T()

    def col(s, x, y, z):
        o = s.t.new("ShaderNodeCombineXYZ")
        for i, q in zip(o.inputs, (x, y, z)):
            s.put(i, q)
        return X(s, o.outputs[0], True)
