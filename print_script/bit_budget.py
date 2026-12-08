"""Bit budget of the derivative script (user, 2026-12-08: "explicitly make use of the bit budget").

Each block slot has an information DEMAND and its visual form an information SUPPLY; ink should follow demand.

Demand (bits per block that has the slot; blocks of Doxo words weighted by freq_blend, so the text's topics do not
decide; lexicon = Doxo words + word list):
  H        the slot's entropy
  H|block  given the other slots of the same block
  H|word   given the rest of the word: among lexicon words identical except in this slot of this block, how
           uncertain the slot is (frequency-weighted). These are the bits the glyph itself must carry; context
           (the rest of the word) supplies the rest.
Supply: mutual information the reader (human_reader, Rust) transmits about the slot's alternatives, under the
slot's own prior, at letter heights SIZES px, foveal noise (x1) and typical crowded noise (x3: the crowding load
of a glyph 1-2 deg from fixation in saccade_info). Channels as written now:
  onset   the bare onset letters (block canvas, no marks)
  marks   vowel (+ -n, + ay/aw where the layout's config has them) as mark states on the zero onset
  coda    which reduced coda sign (l r m s), given that there is one (the extra column is visible)
  medial  which medial (r l y w), given that there is one: as now (full letter + virama) and as one-stroke
          primitives (| - / \\), the minimal form the budget asks for
Ink: stroke length per glyph in letter heights (prior-weighted). Report: demand, supply, surplus = supply - H|word
(> 0: the glyph carries more than context leaves open; ink can go), ink per bit, and the ink share each slot
would get if ink followed H|word. Writes out/bit_budget.json.
"""
import ast
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import blockgram as B                  # noqa: E402
import derivative_glyphs as DG         # noqa: E402
import freq_blend                      # noqa: E402
import human_reader as HR              # noqa: E402
import tejameskri_essence as TE        # noqa: E402
import tejameskri_extract as TX        # noqa: E402

HR.CURVE_TURN = math.inf                # angle = curve, as the optimisers
SIZES = [int(v) for v in os.environ.get("SIZES", "13,11,9").split(",")]
NOISE_X = [1., 3.]
TW = [w for _, w in HR.line_transforms([[(0., 0.), (1., 1.)]])]

# one definition: confusion_to_p and complexity from saccade_info.py (read, not run)
_ns = {"np": np, "TE": TE, "TX": TX, "XH_EM": DG.XH_EM}
for node in ast.parse(open(os.path.join(HERE, "saccade_info.py"), encoding="utf8").read()).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("confusion_to_p", "complexity"):
        exec(compile(ast.Module([node], []), "saccade_info.py", "exec"), _ns)
confusion_to_p, complexity = _ns["confusion_to_p"], _ns["complexity"]
LAT_REF_CX = float(np.mean([complexity(l, w * 8, h * 8) for l, w, h in HR.latin_skeleton_lines(screen=16)]))

L = DG.layout(13)
K = DG.CONFIGS[L["config"]]
PARSES = B.load_parses()
BLEND = freq_blend.load()["weights"]


# ---- demand
def blocks_of(w):
    """Blocks of a word as (onset, medial, vowel, final) tuples ('' when empty); None if unsegmentable."""
    try:
        els = B.word_elements(w, PARSES)[0]
    except Exception:
        return None
    return [(e[1] or "", e[2] or "", e[3] or "", e[4] or "") for e in els if e[0] == "B"]


def mark_value(b):
    """What the marks write for a block under the layout's config (vowel, -n, ay/aw)."""
    marks, _ = DG.mark_state((b[1], b[2], b[3] if b[3] in ("n", "y", "w") else ""), K)
    return tuple(sorted(marks))


SLOTS = {"onset": lambda b: b[0] or "∅",
         "marks": mark_value,
         "coda": lambda b: b[3] if b[3] in DG.CODA else None,          # None: slot absent in this block
         "medial": lambda b: b[1] or None}

lex = {w for w in BLEND if w.isalpha()} | {w.strip().lower() for w in __import__("pandas").read_csv(
    os.path.join(ROOT, "word-list.csv"), usecols=["Word"])["Word"].dropna().astype(str) if w.strip().isalpha()}
