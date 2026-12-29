"""One vowel marker in several shapes: the same words, one row per page of corpus_viewer.py, large and at reading size.
usage: [WORDS="ku pul ..."] marker_sheet.py out.png "label|page.html" ..."""
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

SS, W, X0 = 3, 1500, 215
WORDS = os.environ.get("WORDS", "tu ti to te ku pul su un mu hu yu bur dur flura grupo multi sputnik").split()
font = lambda s, b="": ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf", s * SS)
img = Image.new("L", (W * SS, 2400 * SS), 255)
dr = ImageDraw.Draw(img)


def word(D, w, x, y, h):
    k, r = h * SS / 1000, D["V"]["flat_small"]["w"][w]
    for g, gx in zip(r[:-1:2], r[1:-1:2]):
        for m in re.finditer(r"M(-?\d+) (-?\d+)([la])([^z]*)z", "".join(D["paths"][i] for i in D["glyphs"][g])):
            a, b, X = int(m[1]), int(m[2]), x * SS + gx * k
            if m[3] == "a":
                q = int(m[4].split()[0])
                dr.ellipse((X + a * k, y * SS + (b - q) * k, X + (a + 2 * q) * k, y * SS + (b + q) * k), fill=0)
            else:
                v, P = [int(n) for n in re.findall(r"-?\d+", m[4])], [(a, b)]
                for p, n in zip(v[::2], v[1::2]):
                    P.append((P[-1][0] + p, P[-1][1] + n))
                dr.polygon([(X + p * k, y * SS + n * k) for p, n in P], fill=0)
    return r[-1] / 1000 * h


rows = []
for spec in sys.argv[2:]:
    label, page = spec.split("|")
    s = open(page, encoding="utf8").read()
    rows.append((label, json.JSONDecoder().raw_decode(s[s.index("const D = ") + 10:])[0]))
WORDS = [w for w in WORDS if all(w in D["V"]["flat_small"]["w"] for _, D in rows)]
xs, x = [], X0
for w in WORDS:
    xs.append(x)
    x += max(max(D["V"]["flat_small"]["w"][w][-1] for _, D in rows) * .032, len(w) * 10) + 26
for w, x in zip(WORDS, xs):
    dr.text((x * SS, 12 * SS), w, fill=0, font=font(15, "-Bold"))
y = 58
for label, D in rows:
    dr.text((15 * SS, (y + 6) * SS), label, fill=0, font=font(14))
    for w, x in zip(WORDS, xs):
        word(D, w, x, y, 32)
    x = X0
    for w in WORDS * 2:
        x += word(D, w, x, y + 50, 11) + 9
    y += 92
img.crop((0, 0, W * SS, int(y) * SS)).resize((W * 2, int(y) * 2), Image.LANCZOS).save(sys.argv[1])
print("wrote", sys.argv[1], WORDS)
