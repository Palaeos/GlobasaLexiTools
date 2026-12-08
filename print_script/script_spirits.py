# Letter spirit and distinctness across scripts, for the print-script report (abugida_report.py).
# For each script a basic letter set is rendered in Noto (Tejameskri v2: the consonants extracted from the sheet by
# tejameskri_extract.py, redrawn at one scale with the Latin stroke). Measured per script:
#   - orientation fingerprint: edge orientations (Sobel gradient, weighted by magnitude) in 12 axial bins, 0-180 deg;
#   - cardinal share: share of edge energy within 15 deg of vertical or horizontal (Morin 2018: scripts favour
#     cardinal strokes, and cardinal and oblique strokes tend not to mix);
#   - spirit consistency: mean cosine similarity of each letter's fingerprint to the mean fingerprint of the
#     other letters (one stroke vocabulary = high);
#   - distinctness: 1 - mean likeness to the closest rival at a glance (tejameskri_extract.glance_image method:
#     glyph fitted into a 64 px box, Gaussian blur sigma 4.5, correlation);
#   - perimetric complexity (P^2 / 4 pi A) at 100 px.
# Writes out/script_spirits.json and the figures out/report_fig/f19_spirits.png, f21_complexity_demo.png,
# f22_glance.png (the map, f20, is drawn by abugida_report.py from the JSON).
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

import tejameskri_extract as tx

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
FIG = os.path.join(OUT, "report_fig")
NOTO = "/usr/share/fonts/truetype/noto/"
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
DJ = "/usr/share/fonts/truetype/dejavu/"
EM = 100
SPEC_PX = 56                     # specimen font size (px) for every row
BINS = 12
ACC, INK, GREY, MUTE = (36, 99, 166), (26, 26, 26), (154, 154, 154), (102, 102, 102)


def rng(a, b, skip=""):
    return [chr(c) for c in range(ord(a), ord(b) + 1) if chr(c) not in skip]


# (name, font path, ttc index, letters, short description of the spirit)
SCRIPTS = [
    ("Latin", NOTO + "NotoSans-Regular.ttf", 0, rng("a", "z"), "posts, bowls, arches"),
    ("Greek", NOTO + "NotoSans-Regular.ttf", 0, rng("α", "ω", "ς"), "round, open, few posts"),
    ("Cyrillic", NOTO + "NotoSans-Regular.ttf", 0, rng("а", "я"), "small capitals, verticals"),
    ("Armenian", NOTO + "NotoSansArmenian-Regular.ttf", 0, rng("ա", "ֆ"), "arches on posts"),
    ("Georgian", NOTO + "NotoSansGeorgian-Regular.ttf", 0, rng("ა", "ჰ"), "round loops"),
    ("Hebrew", NOTO + "NotoSansHebrew-Regular.ttf", 0, rng("א", "ת", "ךםןףץ"), "square, heavy top bars"),
    ("Devanagari", NOTO + "NotoSansDevanagari-Regular.ttf", 0, rng("क", "ह", "ऩऱऴ"), "headline, hanging forms"),
    ("Thai", NOTO + "NotoSansThai-Regular.ttf", 0, rng("ก", "ฮ", "ฃฅ"), "loops at stroke ends"),
    ("Ethiopic", NOTO + "NotoSansEthiopic-Regular.ttf", 0, [chr(0x1200 + 8 * i) for i in range(26)],
     "legs on a frame"),
    ("Hangul jamo", CJK, 0, rng("ㄱ", "ㅎ", "ㄲㄳㄵㄶㄸㄺㄻㄼㄽㄾㄿㅀㅃㅄㅆㅉ") + rng("ㅏ", "ㅣ", "ㅐㅒㅔㅖㅘㅙㅚㅝㅞㅟㅢ"),
     "straight bars, right angles"),
    ("Hiragana", CJK, 0, list("あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"),
     "brush curves"),
    ("Canadian syllabics", NOTO + "NotoSansCanadianAboriginal-Regular.ttf", 0,
     list("ᐁᐃᐅᐊᐯᐱᐳᐸᑌᑎᑐᑕᑫᑭᑯᑲᒉᒋᒍᒐᒣᒥᒧᒪᓀᓂᓄᓇᓭᓯᓱᓴ"), "one shape, four turns"),
    ("Cherokee", NOTO + "NotoSansCherokee-Regular.ttf", 0, rng("Ꭰ", "Ᏼ")[:40], "Latin-like capitals"),
    ("Tifinagh", NOTO + "NotoSansTifinagh-Regular.ttf", 0,
     list("ⴰⴱⴳⴷⴹⴻⴼⴽⵀⵃⵄⵅⵇⵉⵊⵍⵎⵏⵓⵔⵕⵖⵙⵚⵛⵜⵟⵡⵢⵣⵥ"), "geometric: circles, lines, dots"),
]


