#!/usr/bin/env python3
"""
Converts CMU Graphics Lab ASF/AMC motion capture to BVH (standard library only).

    python3 -I Tools/People/amc2bvh.py <subject.asf> <trial.amc> <out.bvh> [--fps 120]

The conversion is exact (no resampling, no filtering): every ASF bone becomes a BVH joint with
an identity rest orientation, offsets in centimetres, Y up (CMU's own axes). For a bone with
axis rotation C and per-frame dof rotation M (both Rz*Ry*Rx of the listed angles), the BVH local
rotation is C * M * C^-1; the root also carries the AMC translation. Units: ASF length unit
(1/0.45 inch) -> cm, i.e. x 5.644444.

This is the CMU database's documented convention (mocap.cs.cmu.edu FAQ / ASF-AMC spec) and the
one the reference parsers use (e.g. amc_parser.py: matrix = parent * C * M * C^-1).
"""
import argparse
import math
import sys

CM_PER_UNIT = (1.0 / 0.45) * 2.54  # ASF/AMC length unit in cm


# ---- tiny 3x3 matrix helpers --------------------------------------------------------------
def mmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mT(a):
    return [[a[j][i] for j in range(3)] for i in range(3)]


def rx(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[1, 0, 0], [0, c, -s], [0, s, c]]


