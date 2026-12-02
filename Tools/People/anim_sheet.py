"""
Composes the clip preview strips that retarget.py renders (system python: numpy, Pillow, matplotlib).

    anim_sheet.py <tiles.npy> <meta.json> <out.png>              # clip strip: side + 3/4 rows, foot graph, QA
    anim_sheet.py --overview <tiles.npy> <meta.json> <out.png>   # raw-take overview grid with time labels
"""
import io
import json
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def font(sz):
    for p in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()


def overview(tiles_npy, meta_json, out):
    t = np.load(tiles_npy)
    meta = json.load(open(meta_json))
    n, h, w, _ = t.shape
    cols = min(n, 12)
    rows = (n + cols - 1) // cols
    img = Image.new("RGB", (cols * w, rows * h + 30), (240, 240, 240))
    d = ImageDraw.Draw(img)
    d.text((8, 6), meta["title"], fill=(0, 0, 0), font=font(18))
    for i in range(n):
        r, c = divmod(i, cols)
        img.paste(Image.fromarray(t[i]), (c * w, 30 + r * h))
        d.text((c * w + 6, 30 + r * h + 4), f"{meta['times'][i]:.1f}s", fill=(0, 0, 0), font=font(16))
    img.save(out)


def strip(tiles_npy, meta_json, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sheet = np.load(tiles_npy)
    meta = json.load(open(meta_json))
    H, W, _ = sheet.shape
    n = len(meta["tiles"])
    tw = W // n
    img = Image.fromarray(sheet)
    d = ImageDraw.Draw(img)
    f = font(15)
    for i, t in enumerate(meta["tiles"]):
        x = i * tw
        d.text((x + 6, 4), f"f{t['frame']}  {t['t']:.2f}s", fill=(0, 0, 0), font=f)
        for k, side, col in ((0, "cl", (40, 90, 240)), (1, "cr", (240, 60, 40))):
            if t[side]:
                d.rectangle([x + 6 + k * 18, 24, x + 20 + k * 18, 36], fill=col)
        d.line([(x, 0), (x, H)], fill=(150, 150, 150), width=1)
    # graph: foot heights + contacts
    g = meta["graph"]
    fig, ax = plt.subplots(figsize=(W / 100, 2.2), dpi=100)
    nfr = len(g["l"]["heel"])
    tt = np.arange(nfr) / 30.0
    for s, c in (("l", "#2a5af0"), ("r", "#f03c28")):
        ax.plot(tt, np.array(g[s]["ball"]) * 100, color=c, lw=1.6, label=f"{s} ball")
        ax.plot(tt, np.array(g[s]["heel"]) * 100, color=c, lw=1.0, ls="--", label=f"{s} heel")
        con = np.array(g[s]["contact"], bool)
        y0 = -3 if s == "l" else -5
        for i in range(nfr):
            if con[i]:
                ax.plot([tt[i], tt[i] + 1 / 30], [y0, y0], color=c, lw=4, solid_capstyle="butt")
    for t in meta["tiles"]:
        ax.axvline(t["t"], color="#aaa", lw=0.6)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlim(0, max(tt[-1], 1 / 30))
    ax.set_ylim(-6, 30)
    ax.set_ylabel("cm above floor")
    ax.legend(loc="upper right", ncol=4, fontsize=7)
    ax.grid(alpha=0.25)
    fig.tight_layout(pad=0.3)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    gimg = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    gimg = gimg.resize((W, int(gimg.height * W / gimg.width)))
    m = meta["metrics"]
    lines = [meta["title"]]

    def fmt(v, nd=1):
        if v is None:
            return "-"
        if isinstance(v, dict):
            return "/".join(fmt(v[k], nd) for k in ("l", "r") if k in v)
        return f"{v:.{nd}f}"
    lines.append(f"plant slide p95 cm/s L/R {fmt(m['plant_slide_cm_s'])}   penetration cm {fmt(m['penetration_cm'], 2)}   "
                 f"contact float cm {fmt(m['contact_float_cm'], 2)}   knee max ext {fmt(m['knee_max_extension'], 3)}   "
                 f"knee max accel deg/s2 {fmt(m['knee_max_accel_deg_s2'], 0)}   knee 2nd diff cm {fmt(m.get('knee_pos_2nd_diff_cm'), 1)}")
    lines.append(f"seam pos cm {fmt(m.get('seam_pos_cm'), 2)}   seam accel ratio {fmt(m.get('seam_accel_ratio'), 2)}   "
                 f"loop match {fmt(m.get('loop_match'), 3)}   pelvis drop cm {fmt(m.get('pelvis_drop_max_cm'), 1)}   "
                 f"FBX round-trip mm {fmt(m.get('fbx_roundtrip_err_mm'), 2)}   scale {fmt(m.get('scale_to_target'), 3)}   "
                 f"body in floor cm {fmt(m.get('body_penetration_cm'), 1)} (lift {fmt(m.get('body_lift_max_cm'), 1)})")
    th = 26 * len(lines) + 8
    out_img = Image.new("RGB", (W, th + H + gimg.height), (250, 250, 250))
    dd = ImageDraw.Draw(out_img)
    for i, ln in enumerate(lines):
        dd.text((8, 6 + 26 * i), ln, fill=(0, 0, 0), font=font(18 if i == 0 else 15))
    out_img.paste(img, (0, th))
    out_img.paste(gimg, (0, th + H))
    out_img.save(out)


if __name__ == "__main__":
    if sys.argv[1] == "--overview":
        overview(*sys.argv[2:5])
    else:
        strip(*sys.argv[1:4])