def render(font, ch):
    z = int(font.size)                      # canvas scaled to the font: tall glyphs (g, CJK) are never clipped
    im = Image.new("L", (4 * z, 4 * z), 0)
    ImageDraw.Draw(im).text((z, z), ch, font=font, fill=255)
    a = np.asarray(im) > 127
    if not a.any():
        return None
    ys, xs = np.nonzero(a)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def tejameskri():
    J = json.load(open(os.path.join(OUT, "tejameskri_v2", "glyphs.json"), encoding="utf8"))
    G, SCALE = J["glyphs"], J["scale"]
    out = []
    for k in sorted(k for k in G if G[k]["kind"] == "consonant"):
        a = np.asarray(Image.open(os.path.join(OUT, "tejameskri_v2", f"{k}_norm.png")).convert("L")) < 128
        ys, xs = np.nonzero(a)
        a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        sc = SCALE["sheet_x_height_em"] * EM / tx.NORM_H     # true size next to Latin (sheet's own labels)
        im = Image.fromarray(a.astype(np.uint8) * 255).resize((max(1, int(a.shape[1] * sc)),
                                                               max(1, int(a.shape[0] * sc))), Image.LANCZOS)
        out.append((G[k]["name"], np.asarray(im) > 127))
    return out


def orientation(a):
    """Axial orientation histogram of edges (stroke directions), magnitude-weighted, normalised to sum 1."""
    f = ndimage.gaussian_filter(np.pad(a, 4).astype(float), 1.0)
    gy, gx = ndimage.sobel(f, 0), ndimage.sobel(f, 1)
    mag = np.hypot(gx, gy)
    # gradient is perpendicular to the edge; the stroke direction is the gradient angle + 90 deg
    ang = (np.degrees(np.arctan2(gy, gx)) + 90) % 180
    h, _ = np.histogram(ang, bins=BINS, range=(0, 180), weights=mag)
    return h / (h.sum() + 1e-12)


def cardinal_share(a):
    f = ndimage.gaussian_filter(np.pad(a, 4).astype(float), 1.0)
    gy, gx = ndimage.sobel(f, 0), ndimage.sobel(f, 1)
    mag = np.hypot(gx, gy)
    ang = np.degrees(np.arctan2(gy, gx)) % 90
    near = (ang < 15) | (ang > 75)
    return float(mag[near].sum() / (mag.sum() + 1e-12))


def glance(a):
    h, w = a.shape
    sc = (tx.GLANCE - 8) / max(h, w)
    small = np.asarray(Image.fromarray(a.astype(np.uint8) * 255).resize((max(1, int(w * sc)), max(1, int(h * sc))),
                                                                       Image.BILINEAR), dtype=float) / 255
    box = np.zeros((tx.GLANCE, tx.GLANCE))
    y0, x0 = (tx.GLANCE - small.shape[0]) // 2, (tx.GLANCE - small.shape[1]) // 2
    box[y0:y0 + small.shape[0], x0:x0 + small.shape[1]] = small
    g = ndimage.gaussian_filter(box, tx.GLANCE_SIGMA)
    return (g - g.mean()) / (g.std() + 1e-9), box


