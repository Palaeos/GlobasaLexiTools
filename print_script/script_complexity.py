# Perceptual and writing complexity of reading units per script, weighted by how often each unit occurs in the
# parallel Doxo texts (Doxo_passages.tmx), all set in one design family (Noto Sans) at the same font size.
# Perceptual: perimetric complexity P^2 / (4 pi A) (Pelli et al. 2006; normalised as in Watson 2012), ink
#   perimeter P estimated as pi/4 x the count of ink/background pixel edges (Crofton correction).
# Writing (proxy): pen path = P / 2 (centre-line length of a stroke shape, ends ignored) in em, and a lower bound
#   on pen lifts = connected ink components (8-connected) minus one.
# Size: ink height of the unit as a share of the em (how much of the type size the shape actually uses).
# Units: Latin, Cyrillic, Greek letters; Hiragana/Katakana; Kanji (ja) and Hanzi (zh) characters; Hangul syllable
# blocks; Devanagari aksharas (orthographic syllables). Tejameskri v2 consonants come from the skeletons read
# off the handwritten sheet by tejameskri_extract.py, redrawn at the Latin regular stroke width, weighted by onset
# frequency. Also writes out/script_units.json: the most frequent units per script (used by script_sizes.py).
# Writes print_script/out/script_complexity.json.
import collections
import json
import math
import os
import re
import sys

import numpy as np
import scipy.ndimage
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
EM = 128                                   # render size, px per em
NOTO = "/usr/share/fonts/truetype/noto/"
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"     # index 0 JP, 1 KR, 2 SC
FONTS = {"Latin": (NOTO + "NotoSans-Regular.ttf", 0), "Cyrillic": (NOTO + "NotoSans-Regular.ttf", 0),
         "Greek": (NOTO + "NotoSans-Regular.ttf", 0), "Kana": (CJK, 0), "Kanji (ja)": (CJK, 0),
         "Hanzi (zh)": (CJK, 2), "Hangul": (CJK, 1), "Devanagari": (NOTO + "NotoSansDevanagari-Regular.ttf", 0)}
LANG = {"Latin": "en", "Cyrillic": "ru", "Greek": "el", "Kana": "ja", "Kanji (ja)": "ja", "Hanzi (zh)": "zh",
        "Hangul": "ko", "Devanagari": "hi"}
C_ = "[क-हक़-य़]़?"
AKSHARA = re.compile(f"(?:{C_}्‍?)*{C_}[ा-ौॢॣ]?[ऀ-ः]?"
                     f"|[ऄ-औॠॡ][ऀ-ः]?|(?:{C_}्)+")


def units(script, text):
    if script == "Latin":
        return [c for c in text if "a" <= c.lower() <= "z"]
    if script == "Cyrillic":
        return [c for c in text if "Ѐ" <= c <= "ӿ"]
    if script == "Greek":
        return [c for c in text if "Ͱ" <= c <= "Ͽ" or "ἀ" <= c <= "῿"]
    if script == "Kana":
        return [c for c in text if "ぁ" <= c <= "ヿ" and c not in "・ー"]
    if script in ("Kanji (ja)", "Hanzi (zh)"):
        return [c for c in text if "一" <= c <= "鿿"]
    if script == "Hangul":
        return [c for c in text if "가" <= c <= "힣"]
    return AKSHARA.findall(text)


