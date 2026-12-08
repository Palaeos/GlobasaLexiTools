# Smallest comfortable legible size per script (user: each script needs to be scaled to it). Scripts do not
# share one size: letters with more detail per em need more pixels per em to be as easy to tell apart
# (Pelli et al. 2006: the size needed grows with complexity). Method: an ideal observer in SCREEN PIXELS
# (Pelli et al.; Watson & Ahumada): letters rendered as real pixel coverage at s px/em in their typographic
# placement, blurred by the eye (EYE_SIGMA px), white pixel noise; identification error from template
# distances (union bound). The noise is calibrated so Latin lowercase at LATIN_PX (low end of Butterick's
# 15-25 px screen body range) has TARGET_ERROR; each script's smallest comfortable size is the smallest
# px/em reaching the same error. (A first version used the cycles-per-em observer, which is nearly scale-
# invariant and gave Kana 8 px/em: the eye and the pixel grid must be physical.)
# Hangul is measured on syllable blocks (how Hangul is read), not isolated jamo.
# Writes print_script/out/script_sizes.json.
import json
import math
import os
import sys

import numpy as np
import scipy.ndimage
import scipy.stats
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibrate_sdf as C          # fonts and letter rendering (reruns the quick calibration)
import glyph_lib as GL

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
LATIN_PX = 16
SIZES = range(8, 57)
SETS = {
    "Latin": (C.FONTS["Latin"][0], "abcdefghijklmnopqrstuvwxyz"),
    "Latin caps": (C.FONTS["Latin"][0], "ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    "Hiragana": (C.FONTS["Kana"][0], "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"),
    "Katakana": (C.FONTS["Kana"][0], "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン"),
    "Hangul": (C.FONTS["Hangul"][0], "가나다라마바사아자차카타파하고노도로모보소오조초코토포호구누두루무부수우주추쿠투푸후한국어글"),
}
# most frequent Hanzi and Devanagari aksharas of the parallel Doxo texts (script_complexity.py); 50 units each
# to match the size of the Kana and Hangul sets, and 200 Hanzi to show how a larger inventory raises the size
_units = os.path.join(OUT, "script_units.json")
if os.path.exists(_units):
    _u = json.load(open(_units, encoding="utf8"))
    SETS["Hanzi (50)"] = ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "".join(_u["Hanzi (zh)"][:50]))
    SETS["Hanzi (200)"] = ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "".join(_u["Hanzi (zh)"][:200]))
    SETS["Devanagari (50)"] = ("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", _u["Devanagari"][:50])
else:
    print("(fallback: out/script_units.json missing; run script_complexity.py first for Hanzi and Devanagari)")
EYE_SIGMA = .6                 # optical blur of the eye in screen pixels (the viewing condition)
# at a glance (user: letters should look different at a glance): a brief or parafoveal look keeps only
# coarse shape. Letter identification uses a band near 3 cycles per letter (Solomon & Pelli 1994); the
# glance observer keeps about half that, a Gaussian low-pass of GLANCE_SIGMA_EM = 1 / (2 pi x 1.5 cycles/em)
# on top of the eye, with its own noise calibrated so Latin lowercase at LATIN_PX again has TARGET_ERROR.
GLANCE_SIGMA_EM = 1 / (2 * math.pi * 1.5)
TARGET_ERROR = .01             # "comfortable": 1% letter identification error, Latin lowercase at LATIN_PX


def pixel_letters(font, chars, px):
    """Letters as real screen-pixel coverage at px px/em (area average of the fine render), in their
    typographic placement (shared ascent/descent), padded to one common size: physical images, NOT rescaled
    to a canvas, so smaller letters really carry less signal."""
    imgs = []
    for ch in chars:
        ink, _ = C.letter_field(font, ch, px)
        if ink is None:
            continue
        h, w = ink.shape[0] // C.FINE, ink.shape[1] // C.FINE
        imgs.append(ink[:h * C.FINE, :w * C.FINE].reshape(h, C.FINE, w, C.FINE).mean((1, 3)))
    H, W = max(i.shape[0] for i in imgs), max(i.shape[1] for i in imgs)
    out = np.zeros((len(imgs), H + 4, W + 4), dtype=np.float32)
    for k, im in enumerate(imgs):
        x0 = (W - im.shape[1]) // 2 + 2
        out[k, 2:2 + im.shape[0], x0:x0 + im.shape[1]] = im
    return out


def glance_sigma(px):
    return math.hypot(EYE_SIGMA, GLANCE_SIGMA_EM * px)


def letter_distances(font, chars, px, sigma=EYE_SIGMA):
    """Pairwise Euclidean distances of the eye-blurred pixel images (ideal-observer template distances)."""
    imgs = pixel_letters(font, chars, px)
    pad = int(3 * sigma)
    imgs = np.pad(imgs, ((0, 0), (pad, pad), (pad, pad)))
    blurred = np.stack([scipy.ndimage.gaussian_filter(im, sigma) for im in imgs]).reshape(len(imgs), -1)
    D = torch.cdist(torch.from_numpy(blurred), torch.from_numpy(blurred)).numpy()
    np.fill_diagonal(D, np.inf)
    return D


def identification_error(D, noise):
    """Mean letter identification error of the ideal observer under white pixel noise of sd `noise`
    (union bound: sum over competitors of Phi(-d / 2 sigma), capped at 1)."""
    return float(np.mean(np.minimum(1, scipy.stats.norm.cdf(-D / (2 * noise)).sum(1))))


# calibrate the noise so Latin lowercase at the anchor size has the target error
D_latin = letter_distances(*SETS["Latin"], LATIN_PX)
lo, hi = 1e-3, 1e3
for _ in range(60):
    mid = math.sqrt(lo * hi)
    lo, hi = (mid, hi) if identification_error(D_latin, mid) < TARGET_ERROR else (lo, mid)
NOISE = lo
D_glance = letter_distances(*SETS["Latin"], LATIN_PX, glance_sigma(LATIN_PX))
lo, hi = 1e-4, 1e3
for _ in range(60):
    mid = math.sqrt(lo * hi)
    lo, hi = (mid, hi) if identification_error(D_glance, mid) < TARGET_ERROR else (lo, mid)
GLANCE_NOISE = lo


def distinctness(font, chars, px):
    """1 - identification error at the calibrated noise (higher = more legible)."""
    return 1 - identification_error(letter_distances(font, chars, px), NOISE)


target = distinctness(*SETS["Latin"], LATIN_PX)
result = {"anchor": f"Latin lowercase at {LATIN_PX} px/em, {TARGET_ERROR:.0%} error", "noise_sd": NOISE,
          "eye_sigma_px": EYE_SIGMA,
          "glance_sigma_em": GLANCE_SIGMA_EM, "glance_noise_sd": GLANCE_NOISE, "target_distinctness": target, "scripts": {}}
for name, (font, chars) in SETS.items():
    curve = {px: distinctness(font, chars, px) for px in SIZES}
    ok = [px for px, v in curve.items() if v >= target]
    size = min(ok) if ok else max(SIZES)
    result["scripts"][name] = {"px_per_em": size, "reached": bool(ok),
                               "distinctness_at": {str(k): round(v, 3) for k, v in curve.items() if k % 4 == 0}}
    print(f"{name:11} smallest comfortable size {size:2d} px/em{'' if ok else ' (fallback: target not reached; capped)'}"
          f"  distinctness at 16 px {curve[16]:.3f} (target {target:.3f})", flush=True)
with open(os.path.join(OUT, "script_sizes.json"), "w", encoding="utf8") as fh:
    json.dump(result, fh, ensure_ascii=False, indent=1)
