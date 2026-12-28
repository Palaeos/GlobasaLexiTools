"""Compactness of the print script against Latin, each at its own smallest comfortable size (user, 2026-12-28: "a fairer comparison of the
compactness of Latin vs y1g2", "size Latin to its readable size"). Writes out/compactness.json, read by corpus_viewer.py.
Smallest comfortable size: the observer of script_sizes.py (real pixels, eye blur EYE_SIGMA px, noise set so that Latin lowercase, DejaVu Sans
16 px/em, has 1% letter error). Here one step fairer: errors are counted per WORD of the corpus (a word has fewer blocks than letters) and
glyphs weigh as often as they occur; the size is the smallest at which a word is misread no more often than DejaVu Sans words at 16 px/em.
Every glyph competes with every other one, also with rare ones (hard on the script: ~20 times as many shapes). Average of four pixel positions.
Area per 100 words = running length (words, punctuation, spaces as each script is set) x line pitch, same sentences in both. Pitches:
usual = Latin 1.2 em, script as in the viewer; equal = both get the same white between the lowest and highest ink of neighbouring lines.
Capitals (user, 2026-12-28: "What about a comparison with all caps?") are measured the same way; their usual pitch is the equal-white one,
as they have no descenders (1.2 em would leave them loose).
Needs out/corpus_viewer.html (glyphs and widths). Usage: compactness.py [viewer.html out.json]
(another letter or sign set: corpus_viewer.py writes its page; SCRIPT_ONLY=1 = sizes and areas of the script alone, Latin from out/compactness.json)"""
import json
import math
import multiprocessing
import os
import re
import sys
from collections import Counter

import numpy as np
import scipy.ndimage
import scipy.stats
import torch
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
torch.set_num_threads(4)
SCALE = 8                                          # drawing scale
cfg = json.load(open(os.path.join(HERE, "out", "script_sizes.json")))
NOISE, EYE = cfg["noise_sd"], cfg["eye_sigma_px"]
FONTS = {"DejaVu Sans": "dejavu/DejaVuSans.ttf", "Noto Sans": "noto/NotoSans-Regular.ttf", "Arial": "liberation/LiberationSans-Regular.ttf",
         "Carlito": "crosextra/Carlito-Regular.ttf", "Georgia": "msttcorefonts/Georgia.ttf", "Noto Serif": "noto/NotoSerif-Regular.ttf",
         "Times New Roman": "liberation/LiberationSerif-Regular.ttf"}          # Liberation = the same widths as Arial / Times
FONTS = {k: "/usr/share/fonts/truetype/" + v for k, v in FONTS.items()}
FONTS = {k: v for k, v in FONTS.items() if os.path.exists(v) or print(f"(fallback: {k} not installed, left out)")}

PAGE, RESULT = sys.argv[1:3] if len(sys.argv) > 2 else (os.path.join(HERE, "out", f) for f in ("corpus_viewer.html", "compactness.json"))
s = open(PAGE, encoding="utf8").read()
D, _ = json.JSONDecoder().raw_decode(s[s.index("const D = ") + 10:])
WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
SMALL = D["V"]["flat_small"]                       # the sturdier weight the viewer uses at small sizes
# the same sentences for both: only those that the script writes without any Latin type
units = []
for t in D["texts"]:
    for g, _ in t["units"]:
        ws = WORD.findall(g)
        if ws and not re.search(r"[\d\x03]", g) and all(w.lower() in SMALL["w"] for w in ws) and all(c in SMALL["p"] for c in re.sub(r"[\s\x02]", "", WORD.sub("", g))):
            units.append((g.replace("\x02", ""), ws))
n_words = sum(len(ws) for _, ws in units)
words = Counter(w.lower() for _, ws in units for w in ws)
print(f"{len(units)} sentences, {n_words} words written fully in both scripts")


# ---- glyph pictures
def pieces(g):
    """Polygons and dots of a glyph, thousandths of a letter height."""
    for m in re.finditer(r"M(-?\d+) (-?\d+)([la])([^z]*)z", "".join(D["paths"][i] for i in D["glyphs"][g])):
        x, y, rest = int(m[1]), int(m[2]), m[4]
        if m[3] == "a":
            r = int(rest.split()[0])
            yield "dot", (x + r, y, r)
        else:
            v = [int(q) for q in re.findall(r"-?\d+", rest)]
            P = [(x, y)]
            for a, b in zip(v[::2], v[1::2]):
                P.append((P[-1][0] + a, P[-1][1] + b))
            yield "poly", P


