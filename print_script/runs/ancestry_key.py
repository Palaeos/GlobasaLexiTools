"""Key of a letter set against its Phoenician family (user, 2026-12-29: "Have key of the related Phonecian descended letters"): per sound the
letter, the closest straightened form of phoenician.py (what the search compares with) and the real letters of the family from fonts.
usage: ancestry_key.py out.png "label|code_assign.json|qap.json" ...   (first set = matched in full, others = letter and match)"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import phoenician as PH                        # noqa: E402

SS, H, ROW = 3, 34, 54
NOTO = "/usr/share/fonts/truetype/noto/NotoSans%s-Regular.ttf"
DJ = "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"
font = lambda s, p=DJ % "": ImageFont.truetype(p, s * SS)
# sound: Phoenician (names in the order seen: the font sets them right to left), Greek, Latin, Cyrillic, Hebrew, Arabic, Brahmi; "?" = descent unlikely or disputed
FAM = {"p": ("𐤐", "pe", "Π", "P", "П", "פ", "ف", "𑀧"), "t": ("𐤕", "taw", "Τ", "T", "Т", "ת", "ت", "𑀢"), "k": ("𐤊", "kaf", "Κ", "K", "К", "כ", "ك", "𑀓"),
       "b": ("𐤁", "bet", "Β", "B", "Б", "ב", "ب", "𑀩"), "d": ("𐤃", "dalet", "Δ", "D", "Д", "ד", "د", "𑀤"), "g": ("𐤂", "gimel", "Γ", "C G", "Г", "ג", "ج", "𑀕"),
       "f": ("𐤅𐤐", "pe, waw", "Ϝ", "F", "Ф?", "פ", "ف", "𑀨"), "s": ("𐤔", "shin", "Σ", "S", "С", "ש", "س", "𑀲"), "x": ("𐤔", "shin", "Σ", "S", "Ш", "ש", "ش", "𑀰"),
       "h": ("𐤇𐤄", "he, het", "Η Ε", "H E", "И Е", "חה", "ح ه", "𑀳"), "c": ("𐤑", "tsade", "Ϻ", "", "Ч?", "צץ", "ص", "𑀘"), "j": ("𐤂𐤉", "yod, gimel", "Γ Ι", "J", "Ж?", "גי", "ج", "𑀚"),
       "v": ("𐤅", "waw", "Υ", "V", "Ѵ", "ו", "و", "𑀯"), "z": ("𐤆", "zayin", "Ζ", "Z", "З", "ז", "ز", ""), "m": ("𐤌", "mem", "Μ", "M", "М", "מם", "م", "𑀫"),
       "n": ("𐤍", "nun", "Ν", "N", "Н", "נן", "ن", "𑀦"), "l": ("𐤋", "lamed", "Λ", "L", "Л", "ל", "ل", "𑀮"), "r": ("𐤓", "resh", "Ρ", "R", "Р", "ר", "ر", "𑀭"),
       "w": ("𐤅", "waw", "Υ", "W Y", "У", "ו", "و", "𑀯"), "y": ("𐤉", "yod", "Ι", "I J", "І", "י", "ي", "𑀬")}
HEAD = ["Phoenician", "", "Greek", "Latin", "Cyrillic", "Hebrew", "Arabic", "Brahmi"]
COLX = [700, 770, 880, 965, 1055, 1150, 1240, 1330]
FN = [NOTO % "Phoenician", None, DJ % "", DJ % "", DJ % "", NOTO % "Hebrew", NOTO % "Arabic", NOTO % "Brahmi"]
BR = {"P": "Phoenician", "G": "Greek / Latin / Cyrillic", "A": "Aramaic / Hebrew / Arabic", "B": "Brahmi"}
W = 1400
img = Image.new("L", (W * SS, (len(FAM) * ROW + 150) * SS), 255)
dr = ImageDraw.Draw(img)


def strokes(lines, cx, y, h, w, pen=.115):
    p = pen * h * SS
    for l in lines:
        q = [((cx + (a - .5) * w * h) * SS, (y + b * h) * SS) for a, b in l]
        dr.line(q, fill=0, width=round(p))
        for a, b in q:
            dr.ellipse((a - p / 2, b - p / 2, a + p / 2, b + p / 2), fill=0)


def put(s, x, y, f, anchor="mm", fill=0):
    dr.text((x * SS, y * SS), s, fill=fill, font=f, anchor=anchor)


sets = []
for spec in sys.argv[2:]:
    label, ca, qap = spec.split("|")
    L = json.load(open(ca, encoding="utf8"))["results"][0]["letters"]
    codes = [L[c] for c in FAM]
    D, nm = PH.distance(codes, list(FAM))
    sets.append((label, json.load(open(qap, encoding="utf8")), {c: (1 - D[i, i], nm[c][i]) for i, c in enumerate(FAM)}))
hx = [90, 180, 330] + [470 + 95 * k for k in range(len(sets) - 1)]
put("sound", 35, 30, font(13))
put(sets[0][0], hx[0], 30, font(13, DJ % "-Bold"))
put("closest form", hx[1] + 60, 30, font(13, DJ % "-Bold"))
for k, s in enumerate(sets[1:]):
    put(s[0], 545 + 130 * k, 30, font(13, DJ % "-Bold"))
for h, x in zip(HEAD, COLX):
    put(h, x, 30, font(13, DJ % "-Bold"))
y = 56
for r, (c, fam) in enumerate(FAM.items()):
    if r % 2 == 0:
        dr.rectangle((0, (y - 4) * SS, W * SS, (y + ROW - 4) * SS), fill=240)
    m = y + ROW / 2 - 4
    put(c, 35, m, font(20, DJ % "-Bold"))
    d, best = sets[0][1], sets[0][2][c]
    strokes(d["lines"][c], hx[0], m - H / 2, H, d["widths"][c] * .75)
    name, mir = best[1].replace(" mirrored", ""), "mirrored" in best[1]
    seg = [(PH.P[s[0]], PH.P[s[1]]) for s in PH.FORMS[c][name].split()]
    strokes([[((1 - a) if mir else a, b) for a, b in l] for l in seg], hx[1], m - H / 2, H, .6, .07)
    br, nm_ = name.split(" ", 1) if " " in name else (name, "")
    lab = {"B": "Brahmi"}.get(br, nm_)
    put(lab + (" (mirrored)" if mir else ""), 215, m - 9, font(12), "lm")
    put(f"{100 * best[0]:.0f}% match", 215, m + 9, font(11), "lm", 90)
    for k, (_, d2, b2) in enumerate(sets[1:]):
        strokes(d2["lines"][c], 510 + 130 * k, m - H / 2, H, d2["widths"][c] * .75)
        put(f"{100 * b2[c][0]:.0f}%", 550 + 130 * k, m, font(11), "lm", 90)
    for k, (s, x, f) in enumerate(zip(fam, COLX, FN)):
        put(s, x, m, font(13) if f is None else font(25, f))
    y += ROW
for t in ("Match = overlap with the closest simplified, straight-stroke form the search uses; 100% = the same shape. Mirrored forms count .88 at most, since the old scripts changed direction.",
          "The simplified forms are ours, drawn from general knowledge, not traced from inscriptions.  ? = probably not from this Phoenician letter.  Brahmi's descent from Aramaic is the common view, not certain."):
    y += 17
    put(t, 15, y, font(11), "lm", 60)
img.crop((0, 0, W * SS, int(y + 18) * SS)).resize((W * 2, int(y + 18) * 2), Image.LANCZOS).save(sys.argv[1])
print("wrote", sys.argv[1])
for l, _, b in sets:
    print(l, "mean match", round(sum(v[0] for v in b.values()) / len(b), 2), {c: (round(float(v[0]), 2), v[1]) for c, v in b.items()})
