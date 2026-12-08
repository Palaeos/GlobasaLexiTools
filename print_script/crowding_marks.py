# Experiment (user, 2026-12-07): crowding and vowel-mark legibility for Tejameskri v3 body text, against Latin
# lowercase under the same reader.
# Crowding: a glyph in running text is read with more noise when its neighbours put features near it (Pelli &
#   Tillman 2008); modelled as divisive normalisation: the reader's noise for a target grows by sqrt(1 + KAPPA x
#   clutter), clutter = feature energy the neighbours (from real text: previous/next glyphs, the own block's mark,
#   neighbouring marks) put inside a window of the target's zone +/- MARGIN_EM, relative to the target's own energy.
#   No literature value fixes KAPPA for this reader, so it is swept (0 = isolated letters, as the optimiser so far).
# Vowel marks: the vowel of a block is one of six mark states (a = no mark, i, e, o, u, virama), shapes and
#   positions from the v2 sheet relative to their carrier letter; identified by the reader in the block zone
#   (crowded by the consonant and neighbours); a mark that merges with its consonant or vanishes when the block
#   is drawn antialiased with Latin's stroke at that size counts as misread. Mark geometry variants: as on the
#   sheet, with a gap of one stroke to the letter, and 1.5 x larger.
# Error per written unit = (onset misreads + vowel misreads) / 2, frequency-weighted (onset letters by onset share,
#   mark states by vowel share and virama rate); codas are left out here (see tejameskri_v3_qap.py). Latin:
#   lowercase in English text at 16 px/em, crowded the same way. Uses the assignment in out/tejameskri_v3_qap.json.
# Writes out/crowding_marks.json.
import json
import math
import os
import re
import sys
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import human_reader as HR
import tejameskri_essence as TE
import tejameskri_extract as TX
import blockgram as B

HR.CURVE_TURN = math.inf                          # as tejameskri_v3_qap: angle = curve
fast = HR._fast()
assert fast is not None, "needs the Rust reader (globasa_fast)"
OUT = os.path.join(HERE, "out")
EM_PER_H, ASPECT = .78, .75
MARGIN_EM = .3                                    # crowding window beyond the target zone, each side
KAPPAS = [0., .25, .5, 1.]
LADDER = [20, 18, 16, 14, 13, 12, 11, 10, 9]
N_BLOCKS = 4000                                   # running-text sample for the contexts
SS = 8                                            # supersampling for the antialiased merge test
PAR = HR._params()
ORIENT = {"": "r0", "turned 90° right": "r90", "turned 180°": "r180", "turned 90° left": "r270", "mirrored": "m0",
          "mirrored + 90°": "m90", "flipped": "m180", "mirrored + 270°": "m270"}
OMAP = {"r0": lambda x, y: (x, y), "r90": lambda x, y: (1 - y, x), "r180": lambda x, y: (1 - x, 1 - y),
        "r270": lambda x, y: (y, 1 - x), "m0": lambda x, y: (1 - x, y), "m90": lambda x, y: (y, x),
        "m180": lambda x, y: (x, 1 - y), "m270": lambda x, y: (1 - y, 1 - x)}
ES = TE.load()
fnt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 1000)
XH_EM = (fnt.getbbox("x")[3] - fnt.getbbox("x")[1]) / 1000
LAT_REF = None


def shape_lines(name):
    m = re.match(r"(?:old )?(vowel [a-z]|[a-z<])(?: \((.*)\))?$", name)
    base, o = m[1], ORIENT[m[2] or ""]
    if base == "<":
        ls = [[(1., 0.), (0., .5), (1., 1.)]]
    else:
        ls = ES[("vowel_" + base[-1]) if base.startswith("vowel") else "consonant_" + base]["lines"]
    return [[OMAP[o](x, y) for x, y in l] for l in ls]