def draw_block(g, adv, h, fx, fy, W, H):
    im = Image.new("L", (W * SCALE, H * SCALE), 0)
    d, k = ImageDraw.Draw(im), h * SCALE / 1000
    ox, oy = (W / 2 + fx) * SCALE - adv * k / 2, (H * .4 + fy) * SCALE
    for kind, p in PIECES[g]:
        if kind == "dot":
            d.ellipse([ox + (p[0] - p[2]) * k, oy + (p[1] - p[2]) * k, ox + (p[0] + p[2]) * k, oy + (p[1] + p[2]) * k], fill=255)
        else:
            d.polygon([(ox + a * k, oy + b * k) for a, b in p], fill=255)
    return im


def draw_letter(ch, font, adv, fx, fy, W, H):
    im = Image.new("L", (W * SCALE, H * SCALE), 0)
    ImageDraw.Draw(im).text(((W / 2 + fx) * SCALE - adv / 2, (H * .7 + fy) * SCALE), ch, fill=255, font=font, anchor="ls")
    return im


def word_error(draw, n, weight, W, H):
    """Misread glyphs per word: weight = how often each glyph occurs per word."""
    e = np.zeros(n)
    for fx, fy in ((0, 0), (.5, 0), (0, .5), (.5, .5)):
        a = np.stack([np.asarray(draw(i, fx, fy), dtype=np.float32).reshape(H, SCALE, W, SCALE).mean((1, 3)) / 255 for i in range(n)])
        a = torch.from_numpy(np.stack([scipy.ndimage.gaussian_filter(x, EYE) for x in a]).reshape(n, -1))
        dist = torch.cdist(a, a, compute_mode="donot_use_mm_for_euclid_dist").numpy()
        np.fill_diagonal(dist, np.inf)
        e += np.minimum(1, scipy.stats.norm.cdf(-dist / (2 * NOISE)).sum(1)) / 4
    return float(e @ weight), e


LETTERS = letters = sorted({c for w in words for c in w if c != "-"})
lw = np.array([sum(n * w.count(c) for w, n in words.items()) for c in letters]) / n_words
blocks = Counter()
for w, n in words.items():
    for g in SMALL["w"][w][:-1:2]:
        blocks[g] += n
bl = list(blocks)
bw = np.array([blocks[g] for g in bl]) / n_words
PIECES = {g: list(pieces(g)) for g in {*bl, *(g for g, _ in SMALL["p"].values())}}
BADV = {g: max((max(q[0] for q in p) if k == "poly" else p[0] + p[2]) for k, p in PIECES[g]) for g in bl}      # centred by their ink
SIZES = np.arange(5, 14.1 if os.environ.get("SCRIPT_ONLY") == "1" else 24.1, .5)


def smallest(err, target):
    """Smallest size from which on the error stays at or under the target (between the half-pixel steps: interpolated in log error)."""
    bad = [i for i, e in enumerate(err) if e > target]
    if not bad:
        return float(SIZES[0]), False
    if bad[-1] == len(err) - 1:
        return float(SIZES[-1]), False
    i = bad[-1]
    a, b = math.log(err[i]), math.log(max(err[i + 1], 1e-12))
    return float(SIZES[i] + .5 * (a - math.log(target)) / (a - b)), True


def latin_curve(path, sizes=SIZES, caps=False):
    out, letters = [], [c.upper() for c in LETTERS] if caps else LETTERS
    for px in sizes:
        f = ImageFont.truetype(path, round(px * SCALE))
        adv = [f.getlength(c) for c in letters]
        W, H = int(max(adv) / SCALE) + 7, int(px * 1.5) + 7
        out.append(word_error(lambda i, fx, fy: draw_letter(letters[i], f, adv[i], fx, fy, W, H), len(letters), lw, W, H)[0])
    return out


target = latin_curve(FONTS["DejaVu Sans"], [16.])[0]
print(f"target: {target:.4f} misreads per word (DejaVu Sans, 16 px/em); {lw.sum():.2f} letters or {bw.sum():.2f} blocks per word, "
      f"{len(letters)} letters against {len(bl)} different blocks")
b_err, worst = [], None
for h in SIZES:
    W, H = int(max(BADV.values()) / 1000 * h) + 7, int(h * 2.2) + 7
    v, e = word_error(lambda i, fx, fy: draw_block(bl[i], BADV[bl[i]], h, fx, fy, W, H), len(bl), bw, W, H)
    b_err.append(v)
size_b, ok = smallest(b_err, target)
if not ok:
    print("(fallback: script size at the end of the ladder)")

