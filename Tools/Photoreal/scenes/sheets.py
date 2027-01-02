"""The two sheets of Data/Photoreal/_review/scenes: every scene beside a photograph, and before beside after.   python3 Tools/Photoreal/scenes/sheets.py [before_folder]"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

PR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "Data", "Photoreal"); R = os.path.join(PR, "_review", "scenes"); B = os.path.join(R, sys.argv[1] if len(sys.argv) > 1 else "before_cleanup")
PHOTO = {}                                                       # scene -> photograph under _refs, filled from sheets.json beside this file


def cell(f, w=900, h=506):
    im = Image.open(f).convert("RGB"); k = max(w / im.width, h / im.height); im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS); x, y = (im.width - w) // 2, (im.height - h) // 2; return im.crop((x, y, x + w, y + h))


def sheet(rows, out, heads):
    F = ImageFont.load_default(20); S = Image.new("RGB", (1808, 30 + len(rows) * 540), (18, 18, 18)); D = ImageDraw.Draw(S); [D.text((8 + 908 * i, 5), t, font=F, fill=(230, 230, 230)) for i, t in enumerate(heads)]
    for k, (name, a, b) in enumerate(rows):
        for i, f in enumerate((a, b)):
            if f and os.path.exists(f):
                S.paste(cell(f), (908 * i, 30 + k * 540))
        D.text((8, 30 + k * 540 + 509), name, font=F, fill=(200, 200, 200))
    S.save(os.path.join(R, out), quality=88)


import json  # noqa: E402

PHOTO = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheets.json"))); N = sorted(f[:-4] for f in os.listdir(R) if f.endswith(".png"))
sheet([(n, os.path.join(R, n + ".png"), os.path.join(PR, "_refs", PHOTO[n]) if n in PHOTO else None) for n in N], "scenes_beside_photographs.jpg", ("scene", "photograph"))
sheet([(n, os.path.join(B, n + ".png"), os.path.join(R, n + ".png")) for n in N], "before_after.jpg", (("before the cleanup" if B.endswith("before_cleanup") else "before: " + os.path.basename(B)), "after"))