qap = json.load(open(os.path.join(OUT, "tejameskri_v3_qap.json"), encoding="utf8"))
LET = {c: shape_lines(n) for c, n in qap["assignment"].items()}
CODA = {c: f["lines"] for c, f in qap["coda"]["forms"].items()}
G2 = json.load(open(os.path.join(OUT, "tejameskri_v2", "glyphs.json"), encoding="utf8"))["glyphs"]


def mark_geometry(gap_strokes=0., scale=1.):
    """Mark lines in letter units (letter = unit box; above: y < 0, below: y > 1). gap: extra gap in strokes."""
    out = {}
    for v in ("i", "e", "o", "u", "zero"):
        g = G2[f"mark_{v}"]
        (y0, y1, x0, x1), (cy0, cy1, cx0, cx1) = g["box"], g["carrier_box"]
        ch, cw = cy1 - cy0, cx1 - cx0
        sk = TE.skeleton(f"mark_{v}") if g["path_in_heights"] > 0 else [[(.5, .5)]]
        above = y1 <= cy0 + .5 * ch
        mx0, mx1 = (x0 - cx0) / cw, (x1 - cx0) / cw
        my0, my1 = (y0 - cy0) / ch, (y1 - cy0) / ch
        cxm, cym = (mx0 + mx1) / 2, (my0 + my1) / 2
        hw, hh = (mx1 - mx0) / 2 * scale, (my1 - my0) / 2 * scale
        # keep the edge next to the letter where it was, grow away from it; then add the gap
        edge = my1 if above else my0
        cym = edge - hh if above else edge + hh
        shift = -gap_strokes * TX.LATIN_STROKE * XH_EM / EM_PER_H if above else gap_strokes * TX.LATIN_STROKE * XH_EM / EM_PER_H
        out[v] = [[(cxm + (x - .5) * 2 * hw, cym + (y - .5) * 2 * hh + shift) for x, y in l] for l in sk]
    return out


def to_canvas(lines, dx, dy, sx, sy, gw, gh):
    """Letter-unit lines placed at (dx, dy) px with unit size (sx, sy) px, in canvas units of gw x gh."""
    return [[((dx + x * sx) / gw, (dy + y * sy) / gh) for x, y in l] for l in lines]


def energy(lines, gw, gh):
    if not lines:
        return 0.
    d = np.asarray(fast.reader_desc(HR._tuples(lines), gw, gh, gw, gh, PAR), float)
    return float((d * d).sum())


# ---- running text: Globasa blocks (Tejameskri) and English letters (Latin)
tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
glb = " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S)).lower()
eng = " ".join(re.findall(r'xml:lang="en">\s*<seg>(.*?)</seg>', tmx, re.S)).lower()
eng = re.sub(r"<[^>]+>", " ", eng)
parses = B.load_parses()
seq = []                                         # Tejameskri line: (kind, letter, mark) ; kind full/coda/space
for w in B.WORD_RE.findall(re.sub(r"<[^>]+>", " ", glb)):
    els, _ = B.word_elements(w.replace("-", ""), parses)
    for e in els:
        if e[0] == "H":
            if e[1] in LET:
                seq.append(("full", e[1], "zero"))
        elif e[0] == "B":
            on, vow, fin = e[1] or "∅", e[3], e[4]
            if on in LET:
                seq.append(("full", on, None if vow == "a" else vow))
            if fin in CODA:
                seq.append(("coda", fin, None))
    seq.append(("space", None, None))
    if len(seq) > N_BLOCKS * 1.4:
        break
freq_on = Counter(s[1] for s in seq if s[0] == "full")
freq_mk = Counter(s[2] or "a" for s in seq if s[0] == "full")
eng_l = [c if "a" <= c <= "z" else " " for c in re.sub(r"\s+", " ", eng)][:N_BLOCKS * 3]
lat = {c: (l, w_, h_) for c, (l, w_, h_) in zip("abcdefghijklmnopqrstuvwxyz", HR.latin_skeleton_lines())}
SPACE_EM = fnt.getlength(" ") / 1000
BEAR = sum(n * (fnt.getlength(c) - (fnt.getbbox(c)[2] - fnt.getbbox(c)[0])) / 1000
           for c, n in Counter(x for x in eng_l if x != " ").items()) / sum(1 for x in eng_l if x != " ")