def tmx_text(lang):
    tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
    segs = re.findall(rf'xml:lang="{lang}">\s*<seg>(.*?)</seg>', tmx, re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", s) for s in segs)


def measure(ink):
    """Perimetric complexity, pen path (em), pen-lift lower bound, ink height (em) of a binary glyph image."""
    A = ink.sum()
    if A == 0:
        return None
    edges = (np.count_nonzero(ink[1:, :] != ink[:-1, :]) + np.count_nonzero(ink[:, 1:] != ink[:, :-1])
             + ink[0, :].sum() + ink[-1, :].sum() + ink[:, 0].sum() + ink[:, -1].sum())
    P = math.pi / 4 * edges
    _, n = scipy.ndimage.label(ink, structure=np.ones((3, 3)))
    ys = np.nonzero(ink.any(1))[0]
    return {"complexity": P * P / (4 * math.pi * A), "path_em": P / 2 / EM, "lifts": n - 1,
            "height_em": (ys[-1] - ys[0] + 1) / EM, "stroke_em": 2 * A / P / EM}


def render(font, text):
    img = Image.new("L", (EM * 4, EM * 2), 0)
    ImageDraw.Draw(img).text((EM // 2, EM * 3 // 2), text, font=font, fill=255, anchor="ls")
    return np.asarray(img) > 127


def summarise(rows):
    """rows: [(unit, weight, metrics)] -> frequency-weighted means and quartiles."""
    w = np.array([r[1] for r in rows], dtype=float)
    w /= w.sum()
    out = {"types": len(rows)}
    for k in ("complexity", "path_em", "lifts", "height_em", "stroke_em"):
        v = np.array([r[2][k] for r in rows], dtype=float)
        order = np.argsort(v)
        cum = np.cumsum(w[order])
        out[k] = {"mean": round(float((v * w).sum()), 3),
                  "q25": round(float(v[order][np.searchsorted(cum, .25)]), 3),
                  "q75": round(float(v[order][np.searchsorted(cum, .75)]), 3)}
    return out


result, top_units = {"method": "see header of print_script/script_complexity.py", "scripts": {}}, {}
for script, lang in LANG.items():
    counts = collections.Counter(units(script, tmx_text(lang)))
    path, idx = FONTS[script]
    font = ImageFont.truetype(path, EM, index=idx)
    rows = []
    for u, c in counts.items():
        m = measure(render(font, u))
        if m:
            rows.append((u, c, m))
    result["scripts"][script] = {"tokens": sum(counts.values()), "font": f"{os.path.basename(path)} [{idx}]",
                                 **summarise(rows)}
    top_units[script] = [u for u, _ in counts.most_common(200)]
    if script == "Hangul":          # letters (jamo) per block: initial + vowel (+ final); a compound vowel counts 1
        tot = sum(counts.values())
        result["scripts"][script]["letters_per_unit"] = round(
            sum(c * (2 + ((ord(u) - 0xAC00) % 28 > 0)) for u, c in counts.items()) / tot, 2)
    print(script, result["scripts"][script]["types"], "types, complexity",
          result["scripts"][script]["complexity"]["mean"], flush=True)

# Tejameskri v2 consonants: glyphs extracted from the sheet (tejameskri_extract.py), redrawn from their centre
# lines at one scale for the sheet and the Latin stroke width/x-height ratio; measured there (complexity_norm, path
# per glyph height, pieces). Sizes in em come from the sheet's own handwritten Latin labels matched to Noto Sans
# (tejameskri_extract.latin_scale), so each letter keeps its size next to Latin. Weighted by onset frequency.
TJ = json.load(open(os.path.join(OUT, "tejameskri_v2", "glyphs.json"), encoding="utf8"))["glyphs"]
onset = json.load(open(os.path.join(OUT, "block_stats.json"), encoding="utf8"))["rates_per_block"]["onset"]
lat = result["scripts"]["Latin"]
rows = []
for key, g in TJ.items():
    if g["kind"] != "consonant":
        continue
    m = {"complexity": g["complexity_norm"], "path_em": g["path_in_heights"] * g["height_em"],
         "lifts": g["pieces"] - 1, "height_em": g["height_em"] + lat["stroke_em"]["mean"],
         "stroke_em": lat["stroke_em"]["mean"]}
    rows.append((g["name"], onset.get(g["name"], 0) or 1e-6, m))
# calibration: the extracted glyphs are measured on centre-line redraws, the typeset scripts on font outlines.
# Latin lowercase is put through the same redraw pipeline (thin, prune, redraw at the Latin stroke / x-height ratio)
# and the Tejameskri values are scaled by Latin(outline) / Latin(pipeline), both weighted by English letter counts.
import importlib.util
_spec = importlib.util.spec_from_file_location("tx", os.path.join(HERE, "tejameskri_extract.py"))
tx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tx)
en_counts = collections.Counter(c for c in units("Latin", tmx_text("en")) if c.islower())
lat_font = ImageFont.truetype(FONTS["Latin"][0], EM)
x_bbox = lat_font.getbbox("x")
xh_px = x_bbox[3] - x_bbox[1]
pipe, outl = {}, {}
for ch in en_counts:
    ink = render(lat_font, ch)
    outl[ch] = measure(ink)["complexity"]
    ys, xs = np.nonzero(ink)
    g = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    sk = tx.prune(tx.zhang_suen(g), max(2, round(tx.SPUR * EM / 100)))
    scale = tx.NORM_H / g.shape[0]
    pen = tx.LATIN_STROKE * xh_px * scale        # Latin's own stroke, at this glyph's redraw scale
    canvas = Image.new("L", (int(g.shape[1] * scale + 3 * pen), int(tx.NORM_H + 3 * pen)), 0)
    dr = ImageDraw.Draw(canvas)
    for y, x in zip(*np.nonzero(sk)):
        cx, cy = x * scale + 1.5 * pen, y * scale + 1.5 * pen
        dr.ellipse([cx - pen / 2, cy - pen / 2, cx + pen / 2, cy + pen / 2], fill=255)
    pipe[ch] = tx.perimetric(np.asarray(canvas) > 127)
tot = sum(en_counts.values())
lat_outline = sum(outl[c] * n for c, n in en_counts.items()) / tot
lat_pipeline = sum(pipe[c] * n for c, n in en_counts.items()) / tot
CAL = lat_outline / lat_pipeline
rows = [(n_, w_, {**m_, "complexity": m_["complexity"] * CAL}) for n_, w_, m_ in rows]
result["calibration"] = {"latin_lowercase_outline": round(lat_outline, 3), "latin_lowercase_pipeline": round(lat_pipeline, 3),
                         "factor": round(CAL, 3)}
result["scripts"]["Tejameskri v2 (consonants)"] = {"tokens": None, "font": "glyphs extracted from the v2 sheet",
                                                   "uncalibrated_complexity": round(sum(
                                                       m_["complexity"] / CAL * w_ for _, w_, m_ in rows) / sum(
                                                       w_ for _, w_, _ in rows), 3),
                                                   **summarise(rows)}
print("Tejameskri v2", result["scripts"]["Tejameskri v2 (consonants)"]["complexity"]["mean"])
with open(os.path.join(OUT, "script_complexity.json"), "w", encoding="utf8") as fh:
    json.dump(result, fh, ensure_ascii=False, indent=1)
with open(os.path.join(OUT, "script_units.json"), "w", encoding="utf8") as fh:
    json.dump(top_units, fh, ensure_ascii=False)
