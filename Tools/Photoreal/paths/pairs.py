"""Before/after pictures, side by side with names.   python3 pairs.py out.jpg before.png after.png [before after ...] [--names a,b] [--h 540]"""
import argparse

from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("files", nargs="+"); ap.add_argument("--names", default="before,after"); ap.add_argument("--h", type=int, default=540); ap.add_argument("--cols", type=int, default=2); a = ap.parse_args()
names = a.names.split(","); W = a.h * 16 // 9; rows = -(-len(a.files) // a.cols); im = Image.new("RGB", (a.cols * (W + 6) - 6, rows * (a.h + 6) - 6), (18, 18, 18)); d = ImageDraw.Draw(im); f = ImageFont.load_default(a.h // 24)
for i, p in enumerate(a.files):
    q = Image.open(p).convert("RGB"); r = max(W / q.width, a.h / q.height); q = q.resize((round(q.width * r), round(q.height * r)), Image.LANCZOS); x, y = i % a.cols * (W + 6), i // a.cols * (a.h + 6); im.paste(q.crop(((q.width - W) // 2, (q.height - a.h) // 2, (q.width + W) // 2, (q.height + a.h) // 2)), (x, y)); n = names[i % len(names)]
    if n:
        d.rectangle((x, y, x + 12 + d.textlength(n, font=f), y + a.h // 16), fill=(0, 0, 0)); d.text((x + 6, y + a.h // 120), n, fill=(235, 235, 235), font=f)
im.save(a.out, quality=90)