ok = set(DG.LET) | set("aeiou")
words = {}
for w in lex:
    if set(w) <= ok:
        bl = blocks_of(w)
        if bl:
            words[w] = bl
p_w = {w: BLEND.get(w, 0.) for w in words}
floor = min(v for v in p_w.values() if v > 0) / 10
p_w = {w: (v or floor) for w, v in p_w.items()}           # word-list words absent from the blend: a small floor
Z = sum(p_w.values())
p_w = {w: v / Z for w, v in p_w.items()}


def H(counter):
    t = sum(counter.values())
    return -sum(c / t * math.log2(c / t) for c in counter.values() if c > 0) if t else 0.


demand = {}
for s, f in SLOTS.items():
    tot, uncond = 0., Counter()
    by_block, by_word = defaultdict(Counter), defaultdict(Counter)
    occ = []
    for w, bl in words.items():
        vals = [f(b) for b in bl]
        for k, (b, v) in enumerate(zip(bl, vals)):
            if v is None:
                continue
            uncond[v] += p_w[w]
            rest_b = tuple(x for i, x in enumerate(b) if i != {"onset": 0, "medial": 1, "coda": 3}.get(s, 2)) \
                if s != "marks" else (b[0], b[3] if b[3] in DG.CODA else "")
            by_block[rest_b][v] += p_w[w]
            key = (tuple(tuple(x) if i != k else ("?",) + rest_b for i, x in enumerate(bl)))
            by_word[key][v] += p_w[w]
            occ.append((p_w[w], rest_b, key))
            tot += p_w[w]
    hb = {k: H(c) for k, c in by_block.items()}
    hw = {k: H(c) for k, c in by_word.items()}
    demand[s] = {"H": H(uncond), "H|block": sum(p * hb[rb] for p, rb, _ in occ) / tot,
                 "H|word": sum(p * hw[kk] for p, _, kk in occ) / tot,
                 "per_word": tot, "values": len(uncond),
                 "prior": {repr(k): v / tot for k, v in uncond.items()}}

# ---- supply
z = DG.zone(L["h"], L["scale"])
rows = 1 + 2 * z
ASPECT = DG.ASPECT


def conf_p(glyphs, widths, h, noise_x, canvas_rows):
    """Reader misread matrix P(read j | shown i) at letter height h px."""
    sizes = [(h * ASPECT * u, h * canvas_rows) for u in widths]
    gw, gh = max(s_[0] for s_ in sizes), h * canvas_rows
    cx = [complexity(g, 8 * w_, 8 * gh, LAT_REF_CX) for g, (w_, _) in zip(glyphs, sizes)]
    return confusion_to_p(HR.confusion(glyphs, sizes, gw, gh, cx, HR.HUMAN_NOISE * noise_x), TW)


def mi(glyphs, widths, prior, h, noise_x, canvas_rows):
    """Reader mutual information (bits) about the alternatives, at letter height h px."""
    P = conf_p(glyphs, widths, h, noise_x, canvas_rows)
    q0 = np.asarray(prior, float) / np.sum(prior)
    q = q0 @ P
    with np.errstate(divide="ignore", invalid="ignore"):
        return float((q0 * np.nansum(np.where(P > 0, P * np.log2(P / q[None]), 0), 1)).sum())


def ink(glyphs, widths, prior, canvas_rows):
    """Prior-weighted stroke length in letter heights."""
    q0 = np.asarray(prior, float) / np.sum(prior)
    return float(sum(p * sum(math.hypot((x1 - x0) * ASPECT * u, (y1 - y0) * canvas_rows)
                             for l in g for (x0, y0), (x1, y1) in zip(l, l[1:]))
                     for p, g, u in zip(q0, glyphs, widths)))


def prior_of(s, keys):
    pr = demand[s]["prior"]
    return [pr.get(repr(k), 1e-6) for k in keys]


