"""Candidates side by side: every vowel sign on a few letters, all onsets, and the same sentences at a large and a small size.
Reads pages of corpus_viewer.py (flat, small weight). usage: compare_sheet.py out.png "label=page.html" ..."""
import json
import math
import re
import sys

from PIL import Image, ImageDraw, ImageFont

SS, W = 4, 1500
TEXT = None
font = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", s * SS)
WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
img = Image.new("L", (W * SS, 6000 * SS), 255)
dr = ImageDraw.Draw(img)


def draw(D, g, x, y, h):
    k = h * SS / 1000
    for m in re.finditer(r"M(-?\d+) (-?\d+)([la])([^z]*)z", "".join(D["paths"][i] for i in D["glyphs"][g])):
        a, b = int(m[1]), int(m[2])
        if m[3] == "a":
            r = int(m[4].split()[0])
            dr.ellipse((x * SS + a * k, y * SS + (b - r) * k, x * SS + (a + 2 * r) * k, y * SS + (b + r) * k), fill=0)
        else:
            v, P = [int(q) for q in re.findall(r"-?\d+", m[4])], [(a, b)]
            for p, q in zip(v[::2], v[1::2]):
                P.append((P[-1][0] + p, P[-1][1] + q))
            dr.polygon([(x * SS + p * k, y * SS + q * k) for p, q in P], fill=0)


def text(D, s, y, h, wrap=True):
    V, x, sp = D["V"]["flat_small"], 20, D["space"] / 1000 * h
    for tok in s.split():
        parts = [(V["w"][w.lower()], None) for w in WORD.findall(tok) if w.lower() in V["w"]]
        pre, post = re.match(r"^(\W*)", tok)[1], re.search(r"(\W*)$", tok)[1]
        width = sum(r[-1] for r, _ in parts) / 1000 * h
        if x + width > W - 20 and wrap:
            x, y = 20, y + 2.05 * h
        for c in pre if parts else "":
            if c in V["p"]:
                draw(D, V["p"][c][0], x, y, h); x += (V["p"][c][1] / 1000 + .05) * h + D["gap"] / 1000 * h
        for r, _ in parts:
            for g, gx in zip(r[:-1:2], r[1:-1:2]):
                draw(D, g, x + gx / 1000 * h, y, h)
            x += r[-1] / 1000 * h
        for c in post if parts else tok:
            if c in V["p"]:
                x += D["gap"] / 1000 * h; draw(D, V["p"][c][0], x, y, h); x += (V["p"][c][1] / 1000 + .05) * h
        x += sp
    return y + 2.05 * h


y = 20
for spec in sys.argv[2:]:
    label, page = spec.split("=", 1)
    s = open(page, encoding="utf8").read()
    D, _ = json.JSONDecoder().raw_decode(s[s.index("const D = ") + 10:])
    have = D["V"]["flat_small"]["w"]
    if TEXT is None:
        TEXT = " ".join(g for t in D["texts"] if "anege" in t["name"] for g, _ in t["units"][3:9])
        TEXT = re.sub(r"[\x02\x03]", "", TEXT)
        singles = [w for w in ("ti si mi hi fi li ni bi di ki te se me fe le ne be de ke to so mo ho no do ko lo tu su mu hu fu ku du ta sa ma ha na da ka la "
                               "am in el fem kom lil dur cel pul or fron bon denloka imi exki truki syen kwanti").split() if w in have]
    dr.text((20 * SS, y * SS), label, fill=0, font=font(15))
    y = text(D, " ".join(singles), y + 48, 24)
    y = text(D, TEXT, y + 6, 15)
    y = text(D, TEXT, y + 4, 9) + 14
    dr.line((0, y * SS, W * SS, y * SS), fill=170, width=SS)
    y += 12
img.crop((0, 0, W * SS, int(y) * SS)).resize((W * 2, int(y) * 2), Image.LANCZOS).save(sys.argv[1])
print("wrote", sys.argv[1])
