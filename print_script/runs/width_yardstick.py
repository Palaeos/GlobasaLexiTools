"""Width of the print script's onsets against the average Latin letter (user, 2026-12-28: "The yardstick is the average Latin letter"), each script at
its smallest comfortable size (compactness.json). Latin mean = ink width weighted by how often each letter occurs in the Globasa corpus.
Onset ink = drawn stroke centre lines + one pen width (PEN letter heights). Script tier, 2 s. Usage: runs/width_yardstick.py [qap_tag ...]"""
import json
import os
import re
import sys
from collections import Counter

from PIL import ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out")
PEN = .115                                         # pen, letter heights (as typography.py)
FONTS = {"DejaVu Sans": "dejavu/DejaVuSans.ttf", "Noto Sans": "noto/NotoSans-Regular.ttf", "Arial": "liberation/LiberationSans-Regular.ttf",
         "Carlito": "crosextra/Carlito-Regular.ttf", "Georgia": "msttcorefonts/Georgia.ttf", "Noto Serif": "noto/NotoSerif-Regular.ttf",
         "Times New Roman": "liberation/LiberationSerif-Regular.ttf"}
comp = json.load(open(f"{OUT}/compactness.json"))
page = open(f"{OUT}/corpus_viewer.html", encoding="utf8").read()
D, _ = json.JSONDecoder().raw_decode(page[page.index("const D = ") + 10:])
letters = Counter(c for t in D["texts"] for g, _ in t["units"] for c in re.sub(r"[^a-z]", "", g.lower()))
total = sum(letters.values())
means = []
for r in comp["latin"]:
    if r["caps"]:
        continue
    f = ImageFont.truetype("/usr/share/fonts/truetype/" + FONTS[r["family"]], 1000)
    # the drawn mask, not f.getbbox: that one returns the advance (it made i as wide as its spacing, 2026-12-29)
    ink = {c: (lambda b: b[2] - b[0])(f.getmask(c).getbbox()) / 1000 * r["px"] for c in letters}
    mean = sum(n * ink[c] for c, n in letters.items()) / total
    advance = sum(n * f.getlength(c) for c, n in letters.items()) / total / 1000 * r["px"]
    means.append(mean)
    print(f"{r['family']:16} {r['px']:5.2f} px/em: mean ink {mean:.2f} px, mean advance {advance:.2f}; " + " ".join(f"{c} {ink[c]:.1f}" for c in "iltrnoaem"))
yard = sum(means) / len(means)
H = comp["script"]["px"]
print(f"yardstick {yard:.2f} px (range {min(means):.2f}-{max(means):.2f}) = {yard / H:.3f} letter heights at {H} px")
for tag in sys.argv[1:] or ["_n50xyC1_c"]:
    q = json.load(open(f"{OUT}/tejameskri_v3_qap{tag}.json"))
    w = {}
    for c, lines in q["lines"].items():
        xs = [p[0] for l in lines for p in l]
        w[c] = ((max(xs) - min(xs)) * q["widths"][c] * .75 + PEN) * H
    print(tag, "onset ink px:", " ".join(f"{c} {v:.1f}" for c, v in sorted(w.items(), key=lambda x: x[1])),
          "| below the yardstick:", " ".join(c for c, v in w.items() if v < yard))