def measure(glyphs):
    H = np.array([orientation(a) for _, a in glyphs])
    tot = H.sum(0)
    cons = []
    for i in range(len(H)):
        rest = (tot - H[i]) / (len(H) - 1)
        cons.append(float(H[i] @ rest / (np.linalg.norm(H[i]) * np.linalg.norm(rest) + 1e-12)))
    gl = [glance(a)[0] for _, a in glyphs]
    n = len(gl)
    S = np.array([[float((gl[i] * gl[j]).mean()) for j in range(n)] for i in range(n)])
    np.fill_diagonal(S, -1)
    closest = S.max(1)
    j = S.argmax(1)
    worst = sorted(((float(S[i, j[i]]), glyphs[i][0], glyphs[j[i]][0]) for i in range(n)), reverse=True)
    return {"letters": n, "fingerprint": (tot / tot.sum()).round(4).tolist(),
            "consistency": round(float(np.mean(cons)), 3),
            "cardinal_share": round(float(np.mean([cardinal_share(a) for _, a in glyphs])), 3),
            "closest_rival_likeness": round(float(np.mean(closest)), 3),
            "distinctness": round(1 - float(np.mean(closest)), 3),
            "median_likeness": round(float(np.median(S[np.triu_indices(n, 1)])), 3),
            "complexity": round(float(np.mean([tx.perimetric(a) for _, a in glyphs])), 2),
            "closest_pair": [worst[0][1], worst[0][2], round(worst[0][0], 3)]}


def rose(d, cx, cy, r, hist, col):
    """Axial rose: each bin drawn twice (theta and theta + 180), radius by sqrt share."""
    m = max(hist)
    pts = []
    for k in range(2 * BINS):
        v = hist[k % BINS] / m
        for t in (k, k + 1):
            a = math.radians(t * 180 / BINS)
            pts.append((cx + r * math.sqrt(v) * math.cos(a), cy - r * math.sqrt(v) * math.sin(a)))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(215, 215, 215), width=2)
    d.line([(cx - r, cy), (cx + r, cy)], fill=(215, 215, 215), width=1)
    d.line([(cx, cy - r), (cx, cy + r)], fill=(215, 215, 215), width=1)
    d.polygon(pts, fill=col + (110,), outline=col)


def spirits_figure(data):
    """Specimen rows: name + spirit, letters at one font size per script on a shared baseline, orientation rose.
    One font size for every script (Tejameskri v2 at its true size next to Latin, from the sheet's own labels), so
    the rows also compare sizes as each script is designed."""
    rowh, W, x_end = 100, 2100, 1760
    im = Image.new("RGBA", (W, rowh * len(data) + 10), "white")
    d = ImageDraw.Draw(im)
    fb, fs = ImageFont.truetype(DJ + "DejaVuSans-Bold.ttf", 31), ImageFont.truetype(DJ + "DejaVuSans.ttf", 25)
    for i, (name, glyphs, spirit, m, font) in enumerate(data):
        y = 5 + i * rowh
        if i % 2:
            d.rectangle([0, y, W, y + rowh], fill=(246, 246, 246))
        tj = font is None
        col = ACC if tj else INK
        d.text((12, y + 12), name, font=fb, fill=col)
        d.text((12, y + 54), spirit, font=fs, fill=MUTE)
        sc = SPEC_PX / EM
        base, x = y + rowh * .72, 400
        if tj:
            for _, a in glyphs:
                g = Image.fromarray(a.astype(np.uint8) * 255).resize((max(1, int(a.shape[1] * sc)),
                                                                      max(1, int(a.shape[0] * sc))), Image.LANCZOS)
                if x + g.width > x_end:
                    break
                im.paste(col, (x, int(base - g.height)), g)
                x += g.width + 22
        else:
            f = ImageFont.truetype(font[0], max(8, int(round(EM * sc))), index=font[1])
            for ch, _ in glyphs:
                w = f.getlength(ch)
                if x + w > x_end:
                    break
                d.text((x, base), ch, font=f, fill=col, anchor="ls")
                x += w + 14
        rose(d, W - 150, y + rowh / 2, 38, m["fingerprint"], ACC if tj else (90, 90, 90))
        d.text((W - 98, y + rowh / 2), f"{100 * m['cardinal_share']:.0f} %", font=fb, fill=MUTE, anchor="lm")
    path = os.path.join(FIG, "f19_spirits.png")
    im.convert("RGB").save(path)
    return path


