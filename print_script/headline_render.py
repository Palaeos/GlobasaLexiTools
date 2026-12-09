"""Vowels in the headline (user, 2026-12-08: "I would put the vowels in the headline"; v5 read as "a sea of shapes",
and words and morpheme boundaries should be visible). Prototype renders of one Doxo passage.

The headline is implicit (user, 2026-12-08: "the headline should be implicit from the placement of the vowel
markers"): no line is drawn; every vowel sign stands on one line just above the letters (clear of their top bars),
so the row of signs makes the headline. Morphemes and words are set apart by a spacing hierarchy (letter < morpheme
< word gap). The vowel of a block is written on that line over its letter (marks below the letters are gone):
  a   plain headline (the most frequent vowel: no sign)
  i   tick up at the letter's left      e   tick up at the right       (i/e: 24 minimal pairs, side only)
  u   caret at the left                 o   caret at the right         (o/u: 14, side only)
      tick vs caret separates the heavy pairs (i/u 48, i/o 46, e/o 43, e/u 32; vowel_mark_pairs.py)
  none  a short dash on the line (with no drawn roof, "no vowel" needs its own sign; a stays bare): cluster
        onsets, codas without a reduced form
  -n  a dot above the headline (bindu), at the letter's centre
Medials: the v2 one-stroke signs (r /, l \\, y chevron, w ring) hanging from the headline right of the onset, sized by
bits (.46 of the letter). Codas with a reduced form in the QAP set (l r m s) use it; other codas are letters + dash.
Letter sets: v2 (the sheet's letters upright, clean essences) and a QAP set (QAP_TAG, default _v5). Writes
out/fonts/headline{QAP_TAG}.png (line and mincho styles, 22 px/em, + Latin).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("QAP_TAG", "_v5")
sys.path.insert(0, HERE)
src = open(os.path.join(HERE, "font_styles.py"), encoding="utf8").read()
FS = {"__name__": "fs_headline", "__file__": os.path.join(HERE, "font_styles.py")}
exec(compile(src[:src.rindex("\nmain()")], "font_styles.py", "exec"), FS)
from PIL import Image, ImageDraw, ImageFont   # noqa: E402

DG, B = FS["DG"], FS["DG"].B
ES = DG._ES
PPEM, WPX, PITCH = float(os.environ.get("PPEM", 22)), int(os.environ.get("WPX", 470)), float(os.environ.get("PITCH", 1.75))
LET_GAP, MORPH_GAP, WORD_GAP = .12, .3, .7                  # em: letters, morphemes, words
LIFT = .3                                                   # the implicit headline: signs stand this far above the letters
DASH = .36                                                  # zero sign length (letter heights)
TICK, CARET_W, DOT_R = .22, .3, .07                         # in letter heights
N_END, N_X = .55, .95                                       # -n: vowel sign ends / dot centre (letter widths)
MED_H, MED_W = 1.89 / 4.11, .35                             # medial sign height (bits), slot width (letter widths)
# medial + coda (user, 2026-12-08: "when medials and codas cooccur, push the medial up into vowel line"; "the medials
# should not occupy the vowel marker space, but can overlap it when pushed by a coda"): a medial keeps its slot right
# of the onset; when a reduced coda follows, the coda takes that slot and pushes the medial up, SLOT_SEP clear of the
# coda's top, so it may overlap the vowel-marker band (vowel signs keep their full length over the onset).
# Codas without a reduced form (letter + dash) are full height: the medial keeps its slot. MED_LIFT=0: never pushed
MED_LIFT = os.environ.get("MED_LIFT", "1") == "1"
# vowel / -n signs from the search (VOWEL_CODE = out/vowel_code{TAG}.json, size SIGN_TICK; user, 2026-12-08: "refine
# the vowel markers and anusvara mark", "very restricted in their shapes"); unset: the hand signs below
import json                                                  # noqa: E402
import headline_signs as HS                                 # noqa: E402
VSIGN = VSIGN_N = None
if os.environ.get("VOWEL_CODE"):
    _vc = json.load(open(os.environ["VOWEL_CODE"], encoding="utf8"))
    _sz = os.environ.get("SIGN_TICK", min(_vc["sizes"], key=lambda k: _vc["sizes"][k]["best"]["cost"]))
    HS.TICK, HS.CARET_W = float(_sz), 1.36 * float(_sz)
    VSIGN, VSIGN_N = _vc["sizes"][_sz]["best"]["signs"], _vc["sizes"][_sz]["best"]["n"]
    print(f"vowel signs (tick {_sz}): {VSIGN}, -n {VSIGN_N}", flush=True)
if os.environ.get("HS_SIGNS") and VSIGN is None:           # vowel sign variants on the hand design (as saccade_info HS_SIGNS)
    VSIGN = dict(HS.HAND["signs"])
    VSIGN.update(json.loads(os.environ["HS_SIGNS"]))
    VSIGN_N = os.environ.get("HS_N", HS.HAND["n"])
    if os.environ.get("V_DOT_R"):
        HS.V_DOT_R = float(os.environ["V_DOT_R"])
SIDE = {"i": ("tick", .18), "e": ("tick", .82), "u": ("caret", .2), "o": ("caret", .8)}
MED = {"r": [[(.15, 1.), (.85, 0.)]], "l": [[(.15, 0.), (.85, 1.)]], "y": [[(0., 1.), (.5, 0.), (1., 1.)]],
       "w": [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in [k * math.pi / 6 for k in range(13)]]]}


def v2_set():
    out = {}
    for c in "bcdfghjklmnprstvwxyz":
        e = ES[f"consonant_{c}"]
        ls = [[tuple(p) for p in l] for l in e["lines"]]
        if e["round"]:
            ls = [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in [k * math.pi / 12 for k in range(25)]]] + ls[1:]
        w = DG_W.get(c, .75)
        out[c] = (w, ls)
    e = ES["consonant_w"]                                   # vowel carrier: v2 has standalone vowels; use the ring
    out["∅"] = (.75, [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in [k * math.pi / 12 for k in range(25)]]])
    return out


import json                                                  # noqa: E402
_sheet = json.load(open(os.path.join(DG.TX.OUT, "glyphs.json"), encoding="utf8"))["glyphs"]
DG_W = {k.split("_")[1]: max(.3, g["width_em"] / g["height_em"]) for k, g in _sheet.items() if k.startswith("consonant_")}
SETS = {"v2 letters": v2_set(), f"{os.environ['QAP_TAG'].strip('_')} letters": {c: (DG.ASPECT, ls) for c, ls in DG.LET.items()}}
# a feature-code letter set (code_assign.py): CODE_ASSIGN = path of its json, CODE_ROW = which result row (default
# the last); letters are feature codewords on the unit frame, drawn ASPECT wide; codas: letters + zero sign (the coda
# projection is not built yet). MED_MARKERS (block_code.py json) replaces the medial signs with the chosen markers.
import feature_params as FP                                  # noqa: E402  (the parameterized stroke features)
FEAT_GEOM = {"O": FP.RING}
if os.environ.get("CODE_ASSIGN"):
    _ca = json.load(open(os.environ["CODE_ASSIGN"], encoding="utf8"))["results"]
    _row = _ca[int(os.environ.get("CODE_ROW", len(_ca) - 1))]
    _realize = lambda code, rnd: [list(l) for l in FP.realize(code, {"round": float(rnd)})]   # circles realize squares
    for _rnd in ([False, True] if os.environ.get("ROUND") == "both" else [os.environ.get("ROUND") == "1"]):
        SETS[f"code λ{_row['lambda']:g}{' round' * _rnd}"] = {c: (FP.width_of(code), _realize(code, _rnd))
                                                             for c, code in _row["letters"].items()}
if os.environ.get("MED_MARKERS"):
    _mm = json.load(open(os.environ["MED_MARKERS"], encoding="utf8"))["medial_markers"]
    _mk = _mm["markers"]
    MED_H, MED_W = _mm.get("med_h", MED_H), _mm.get("slot_w", MED_W * .76) / .76      # slot drawn MED_W x .76 wide
    os.environ.setdefault("MED_GAP", str(_mm.get("gap", FP.SLOT_SEP)))                # as the markers were chosen
    _MG = {"v": [(.5, 0.), (.5, 1.)], "h": [(0., 0.), (1., 0.)], "p": [(0., 1.), (1., 0.)], "n": [(0., 0.), (1., 1.)],
           "o": FEAT_GEOM["O"], "d": [(.5, .5)]}
    if _mm.get("kind") == "features":                      # parameterized markers (feature_params on the slot frame)
        MED.update({m: [list(l) for l in FP.realize(code, {"round": float(_mm.get("round", True))})]
                    for m, code in _mk.items()})
    else:
        MED.update({m: [list(_MG[k]) for k in code] for m, code in _mk.items()})
SET_CODAS = {"v2 letters": {},                              # v2: codas are letters + zero sign
             f"{os.environ['QAP_TAG'].strip('_')} letters": {c: (DG.ASPECT * DG.RWF, [[tuple(p) for p in l] for l in ls])
                                                            for c, ls in DG.CODA.items()}}
SET_CODAS.update({k: {} for k in SETS if k.startswith("code")})
if os.environ.get("CODA_CODE"):                       # reduced codas as fragments of the code letters (coda_code.py)
    _cc = json.load(open(os.environ["CODA_CODE"], encoding="utf8"))
    _cw = DG.ASPECT * float(_cc.get("coda_w", os.environ.get("CODA_W", 4 / 9)))
    _ch = float(_cc.get("coda_h", 1.))                     # coda height, standing on the baseline
    for k in SETS:
        if k.startswith("code"):
            SET_CODAS[k] = {c: (_cw, [[(x * _cw, 1 - _ch + y * _ch) for x, y in l] for l in FP.realize(frag)])
                            for c, frag in _cc.get("codas", {}).items()}


# N_SLOT=bar|caret|stem|dot (user 2026-12-09: -n is a thin MARK in the coda slot): without a medial the mark overlaps the
# block's right side (zero extra advance, .6 x the coda width, coda zone y .55..1); with a medial it is drawn in the
# normal coda slot after the medial. Unset: the -n dot on the headline (what the saccade runs score by default).
N_SLOT = os.environ.get("N_SLOT")
N_DOT_W = float(os.environ.get("N_DOT_W", .15))
# N_DOT_R (letter heights): the coda dot is a filled disc of this radius (3-tuple point (x, y, r) = a disc), N_DOT_GAP clear of
# its onset and N_DOT_TRAIL before the next glyph (user 2026-12-09: fatter and further from its neighbours)
N_DOT_R = float(os.environ.get("N_DOT_R", 0))
N_DOT_GAP = float(os.environ.get("N_DOT_GAP", .08))
N_DOT_TRAIL = float(os.environ.get("N_DOT_TRAIL", N_DOT_GAP))
DOT_CY = .78
N_SHAPES = {"stem": [[(.5, .4), (.5, 1.)]], "bar": [[(0., .78), (1., .78)]], "caret": [[(0., 1.), (.5, .55), (1., 1.)]],
            "dot": [[(.5, .78)]]}


def blocks_of(word, parses):
    """Morphemes of a word, each a list of units: (letter, vowel or None, medial, n, reduced coda that follows)."""
    els = B.word_elements(word, parses)[0]
    morphs, cur = [], []
    for e in els:
        if e[0] == "|":
            morphs.append(cur)
            cur = []
        elif e[0] == "H":
            cur.append((e[1], "zero", "", False, False))
        elif e[0] == "B":
            on, med, v, fin = e[1] or "∅", e[2], e[3], e[4]
            cur.append((on, v, med, fin == "n", fin if fin in CODAS else ""))
            if fin and fin != "n":
                cur.append(("coda:" + fin, None, "", False, False) if fin in CODAS else (fin, "zero", "", False, False))
    morphs.append(cur)
    return [m for m in morphs if m]


CODAS = {}


def unit_lines(u, letters):
    """(width in letter heights, polylines in letter heights, y down from the headline; roof (x0, x1) or None)."""
    c, v, med, n, coda = u
    n_dot = bool(n) and bool(N_SLOT)                        # -n drawn in the coda position (N_SLOT=dot)
    lift = bool(med) and (bool(coda) or n_dot) and MED_LIFT  # medial + coda / -n dot: the coda pushes the medial up (stacked)
    if c.startswith("coda:"):
        w, ls = CODAS[c[5:]]
        return w, [list(l) for l in ls], None
    w, ls = letters[c]
    out = [[(x * w, y) for x, y in l] for l in ls]
    width = w
    if med:
        x0 = w + float(os.environ.get("MED_GAP", FP.SLOT_SEP if os.environ.get("CODE_ASSIGN") else .08))
        # pushed: the coda takes the slot, the medial rises above it (SLOT_SEP clear of the coda's top) and may
        # overlap the vowel-marker band; the block then ends at the letter (the coda follows in the slot)
        top = ((DOT_CY - N_DOT_R if N_DOT_R and N_SLOT == "dot" else min(yy for l in N_SHAPES[N_SLOT] for _, yy in l)) if n_dot else min(yy for l in CODAS[coda][1] for _, yy in l)) if lift else 0.
        push = max(0., MED_H - (top - FP.SLOT_SEP)) if lift else 0.
        out += [[(x0 + x * MED_W * .76, y * MED_H - push) for x, y in l] for l in MED[med]]
        width = w if lift else x0 + MED_W * .76              # the slot's real right edge (gap included)
    y = -LIFT                                               # the implicit headline
    # every sign stands on a dash along the line (a piece of the headline, so the eye completes the line); the vowel
    # is the dash's ending: none = plain dash, i / e = tick up at the left / right end, u / o = a bump at the left /
    # right; a = no sign. -n (user, 2026-12-08: "the anusvara mark should be placed to be less intrusive on the
    # saccade"): a dot ON the line at the block's right end, never above the band (a lone salient blob in the gap
    # between lines would pull the eye and make the band taller); the dash shortens to leave room for it
    # with -n the vowel sign ends at N_END and the dot sits at N_X (user, 2026-12-08: "the anusvara overlapping with
    # the vowel marker": at .66 / .9 the dot, ~2.6 strokes wide, fused with the tick or caret of e / o)
    if VSIGN is not None:                                   # searched signs (vowel_code.py, headline_signs.py)
        out += [[(x * w, yy) for x, yy in l] for l in HS.sign_lines(VSIGN.get(v), VSIGN_N if n and not N_SLOT else None, w, LIFT)]
        if not (n and N_SLOT):
            return width, out, None
    x0, x1 = w * .12, (w * N_END if n else w * .88)
    if VSIGN is None and (v == "zero" or v in SIDE):
        if v == "zero":
            out.append([(x0, y), (x1, y)])
        else:
            kind, fx = SIDE[v]
            left = fx < .5
            if kind == "tick":
                out.append([(x0, y - TICK), (x0, y), (x1, y)] if left else [(x0, y), (x1, y), (x1, y - TICK)])
            else:
                c = x0 + CARET_W / 2 if left else x1 - CARET_W / 2
                out.append([(x0, y)] * (not left) + [(c - CARET_W / 2, y), (c, y - TICK), (c + CARET_W / 2, y)]
                           + [(x1, y)] * left)
    if n and N_SLOT:
        # user 2026-12-09: -n is a thin mark (dot) in the coda position; with a medial the medial is stacked above it
        # (same column, pushed up above); without one it takes a narrow coda slot (N_DOT_W letter widths) or, with
        # N_OVERLAP=1, no extra advance (over the block's right side)
        disc = N_DOT_R and N_SLOT == "dot"
        if med:
            xs = w + float(os.environ.get("MED_GAP", FP.SLOT_SEP if os.environ.get("CODE_ASSIGN") else .08))
            cw = MED_W * .76                               # the medial's column
            if disc:
                out.append([(xs + cw / 2, DOT_CY, N_DOT_R)])
                width = max(width, xs + max(cw, 2 * N_DOT_R + N_DOT_TRAIL))
            else:
                out += [[(xs + x * cw, yy) for x, yy in l] for l in N_SHAPES[N_SLOT]]
                width = max(width, xs + cw)             # the block ends at its slot's right edge (the dot has no unit of its own)
        elif os.environ.get("N_OVERLAP") == "1":
            tw = .6 * w * (5 / 9)
            out += [[(w - tw + x * tw, yy) for x, yy in l] for l in N_SHAPES[N_SLOT]]
        elif disc:
            out.append([(w + N_DOT_GAP + N_DOT_R, DOT_CY, N_DOT_R)])
            width = w + N_DOT_GAP + 2 * N_DOT_R + N_DOT_TRAIL
        else:
            cw = N_DOT_W * w
            out += [[(w + .02 + x * cw, yy) for x, yy in l] for l in N_SHAPES[N_SLOT]]
            width = w + .02 + cw
    elif n:
        out.append([(w * N_X, y)])                          # a 1-point line: drawn as a dot, on the line
    return width, out, None


def render(text, letters, h, st, width_px, pitch_em):
    em = h / DG.EM_PER_H
    parses = B.load_parses()
    ok = set(letters) | set("aeiou")
    words = []
    for w in B.WORD_RE.findall(text.lower()):
        w = "".join(ch for ch in w.replace("-", "") if ch in ok)
        if w:
            words.append([[unit_lines(u, letters) + (u[0].startswith("coda:") or bool(u[2]),) for u in m]
                          for m in blocks_of(w, parses)])
    lg, mg, wg = LET_GAP * em, MORPH_GAP * em, WORD_GAP * em
    wlen = lambda w: sum(sum(u[0] * h for u in m) + lg * (len(m) - 1) for m in w) + mg * (len(w) - 1)
    lines, cur, x = [], [], 0.
    for w in words:
        if cur and x + wlen(w) > width_px:
            lines.append(cur)
            cur, x = [], 0.
        cur.append(w)
        x += wlen(w) + wg
    lines.append(cur)
    top = (LIFT + TICK + .1) * h                            # room above the letters for the vowel signs
    margin = .25 * h
    H = int(margin * 2 + top + (len(lines) - 1) * pitch_em * em + 1.1 * h) + 1
    SS = FS["SS"]
    img = Image.new("L", (int(width_px + 2 * margin) * SS, H * SS), 255)
    dr = ImageDraw.Draw(img)
    rdot = FS["stem_px"](h) * st["weight"] * 1.3 * SS
    for i, ln in enumerate(lines):
        x, y0 = margin, margin + top + i * pitch_em * em
        for w in ln:
            for mi, m in enumerate(w):
                roof = None
                for ui, (uw, ls, has_roof, _) in enumerate(m):
                    pts = [[((x + gx * h) * SS, (y0 + gy * h) * SS) for gx, gy, *_ in l] for l in ls]
                    rads = [l[0][2] * h * SS if len(l[0]) > 2 else None for l in ls]
                    for k_, l in enumerate(ls):           # solid blobs from the signs (n identical points, radius (n - 2) / 100)
                        if len(l) >= 3 and len(l[0]) == 2 and all(tuple(q) == tuple(l[0]) for q in l):
                            pts[k_], rads[k_] = pts[k_][:1], (len(l) - 2) / 100. * h * SS
                    FS["draw_glyph"](dr, [p for p in pts if len(p) > 1], 0, 0, 1, 1, h * SS, st)
                    for p, rd_ in zip(pts, rads):
                        if len(p) == 1:
                            r_ = rd_ or rdot                  # a filled disc of the given radius, else the pen-width dot
                            dr.ellipse([p[0][0] - r_, p[0][1] - r_, p[0][0] + r_, p[0][1] + r_], fill=0)
                    x_end = x + uw * h
                    nxt_roof = ui + 1 < len(m) and m[ui + 1][2]
                    if has_roof and os.environ.get("DRAWN_HEADLINE") == "1":   # the drawn variant (off: implicit)
                        r0 = x if roof is None else roof
                        r1 = x_end + (lg if nxt_roof else 0.)
                        FS["draw_glyph"](dr, [[(r0 * SS, y0 * SS), (r1 * SS, y0 * SS)]], 0, 0, 1, 1, h * SS, st)
                        roof = None
                    # a coda or a medial stands the slot separation from its neighbours on both sides (implicit
                    # crowding; user, 2026-12-08: medials crowded complex letters) in code sets
                    near = ui < len(m) - 1 and (m[ui + 1][3] or m[ui][3])
                    sep = FP.SLOT_SEP * h if (near and os.environ.get("CODE_ASSIGN")) else lg
                    x = x_end + (sep if ui < len(m) - 1 else 0.)
                x += mg if mi < len(w) - 1 else 0.
            x += wg
    return img.resize((int(width_px + 2 * margin), H), Image.LANCZOS)


if os.environ.get("ONLY_LAST") == "1":                    # interim sheets: the feature-code set only (v2 / QAP columns dropped)
    SETS = {k: SETS[k] for k in list(SETS)[-1:]}
text = FS["doxo_passage"]()
f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", 15)
h = PPEM * DG.EM_PER_H
rows_img = []
LAT_PPEM = float(os.environ.get("LATIN_PPEM", PPEM))       # Latin at the size where it is equally legible (interim_render.py)
LAT_NOTE = os.environ.get("LATIN_NOTE", "same px/em")
n_words = len(text.split())


def ink_area(im):
    """Text-block area (px^2) per 100 words at this size: line width x the height of the inked rows (line pitch in)."""
    import numpy as np
    a = np.asarray(im) < 200
    rows = np.flatnonzero(a.any(1))
    return WPX * (rows[-1] - rows[0] + 1) / n_words * 100


for style in ("line", "mincho"):
    st = FS["STYLES"][style]
    cols = []
    for name, letters in SETS.items():
        CODAS.clear()
        CODAS.update(SET_CODAS[name])
        im = render(text, letters, h, st, WPX, PITCH)
        cols.append((im, f"{style}: {name}, vowels on an implicit headline", ink_area(im)))
    lat = FS["render_latin"](" ".join(text.split()), LAT_PPEM, FS["LATIN_FONT"][style], WPX)
    cols.append((lat, f"Latin x{LAT_PPEM / PPEM:.2f} ({LAT_PPEM:.1f} px/em; {LAT_NOTE})", ink_area(lat)))
    lat_area = cols[-1][2]
    cc = []
    for im, title, ar in cols:
        c = Image.new("L", (max(im.width, 470), im.height + 44), 255)
        c.paste(im, (0, 22))
        d_ = ImageDraw.Draw(c)
        d_.text((4, 3), title, fill=0, font=f)
        d_.text((4, im.height + 24), f"ink area {ar / 1000:.1f}k px2 per 100 words; x{ar / lat_area:.2f} of Latin", fill=0, font=f)
        cc.append(c)
    cols = cc
    W = sum(c.width for c in cols) + 20 * len(cols)
    row = Image.new("L", (W, max(c.height for c in cols)), 255)
    x = 0
    for c in cols:
        row.paste(c, (x, 0))
        x += c.width + 20
    rows_img.append(row)
sheet = Image.new("L", (max(r.width for r in rows_img), sum(r.height for r in rows_img) + 30), 255)
y = 0
for r in rows_img:
    sheet.paste(r, (0, y))
    y += r.height + 30
out = os.path.join(HERE, "out", "fonts", f"headline{os.environ['QAP_TAG']}{os.environ.get('OUT_TAG', '')}.png")
sheet.save(out)
print("wrote", out, sheet.size)


# ---- key sheet (KEY_OUT=path.png): onsets with Latin labels, vowel marks on one onset, medials, codas, -n with and
# without a medial, example blocks; at the sample's scale (PPEM). KEY_STAGE labels the set (never a v2 name).
if os.environ.get("KEY_OUT"):
    name = list(SETS)[-1]
    letters = SETS[name]
    CODAS.clear()
    CODAS.update(SET_CODAS[name])
    st = FS["STYLES"]["line"]
    ok = set(letters) | set("aeiou")
    onset = "k" if "k" in letters else next(c for c in letters if c != "∅")
    GROUPS = [
        ("onsets (+ a)", [(c + "a" if c != "∅" else "a") for c in letters]),
        (f"vowel marks on {onset}", [onset + v for v in "aieou"] + ["tre" if "t" in letters else onset + "r"]),
        ("medials (slot right of the onset)", [onset + m + "a" for m in "rlyw"]),
        ("codas (slot right of the vowel)", [onset + "a" + c for c in "lrms"]),
        ("medial stacked above a coda (coda pushes the medial up)", [onset + "r" + "al", onset + "yam", onset + "was", onset + "lar"]),
        ("-n: a dot in the coda position, without / with a medial (stacked)", [onset + "an", onset + "ran", "ban", "bran"]),
        ("zero sign (virama): alone on a letter (k, t), then rarer codas as a full letter + the zero sign (-k -t -p -b), and one with a medial",
         [onset, "t" if "t" in letters else onset] + [onset + "a" + c for c in "ktpb"] + [onset + "rak"]),
        ("example blocks", ["kran", "tre", "bon", "kal", "nur", "sim"]),
    ]
    wcell, hh = int(h * 3.3), None
    rows = []
    for title, words in GROUPS:
        cells = []
        for w in words:
            if not set(w) <= ok:
                continue
            im = render(w, letters, h, st, wcell, PITCH)
            c = Image.new("L", (max(im.width, 70), im.height + 24), 255)
            c.paste(im, (0, 0))
            ImageDraw.Draw(c).text((6, im.height + 4), w if w != "a" or title != "onsets (+ a)" else "a", fill=0, font=f)
            cells.append(c)
        per_row = 10
        for k0 in range(0, len(cells), per_row):
            chunk = cells[k0:k0 + per_row]
            rw = Image.new("L", (max(760, sum(c.width for c in chunk) + 8 * len(chunk) + 8), max(c.height for c in chunk) + 24), 255)
            if k0 == 0:
                ImageDraw.Draw(rw).text((6, 2), title, fill=0, font=f)
            x = 8
            for c in chunk:
                rw.paste(c, (x, 24))
                x += c.width + 8
            rows.append(rw)
    stage = os.environ.get("KEY_STAGE", os.environ["QAP_TAG"])
    head = f"Key: letter set {stage}; drawn at {PPEM:g} px/em (same scale as the sample); Latin spelling under each block"
    sheet = Image.new("L", (max(r.width for r in rows), sum(r.height for r in rows) + 30), 255)
    ImageDraw.Draw(sheet).text((6, 4), head, fill=0, font=f)
    y = 30
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet.save(os.environ["KEY_OUT"])
    print("wrote key", os.environ["KEY_OUT"], sheet.size)