on_keys = sorted(k for k in DG.LET if repr(k) in demand["onset"]["prior"])
mk_keys = sorted((eval(k) for k in demand["marks"]["prior"]), key=repr)
co_keys = sorted(c for c in DG.CODA if repr(c) in demand["coda"]["prior"])
me_keys = sorted(eval(k) for k in demand["medial"]["prior"])
PRIM = [[[(.5, 0.), (.5, 1.)]], [[(0., .5), (1., .5)]], [[(0., 1.), (1., 0.)]], [[(0., 0.), (1., 1.)]]]
coda_canvas = lambda c: [[(x, (y + z) / rows) for x, y in l] for l in DG.CODA[c]]
channels = {
    "onset": ([DG.block_glyph((c, ()), L) for c in on_keys], [1.] * len(on_keys), prior_of("onset", on_keys), rows),
    "marks": ([DG.block_glyph(("∅", k), L) for k in mk_keys], [1.] * len(mk_keys), prior_of("marks", mk_keys), rows),
    "coda": ([coda_canvas(c) for c in co_keys], [DG.RWF] * len(co_keys), prior_of("coda", co_keys), rows),
    "medial (full letter, now)": ([DG.block_glyph((c, ("zero",)), L) for c in me_keys], [1.] * len(me_keys),
                                  prior_of("medial", me_keys), rows),
    "medial (one stroke)": ([[[(x, (1 + z + y * .25 - .25 + 0.) / rows) for x, y in l] for l in PRIM[i % 4]]
                             for i, _ in enumerate(me_keys)], [DG.RWF] * len(me_keys), prior_of("medial", me_keys),
                            rows),
}
slot_of = lambda ch: ch.split()[0]
res = {"layout": {k: v for k, v in L.items() if k != "marks"}, "sizes_px": SIZES, "noise_x": NOISE_X,
       "demand": {s: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items() if k != "prior"}
                  for s, d in demand.items()}, "channels": {}}
print(f"layout h {L['h']}: {L['config']}, {L['side']}, x{L['scale']}; {len(words)} lexicon words")
print(f"{'slot':8} {'per word':>15} {'values':>6} {'H':>6} {'H|block':>8} {'H|word':>7}")
for s, d in demand.items():
    print(f"{s:8} {d['per_word']:15.3f} {d['values']:6} {d['H']:6.2f} {d['H|block']:8.2f} {d['H|word']:7.2f}")
print("\nsupply (bits the reader transmits) at h px x noise; surplus vs H|word; ink in letter heights")
for ch, (gl, wd, pr, cr) in channels.items():
    d = demand[slot_of(ch)]
    row = {"ink": round(ink(gl, wd, pr, cr), 3), "supply": {}}
    for h in SIZES:
        for nx in NOISE_X:
            row["supply"][f"h{h}_noise{nx:g}"] = round(mi(gl, wd, pr, h, nx, cr), 3)
    sup13 = row["supply"][f"h{SIZES[0]}_noise{NOISE_X[-1]:g}"]
    row["surplus_vs_H_word"] = round(sup13 - d["H|word"], 3)
    row["ink_per_supplied_bit"] = round(row["ink"] / max(sup13, 1e-6), 3)
    res["channels"][ch] = row
    print(f"  {ch:27} ink {row['ink']:5.2f} | " + " ".join(f"{k} {v:4.2f}" for k, v in row["supply"].items())
          + f" | need {d['H|word']:.2f} (H {d['H']:.2f}) -> surplus {row['surplus_vs_H_word']:+.2f} at "
            f"h{SIZES[0]} crowded")
# ink budget: per block, ink spent on each slot now vs ink in proportion to the bits it must carry
now = {s: res["channels"][c]["ink"] * demand[s]["per_word"]
       for s, c in (("onset", "onset"), ("marks", "marks"), ("coda", "coda"), ("medial", "medial (full letter, now)"))}
need = {s: demand[s]["H|word"] * demand[s]["per_word"] for s in now}
tot_ink, tot_need = sum(now.values()), sum(need.values())
res["ink_budget"] = {s: {"ink_share_now": round(now[s] / tot_ink, 3), "bits_share": round(need[s] / tot_need, 3)}
                     for s in now}
print("\nink budget per word (share of ink now vs share of the bits the glyphs must carry, H|word):")
for s, v in res["ink_budget"].items():
    print(f"  {s:8} ink {v['ink_share_now']:.2f}  bits {v['bits_share']:.2f}  "
          f"-> {'over' if v['ink_share_now'] > 1.25 * v['bits_share'] else 'under' if v['ink_share_now'] < .8 * v['bits_share'] else 'balanced'}")