def outline(a):
    return a & ~ndimage.binary_erosion(a)


def complexity_demo():
    """Panel A: ink (grey) and outline (blue) with P^2 / 4 pi A. Panel B: one Tejameskri skeleton, three pens."""
    lat = ImageFont.truetype(NOTO + "NotoSans-Regular.ttf", 160)
    hz = ImageFont.truetype(CJK, 160)
    deva = ImageFont.truetype(NOTO + "NotoSansDevanagari-Regular.ttf", 160)
    items = [("l", lat), ("o", lat), ("a", lat), ("g", lat), ("क्ष", deva), ("한", hz), ("就", hz), ("曜", hz)]
    W, H = 2100, 720
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    fb, fs = ImageFont.truetype(DJ + "DejaVuSans-Bold.ttf", 31), ImageFont.truetype(DJ + "DejaVuSans.ttf", 27)
    d.text((20, 10), "A  Perimetric complexity = outline² / (4π × ink area)", font=fb, fill=INK)
    x, vals, tiles = 40, [], []
    for ch, f in items:
        a = render(f, ch) if ch != "क्ष" else None
        if a is None:                     # conjunct: shape with raqm
            t = Image.new("L", (600, 400), 0)
            ImageDraw.Draw(t).text((50, 50), ch, font=f, fill=255,
                                   layout_engine=getattr(ImageFont, "LAYOUT_RAQM", None) or ImageFont.Layout.BASIC)
            a = np.asarray(t) > 127
            ys, xs = np.nonzero(a)
            a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        c = tx.perimetric(a)
        vals.append((ch, c))
        rgb = np.full(a.shape + (3,), 255, np.uint8)
        rgb[a] = (205, 205, 205)
        o = ndimage.binary_dilation(outline(a), iterations=1)
        rgb[o] = ACC
        tiles.append((c, Image.fromarray(rgb)))
    for c, g in sorted(tiles, key=lambda t: t[0]):          # simplest first
        im.paste(g, (x, 290 - g.height))
        d.text((x + g.width / 2, 330), f"{c:.1f}", font=fb, fill=INK, anchor="mm")
        x += max(g.width, 60) + 140
    d.text((40, 365), "grey = ink, blue = outline. Each extra stroke, end or enclosed space lengthens the outline "
                      "faster than the ink.", font=fs, fill=MUTE)
    # panel B: one skeleton, three pens (stroke width / letter height)
    d.text((20, 430), "B  One skeleton, three pens: a thinner pen for the same height means more outline per ink",
           font=fb, fill=INK)
    sk = np.asarray(Image.open(os.path.join(OUT, "tejameskri_v2", "consonant_n_skel.png")).convert("L")) < 128
    ys, xs = np.nonzero(sk)
    x = 60
    J = json.load(open(os.path.join(OUT, "tejameskri_v2", "glyphs.json"), encoding="utf8"))
    xh_rel = J["scale"]["sheet_x_height_px"] / J["glyphs"]["consonant_n"]["height_px"]
    for label, pen_rel in (("brush on the sheet", 2 * tx.LATIN_STROKE * xh_rel),
                           ("Latin pen, letter shrunk to x-height", tx.LATIN_STROKE),
                           ("Latin pen, true size", tx.LATIN_STROKE * xh_rel)):
        Ht = 130
        sc = Ht / (ys.max() - ys.min() + 1)
        pen = pen_rel * Ht
        cw = int((xs.max() - xs.min()) * sc + 3 * pen)
        t = Image.new("L", (cw, int(Ht + 3 * pen)), 0)
        dt = ImageDraw.Draw(t)
        for yy, xx in zip(ys - ys.min(), xs - xs.min()):
            cx_, cy_ = xx * sc + 1.5 * pen, yy * sc + 1.5 * pen
            dt.ellipse([cx_ - pen / 2, cy_ - pen / 2, cx_ + pen / 2, cy_ + pen / 2], fill=255)
        a = np.asarray(t) > 127
        c = tx.perimetric(a)
        im.paste(INK, (x, 490), t)
        d.text((x + cw + 25, 540), f"{c:.1f}", font=fb, fill=INK)
        d.text((x + cw + 25, 580), label, font=fs, fill=MUTE)
        x += cw + 560
    path = os.path.join(FIG, "f21_complexity_demo.png")
    im.save(path)
    return path, vals


