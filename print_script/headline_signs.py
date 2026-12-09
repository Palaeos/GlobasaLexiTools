"""Headline signs: vowel and -n signs on the implicit headline (headline_render.py), from a very restricted inventory
(user, 2026-12-08: "the vowel markers should be very restricted in their shapes"):
  vowel sign  = the dash along the line, plain or with ONE tick (up) or ONE caret at its left end, centre or right end:
                dash, tick-L, tick-C, tick-R, caret-L, caret-C, caret-R; a = no sign (bare)
  -n          = one dot, tick or caret at the line's right end (the vowel sign then ends at N_END)
vowel_code.py chooses which vowel gets which sign; headline_render / block_code / saccade_info draw them from here.
Coordinates: x in letter widths (0..1 over the letter), y in letter heights (0 = letter top, negative = above).
"""
LIFT = .3                       # the implicit headline: signs stand this far above the letters
TICK, CARET_W = .22, .3         # tick height / caret width, letter heights
import math
import os
V_DOT_R = float(os.environ.get("V_DOT_R", .10))   # radius (letter heights) of a free vowel dot (kind "dot": no line, a filled disc)
N_END, N_X = float(os.environ.get("HS_N_END", .55)), float(os.environ.get("HS_N_X", .9))   # (env: the -n-above clearance tests)
N_BLOB_R = float(os.environ.get("HS_N_BLOB_R", .05))   # radius of the -n "blob" sign
# with -n: the vowel sign ends at N_END; the -n sign stands at N_X (letter widths)
X0, X1 = .12, .88
VOWEL_SIGNS = ["dash", "tick-L", "tick-C", "tick-R", "caret-L", "caret-C", "caret-R"]
N_SIGNS = ["dot", "tick", "caret"]
HAND = {"signs": {"zero": "dash", "i": "tick-L", "e": "tick-R", "u": "caret-L", "o": "caret-R"}, "n": "dot"}


def _tick(x, y, w):
    return [[(x, y), (x, y - TICK)]]


def _caret(xc, y, w):
    hw = CARET_W / 2 / w                       # caret half-width in letter widths
    return [[(xc - hw, y), (xc, y - TICK), (xc + hw, y)]]


def disc(xc, y, w, R, step=.045):
    """A solid disc: ONE blob line (round(R * 100) + 2 identical points; human_reader.split_blobs reads it as an
    isotropic blob, the renderer fills it). Replaces the concentric-ring model (user 2026-12-09: rings were wrong)."""
    return [[(xc, y)] * (round(R * 100) + 2)]


def sign_lines(v_sign, n_sign, w, lift=LIFT):
    """Polylines of a block's headline signs: v_sign (None = a) and n_sign (None = no -n), letter width w."""
    y = -lift
    out = []
    x1 = N_END if n_sign else X1
    if v_sign:
        kind, _, pos = v_sign.partition("-")
        hw = CARET_W / 2 / w
        if kind != "dot":
            out.append([(X0, y), (x1, y)])
        if kind == "dot":                         # line bit absent: a filled disc at the top left / right
            xc = {"L": X0 + V_DOT_R / w, "C": (X0 + x1) / 2, "R": x1 - V_DOT_R / w}[pos]
            out += disc(xc, y, w, V_DOT_R)
        elif kind == "tick":
            out += _tick({"L": X0, "C": (X0 + x1) / 2, "R": x1}[pos], y, w)
        elif kind == "caret":
            out += _caret({"L": X0 + hw, "C": (X0 + x1) / 2, "R": x1 - hw}[pos], y, w)
    if n_sign == "dot":
        out.append([(N_X, y)])
    elif n_sign == "blob":                        # a solid -n dot above the line (radius N_BLOB_R letter heights)
        out += disc(N_X, y, w, N_BLOB_R)
    elif n_sign == "tick":
        out += _tick(N_X, y, w)
    elif n_sign == "caret":
        out += _caret(min(N_X, 1. - CARET_W / 2 / w), y, w)
    return out


def positions(v_sign):
    """Where a sign's feature sits (for neighbour crowding): set of 'L' / 'C' / 'R'."""
    return {v_sign.partition("-")[2]} if v_sign and "-" in v_sign else set()