def tej_layout(h, marks, coda_rwf=.556):
    """Glyph boxes of the Tejameskri line at letter height h px: list of (kind, letter, mark, x0, width)."""
    em = h / EM_PER_H
    w = h * ASPECT
    x, out = 0., []
    for kind, c, mk in seq:
        if kind == "space":
            x += SPACE_EM * em
            continue
        ww = w if kind == "full" else w * coda_rwf
        out.append((kind, c, mk, x, ww))
        x += ww + BEAR * em
    return out


def tej_glyph_lines(item, h, marks):
    kind, c, mk, x0, ww = item
    ls = LET[c] if kind == "full" else CODA[c]
    out = [[(x0 + x * ww, y * h) for x, y in l] for l in ls]
    if mk:
        out += [[(x0 + x * ww, y * h) for x, y in l] for l in marks[mk]]
    return out


def clutter_tej(h, marks):
    """Mean clutter per onset letter and per mark state: neighbour energy in the target window / own energy."""
    em, w = h / EM_PER_H, h * ASPECT
    lay = tej_layout(h, marks)
    mg = MARGIN_EM * em
    top, bot = .45 * h, .45 * h                                   # mark zones above / below the letter
    gh = h + top + bot
    on_c, mk_c = Counter(), Counter()
    on_n, mk_n = Counter(), Counter()
    for i, it in enumerate(lay):
        if it[0] != "full":
            continue
        kind, c, mk, x0, ww = it
        wx0, wx1 = x0 - mg, x0 + ww + mg
        gw = wx1 - wx0
        nb = []
        for j in range(max(0, i - 3), min(len(lay), i + 4)):
            if j == i:
                continue
            for l in tej_glyph_lines(lay[j], h, marks):
                nb.append(l)
        own_mark = [[(x0 + x * ww, y * h) for x, y in l] for l in marks[mk]] if mk else []
        letter = [[(x0 + x * ww, y * h) for x, y in l] for l in LET[c]]
        tr = lambda ls: [[((x - wx0) / gw, (y + top) / gh) for x, y in l] for l in ls]
        e_self = energy(tr(letter), gw, gh)
        on_c[c] += energy(tr(nb + own_mark), gw, gh) / max(e_self, 1e-9)
        on_n[c] += 1
        if mk:
            e_mark = energy(tr(own_mark), gw, gh)
            mk_c[mk] += energy(tr(nb + letter), gw, gh) / max(e_mark, 1e-9)
            mk_n[mk] += 1
    return ({c: on_c[c] / on_n[c] for c in on_n}, {m: mk_c[m] / mk_n[m] for m in mk_n})


def clutter_lat():
    em = 16.
    gh = lat["a"][2]
    x, lay = 0., []
    for ch in eng_l:
        if ch == " ":
            x += SPACE_EM * em
            continue
        l, w_, _ = lat[ch]
        lay.append((ch, x, w_))
        x += w_
    mg = MARGIN_EM * em
    cl, n = Counter(), Counter()
    for i, (c, x0, w_) in enumerate(lay):
        wx0 = x0 - mg
        gw = w_ + 2 * mg
        tr = lambda ls, ox, ww: [[((ox + x * ww - wx0) / gw, y) for x, y in l] for l in ls]
        nb = []
        for j in range(max(0, i - 3), min(len(lay), i + 4)):
            if j != i:
                cj, xj, wj = lay[j]
                nb += tr(lat[cj][0], xj, wj)
        e_self = energy(tr(lat[c][0], x0, w_), gw, gh)
        cl[c] += energy(nb, gw, gh) / max(e_self, 1e-9)
        n[c] += 1
    return {c: cl[c] / n[c] for c in n}


