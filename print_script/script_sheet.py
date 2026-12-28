"""Sheet of a whole letter set (user, 2026-12-28: "The results should include the whole script including vowels, medials and codas"):
onsets, vowel signs, medials, codas, medial + coda stacks, rare codas with the zero sign, and a running text, drawn from the geometry the
saccade score uses (saccade_info.py SHEET_DUMP=dump.json). STYLE=plain: the scored strokes; soft: the same strokes with rounded outer
corners (a render style only; not scored). Usage: script_sheet.py dump.json out.png "title" [plain|soft]"""
import json
import math
import sys

from PIL import Image, ImageDraw, ImageFont

dump, out, title = sys.argv[1:4]
STYLE = sys.argv[4] if len(sys.argv) > 4 else "plain"
d = json.load(open(dump))
if d.get("ends"):
    import typography
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SS = 3                                             # supersampling
W, HMAX = 1500, 3200
font = lambda s: ImageFont.truetype(F, s * SS)
img = Image.new("L", (W * SS, HMAX * SS), 255)
dr = ImageDraw.Draw(img)
PEN = .115                                         # stroke width, letter heights
ROUND = .2                                         # soft: corner radius, letter heights


def chains(lines):
    """Join two-stroke corners into polylines (soft style): only vertices where exactly two stroke ends meet."""
    ls = [[tuple(round(v, 4) for v in p) for p in l] for l in lines]
    while True:
        ends = {}
        for i, l in enumerate(ls):
            if len(l) > 1 and l[0] != l[-1]:
                for e in (0, -1):
                    ends.setdefault(l[e], []).append((i, e))
        def touches(p):
            n = 0
            for l in ls:
                for a, b in zip(l, l[1:]):
                    L = math.dist(a, b)
                    if L > 1e-6 and min(math.dist(p, a), math.dist(p, b)) > 1e-3 and abs(math.dist(p, a) + math.dist(p, b) - L) < 1e-3:
                        n += 1
            return n
        m = next((v for p, v in ends.items() if len(v) == 2 and v[0][0] != v[1][0] and not touches(p)), None)
        if m is None:
            return ls
        (i, a), (j, b) = m
        A = ls[i] if a == -1 else ls[i][::-1]
        B = ls[j] if b == 0 else ls[j][::-1]
        ls = [l for k, l in enumerate(ls) if k not in (i, j)] + [A + B[1:]]


def soften(l):
    if len(l) < 3 or len(l) > 12:
        return l
    o = [l[0]]
    for p, q, r in zip(l, l[1:], l[2:]):
        a, b = math.dist(p, q), math.dist(q, r)
        if min(a, b) < 1e-6:
            continue
        k = min(ROUND, .45 * a, .45 * b)
        s = (q[0] + (p[0] - q[0]) * k / a, q[1] + (p[1] - q[1]) * k / a)
        e = (q[0] + (r[0] - q[0]) * k / b, q[1] + (r[1] - q[1]) * k / b)
        o += [tuple((1 - t) ** 2 * s[c] + 2 * t * (1 - t) * q[c] + t * t * e[c] for c in (0, 1)) for t in [n / 8 for n in range(9)]]
    return o + [l[-1]]


def move(l, f):
    """The line with its points moved; a pen width per point (typography.py) stays."""
    return [(*f(p[0], p[1]), *p[2:]) for p in l]


