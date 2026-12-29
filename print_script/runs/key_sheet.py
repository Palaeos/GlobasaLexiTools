"""Key of one or more letter sets: every sound under its letter (shaded = changed against the first set), vowel signs, middle and final
consonants, and whole words with their Latin spelling, drawn by corpus_viewer.py pages.
usage: key_sheet.py out.png "label|out/tejameskri_v3_qap_TAG.json|page.html" ..."""
import json
import re
import sys

from PIL import Image, ImageDraw, ImageFont

SS, W, PEN = 3, 1500, .115
font = lambda s, b="": ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf", s * SS)
img = Image.new("L", (W * SS, 3000 * SS), 255)
dr = ImageDraw.Draw(img)
SOUND = {"∅": "no consonant", "c": "c (ch)", "x": "x (sh)", "j": "j (dge)"}
ORDER = "∅ptkbdgfsxhcjvzmnlrwy"


def strokes(lines, x, y, h, w):
    p = PEN * h * SS
    for l in lines:
        q = [((x + a * w * h) * SS, (y + b * h) * SS) for a, b in l]
        dr.line(q, fill=0, width=round(p), joint="curve")
        for a, b in q:
            dr.ellipse((a - p / 2, b - p / 2, a + p / 2, b + p / 2), fill=0)


def glyphs(D, word, x, y, h):
    """A word as the viewer sets it; returns its width."""
    k = h * SS / 1000
    r = D["V"]["flat_small"]["w"][word]
    for g, gx in zip(r[:-1:2], r[1:-1:2]):
        for m in re.finditer(r"M(-?\d+) (-?\d+)([la])([^z]*)z", "".join(D["paths"][i] for i in D["glyphs"][g])):
            a, b, X, Y = int(m[1]), int(m[2]), (x + gx / 1000 * h) * SS, y * SS
            if m[3] == "a":
                q = int(m[4].split()[0])
                dr.ellipse((X + a * k, Y + (b - q) * k, X + (a + 2 * q) * k, Y + (b + q) * k), fill=0)
            else:
                v, P = [int(n) for n in re.findall(r"-?\d+", m[4])], [(a, b)]
                for p, n in zip(v[::2], v[1::2]):
                    P.append((P[-1][0] + p, P[-1][1] + n))
                dr.polygon([(X + p * k, Y + n * k) for p, n in P], fill=0)
    return r[-1] / 1000 * h


mid = lambda s, x, y, f: dr.text((x * SS, y * SS), s, fill=0, font=f, anchor="mt")
sets = []
for spec in sys.argv[2:]:
    label, js, page = spec.split("|")
    s = open(page, encoding="utf8").read()
    sets.append((label, json.load(open(js, encoding="utf8")), json.JSONDecoder().raw_decode(s[s.index("const D = ") + 10:])[0]))
have = set.intersection(*(set(D["V"]["flat_small"]["w"]) for _, _, D in sets))
first, y = sets[0][1], 16
X0, H = 150, 40
dr.text((20 * SS, y * SS), "Consonants (shaded = differs from the first row)", fill=0, font=font(17, "-Bold"))
y += 34
step = (W - X0 - 20) / len(ORDER)
for i, c in enumerate(ORDER):
    s = SOUND.get(c, c)
    if c == "∅":
        mid("none", X0 + step * (i + .5), y, font(14))
    else:
        mid(s.split()[0], X0 + step * (i + .5), y, font(18, "-Bold"))
        if " " in s:
            mid(s.split()[1], X0 + step * (i + .5), y + 21, font(12))
y += 42
for label, d, _ in sets:
    dr.text((20 * SS, (y + 12) * SS), label, fill=0, font=font(14))
    for i, c in enumerate(ORDER):
        w, cx = d["widths"][c] * .75, X0 + step * (i + .5)
        if d["assignment"][c].rstrip("~") != first["assignment"][c].rstrip("~"):
            dr.rectangle(((cx - step / 2 + 3) * SS, (y - 7) * SS, (cx + step / 2 - 3) * SS, (y + H + 7) * SS), fill=222)
        strokes(d["lines"][c], cx - w * H / 2, y, H, w)
    y += H + 22
WORDS = [("Vowels (a has no marker)", "ta te ti to tu na no da de in un ki ku".split()),
         ("Middle consonants r, l, y, w (small, after the first letter)", "treme grupo bla flura byen dyer kwas swini".split()),
         ("Final consonants n (a short upright stroke), m, l, r, s", "in bon am kom el pul or dur bus gras".split()),
         ("Other finals (full letter, bar above = no vowel) and longer words", "bax sputnik day texto globasa denloka insan lexi doste".split())]
for title, ws in WORDS:
    ws = [w for w in ws if w in have]
    y += 8
    dr.text((20 * SS, y * SS), title, fill=0, font=font(17, "-Bold"))
    y += 46
    xs, x = [], X0
    for w in ws:
        xs.append(x)
        x += max(max(D["V"]["flat_small"]["w"][w][-1] / 1000 * 32 for _, _, D in sets), len(w) * 11) + 34
    for label, _, D in sets:
        dr.text((20 * SS, (y + 8) * SS), label, fill=0, font=font(14))
        for w, x in zip(ws, xs):
            glyphs(D, w, x, y, 32)
        y += 62
    y -= 18
    for w, x in zip(ws, xs):
        dr.text((x * SS, y * SS), w, fill=0, font=font(16))
    y += 30
img.crop((0, 0, W * SS, int(y + 10) * SS)).resize((W * 2, int(y + 10) * 2), Image.LANCZOS).save(sys.argv[1])
print("wrote", sys.argv[1], "missing words:", [w for _, ws in WORDS for w in ws if w not in have])