def merge_lost(h, marks):
    """Per mark state: 1 if, drawn antialiased with Latin's stroke at this size over the typical letters, the mark
    merges with its letter or vanishes (frequency-weighted share of letters where it does)."""
    em, w = h / EM_PER_H, h * ASPECT
    pen = TX.LATIN_STROKE * XH_EM * em
    top = .45 * h
    W_, H_ = int(math.ceil(w + 2 * pen)) + 2, int(math.ceil(h * 1.9 + 2 * pen)) + 2

    def raster(ls):
        img = Image.new("L", (W_ * SS, H_ * SS), 0)
        d = ImageDraw.Draw(img)
        for l in ls:
            pts = [((pen + 1 + x * w) * SS, (pen + 1 + top + y * h) * SS) for x, y in l]
            if len(pts) > 1:
                d.line(pts, fill=255, width=max(1, int(round(pen * SS))))
            for px, py in pts:
                r = pen * SS / 2
                d.ellipse([px - r, py - r, px + r, py + r], fill=255)
        a = np.asarray(img.resize((W_, H_), Image.BOX)) > 127
        return a
    out = {}
    tot = sum(freq_on.values())
    for mk, ml in marks.items():
        bad = 0.
        for c, n in freq_on.items():
            L_, M_ = raster(LET[c]), raster(ml)
            if not M_.any():
                bad += n
                continue
            k_l = ndimage.label(L_, np.ones((3, 3)))[1]
            k_m = ndimage.label(M_, np.ones((3, 3)))[1]
            k_b = ndimage.label(L_ | M_, np.ones((3, 3)))[1]
            bad += n * (k_b < k_l + k_m)
        out[mk] = bad / tot
    return out


def pelli_cx(lines, w, h):
    return TX.perimetric(np.asarray(TE.draw(lines, False, w=int(w), h=int(h), pen=max(1, int(round(
        TX.LATIN_STROKE * XH_EM * 128))), m=12)) < 128) if lines else 1.


def conf(glyphs, sizes, gw, gh, cxv):
    M = np.asarray(fast.reader_conf([HR._tuples(g) for g in glyphs], [tuple(map(float, s)) for s in sizes],
                                    float(gw), float(gh), [float(c) for c in cxv],
                                    [float(t) for _, t in HR.line_transforms([[(0., 0.), (1., 1.)]])],
                                    float(HR.HUMAN_NOISE), PAR)).reshape(len(glyphs), len(glyphs))
    M = (M + M.T) / 2
    np.fill_diagonal(M, 0)
    return M


# complexity (Pelli) relative to Latin lowercase, both at the same em and pen (as tejameskri_v3_qap)
lat_cx_raw = {c: pelli_cx(l, w_ * 8, h_ * 8) for c, (l, w_, h_) in lat.items()}
LAT_REF_CX = float(np.mean(list(lat_cx_raw.values())))
emb = lat["a"][2] / 16
TJ_HPX = 8 * 16 * EM_PER_H                      # Tejameskri letter height at the Latin drawing scale (8 px per screen px)
CX_LET = {c: pelli_cx(l, TJ_HPX * ASPECT, TJ_HPX) / LAT_REF_CX for c, l in LET.items()}
lat_cx = {c: v / LAT_REF_CX for c, v in lat_cx_raw.items()}
fl = Counter(c for c in eng_l if c != " ")
LET_K = sorted(lat)


def latin_error(kappa, cl):
    l_ = [lat[c][0] for c in LET_K]
    sz = [(lat[c][1], lat[c][2]) for c in LET_K]
    gw, gh = max(s[0] for s in sz), max(s[1] for s in sz)
    cxv = [lat_cx[c] * (1 + kappa * cl[c]) for c in LET_K]
    M = conf(l_, sz, gw, gh, cxv)
    f = np.array([fl[c] for c in LET_K], float)
    f /= f.sum()
    return float((f[:, None] * M).sum())