def draw(lines, x, y, h):
    """Lines in letter heights at (x, y = letter top), letter height h px."""
    if any(len(l[0]) > 2 and l[0][2] < 0 for l in lines):      # flat / soft stroke ends (typography.py)
        typography.paint(img, lines, x * SS, y * SS, h * SS, d.get("ends") == "soft")
        return
    w = max(1, round(PEN * h * SS))
    disc = [l for l in lines if len(l) > 2 and all(math.dist(p, l[0]) < 1e-6 for p in l)]      # solid dots: n equal points
    rest = [l for l in lines if l not in disc]
    for l in disc:
        r = (len(l) - 2) / 100 * h * SS
        cx, cy = (x + l[0][0] * h) * SS, (y + l[0][1] * h) * SS
        dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
    for l in ([soften(c) for c in chains(rest)] if STYLE == "soft" else rest):
        P = [((x + p[0] * h) * SS, (y + p[1] * h) * SS) for p in l]
        if len(l[0]) > 2:                                      # pen width per point: a tapered piece between two discs
            R = [PEN * h * SS / 2 * p[2] for p in l]
            for (a, b), (c, e), r, q in zip(P, P[1:], R, R[1:]):
                L = math.hypot(c - a, e - b)
                if L > 1e-6:
                    nx, ny = (b - e) / L, (c - a) / L
                    dr.polygon([(a + nx * r, b + ny * r), (c + nx * q, e + ny * q), (c - nx * q, e - ny * q), (a - nx * r, b - ny * r)], fill=0)
            for (a, b), r in zip(P, R):
                dr.ellipse((a - r, b - r, a + r, b + r), fill=0)
            continue
        dr.line(P, fill=0, width=w, joint="curve")
        for a, b in P:
            dr.ellipse((a - w / 2, b - w / 2, a + w / 2, b + w / 2), fill=0)


def row(label, items, y, h=46, cell=68):
    dr.text((20 * SS, (y - 48) * SS), label, font=font(15), fill=90)
    x = 24
    for lines, adv, lab in items:
        c = max(cell, adv * h + 26)
        if x + c > W - 10:
            x, y = 24, y + h + 62
        draw(lines, x + (c - adv * h) / 2, y, h)
        dr.text(((x + c / 2) * SS, (y + h + 20) * SS), lab, font=font(14), fill=60, anchor="mm")
        x += c
    return y + h + 116


G = d["glyphs"]
by = {}
for g in G:
    by.setdefault((g["onset"], tuple(g["marks"])), g)
it = lambda g, lab: (g["lines"], g["adv"], lab)
VOW = {"i", "e", "o", "u", "zero"}
dr.text((20 * SS, 14 * SS), title, font=font(20), fill=0)
order = "∅tsmdklnfbhprygjxcwvz"
y = row("Onsets (with a: no vowel sign)", [(o["lines"], o["adv"], o["onset"]) for c in order for o in d["onsets"] if o["onset"] == c], 100)
v = [it(by[c, m], f"{c.replace('∅', '')}{lab}") for c in "∅td" for m, lab in (((), "a"), (("i",), "i"), (("e",), "e"), (("o",), "o"), (("u",), "u"), (("zero",), "-")) if (c, m) in by]
y = row("Vowel signs; - = zero sign (no vowel)", v, y)
med = [next((g for g in G if g["marks"] and mk in g["marks"] and not any(m.startswith("c:") for m in g["marks"]) and g["onset"] == c), None)
       for mk, cs in (("r-", "tpk"), ("l-", "pkf"), ("y-", "∅bs"), ("w-", "∅ks")) for c in cs]
y = row("Medials r, l, y, w (as they occur in words)", [it(g, g["latin"] if isinstance(g["latin"], str) else f"{g['onset'].replace('∅', '')}{next(m for m in g['marks'] if m[-1] == '-')[0]}{next((m for m in g['marks'] if m in 'ieou'), 'a')}") for g in med if g], y)
cod = []
for m in ("n_thin", "l", "r", "m", "s"):
    c = by[None, (m,)]
    o = by.get(("t", ()))
    off = o["adv"] + d["gap"]
    cod.append((o["lines"] + [move(l, lambda a, b: (a + off, b)) for l in c["lines"]], off + c["adv"], "ta" + m[0]))
stk = [next((g for g in G if any(x == "c:" + m for x in g["marks"])), None) for m in "nlrms"]
lab = lambda g: g["onset"].replace("∅", "") + next(m for m in g["marks"] if m[-1] == "-")[0] + next((m for m in g["marks"] if m in VOW), "a") + next(m for m in g["marks"] if m[:2] == "c:")[2:]
y = row("Codas -n -l -r -m -s; then medial stacked above a coda", cod + [it(g, lab(g)) for g in stk if g], y)

# punctuation (user, 2026-12-28: "The preview should be aware of headings and punctuation"): the familiar marks in the script's pen, letter
# heights (provisional shapes, not optimised and not in the saccade score). They turn with their line
def _dot(x, y, r=.085):
    return [(x, y)] * (round(r * 100) + 2)


def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


