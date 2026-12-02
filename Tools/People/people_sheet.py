"""
Composes a character's preview tiles into one contact sheet (system python3 + PIL).

    python3 -I Tools/People/people_sheet.py <sheet.json>

sheet.json: {"out", "title", "stats", "rows": [[tile.png, ...], ...], "row_labels": [...]}
Called by build_people.py after it renders the tiles.
"""
import json
import sys

from PIL import Image, ImageDraw, ImageFont


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            pass
    return ImageFont.load_default()


def main():
    spec = json.load(open(sys.argv[1]))
    rows = [[Image.open(p).convert("RGB") for p in r] for r in spec["rows"]]
    tw, th = rows[0][0].size
    ncol = max(len(r) for r in rows)
    head = 70
    lab = 26
    W = ncol * tw
    H = head + len(rows) * (th + lab)
    sheet = Image.new("RGB", (W, H), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    d.text((16, 10), spec["title"], fill=(235, 232, 225), font=font(30))
    d.text((16, 44), spec["stats"], fill=(170, 168, 160), font=font(18))
    y = head
    for i, r in enumerate(rows):
        d.text((12, y + 3), spec["row_labels"][i] if i < len(spec["row_labels"]) else "", fill=(200, 196, 186), font=font(18))
        y += lab
        for j, im in enumerate(r):
            sheet.paste(im, (j * tw, y))
        y += th
    sheet.save(spec["out"])
    print("sheet", spec["out"], sheet.size)


if __name__ == "__main__":
    main()