def tej_error(h, kappa, cl_on, cl_mk, marks, lost):
    w = h * ASPECT
    letters = sorted(freq_on)
    cxv = [CX_LET[c] * (1 + kappa * cl_on.get(c, 0.)) for c in letters]
    M = conf([LET[c] for c in letters], [(w, h)] * len(letters), w, h, cxv)
    f = np.array([freq_on[c] for c in letters], float)
    f /= f.sum()
    e_on = float((f[:, None] * M + f[None, :] * M).sum() / 2)
    # marks: the block zone (letter + mark zones), mark states compared alone (the letter cancels; it crowds)
    top = .45
    states = ["a", "i", "e", "o", "u", "zero"]
    gh = h * (1 + 2 * top)
    gl = [[] if s == "a" else [[(x, (y + top) / (1 + 2 * top)) for x, y in l] for l in marks[s]] for s in states]
    cx_m = [1. if s == "a" else (1 + kappa * cl_mk.get(s, 0.)) for s in states]
    Mm = conf(gl, [(w, gh)] * len(states), w, gh, cx_m)
    fm = np.array([freq_mk[s] for s in states], float)
    fm /= fm.sum()
    e_mk = float((fm[:, None] * Mm + fm[None, :] * Mm).sum() / 2)
    e_mk += float(sum(fm[k] * lost[s] for k, s in enumerate(states) if s != "a"))
    return (e_on + e_mk) / 2, e_on, e_mk


VARIANTS = {"v2 marks as drawn": mark_geometry(0., 1.), "gap 1 stroke": mark_geometry(1., 1.),
            "gap 1 stroke, 1.5x": mark_geometry(1., 1.5)}
cl_lat = clutter_lat()
res = {"method": "see header of print_script/crowding_marks.py", "margin_em": MARGIN_EM, "kappas": KAPPAS,
       "latin_bar": {}, "variants": {}}
for k in KAPPAS:
    res["latin_bar"][k] = round(latin_error(k, cl_lat), 5)
print("Latin lowercase at 16 px/em, misreads per letter by crowding strength:", res["latin_bar"],
      f"(mean clutter {np.mean(list(cl_lat.values())):.2f})", flush=True)
for vn, marks in VARIANTS.items():
    rows = []
    for h in LADDER:
        cl_on, cl_mk = clutter_tej(h, marks)
        lost = merge_lost(h, marks)
        row = {"h": h, "px_per_em": round(h / EM_PER_H, 1), "mark_lost": {m: round(v, 3) for m, v in lost.items()},
               "clutter_onset_mean": round(float(np.mean(list(cl_on.values()))), 2),
               "clutter_mark": {m: round(v, 2) for m, v in cl_mk.items()}}
        for k in KAPPAS:
            e, eo, em_ = tej_error(h, k, cl_on, cl_mk, marks, lost)
            row[f"k{k}"] = {"unit": round(e, 5), "onset": round(eo, 5), "marks": round(em_, 5)}
        rows.append(row)
        print(f"{vn:20} h {h:2} px: " + "  ".join(f"k{k}: {row[f'k{k}']['unit']:.4f} (on {row[f'k{k}']['onset']:.4f}, "
                                                     f"mk {row[f'k{k}']['marks']:.4f})" for k in KAPPAS)
              + f"  lost {row['mark_lost']}", flush=True)
    summ = {}
    for k in KAPPAS:
        bar = res["latin_bar"][k]
        curve = [(r["h"], r[f"k{k}"]["unit"]) for r in rows]
        hmin = None
        for (h1, e1), (h2, e2) in zip(curve, curve[1:]):
            if e1 <= bar < e2:
                t = (math.log(bar) - math.log(e1)) / (math.log(e2) - math.log(e1))
                hmin = h1 + t * (h2 - h1)
        if hmin is None and curve[-1][1] <= bar:
            hmin = curve[-1][0]
        summ[k] = {"min_legible_h_px": round(hmin, 2) if hmin else None,
                   "px_per_em": round(hmin / EM_PER_H, 1) if hmin else None}
    res["variants"][vn] = {"ladder": rows, "summary": summ}
    print(f"{vn}: minimum legible size by crowding strength:", summ, flush=True)
with open(os.path.join(OUT, "crowding_marks.json"), "w", encoding="utf8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=1)
