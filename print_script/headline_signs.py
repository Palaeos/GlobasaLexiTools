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
X0, X1 = float(os.environ.get("HS_X0", .12)), float(os.environ.get("HS_X1", .88))   # env: end-position tests (2026-12-10); defaults unchanged
# HS_ROW_W (letter heights; unset = off): one fixed mark-row width centred over every onset, narrow ones included (marks keep
# the same size and spacing on every letter); sign_lines then returns x in the letter's own widths, the row hanging over a narrow letter
VOWEL_SIGNS = ["dash", "tick-L", "tick-C", "tick-R", "caret-L", "caret-C", "caret-R"]
# double marks (user, 2026-12-10: "double dots and double ticks ... options in the design space"): position LR = both ends at
# once (dot-LR: two discs, tick-LR: two ticks on the dash). Not in VOWEL_SIGNS, so searches that enumerate it are unchanged;
# DOUBLE_SIGNS lists them. Double dots take their own radius V_DOT2_R (unset: V_DOT_R, so nothing changes).
V_DOT2_R = float(os.environ["V_DOT2_R"]) if os.environ.get("V_DOT2_R") else None   # None: the single-dot radius V_DOT_R (read at call time)
DOUBLE_SIGNS = ["dot-LR", "tick-LR"]
N_SIGNS = ["dot", "tick", "caret"]
# -n signs that do not crowd the vowel marks (user, 2026-12-10; DECISIONS.md open question): new kinds, the existing ones are
# unchanged. They stand at the line's right end (N_X) with the vowel sign squeezed to N_END as for the tick, except "fused".
#   down   a stroke hanging DOWN from the line (vowel ticks point up), NDOWN long into the space between line and letter
#   ring   a small hollow circle on the line (radius NRING_R letter heights; vowel dots are filled)
#   chev   an inverted caret (a chevron pointing down) hanging from the line
#   diag   a short slanted stroke crossing down from the line
#   fused  no extra mark: -n changes the vowel's own sign, one rule for all: ticks hang down instead of standing up, filled dots
#          become rings of the same outer radius, a (no mark) + n = a down tick at N_X; the sign keeps its full range
NDOWN = float(os.environ.get("NDOWN", .16))
NRING_R = float(os.environ.get("NRING_R", .08))
NEW_N_SIGNS = ["down", "ring", "chev", "diag", "fused"]
# middle -n signs (user, 2026-12-10: "no sign below the onset and none above the vowel marks", vowel marks never vary with -n): the
# -n mark stands at the centre of the slot between the vowel marks' ends (L and R), no squeeze, no line of its own:
#   mid       a tick at the centre, in the same height band as the vowel ticks (a + n = this tick alone)
#   midring / midchev / midqdiag  a hollow ring, an up chevron, a short slanted stroke at the centre (for comparison)
#   middown   a stroke hanging from the line into the gap above the letter (works with dot vowels, which have no line)
MID_N_SIGNS = ["mid", "midring", "midchev", "middiag", "middown"]
ROW_W = float(os.environ["HS_ROW_W"]) if os.environ.get("HS_ROW_W") else None
# SIGN_SET=file.json (sign_search.py): {"vowels": {name: lines}}, used as the sign "set:<name>"; x in letter heights from the row's centre, y in
# letter heights from the implicit headline (negative = up)
SIGN_SET = {}
if os.environ.get("SIGN_SET"):
    import json
    with open(os.environ["SIGN_SET"], encoding="utf8") as _fh:
        SIGN_SET = json.load(_fh).get("vowels", {})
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