def glance_figure(pairs):
    """Each pair: sharp and blurred (glance) views with their likeness."""
    W = 2100
    im = Image.new("RGB", (W, 300 * ((len(pairs) + 1) // 2) + 20), "white")
    d = ImageDraw.Draw(im)
    fb, fs = ImageFont.truetype(DJ + "DejaVuSans-Bold.ttf", 34), ImageFont.truetype(DJ + "DejaVuSans.ttf", 28)
    for i, (label, a, b) in enumerate(pairs):
        x0, y0 = (i % 2) * (W // 2) + 20, (i // 2) * 300 + 10
        ga, ba = glance(a)
        gb, bb = glance(b)
        lk = float((ga * gb).mean())
        d.text((x0, y0), label, font=fb, fill=INK)
        d.text((x0 + 520, y0), f"likeness {lk:.2f}", font=fb, fill=ACC if lk > .6 else MUTE)
        x = x0
        for box, gimg in ((ba, ga), (bb, gb)):
            sharp = Image.fromarray((255 - box * 255).astype(np.uint8)).resize((180, 180), Image.NEAREST)
            bl = ndimage.gaussian_filter(box, tx.GLANCE_SIGMA)
            bl = Image.fromarray((255 - 255 * bl / bl.max()).astype(np.uint8)).resize((180, 180), Image.BILINEAR)
            im.paste(sharp.convert("RGB"), (x, y0 + 45))
            im.paste(bl.convert("RGB"), (x + 190, y0 + 45))
            x += 400
        d.text((x0, y0 + 232), "sharp | at a glance (blurred)", font=fs, fill=MUTE)
    path = os.path.join(FIG, "f22_glance.png")
    im.save(path)
    return path


def _bez(p0, p1, p2, n=24):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def _arc(cx, cy, rx, ry, a0, a1, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# fundamental strokes per script (schematic, unit box, y down): (name, [polylines]); "dot" = filled point
STROKES = [
    ("Latin", "stem, bowl, arch, bar, diagonal, dot", [
        ("stem", [[(.5, .05), (.5, .95)]]), ("bowl", [_arc(.5, .62, .33, .33, 0, 360)]),
        ("arch", [[(.17, .95), (.17, .6)] + _arc(.5, .6, .33, .3, 180, 360) + [(.83, .95)]]),
        ("bar", [[(.12, .5), (.88, .5)]]), ("diagonal", [[(.2, .95), (.8, .05)]]), ("dot", [[(.5, .5)]])],
     ("text", NOTO + "NotoSans-Regular.ttf", 0, "bdnoxi")),
    ("Han (the eight strokes of yǒng)", "dot, horizontal, vertical, hook, rising, left- and right-falling, turn", [
        ("diǎn 点", [[(.4, .3), (.62, .58)]]), ("héng 横", [[(.08, .52), (.92, .46)]]),
        ("shù 竖", [[(.5, .05), (.5, .95)]]), ("gōu 钩", [[(.6, .05), (.6, .85), (.35, .65)]]),
        ("tí 提", [[(.15, .8), (.85, .4)]]), ("piě 撇", [_bez((.75, .08), (.62, .7), (.12, .92))]),
        ("nà 捺", [_bez((.2, .08), (.45, .75), (.9, .9))]), ("zhé 折", [[(.12, .2), (.82, .2), (.82, .92)]])],
     ("text", CJK, 0, "永字")),
    ("Hangul", "vertical, horizontal, short tick, corner, diagonal, circle", [
        ("vertical", [[(.5, .05), (.5, .95)]]), ("horizontal", [[(.08, .5), (.92, .5)]]),
        ("tick", [[(.35, .5), (.65, .5)]]), ("corner", [[(.12, .2), (.85, .2), (.85, .92)]]),
        ("diagonal", [[(.55, .1), (.15, .92)]]), ("circle", [_arc(.5, .5, .35, .35, 0, 360)])],
     ("text", CJK, 0, "한글")),
    ("Devanagari", "headline, stem, bowl, hook, curl", [
        ("headline", [[(.02, .15), (.98, .15)]]), ("stem", [[(.72, .15), (.72, .95)]]),
        ("bowl", [_arc(.45, .55, .3, .25, 0, 360)]), ("hook", [_arc(.45, .4, .3, .25, 270, 450) + [(.3, .85)]]),
        ("curl", [_arc(.5, .55, .32, .32, 200, 520)])],
     ("deva", NOTO + "NotoSansDevanagari-Regular.ttf", 0, "कदम")),
    ("Tejameskri v2 (read from the sheet)", "stem, bar, corner, cup, circle, zigzag", [
        ("stem", [[(.5, .05), (.5, .95)]]), ("bar", [[(.1, .5), (.9, .5)]]),
        ("corner", [[(.15, .15), (.8, .15), (.8, .92)]]), ("cup", [[(.18, .1), (.18, .88), (.82, .88), (.82, .1)]]),
        ("circle", [_arc(.5, .5, .36, .4, 0, 360)]), ("zigzag", [[(.2, .1), (.8, .1), (.25, .5), (.8, .9)]])],
     ("tj", None, 0, "ndjv")),
]


def strokes_figure():
    """Fundamental strokes of each script, schematic, with letters that use them."""
    cell, rowh, W = 150, 250, 2100
    im = Image.new("RGB", (W, rowh * len(STROKES) + 10), "white")
    d = ImageDraw.Draw(im)
    fb, fs, fc = (ImageFont.truetype(DJ + "DejaVuSans-Bold.ttf", 31), ImageFont.truetype(DJ + "DejaVuSans.ttf", 25),
                  ImageFont.truetype(CJK, 24))
    for i, (name, desc, strokes, ex) in enumerate(STROKES):
        y = 5 + i * rowh
        tj = name.startswith("Tejameskri")
        col = ACC if tj else INK
        if i % 2:
            d.rectangle([0, y, W, y + rowh], fill=(246, 246, 246))
        d.text((15, y + 10), name, font=fb, fill=col)
        x = 15
        for sname, lines in strokes:
            x0, y0, sz = x + 15, y + 60, cell - 40
            d.rectangle([x0, y0, x0 + sz, y0 + sz], outline=(215, 215, 215), width=2)
            for ln in lines:
                pts = [(x0 + px * sz, y0 + py * sz) for px, py in ln]
                if len(pts) == 1:
                    d.ellipse([pts[0][0] - 10, pts[0][1] - 10, pts[0][0] + 10, pts[0][1] + 10], fill=col)
                else:
                    d.line(pts, fill=col, width=12, joint="curve")
                    for q in (pts[0], pts[-1]):
                        d.ellipse([q[0] - 6, q[1] - 6, q[0] + 6, q[1] + 6], fill=col)
            d.text((x0 + sz / 2, y0 + sz + 22), sname, font=fc, fill=MUTE, anchor="mm")
            x += cell
        ex_x = 15 + 8 * cell + 40
        kind, path, idx, txt = ex
        if kind == "tj":
            J = json.load(open(os.path.join(OUT, "tejameskri_v2", "glyphs.json"), encoding="utf8"))
            arrs = []
            for k in txt:
                a = np.asarray(Image.open(os.path.join(OUT, "tejameskri_v2", f"consonant_{k}_norm.png")).convert("L")) < 128
                ys, xs = np.nonzero(a)
                arrs.append(a[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
            sc = 150 / max(a.shape[0] for a in arrs)            # one scale: relative sizes kept
            for a in arrs:
                g = Image.fromarray(a.astype(np.uint8) * 255).resize((int(a.shape[1] * sc), int(a.shape[0] * sc)),
                                                                     Image.LANCZOS)
                im.paste(col, (ex_x, y + 210 - g.height), g)
                ex_x += g.width + 30
        else:
            f = ImageFont.truetype(path, 150, index=idx)
            kw = {"layout_engine": getattr(ImageFont, "LAYOUT_RAQM", None)} if kind == "deva" else {}
            kw = {k: v for k, v in kw.items() if v is not None}
            d.text((ex_x, y + 210), txt, font=f, fill=col, anchor="ls", **kw)
    path = os.path.join(FIG, "f23_strokes.png")
    im.save(path)
    return path


def main():
    os.makedirs(FIG, exist_ok=True)
    data, res = [], {}
    for name, path, idx, letters, spirit in SCRIPTS:
        f = ImageFont.truetype(path, EM, index=idx)
        glyphs = [(c, a) for c in letters if (a := render(f, c)) is not None and a.sum() > 30]
        m = measure(glyphs)
        res[name] = {**m, "spirit": spirit}
        data.append((name, glyphs, spirit, m, (path, idx)))
        print(f"{name:20} n={m['letters']:3} consistency {m['consistency']:.3f} cardinal {m['cardinal_share']:.2f} "
              f"distinct {m['distinctness']:.3f} cx {m['complexity']:.1f} closest {m['closest_pair']}")
    tj = tejameskri()
    m = measure(tj)
    res["Tejameskri v2"] = {**m, "spirit": "frames, hooks, digit-like forms"}
    res["Tejameskri v2"]["per_letter_cardinal"] = {n_: round(cardinal_share(a_), 3) for n_, a_ in tj}
    data.append(("Tejameskri v2", tj, "frames, hooks, digit-like forms", m, None))
    print(f"Tejameskri v2 consistency {m['consistency']:.3f} cardinal {m['cardinal_share']:.2f} "
          f"distinct {m['distinctness']:.3f} closest {m['closest_pair']}")
    sp = spirits_figure(data)
    st = strokes_figure()
    cd, vals = complexity_demo()
    lat = ImageFont.truetype(NOTO + "NotoSans-Regular.ttf", EM)
    tjd = dict(tj)
    gp = glance_figure([("Latin n / h", render(lat, "n"), render(lat, "h")),
                        ("Latin c / e", render(lat, "c"), render(lat, "e")),
                        ("Tejameskri v2 j / m", tjd["j"], tjd["m"]),
                        ("Tejameskri v2 n / t", tjd["n"], tjd["t"])])
    with open(os.path.join(OUT, "script_spirits.json"), "w", encoding="utf8") as fh:
        json.dump({"scripts": res, "complexity_demo": vals,
                   "figures": {"strokes": st, "spirits": sp, "complexity_demo": cd, "glance": gp}}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