_TK = [[(.05, 0.), (.05, .24)], [(.25, 0.), (.25, .24)]]
PUNCT = {".": ([_dot(.09, .94)], .18), ",": ([[(.13, .9), (.03, 1.16)]], .18), ":": ([_dot(.09, .38), _dot(.09, .94)], .18),
         ";": ([_dot(.12, .38), [(.13, .9), (.03, 1.16)]], .2), "!": ([[(.09, 0.), (.09, .62)], _dot(.09, .94)], .18),
         "?": ([_arc(.22, .22, .2, .22, 180, 405) + [(.22, .62)], _dot(.22, .94)], .44), "\u2026": ([_dot(.09, .94), _dot(.36, .94), _dot(.63, .94)], .72),
         "(": ([_arc(.3, .5, .28, .62, 235, 125)], .2), ")": ([_arc(-.1, .5, .28, .62, -55, 55)], .2),
         "\u2014": ([[(0., .55), (.6, .55)]], .6), "-": ([[(0., .55), (.28, .55)]], .28), '"': (_TK, .3), "'": (_TK[:1], .1)}
PUNCT.update({"\u201c": PUNCT['"'], "\u201d": PUNCT['"'], "\u2018": PUNCT["'"], "\u2019": PUNCT["'"], "\u2013": PUNCT["\u2014"]})


if d.get("ends", "round") != "round":                # the punctuation gets the same stroke ends
    typography.ENDS = d["ends"]
    PUNCT = {c: (typography.finished(l, sign=True), w) for c, (l, w) in PUNCT.items()}
LATIN = 1.25                                       # type size of words kept in Latin script, letter heights: capitals and strokes near the script's own


def token(t):
    """(lines, width) of a word with its punctuation, letter heights."""
    ls, x = [], 0.
    for part in (t["pre"], None, t["post"]):
        if part is None:
            for g in t["glyphs"]:
                ls += [move(l, lambda a, b: (a + x, b)) for l in g["lines"]]
                x += g["adv"] + d["gap"]
        for c in part or "":
            if c not in PUNCT:
                print(f"(fallback: no sign for {c!r}, left out)")
                continue
            p, w = PUNCT[c]
            ls += [move(l, lambda a, b: (a + x + .05, b)) for l in p]
            x += w + .05 + d["gap"]
    return ls, x


SENTENCE = 1.6                                     # word space after a sentence (no capitals show its start, user 2026-12-28)
SQUEEZE = .22                                      # justified lines may also close their word spaces by this share to take one more word
MARK_ROOM = .73                                    # room for the vowel signs, so that lines facing signs to signs stand as far apart as feet to feet