def _ring(xc, y, w, r, n=16):
    return [[(xc + r * math.cos(2 * math.pi * k / n) / w, y + r * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]]


def _fused_lines(v_sign, w, lift):
    """-n fused into the vowel sign: ticks hang down, filled dots become rings; bare a + n = a down tick at N_X."""
    y = -lift
    out = []
    if not v_sign:
        return [[(N_X, y), (N_X, y + NDOWN)]]
    kind, _, pos = v_sign.partition("-")
    if kind != "dot":
        out.append([(X0, y), (X1, y)])
    for q in ("L", "R") if pos == "LR" else (pos,):
        if kind == "dot":
            r = V_DOT2_R if pos == "LR" and V_DOT2_R is not None else V_DOT_R
            out += _ring({"L": X0 + r / w, "C": (X0 + X1) / 2, "R": X1 - r / w}[q], y, w, r)
        elif kind == "tick":
            xc = {"L": X0, "C": (X0 + X1) / 2, "R": X1}[q]
            out.append([(xc, y), (xc, y + TICK)])
        elif kind == "caret":
            hw = CARET_W / 2 / w
            xc = {"L": X0 + hw, "C": (X0 + X1) / 2, "R": X1 - hw}[q]
            out.append([(xc - hw, y), (xc, y + TICK), (xc + hw, y)])
    return out


def sign_lines(v_sign, n_sign, w, lift=LIFT):
    """Polylines of a block's headline signs (see _sign_lines); with HS_ROW_W the signs are laid out on a fixed-width row
    centred over the letter and mapped back to the letter's widths."""
    if ROW_W is None or abs(ROW_W - w) < 1e-12:
        return _sign_lines(v_sign, n_sign, w, lift)
    off = (w - ROW_W) / 2
    return [[((x * ROW_W + off) / w, y) for x, y in l] for l in _sign_lines(v_sign, n_sign, ROW_W, lift)]


def _sign_lines(v_sign, n_sign, w, lift=LIFT):
    """Polylines of a block's headline signs: v_sign (None = a) and n_sign (None = no -n), letter width w."""
    y = -lift
    out = []
    if v_sign and v_sign.startswith("set:"):
        return [[(.5 + a / w, y + b) for a, b in l] for l in SIGN_SET[v_sign[4:]]]
    if n_sign == "fused":
        return _fused_lines(v_sign, w, lift)
    x1 = N_END if n_sign and n_sign not in MID_N_SIGNS else X1       # the middle signs leave the vowel marks alone
    if v_sign:
        kind, _, pos = v_sign.partition("-")
        hw = CARET_W / 2 / w
        if kind == "cup":                         # user, 2026-12-28: "The e marker should use rounding": the two ticks and their line as one round cup
            out.append([((X0 + x1) / 2 - (x1 - X0) / 2 * math.cos(math.pi * k / 16), y - TICK + TICK * math.sin(math.pi * k / 16)) for k in range(17)])
        elif kind == "cupbig":                    # wider (the whole row) and deeper cup
            out.append([(.5 - .5 * math.cos(math.pi * k / 16), y - TICK + (TICK + .07) * math.sin(math.pi * k / 16)) for k in range(17)])
        elif kind == "cupflat":                   # the two ticks on their line, with rounded corners (radius .13)
            r_ = .13
            arc = lambda x_, s_: [(x_ - s_ * r_ / w * math.cos(math.pi / 2 * k / 6), y - r_ + r_ * math.sin(math.pi / 2 * k / 6)) for k in range(7)]
            out.append([(X0, y - TICK)] + arc(X0 + r_ / w, 1) + arc(x1 - r_ / w, -1)[::-1] + [(x1, y - TICK)])
        elif kind == "ring":                      # a hollow ring (radius .13)
            out += _ring((X0 + x1) / 2, y - .05, w, .13)
        elif kind != "dot":
            out.append([(X0, y), (x1, y)])
        if kind == "dot":                         # line bit absent: a filled disc at the top left / right (LR: both)
            for q in ("L", "R") if pos == "LR" else (pos,):
                r = V_DOT2_R if pos == "LR" and V_DOT2_R is not None else V_DOT_R
                xc = {"L": X0 + r / w, "C": (X0 + x1) / 2, "R": x1 - r / w}[q]
                out += disc(xc, y, w, r)
        elif kind == "tick":
            for q in ("L", "R") if pos == "LR" else (pos,):
                out += _tick({"L": X0, "C": (X0 + x1) / 2, "R": x1}[q], y, w)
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
    elif n_sign == "down":
        out.append([(N_X, y), (N_X, y + NDOWN)])
    elif n_sign == "ring":
        out += _ring(N_X, y, w, NRING_R)
    elif n_sign == "chev":
        hw = CARET_W / 2 / w
        xc = min(N_X, 1. - hw)
        out.append([(xc - hw, y), (xc, y + NDOWN), (xc + hw, y)])
    elif n_sign == "diag":
        out.append([(N_X - .05 / w, y), (N_X + .05 / w, y + NDOWN)])
    elif n_sign in MID_N_SIGNS:                    # the slot's centre, the vowel marks keep their full range
        xc = (X0 + X1) / 2
        if n_sign == "mid":
            out += _tick(xc, y, w)
        elif n_sign == "midring":
            out += _ring(xc, y, w, NRING_R)
        elif n_sign == "midchev":
            out += _caret(xc, y, w)
        elif n_sign == "middiag":
            out.append([(xc - .05 / w, y), (xc + .05 / w, y - TICK)])
        else:
            out.append([(xc, y), (xc, y + NDOWN)])
    return out


def positions(v_sign):
    """Where a sign's feature sits (for neighbour crowding): set of 'L' / 'C' / 'R'."""
    p = v_sign.partition("-")[2] if v_sign and "-" in v_sign else ""
    return set(p) if p == "LR" else {p} if p else set()          # LR (double marks): both ends
