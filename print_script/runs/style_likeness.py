"""How alike the onsets are as drawn at 9 and 11 px in each finish, and how much of the ink stays dark (thin strokes turn grey).
usage: style_likeness.py dump.json ..."""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import typography as T          # noqa: E402

for path in sys.argv[1:]:
    d = json.load(open(path))
    on = d["onsets"]
    codas = [(g["marks"][0][0], g["lines"]) for g in d["glyphs"] if not g["onset"]]
    for h in (9, 11):
        def pic(ls):
            o = []
            for s in (-1 / 3, 0, 1 / 3):
                im = Image.new("L", (2 * h * 12, int(2.4 * h) * 12), 255)
                T.paint(im, ls, (.4 * h + s) * 12, .8 * h * 12, h * 12, d.get("ends") == "soft")
                o.append(255 - np.asarray(im.resize((2 * h, int(2.4 * h)), Image.BOX), float).ravel())
            return o
        P = [(o["onset"], pic(o["lines"])) for o in on] + [("-" + c, pic(l)) for c, l in codas]
        M = sorted(((max(float(np.corrcoef(p[1], x)[0, 1]) for x in q), f"{a}/{b}") for i, (a, p) in enumerate(P) for b, q in P[:i]
                    if (a[0] == "-") == (b[0] == "-")), reverse=True)
        L = [m for m in M if "-" not in m[1]]
        ink = np.concatenate([p[1] for _, p in P])
        print(f"{os.path.basename(path):14} {h:2} px: mean {np.mean([m for m, _ in L]):.3f}; closest " + ", ".join(f"{n} {v:.2f}" for v, n in L[:4])
              + "; finals " + ", ".join(f"{n} {v:.2f}" for v, n in [m for m in M if "-" in m[1]][:2]) + f"; ink in dark pixels {ink[ink > 128].sum() / ink.sum():.0%}")