# ---- onset letters: featural rule (user, 2026-12-08). A derived onset letter doubles a simple letter or attaches a
# piece of >= 2 strokes; a ONE-stroke difference between two onset letters is acceptable only when the pair has no
# minimal pairs (letter names such as iwe / ive do not count). Stroke difference: straight strokes (collinear runs on
# the half-unit node grid) in the symmetric difference of the two skeletons, upright and turned 180 deg (turned
# boustrophedon lines); minimal pairs: lexicon words identical except for this letter at one position (block onset
# or half-block consonant), excluding letter names; weight = sum of the smaller word probability of each pair.
_wl = __import__("pandas").read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
LETTER_NAMES = {str(w).strip().lower() for w, t in zip(_wl["Word"], _wl["TranslationEng"])
                if str(t).startswith("n: letter ")}
# proper names (user, 2026-12-08: deysi / deyzi is not a minimal pair): Doxo words never written in lowercase and not
# in the word list are names, not words (Deyzi); a word-list word used as a name too (deysi, daisy) stays a word
_tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
_raw = re.findall(r"[A-Za-z]+", re.sub(r"<[^>]+>", " ", " ".join(
    re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', _tmx, re.S))))
_lower = {t for t in _raw if t.islower()}
_wordlist = {str(w).strip().lower() for w in _wl["Word"]}
PROPER_NAMES = {t.lower() for t in _raw if t[0].isupper()} - _lower - _wordlist


def unit_segments(lines):
    """Skeleton as a set of half-unit grid steps ((x0, y0), (x1, y1)), sorted endpoints."""
    out = set()
    for l in lines:
        for (x0, y0), (x1, y1) in zip(l, l[1:]):
            n = max(1, round(max(abs(x1 - x0), abs(y1 - y0)) / .5))
            pts = [(round((x0 + (x1 - x0) * k / n) * 2) / 2, round((y0 + (y1 - y0) * k / n) * 2) / 2)
                   for k in range(n + 1)]
            out |= {tuple(sorted((a_, b_))) for a_, b_ in zip(pts, pts[1:]) if a_ != b_}
    return out


def strokes(segs):
    """Number of straight strokes: maximal collinear chains of half-unit steps."""
    segs = set(segs)
    n = 0
    while segs:
        (a_, b_) = segs.pop()
        d = (b_[0] - a_[0], b_[1] - a_[1])
        n += 1
        for end, sgn in ((b_, 1), (a_, -1)):
            cur = end
            while True:
                nxt = (cur[0] + sgn * d[0], cur[1] + sgn * d[1])
                k = tuple(sorted((cur, nxt)))
                if k not in segs:
                    break
                segs.remove(k)
                cur = nxt
    return n


XFORM = {"upright": lambda x, y: (x, y), "turned": lambda x, y: (1 - x, 1 - y),
         "mirrored": lambda x, y: (1 - x, y), "flipped": lambda x, y: (x, 1 - y)}


def shape_diff(la, lb, how="upright"):
    """Straight strokes in the symmetric difference of two skeletons, lb transformed."""
    return strokes(unit_segments(la) ^ unit_segments([[XFORM[how](x, y) for x, y in l] for l in lb]))


def stroke_diff(a_, b_):
    return min(shape_diff(DG.LET[a_], DG.LET[b_], t) for t in ("upright", "turned"))


def letter_slots(w):
    """Letters of a word by element position: ('B', i) onsets (zero onset as ∅) and ('H', i) half-block consonants."""
    try:
        els = B.word_elements(w, PARSES)[0]
    except Exception:
        return None
    return [(e[1] or "∅") if e[0] == "B" else e[1] if e[0] == "H" else None for e in els], els


mp = defaultdict(lambda: [0, 0., []])
groups = defaultdict(list)
for w in words:
    if w in LETTER_NAMES or w in PROPER_NAMES:
        continue
    r = letter_slots(w)
    if r is None:
        continue
    lets, els = r
    for i, c in enumerate(lets):
        if c is None:
            continue
        key = (i, tuple(e if j != i else (e[0], "?") + tuple(e[2:]) for j, e in enumerate(els)))
        groups[key].append((c, w))
for key, members in groups.items():
    for (c1, w1), (c2, w2) in ((x, y) for k_, x in enumerate(members) for y in members[k_ + 1:]):
        if c1 != c2:
            pair = tuple(sorted((c1, c2)))
            mp[pair][0] += 1
            mp[pair][1] += min(p_w[w1], p_w[w2])
            if len(mp[pair][2]) < 4:
                mp[pair][2].append(f"{w1}/{w2}")
onsets = sorted(DG.LET)
pairs = []
for i, a_ in enumerate(onsets):
    for b_ in onsets[i + 1:]:
        sd = stroke_diff(a_, b_)
        n_mp, wt, ex = mp.get((a_, b_), [0, 0., []])
        pairs.append({"pair": f"{a_}/{b_}", "stroke_diff": sd, "minimal_pairs": n_mp,
                      "minimal_pair_weight": round(wt, 6), "examples": ex})
close = sorted((p_ for p_ in pairs if p_["stroke_diff"] <= 1), key=lambda p_: -p_["minimal_pair_weight"])
res["onset_featural"] = {"letter_names_excluded": sorted(LETTER_NAMES), "proper_names_excluded": len(PROPER_NAMES), "one_stroke_pairs": close,
                         "violations": [p_["pair"] for p_ in close if p_["minimal_pairs"] > 0]}
print(f"\nonset letters one stroke apart (upright or turned): {len(close)} pairs; with minimal pairs (letter names and "
      f"{len(PROPER_NAMES)} proper names excluded) = rule violations:")
for p_ in close:
    flag = "VIOLATION" if p_["minimal_pairs"] else "ok"
    print(f"  {p_['pair']:4} diff {p_['stroke_diff']} stroke(s): {p_['minimal_pairs']:3} minimal pairs "
          f"(weight {p_['minimal_pair_weight']:.2e}) {flag} {' '.join(p_['examples'])}")

# ---- further small-scale criteria (user, 2026-12-08: "add 1, 3, 5 and 6")
# Words as glyph sequences (types as saccade_info draws them: ("full", (letter, marks)) or ("coda", c)).
seq_of = {}
for w in words:
    try:
        els = B.word_elements(w, PARSES)[0]
    except Exception:
        continue
    seq_of[w] = [(k, t) for k, t, _ in DG.element_glyphs(els, K)]
t_freq = Counter()
for w, sq in seq_of.items():
    for t in sq:
        t_freq[t] += p_w[w]
# functional load of a glyph-type pair: words identical except for that glyph at one position (letter and proper
# names excluded); weight = sum of the smaller word probability; position 0 counted separately (word start)
_g = defaultdict(list)
for w, sq in seq_of.items():
    if w in LETTER_NAMES or w in PROPER_NAMES:
        continue
    for i in range(len(sq)):
        _g[(i, tuple(sq[:i]), tuple(sq[i + 1:]))].append((sq[i], w))
load_all, load_init = Counter(), Counter()
ex_load = defaultdict(list)
for (i, _, _), mem in _g.items():
    for k_, (t1, w1) in enumerate(mem):
        for t2, w2 in mem[k_ + 1:]:
            if t1 != t2:
                pr_ = tuple(sorted((t1, t2), key=repr))
                v = min(p_w[w1], p_w[w2])
                load_all[pr_] += v
                if i == 0:
                    load_init[pr_] += v
                if len(ex_load[pr_]) < 3:
                    ex_load[pr_].append(f"{w1}/{w2}")
del _g
tname = lambda t: t[1] if t[0] == "coda" else t[1][0] + ("+" + "+".join(t[1][1]) if t[1][1] else "")

# 1. mirror and flip: onset letters within one stroke of each other when mirrored left-right or flipped
# top-bottom (b/d, p/q in Latin; a learner's and dyslexic reader's confusion), with their minimal pairs
mirror = []
for i, a_ in enumerate(onsets):
    for b_ in onsets[i + 1:]:
        md = {h_: shape_diff(DG.LET[a_], DG.LET[b_], h_) for h_ in ("mirrored", "flipped")}
        how = min(md, key=md.get)
        if md[how] <= 1:
            n_mp, wt, ex = mp.get((a_, b_), [0, 0., []])
            mirror.append({"pair": f"{a_}/{b_}", "how": how, "stroke_diff": md[how], "upright_diff": stroke_diff(a_, b_),
                           "minimal_pairs": n_mp, "minimal_pair_weight": round(wt, 6), "examples": ex})
mirror.sort(key=lambda r: (-r["minimal_pair_weight"], r["stroke_diff"]))
res["mirror"] = mirror
print(f"\n1. mirror / flip: onset pairs within one stroke when mirrored or flipped ({len(mirror)}):")
for r in mirror:
    print(f"  {r['pair']:4} {r['how']:8} diff {r['stroke_diff']} (upright/turned {r['upright_diff']}): "
          f"{r['minimal_pairs']:3} minimal pairs {r['minimal_pair_weight']:.2e} {' '.join(r['examples'])}"
          + ("  RISK" if r["minimal_pairs"] else ""))

# 3. even grey: ink (stroke length) per advance, per glyph and per neighbouring pair in running words, text-weighted;
# coefficient of variation (CV) against Latin lowercase (DejaVu skeletons) on the same words
bear_h = (.1 + L["extra_bearing_em"]) / DG.EM_PER_H         # side bearing in letter heights


def ink_adv(t):
    wu, ls = DG.glyph(t[0], t[1], L)
    ink_ = sum(math.hypot((x1 - x0) * ASPECT * wu, (y1 - y0) * rows) for l in ls for (x0, y0), (x1, y1) in zip(l, l[1:]))
    return ink_, ASPECT * wu + bear_h


IA = {t: ink_adv(t) for t in t_freq}
_lat = HR.latin_skeleton_lines(screen=16)
LAT_IA = {ch: (sum(math.hypot((x1 - x0) * w_, (y1 - y0) * h_) for l in ls for (x0, y0), (x1, y1) in zip(l, l[1:])), w_)
          for ch, (ls, w_, h_) in zip("abcdefghijklmnopqrstuvwxyz", _lat)}
assert max(abs(v) for ls, _, _ in _lat for l in ls for p_ in l for v in p_) <= 1.01, "Latin skeletons not unit box"


def grey(units_of):
    """Text-weighted mean and CV of ink density per glyph and per neighbouring pair; darkest frequent pairs."""
    g1, g2 = Counter(), Counter()
    for w in seq_of:
        u = units_of(w)
        for a_ in u:
            g1[a_] += p_w[w]
        for a_, b_ in zip(u, u[1:]):
            g2[(a_, b_)] += p_w[w]
    return g1, g2


def cv(counter, dens):
    v = np.array([dens(k) for k in counter])
    p_ = np.array(list(counter.values()))
    p_ = p_ / p_.sum()
    m = float((p_ * v).sum())
    return m, float(np.sqrt((p_ * (v - m) ** 2).sum()) / m), v, p_


d1, d2 = grey(lambda w: seq_of[w])
l1, l2 = grey(lambda w: [c for c in w if c in LAT_IA])
dens_d1 = lambda t: IA[t][0] / IA[t][1]
dens_d2 = lambda ab: (IA[ab[0]][0] + IA[ab[1]][0]) / (IA[ab[0]][1] + IA[ab[1]][1])
dens_l1 = lambda c: LAT_IA[c][0] / LAT_IA[c][1]
dens_l2 = lambda ab: (LAT_IA[ab[0]][0] + LAT_IA[ab[1]][0]) / (LAT_IA[ab[0]][1] + LAT_IA[ab[1]][1])
gd1, gd2, gl1, gl2 = cv(d1, dens_d1), cv(d2, dens_d2), cv(l1, dens_l1), cv(l2, dens_l2)
keys2 = list(d2)
hot = sorted(range(len(keys2)), key=lambda i: -gd2[3][i] * max(0., gd2[2][i] / gd2[0] - 1))[:8]
res["grey"] = {"derivative": {"glyph_cv": round(gd1[1], 3), "pair_cv": round(gd2[1], 3)},
               "latin": {"glyph_cv": round(gl1[1], 3), "pair_cv": round(gl2[1], 3)},
               "darkest_frequent_pairs": [{"pair": f"{tname(keys2[i][0])} {tname(keys2[i][1])}",
                                           "density_vs_mean": round(float(gd2[2][i] / gd2[0]), 2),
                                           "share": round(float(gd2[3][i]), 4)} for i in hot]}
print(f"\n3. even grey (ink per advance; CV = spread, lower = evener): derivative glyphs {gd1[1]:.2f}, neighbouring "
      f"pairs {gd2[1]:.2f}; Latin lowercase glyphs {gl1[1]:.2f}, pairs {gl2[1]:.2f}")
print("  darkest frequent pairs (density / mean, text share): " + "; ".join(
    f"{r['pair']} {r['density_vs_mean']:.2f} ({r['share']:.3f})" for r in res["grey"]["darkest_frequent_pairs"]))

# 5. block boundaries: (a) a coda sign that is an onset letter squeezed (width lost at small size or in a crowd
# reads as the next block's onset); (b) the zero mark (consonant without vowel) against the same letter with
# vowel a (no mark): misreading it adds or drops a block; risk = reader misread rate x words that differ only there
co_on = []
for c in DG.CODA:
    for o in DG.LET:
        d_ = min(shape_diff(DG.CODA[c], DG.LET[o], t) for t in ("upright", "turned"))
        if d_ <= 1:
            co_on.append({"coda": c, "onset": o, "stroke_diff": d_})
zl = sorted({t[1][0] for t in t_freq if t[0] == "full" and t[1][1] == ("zero",)} & set(on_keys))
gl_z = [DG.block_glyph((c, ("zero",)), L) for c in zl] + [DG.block_glyph((c, ()), L) for c in zl]
zero_rows = []
for h, nx in ((SIZES[0], 1.), (SIZES[0], 3.), (SIZES[-1], 3.)):
    Pz = conf_p(gl_z, [1.] * len(gl_z), h, nx, rows)
    n = len(zl)
    for i, c in enumerate(zl):
        pr_ = tuple(sorted((("full", (c, ("zero",))), ("full", (c, ()))), key=repr))
        zero_rows.append({"letter": c, "h": h, "noise_x": nx, "p_misread": round(float((Pz[i, n + i] + Pz[n + i, i]) / 2), 4),
                          "load": load_all.get(pr_, 0.), "examples": ex_load.get(pr_, [])})
# (c) a coda sign read as a full block with vowel a (its own letter or a look-alike): the reader on coda signs
# (narrow) and the onset letters with no mark (= Ca) together, so the width cue is in play
cs = sorted(DG.CODA)
gl_c = [DG.coda_glyph(c, L) for c in cs] + [DG.block_glyph((o, ()), L) for o in on_keys]
wd_c = [DG.RWF] * len(cs) + [1.] * len(on_keys)
coda_rows = []
for h, nx in ((SIZES[0], 1.), (SIZES[0], 3.), (SIZES[-1], 3.)):
    Pc = conf_p(gl_c, wd_c, h, nx, rows)
    for i, c in enumerate(cs):
        j = len(cs) + int(np.argmax(Pc[i, len(cs):]))
        coda_rows.append({"coda": c, "h": h, "noise_x": nx, "p_read_as_block": round(float(Pc[i, len(cs):].sum()), 4),
                          "top_block": on_keys[j - len(cs)] + "a", "p_top": round(float(Pc[i, j]), 4),
                          "p_block_read_as_coda": round(float(Pc[len(cs):, i].max()), 4)})
    nb = len(cs)
    coda_rows.append({"coda": "(onset letters, reference)", "h": h, "noise_x": nx,
                      "p_misread_any": round(float(1 - np.diag(Pc)[nb:].mean()), 4),
                      "p_read_as_coda": round(float(Pc[nb:, :nb].sum(1).mean()), 4)})
zr = [r for r in zero_rows if r["h"] == SIZES[0] and r["noise_x"] == 3.]
res["boundaries"] = {"coda_like_onset": co_on, "zero_mark": zero_rows, "coda_as_block": coda_rows,
                     "zero_mark_risk_h13_crowded": round(sum(r["p_misread"] * r["load"] for r in zr), 7)}
print(f"\n5. block boundaries: coda signs within one stroke of an onset letter (width ignored): "
      + (", ".join(f"{r['coda']}~{r['onset']} ({r['stroke_diff']})" for r in co_on) or "none"))
for h, nx in ((SIZES[0], 1.), (SIZES[0], 3.), (SIZES[-1], 3.)):
    rr = [r for r in zero_rows if r["h"] == h and r["noise_x"] == nx]
    tl = sum(r["load"] for r in rr)
    print(f"  zero mark vs vowel a at h{h} noise x{nx:g}: misread {np.mean([r['p_misread'] for r in rr]):.3f} mean, "
          f"load-weighted {sum(r['p_misread'] * r['load'] for r in rr) / max(tl, 1e-12):.3f}")
for h, nx in ((SIZES[0], 1.), (SIZES[0], 3.), (SIZES[-1], 3.)):
    print(f"  coda sign read as a full Ca block at h{h} noise x{nx:g}: " + ", ".join(
        f"{r['coda']} {r['p_read_as_block']:.3f} (most {r['top_block']} {r['p_top']:.3f})"
        for r in coda_rows if r["h"] == h and r["noise_x"] == nx and "top_block" in r)
        + "; onset blocks: misread {p_misread_any:.3f}, read as a coda {p_read_as_coda:.3f}".format(
        **next(r for r in coda_rows if r["h"] == h and r["noise_x"] == nx and "p_misread_any" in r)))
top_z = sorted(zr, key=lambda r: -r["p_misread"] * r["load"])[:5]
print("  riskiest (h13 crowded, misread x load): " + "; ".join(
    f"{r['letter']} {r['p_misread']:.3f} x {r['load']:.1e} {' '.join(r['examples'][:2])}" for r in top_z))

# 6. word beginnings: the next word's first letters are previewed in the parafovea (boundary preview), so the
# word-initial onset is read small and crowded. Onset pairs ranked by parafoveal misread rate (h SIZES[-1],
# noise x3) x minimal-pair weight at word start; share of all onset confusion risk that falls on word starts.
mp_init = Counter()                                     # onset-letter minimal pairs at element 0 (word start)
for (pos, _), mem in groups.items():
    if pos == 0:
        for k_, (c1, w1) in enumerate(mem):
            for c2, w2 in mem[k_ + 1:]:
                if c1 != c2:
                    mp_init[tuple(sorted((c1, c2)))] += min(p_w[w1], p_w[w2])
P9 = conf_p(channels["onset"][0], channels["onset"][1], SIZES[-1], 3., rows)
ix = {c: i for i, c in enumerate(on_keys)}
init_rows = []
tot_all = tot_init = 0.
for i, a_ in enumerate(on_keys):
    for b_ in on_keys[i + 1:]:
        pm = float((P9[ix[a_], ix[b_]] + P9[ix[b_], ix[a_]]) / 2)
        w_init = mp_init.get((a_, b_), 0.)
        w_all = mp.get((a_, b_), [0, 0.])[1]
        tot_all += pm * w_all
        tot_init += pm * w_init
        if w_init:
            init_rows.append({"pair": f"{a_}/{b_}", "p_misread": round(pm, 4), "init_weight": w_init,
                              "risk": pm * w_init, "stroke_diff": stroke_diff(a_, b_)})
init_rows.sort(key=lambda r: -r["risk"])
res["word_start"] = {"h": SIZES[-1], "noise_x": 3., "share_of_onset_risk_at_word_start": round(tot_init / max(tot_all, 1e-12), 3),
                     "pairs": [{k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()}
                               for r in init_rows[:15]]}
print(f"\n6. word starts (h{SIZES[-1]}, crowded): {tot_init / max(tot_all, 1e-12):.0%} of onset confusion risk falls "
      f"on the word-initial letter; riskiest pairs (misread x word-start minimal-pair weight):")
for r in init_rows[:8]:
    print(f"  {r['pair']:4} misread {r['p_misread']:.3f} x {r['init_weight']:.1e} = {r['risk']:.1e} "
          f"(strokes apart {r['stroke_diff']})")
with open(os.path.join(OUT, "bit_budget.json"), "w", encoding="utf8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=1)
print("wrote out/bit_budget.json")