def text(y, h, x0, x_end, latin, rongo, blocks=None):
    """The document: title and headings larger on lines of their own, paragraphs indented at their own reading side. rongo: every second line
    turned 180 degrees with its Latin gloss (user, 2026-12-28; from the top left downwards); the order starts again upright, left to right, after every explicit break:
    heading, paragraph, line break (user, 2026-12-28)."""
    rows = []                                                # (kind, first of its block, letter height, [(x, token, lines)])
    def justified(cur, avail, H):
        """Word positions with the spaces stretched or closed in proportion, first and last word at the edges."""
        S = sum(q[4] for q in cur[:-1])
        r = 1 + (avail - (cur[-1][0] + cur[-1][3] - d["gap"] * H)) / S if S else 1.
        o, u = [], cur[0][0]
        for _, t_, l_, w_, s_ in cur:
            o.append((u, t_, l_))
            u += w_ + s_ * r
        return o

    for b in blocks or d["blocks"]:
        H = h * {"title": 1.7, "heading": 1.3, "para": 1., "line": 1.}[b["kind"]]
        x, cur = (.9 * H if b["kind"] == "para" else 0.), []
        first = True
        for t in b["tokens"]:
            ls, wd = token(t) if t["glyphs"] or t["pre"] or t["post"] else ([], font(round(H * LATIN)).getlength(t["latin"]) / SS / H + d["gap"])
            wd = max(wd, (font(12).getlength(t["latin"]) / SS + 2) / H) if latin else wd
            sp = d["space"] * H * (SENTENCE if t["post"][:1] in (".", "!", "?", "\u2026") and t["post"] else 1.)
            avail, body = x_end - x0, b["kind"] in ("para", "line")
            if cur and x + wd * H > avail:
                over, S = x + (wd - d["gap"]) * H - avail, sum(q[4] for q in cur)
                loose = (avail - (x - cur[-1][4] - d["gap"] * H)) / max(1e-6, S - cur[-1][4])
                if body and len(cur) > 1 and over <= SQUEEZE * S and over / S < loose:      # the word still fits
                    rows.append((b["kind"], first, H, justified(cur + [(x, t, ls, wd * H, sp)], avail, H)))
                    x, cur, first = 0., [], False
                    continue
                if body and len(cur) > 1:     # justified body text (user, 2026-12-28): the word spaces share the rest; not the last line
                    cur = justified(cur, avail, H)
                rows.append((b["kind"], first, H, [q[:3] for q in cur]))
                x, cur, first = 0., [], False
            cur.append((x, t, ls, wd * H, sp))
            x += wd * H + sp
        if cur:
            rows.append((b["kind"], first, H, [q[:3] for q in cur]))
    side = lambda H, marks: MARK_ROOM * H if marks else (24 if latin else .2 * H)       # room above / below a line: its vowel signs, or its feet and gloss
    turned, prev = False, None
    y += side(rows[0][2], True)
    for n, (kind, first, H, items) in enumerate(rows):
        head = kind in ("title", "heading")
        turned = rongo and not (first or head) and not prev[1]
        if prev:
            y += side(prev[2], prev[1]) + side(H, not turned) + (.9 * h if head and first else .55 * h if first and kind == "para" else 0) + (.2 * h if prev[0] in ("title", "heading") and not head else 0)
        for x, t, ls in items:
            if turned:
                draw([move(l, lambda a, b: (-a, 1 - b)) for l in ls], x_end - x, y, H)
            else:
                draw(ls, x0 + x, y, H)
            if latin and t.get("reading"):                   # the reading of a Latin-script name, small, in the script (below its descenders)
                hs, u, dyr = 13, 0., .28 * H + 14
                for g in t["reading"]:
                    if turned:
                        draw([move(l, lambda a, b: (-a, 1 - b)) for l in g["lines"]], x_end - x - u, y - dyr - hs, hs)
                    else:
                        draw(g["lines"], x0 + x + u, y + H + dyr, hs)
                    u += (g["adv"] + d["gap"]) * hs
            for size, tx, fill, dy in ([(round(H * LATIN), t["latin"], 0, None)] if not t["glyphs"] and not ls else [(12, t["latin"], 130, 14)] if latin else []):
                f_ = font(size)
                tw, th = int(f_.getlength(tx)) + 2 * SS, round(size * 1.5) * SS
                t_ = Image.new("L", (tw, th), 255)
                ImageDraw.Draw(t_).text((0, th / 2 + (H / 2 * SS if dy is None else 0)), tx, font=f_, fill=fill, anchor="lm" if dy else "ls")   # Latin words: capitals on the letters' foot line
                yc = y + H / 2 if dy is None else (y - dy if turned else y + H + dy)
                img.paste(t_.rotate(180) if turned else t_, (round((x_end - x) * SS) - tw if turned else round((x0 + x) * SS), round(yc * SS) - th // 2))
        y += H
        prev = (kind, turned, H)
    return y + 24


rongo = len(sys.argv) > 5 and sys.argv[5] == "rongorongo"
dr.text((20 * SS, (y - 48) * SS), "Doxo text" + (", rongorongo: from the top left down; every second line is turned 180 degrees and read right to left; every paragraph starts upright from the left" if rongo else ""),
        font=font(15), fill=90)
y = text(y - 20, 32, 30, W - 30, True, rongo)
dr.text((20 * SS, (y + 20) * SS), "small", font=font(15), fill=90)
y = text(y + 40, 16, 30, 760, False, rongo, d.get("small_blocks"))
if y > HMAX:
    print(f"(text cut off at {HMAX} px: lower SHEET_WORDS)")
img.crop((0, 0, W * SS, int(min(y, HMAX) * SS))).resize((W, int(min(y, HMAX))), Image.LANCZOS).save(out)
print("wrote", out)
