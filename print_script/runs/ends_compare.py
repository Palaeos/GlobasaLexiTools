"""Letters, signs and words close up in several finishes. usage: ends_compare.py picture.png "Label=dump.json" ..."""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import typography as T          # noqa: E402

out, sets = os.path.abspath(sys.argv[1]), [a.split("=", 1) for a in sys.argv[2:]]
K, W, ROW = 3, 1500, 400
im = Image.new("L", (W * K, ROW * len(sets) * K), 255)
dr = ImageDraw.Draw(im)
font = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", s * K)
for r, (lab, path) in enumerate(sets):
    d = json.load(open(path))
    put = lambda ls, x, y, h: T.paint(im, ls, x * K, y * K, h * K, d.get("ends") == "soft")
    y = r * ROW
    dr.text((20 * K, (y + 10) * K), lab, font=font(20), fill=70)
    x = 26
    for c in "∅tsmdklnfbhprygjxcwvz":
        o = next(o for o in d["onsets"] if o["onset"] == c)
        put(o["lines"], x, y + 58, 66)
        x += o["adv"] * 66 + 26
    words = {t["word"]: t["glyphs"] for b in d["blocks"] for t in b["tokens"] if t["glyphs"]}
    for h, yy, ws in ((56, y + 200, "rubahe belo bruno syahe dutaluji safe daypetra"), (18, y + 312, " ".join(list(words)[:42])), (11, y + 360, " ".join(list(words)[:66]))):
        x = 26
        for w in ws.split():
            L = sum(g["adv"] + d["gap"] for g in words.get(w, [])) * h
            if x + L > W - 10:
                break
            for g in words.get(w, []):
                put(g["lines"], x, yy, h)
                x += (g["adv"] + d["gap"]) * h
            x += d["space"] * h
im.resize((W, ROW * len(sets)), Image.LANCZOS).save(out)