# ---- running length and height
dots = lambda p: (p[1] - p[2], p[1] + p[2])
ys = [y for g in bl for k, p in PIECES[g] for y in (dots(p) if k == "dot" else [q[1] for q in p])]
top, foot = min(ys) / 1000, max(ys) / 1000
gap, space = D["gap"] / 1000, D["space"] / 1000
length = 0.
for g, _ in units:                                 # as shape() and breakLines() of the viewer
    for tok in g.split(" "):
        length += sum(SMALL["w"][w.lower()][-1] / 1000 for w in WORD.findall(tok))
        length += sum(SMALL["p"][c][1] / 1000 + .05 + gap for c in WORD.sub("", tok))
        length += space * (1.6 if re.search(r"[.!?…][\"”’)]*$", tok) else 1)
length *= 100 / n_words                            # letter heights per 100 words
usual_b = 1 + (2 * .73 + 2 * .25) / 2              # viewer, rongorongo, no gloss: vowel signs face vowel signs, feet face feet
rows, joined = [], [g + " " for g, _ in units]


def curve_job(job):
    torch.set_num_threads(1)
    return latin_curve(FONTS[job[0]], caps=job[1])


if os.environ.get("SCRIPT_ONLY") == "1":
    old = json.load(open(os.path.join(HERE, "out", "compactness.json")))
    now, clear = old["script"], old["clear_px"]
    a = [round(length * size_b * x) for x in (usual_b * size_b, (foot - top) * size_b + clear)]
    print(f"{os.path.basename(PAGE)}: letter height {size_b:.2f} px ({now['px']}), line {length:.1f} letter heights per 100 words ({now['length_h']}), ink {foot - top:.2f} high ({now['ink_h']}), "
          f"area {a[0]} / {a[1]}: {a[0] / now['area_usual'] - 1:+.0%} / {a[1] / now['area_equal'] - 1:+.0%} against the base set (out/compactness.json)")
    json.dump({"px": size_b, "length_h": length, "ink_h": foot - top, "err": b_err, "area_usual": a[0], "area_equal": a[1]}, open(RESULT, "w"))
    sys.exit()
jobs = [(f, c) for c in (False, True) for f in FONTS]
with multiprocessing.get_context("spawn" if torch.cuda.is_initialized() else "fork").Pool(4) as pool:
    curves = pool.map(curve_job, jobs, chunksize=1)
for (name, caps), err in zip(jobs, curves):
    path = FONTS[name]
    px, ok = smallest(err, target)
    f = ImageFont.truetype(path, 1000)
    L = sum(f.getlength(g.upper() if caps else g) for g in joined) / 1000 * 100 / n_words
    box = f.getbbox("ABDEHIKLMNOPRSTUXZ" if caps else "bdfhklpgjy", anchor="ls")      # J and commas may hang lower, as in the script
    rows.append({"font": name + (", capitals" if caps else ""), "family": name, "caps": caps, "px": round(px, 2), "found": ok, "x_height_px": round(-f.getbbox("x", anchor="ls")[1] / 1000 * px, 2), "length_em": round(L, 2),
                 "ink_em": (box[3] - box[1]) / 1000, "err": [round(e, 5) for e in err]})
ref = rows[0]
clear = 1.2 * ref["px"] - ref["ink_em"] * ref["px"]      # px of white between the ink of two lines, DejaVu Sans at 1.2 em
script = {"px": round(size_b, 2), "length_h": round(length, 2), "ink_h": round(foot - top, 3), "err": [round(e, 5) for e in b_err],
          "area_usual": round(length * size_b * usual_b * size_b), "area_equal": round(length * size_b * ((foot - top) * size_b + clear))}
print(f"script: letter height {size_b:.1f} px, line {length * size_b:.0f} px per 100 words, area {script['area_usual']} (usual) / {script['area_equal']} px2 (equal white, {clear:.1f} px)")
for r in rows:
    r["pitch_em"] = r["ink_em"] + clear / r["px"] if r["caps"] else 1.2
    r["area_usual"] = round(r["length_em"] * r["px"] * r["pitch_em"] * r["px"])
    r["area_equal"] = round(r["length_em"] * r["px"] * (r["ink_em"] * r["px"] + clear))
    print(f"{r['font']:26} {r['px']:5.1f} px/em (x-height {r['x_height_px']:.1f}): line {r['length_em'] * r['px']:.0f}, area {r['area_usual']} / {r['area_equal']}; "
          f"script takes {script['area_usual'] / r['area_usual']:.0%} / {script['area_equal'] / r['area_equal']:.0%}, line length {length * size_b / r['length_em'] / r['px']:.0%}")
print("misreads per word by size (script letter height | DejaVu px/em):", " ".join(f"{h:g}:{a:.3f}|{b:.3f}" for h, a, b in zip(SIZES, b_err, ref["err"]) if h % 1 == 0))
json.dump({"target_misreads_per_word": target, "sentences": len(units), "words": n_words, "sizes": SIZES.tolist(), "clear_px": clear, "script": script, "latin": rows},
          open(RESULT, "w"), indent=1)
