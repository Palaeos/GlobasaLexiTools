"""Fine tweaks of one letter, off the grid (user, 2026-12-29: "Could the y letter get microtweaks to be better looking?").
Per tweak: awkwardness counts (naturalness.py) and the closest other letters as the eye sees them at 7 and 9 px letter height: pixel images with
eye blur, best of small shifts, distance / ink; compared with the closest pairs elsewhere in the set.
usage: letter_tweaks.py out.png [y] [qap.json]   (writes the tweaks as out/tejameskri_v3_qap_n50x{NAME}_c.json if WRITE=NAME,NAME)"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, shift

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import naturalness as NAT   # noqa: E402

PEN, SS = .115, 16
L = sys.argv[2] if len(sys.argv) > 2 else "y"
D = json.load(open(sys.argv[3] if len(sys.argv) > 3 else f"{HERE}/out/tejameskri_v3_qap_n50x_c.json"))
# x 0..1 over the letter's width (share of .75), y 0 = top .. 1 = foot
TWEAKS = {   # name: (note, share, lines)
    "now": ("now", .5, [[(0, 0), (1, 0)], [(.5, 0), (0, 1)], [(1, 0), (0, .5)]]),
    "A": ("slash stops at the stem", .5, [[(0, 0), (1, 0)], [(.5, 0), (0, 1)], [(1, 0), (.33, .34)]]),
    "B": ("slash stops, meets lower", .5, [[(0, 0), (1, 0)], [(.5, 0), (.1, 1)], [(1, 0), (.28, .55)]]),
    "C": ("as B, a little wider", .6, [[(0, 0), (1, 0)], [(.42, 0), (.1, 1)], [(1, 0), (.25, .54)]]),
    "D": ("no right half of bar", .5, [[(0, 0), (.45, 0)], [(.45, 0), (.1, 1)], [(1, 0), (.28, .5)]]),
    "E": ("tilted bar, off the top", .5, [[(0, 0), (1, 0)], [(1, 0), (.2, 1)], [(1, .4), (.1, .62)]]),
    "F": ("upright stem, slash to stem", .5, [[(0, 0), (1, 0)], [(.4, 0), (.4, 1)], [(1, 0), (.4, .5)]]),
    "G": ("upright stem, low slash through", .5, [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)], [(1, .32), (0, .64)]]),
    "H": ("slanted stem, low slash through", .5, [[(0, 0), (1, 0)], [(.62, 0), (.3, 1)], [(1, .34), (0, .66)]]),
    # round 2, near C (chosen by the user), after the saccade scores: C +2.1%, B +1.3, E +2.8, G +4.3, control "now" +.3
    "C1": ("C, old width and lean", .5, [[(0, 0), (1, 0)], [(.5, 0), (0, 1)], [(1, 0), (.24, .52)]]),
    "C2": ("C1, slash runs just through", .5, [[(0, 0), (1, 0)], [(.5, 0), (0, 1)], [(1, 0), (0, .68)]]),
    "C3": ("C1, a touch wider", .55, [[(0, 0), (1, 0)], [(.45, 0), (0, 1)], [(1, 0), (.2, .55)]]),
}
if os.environ.get("ONLY"):
    TWEAKS = {k: TWEAKS[k] for k in os.environ["ONLY"].split(",")}
if L != "y":
    sys.exit("only y has tweaks so far")


def image(lines, share, px):
    """Grey image at px letter height, eye blur 1 px; canvas 1.6 x 1.6 letter heights, the letter's box centred."""
    n = int(1.6 * px * SS)
    im = Image.new("L", (n, n), 0)
    dr, k, w = ImageDraw.Draw(im), px * SS, share * .75
    p = PEN * k
    for l in lines:
        q = [(n / 2 + (x - .5) * w * k, n / 2 + (y - .5) * k) for x, y in l]
        dr.line(q, fill=255, width=round(p), joint="curve")
        for a, b in q:
            dr.ellipse((a - p / 2, b - p / 2, a + p / 2, b + p / 2), fill=255)
    a = gaussian_filter(np.asarray(im, float) / 255, SS)
    return a[SS // 2::SS // 2, SS // 2::SS // 2]


def dist(a, b):
    return min(np.linalg.norm(a - shift(b, (0, dx), order=1)) for dx in np.arange(-3, 3.1, .5)) / np.sqrt(np.linalg.norm(a) * np.linalg.norm(b))


others = {c: (D["lines"][c], D["widths"][c]) for c in D["lines"] if c != L}
res = {}
for px in (7, 9):
    im = {c: image(*v, px) for c, v in others.items()}
    if px == 7:
        pairs = sorted((dist(im[a], im[b]), a + b) for i, a in enumerate(im) for b in list(im)[i + 1:])
        print("closest pairs elsewhere, 7 px:", " ".join(f"{p} {v:.2f}" for v, p in pairs[:8]))
    for n, (note, share, ls) in TWEAKS.items():
        res[n, px] = sorted((dist(image(ls, share, px), v), c) for c, v in im.items())[:3]
ref = NAT.reference()
for n, (note, share, ls) in TWEAKS.items():
    m = NAT.measure_lines([[list(p) for p in l] for l in ls], share * .75)
    print(f"{n:4s}{note:34s}" + "  |  ".join(f"{px} px " + " ".join(f"{c} {v:.2f}" for v, c in res[n, px]) for px in (7, 9)), " looks", [round(float(x), 2) for x in NAT.costs(m, ref)])

# picture: big, then small sizes between neighbours
f = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", s * 2)
W, H = 60 + 150 * len(TWEAKS), 330
img = Image.new("L", (W * 2, H * 2), 255)
dr = ImageDraw.Draw(img)


def draw(ls, share, cx, y, h):
    p, w = PEN * h * 2, share * .75
    for l in ls:
        q = [((cx + (a - .5) * w * h) * 2, (y + b * h) * 2) for a, b in l]
        dr.line(q, fill=0, width=max(1, round(p)), joint="curve")
        for a, b in q:
            dr.ellipse((a - p / 2, b - p / 2, a + p / 2, b + p / 2), fill=0)


for i, (n, (note, share, ls)) in enumerate(TWEAKS.items()):
    cx = 30 + 150 * (i + .5)
    dr.text((cx * 2, 20), n, fill=0, font=f(16), anchor="mt")
    draw(ls, share, cx, 45, 100)
    for y, h in ((180, 32), (235, 18)):
        x = cx - 1.35 * h
        for c in "dy" + "ksx":
            v = (ls, share) if c == "y" else others[c]
            draw(*v, x + v[1] * .375 * h, y, h)
            x += (v[1] * .75 + .22) * h
    words = note.split()
    dr.text((cx * 2, 275 * 2), " ".join(words[:3]) + "\n" + " ".join(words[3:]), fill=0, font=f(10), anchor="ma", align="center")
img.save(sys.argv[1])
for n in filter(None, os.environ.get("WRITE", "").split(",")):
    d = json.loads(json.dumps(D))
    d["lines"][L], d["widths"][L] = [[list(p) for p in l] for l in TWEAKS[n][2]], TWEAKS[n][1]
    d["method"] += f"; {L} tweaked by hand: {n} ({TWEAKS[n][0]}), runs/letter_tweaks.py"
    p = f"{HERE}/out/tejameskri_v3_qap_n50x{L}{n}_c.json"
    assert not os.path.exists(p), p
    json.dump(d, open(p, "w"), indent=1, ensure_ascii=False)
    print("wrote", p)