def ry(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def rz(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def euler_xyz(x, y, z):
    """Static-axis XYZ: R = Rz * Ry * Rx (the ASF 'axis XYZ' and AMC dof convention)."""
    return mmul(rz(z), mmul(ry(y), rx(x)))


def to_zxy(m):
    """Decompose R = Rz * Rx * Ry (BVH channels 'Zrotation Xrotation Yrotation') -> degrees."""
    # R = Rz(z) Rx(x) Ry(y):  m[2][1] = sin x
    sx = max(-1.0, min(1.0, m[2][1]))
    x = math.asin(sx)
    if abs(sx) < 0.999999:
        z = math.atan2(-m[0][1], m[1][1])
        y = math.atan2(-m[2][0], m[2][2])
    else:  # gimbal lock
        z = math.atan2(m[1][0], m[0][0])
        y = 0.0
    return math.degrees(z), math.degrees(x), math.degrees(y)


# ---- ASF ----------------------------------------------------------------------------------
class Bone:
    def __init__(self, name):
        self.name = name
        self.direction = [0.0, 0.0, 0.0]
        self.length = 0.0
        self.axis = [0.0, 0.0, 0.0]
        self.dof = []
        self.children = []
        self.parent = None


def parse_asf(path):
    bones = {}
    root = Bone("root")
    bones["root"] = root
    section = None
    cur = None
    root_order = ["TX", "TY", "TZ", "RX", "RY", "RZ"]
    root_axis = "XYZ"
    with open(path, errors="replace") as f:
        lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith(":"):
            section = ln.split()[0][1:]
            if section == "root":
                pass
            i += 1
            continue
        tok = ln.split()
        if section == "root":
            if tok[0] == "order":
                root_order = [t.upper() for t in tok[1:]]
            elif tok[0] == "axis":
                root_axis = tok[1].upper()
            elif tok[0] == "orientation":
                root.axis = [float(v) for v in tok[1:4]]
        elif section == "bonedata":
            if tok[0] == "begin":
                cur = None
            elif tok[0] == "name":
                cur = Bone(tok[1])
                bones[cur.name] = cur
            elif tok[0] == "direction" and cur:
                cur.direction = [float(v) for v in tok[1:4]]
            elif tok[0] == "length" and cur:
                cur.length = float(tok[1])
            elif tok[0] == "axis" and cur:
                if tok[4].upper() != "XYZ":
                    raise ValueError(f"{path}: bone {cur.name} axis order {tok[4]} unsupported")
                cur.axis = [float(v) for v in tok[1:4]]
            elif tok[0] == "dof" and cur:
                cur.dof = [t.lower() for t in tok[1:]]
        elif section == "hierarchy":
            if tok[0] in ("begin", "end"):
                pass
            else:
                p = bones[tok[0]]
                for c in tok[1:]:
                    p.children.append(bones[c])
                    bones[c].parent = p
        i += 1
    if root_axis != "XYZ":
        raise ValueError(f"{path}: root axis {root_axis} unsupported")
    root.order = root_order
    return root, bones


# ---- AMC ----------------------------------------------------------------------------------
def parse_amc(path):
    frames = []
    cur = None
    with open(path, errors="replace") as f:
        for ln in f:
            ln = ln.strip()
            if not ln or ln.startswith("#") or ln.startswith(":"):
                continue
            tok = ln.split()
            if tok[0].isdigit() and len(tok) == 1:
                cur = {}
                frames.append(cur)
            elif cur is not None:
                cur[tok[0]] = [float(v) for v in tok[1:]]
    return frames


# ---- BVH writer ---------------------------------------------------------------------------
def convert(asf, amc, out, fps=120.0):
    root, bones = parse_asf(asf)
    frames = parse_amc(amc)
    order = []  # joints in BVH channel order (depth first)

    def offset_of(b):
        if b.parent is None:
            return [0.0, 0.0, 0.0]
        p = b.parent
        return [p.direction[k] * p.length * CM_PER_UNIT for k in range(3)]

    lines = ["HIERARCHY"]

    def write(b, depth):
        ind = "  " * depth
        order.append(b)
        o = offset_of(b)
        if b.parent is None:
            lines.append(f"ROOT {b.name}")
        else:
            lines.append(f"{ind}JOINT {b.name}")
        lines.append(ind + "{")
        lines.append(f"{ind}  OFFSET {o[0]:.6f} {o[1]:.6f} {o[2]:.6f}")
        if b.parent is None:
            lines.append(f"{ind}  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation")
        else:
            lines.append(f"{ind}  CHANNELS 3 Zrotation Xrotation Yrotation")
        if b.children:
            for c in b.children:
                write(c, depth + 1)
        else:
            e = [b.direction[k] * b.length * CM_PER_UNIT for k in range(3)]
            lines.append(f"{ind}  End Site")
            lines.append(ind + "  {")
            lines.append(f"{ind}    OFFSET {e[0]:.6f} {e[1]:.6f} {e[2]:.6f}")
            lines.append(ind + "  }")
        lines.append(ind + "}")

    write(root, 0)
    lines.append("MOTION")
    lines.append(f"Frames: {len(frames)}")
    lines.append(f"Frame Time: {1.0 / fps:.8f}")

    C = {b.name: euler_xyz(*b.axis) for b in order}
    Ci = {k: mT(v) for k, v in C.items()}
    for fr in frames:
        vals = []
        for b in order:
            if b.parent is None:
                d = dict(zip(root.order, fr.get("root", [0.0] * 6)))
                t = [d.get("TX", 0.0) * CM_PER_UNIT, d.get("TY", 0.0) * CM_PER_UNIT, d.get("TZ", 0.0) * CM_PER_UNIT]
                M = euler_xyz(d.get("RX", 0.0), d.get("RY", 0.0), d.get("RZ", 0.0))
                vals += t
            else:
                ang = {"rx": 0.0, "ry": 0.0, "rz": 0.0}
                if b.name in fr:
                    for k, v in zip(b.dof, fr[b.name]):
                        ang[k] = v
                M = euler_xyz(ang["rx"], ang["ry"], ang["rz"])
            L = mmul(C[b.name], mmul(M, Ci[b.name]))
            vals += list(to_zxy(L))
        lines.append(" ".join(f"{v:.5f}" for v in vals))
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    return len(frames), len(order)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("asf")
    ap.add_argument("amc")
    ap.add_argument("out")
    ap.add_argument("--fps", type=float, default=120.0)
    a = ap.parse_args()
    n, j = convert(a.asf, a.amc, a.out, a.fps)
    print(f"{a.out}: {n} frames, {j} joints @ {a.fps:g} fps")


if __name__ == "__main__":
    sys.exit(main())
