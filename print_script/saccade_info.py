# Information per saccade (user, 2026-12-07/08): the objective for the user's derivative of the Tejameskri v2
# letter spirit (Tejameskri v2 is another author's script; the derivative is not called Tejameskri) is the text
# information a reader takes in per fixation, not bits per page area. Tier: judgement (a perception model with
# literature constants and one calibrated gain); compares the derivative with Globasa written in Latin lowercase.
#
# Measure (Legge et al. 2007, J Vis 7(2):9): the visual span = information transmitted summed over the letter slots
#   around fixation; 13 trigram slots of normal central vision transmit 50.6 bits (0-4.7 bits a slot), and one more
#   letter recognised adds ~40% reading speed. Pelli & Tillman 2008: reading rate ~ the uncrowded span. Here every
#   glyph of running Doxo text around a fixation (word centres) contributes the mutual information its reader
#   confusion transmits under the text's own priors; summed = bits per fixation. Also reported: Globasa letters
#   correctly read per fixation (a common currency for blocks vs Latin letters) and glyphs read >= 80% correct.
# Eccentricity: px -> degrees at VIEW_CM (1 CSS px = 1/96 in).
# Acuity: letter size threshold grows linearly with eccentricity (Anstis 1974, cited by Legge et al. 2007); the
#   reader sees a glyph at phi as if drawn at size / (1 + phi / E2). E2 = foveal acuity / Anstis slope: acuity =
#   critical print size 0.2 deg / 3 (Legge et al. 2007: CPS ~ 3x the acuity limit); slope 0.046 deg/deg (Anstis
#   1974, from memory, not rechecked).
# Crowding (Pelli & Tillman 2008 Bouma law): EXTENT = critical spacing b x phi, the same for every object, radial
#   b = 0.5 (Bouma 1970), tangential (adjacent lines) half of it (assumed anisotropy), floored at a few arcmin
#   foveally; a flanker at centre distance d weighs 1 / (1 + (d / s_c)^4) (smooth edge, assumed). AMPLITUDE:
#   grows with flanker complexity and saturates (Bernard & Chung 2011, J Vis 11(8):1): A = (1 + C50) cx / (cx +
#   C50); weaker between dissimilar objects (Pelli & Tillman 2008; Zhang et al. 2009: flankers of another
#   complexity group crowd much less): x 2^-|log2(cx_target / cx_flanker)|. Load L = sum over flankers; the
#   reader's noise grows by sqrt(1 + KAPPA L) (divisive normalisation, as crowding_marks.py). Within-glyph crowding
#   of complex glyphs (Zhang et al. 2009) comes from the reader itself (Pelli complexity noise, features merging at
#   small effective size).
# Calibration: KAPPA alone, by bisection, so that Latin lowercase trigrams (uniform letters, monospaced standard
#   spacing, 1 deg x-height, slots -6..6, Legge's accuracy -> bits line) give 50.6 bits.
# Reader: human_reader (Rust), all reader transforms (rongorongo turned lines) as in the optimisers; confusion
#   M_ij -> P(j|i) = M_ij / (1 + sum_k M_ik), P(i|i) = 1 / (1 + sum_k M_ik); tables over effective size x noise,
#   bilinear in logs.
# The script: letters out/print_letters{QAP_TAG}.json (searched sets; sets that rearrange Tejameskri v2 keep the name tejameskri_v3_qap and are local only); a block = onset letter + its mark state drawn as ONE glyph
#   (letter + marks, so mark-letter interactions are read, not added); l r m s codas = reduced glyphs (RWF wide);
#   unmarked parts (medials, -y/-w outside ay/aw) = full letters with the virama. Mark layouts = every feasible
#   row of out/mark_optimizer.json (config, side, scale, marks). Optimisation at each letter height: the mark
#   layout and the letter spacing (side bearing) that maximise bits per fixation; line pitch from the row.
# Latin: DejaVu Sans lowercase skeletons, proportional advances, line pitch 1.2 em, over a px/em ladder.
# Reader transforms: the derivative is read in rongorongo boustrophedon (180 deg weighted 2); Latin and Classical
#   Chinese are read upright (180 deg weighted 1 like the quarter turns).
# Misread conversion: P(j|i) = M_ij / D_i, P(i|i) = s_i / D_i, s_i rising from 1 (small errors: the reader's union
#   bound) to the saturated pairwise value as the row saturates, so the far periphery falls to chance, not below.
# Other readability criteria (reported; only bits per fixation chooses, then the tie-breaker below):
#   word identification: the fixated word and the next word (preview), glyph misreads sampled from the reader at
#     their eccentricity and crowding, respelled: right / another real word (Doxo + word list; an error the reader
#     does not notice) / non-word (noticed, costs a refixation).
#   context (user, 2026-12-08: context resolves confusions): each misread sample is also decoded (Decoder): the
#     MAP lexicon word of the same glyph count under a Witten-Bell bigram prior on the previous unit (backing off to
#     Doxo unigrams mixed with freq_blend; leave-one-out counts, so the text is not its own prior) x the reader
#     likelihood of the glyphs read. ctx_right / ctx_other_word: right / wrong real word after decoding. Classical
#     Chinese decodes characters with a character bigram (no non-word signal, but context still helps it).
#   word shape (user, 2026-12-08): a second channel in the decoder: each glyph's coarse outline (ink extent per
#     zone: above / letter / below for the derivative, ascender / x-height / descender for Latin, plus width class)
#     drawn as boxes and read by the same reader, with only ENV_CROWD (default 0.25, assumed, not calibrated) of
#     the crowding load: coarse configuration survives crowding better than parts. ctx_letters_right = decoding
#     without the shape channel, to show its share. Square characters (Chinese, logograms) get no shape channel.
#   Tie-breaker: among layouts within 2% of the best bits, fewest real-word misreads left after context decoding
#     (fixated + next).
# Speed (user, 2026-12-08): layouts are screened with crowd_fast (flanker geometry precomputed per layout, designs
#   scored in one vectorised pass; Rust crowd_context when built) and only the finalists get the full scorer; reader
#   tables in Rust (globasa_fast.info_tables) when built; KAPPA and GAP_FRAC cached in out/saccade_calibration.json
#   by the constants they depend on (RECALIBRATE=1 reruns); reader tables cached on disk (cache/reader_tables/,
#   keyed by glyphs, sizes, priors, grids, reader parameters and reader source; READER_CACHE=0 off). SECTIONS picks
#   what runs: default latin,derivative,ligatures; add reference for Classical Chinese and logographic Globasa (not a
#   focus for now, user 2026-12-08); search runs: SECTIONS=derivative. FAST_SCREEN=0 scores every layout fully.
#   word-boundary preview: letters ahead whose word gaps are visible; a gap is seen if >= GAP_FRAC x critical
#     spacing at its eccentricity, GAP_FRAC calibrated so Latin at 16 px/em previews 15 letters (McConkie & Rayner
#     word-length span, from memory, not rechecked).
#   robustness: bits per fixation at half acuity (blur, older eyes) and with noise x 1.4 (low contrast).
#   size reserve: the smallest size reaching 95% of the plateau.
# Classical Chinese reference (user goal: compete with Classical Chinese in information density): Daodejing (Wang
#   Bi received text, zh.wikisource, chapters only), Noto Sans CJK TC skeletons, full-width, pitch 1.7 em, upright.
#   Content in English-word units through translations: Legge 1891 (Gutenberg #216; with / without his
#   parenthetical insertions) for the Daodejing, the English side of Doxo for Globasa. Reported per fixation and
#   per page area (px^2 per English word at each script's 95% size).
# Writes out/saccade_info{TAG}.json.
import ast
import json
import math
import os
import re
import sys
from collections import Counter, OrderedDict

import numpy as np
import scipy.special
from PIL import ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import human_reader as HR
import tejameskri_essence as TE
import tejameskri_extract as TX
import blockgram as B
import crowd_fast as CF


class _Model:
    """This script's globals as attributes, for crowd_fast (works under python -m cProfile / runpy too)."""
    def __getattr__(self, k):
        return globals()[k]


MODEL = _Model()
INNER_CROWD = os.environ.get("INNER_CROWD", "1") == "1"   # default 1 (DECISIONS 2026-12-09; INNER_CROWD=0 reproduces older runs); within-glyph crowding between parts (Hangul section header)
INNER_TAB = None                                         # per-type part pairs of the glyph set being scored



HR.CURVE_TURN = math.inf                           # angle = curve, as the optimisers
assert HR._fast() is not None, "needs the Rust reader (globasa_fast)"
OUT = os.path.join(HERE, "out")
TAG = os.environ.get("TAG", "")
SECTIONS = set(os.environ.get("SECTIONS", "latin,derivative,ligatures").split(","))   # + reference: Chinese, logograms
                                                    # (user 2026-12-08: not a focus for now, off by default)
if "reference" in SECTIONS:                       # the summary compares against the Latin ladder
    SECTIONS.add("latin")
FAST_SCREEN = os.environ.get("FAST_SCREEN", "1") == "1"   # screen layouts with crowd_fast; finalists get the full scorer
GRAD = os.environ.get("GRAD") == "1"
# INFO_MODE (information-theory audit, 2026-12-09; docs/print_script/bitstream_handover.md "Audit"): what a glyph
# contributes to bits per fixation.
#   unigram (default, the old measure): sum over glyphs of I(X_i; Y_i) under the text's unigram glyph prior. For a
#     memoryless reader this is an UPPER bound on I(text window; percepts): it credits every glyph with its unigram
#     surprisal even where the rest of the word already fixes it, and the overcount differs between scripts (a block
#     prior already holds the in-block letter dependencies, a Latin letter prior holds none).
#   word: within-word chain rule, sum_i I(X_i; Y_i | X_<i in the word) with the prefix prior from the lexicon (word-list
#     + Doxo words, freq_blend weights, so Doxo topics do not decide), mixed CTX_EPS with the unigram glyph prior.
#     I(X_i; Y_i | C) = I(X_i; Y_i) - I(C; Y_i) falls as the context grows, so this lies between the full-history
#     lower bound and the unigram upper bound; read perfectly, a word earns its surprisal -log2 p(word | it goes on),
#     the same in every script. Words are taken as independent (no between-word context: an open refinement).
INFO_MODE = os.environ.get("INFO_MODE", "unigram")
assert INFO_MODE in ("unigram", "word"), INFO_MODE
CTX_EPS = float(os.environ.get("CTX_EPS", .01))
CTX_TEST = os.environ.get("CTX_TEST") == "1"          # check: every context prior = the unigram -> unigram numbers
# KAPPA_CAL: the crowding gain is fitted on Legge's trigram span. accuracy (default): the model's P(correct) per slot
# through Legge's accuracy -> bits line (the line belongs to the human confusion structure); mi: the model's own mutual
# information of uniform trigrams (the quantity every bits figure here is in) = 50.6 bits
KAPPA_CAL = os.environ.get("KAPPA_CAL", "accuracy")

# ---- viewing and perception constants (see header)
VIEW_CM = 40.
DEG_PER_PX = math.degrees(math.atan(2.54 / 96 / VIEW_CM))
B_RAD = float(os.environ.get("BOUMA_B", .5))
B_TAN = B_RAD / 2
S_FOV_DEG = 4 / 60
EDGE_P = 4.
C50 = 1.
E2_DEG = (.2 / 3) / .046
LEGGE_BITS, LEGGE_SLOTS, LEGGE_XH_DEG = 50.6, 6, 1.
EXT_DEG = 12.                                      # glyphs farther from fixation are ignored (info ~ 0 there)
FLANK_K = 40                                       # own-line flankers each side (zone reach, cut at 2 s_c)
FLANK_LINES = 6                                    # neighbouring lines each side
N_FIX = int(os.environ.get("N_FIX", 1200))
EFF_GRID = np.geomspace(2.5, 64, 11)               # effective px per em: Latin (the trigram calibration needs ~48)
N_SIZES = 9                                        # size points of the other scripts' grids (up to their largest size)
M_GRID = np.geomspace(1, 300, 14)                  # noise multipliers (far periphery must reach chance)
H_LADDER = [int(v) for v in os.environ.get("LADDER", "16,14,13,12,11,10,9").split(",")]   # letter heights, px
LAT_LADDER = [24, 20, 18, 16, 14, 12]              # Latin px per em
BEARINGS = [float(x) for x in os.environ.get("BEARINGS", "0,.03,.06,.1,.15").split(",")]                 # extra side bearing per glyph, em (derivative)
EM_PER_H, ASPECT, RWF = .78, .75, 5 / 9
LATIN_PITCH = 1.2
rng = np.random.default_rng(11)

# ---- mark geometry and mark states, read from mark_optimizer.py without running it (one definition)
fnt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 1000)
XH_EM = (fnt.getbbox("x")[3] - fnt.getbbox("x")[1]) / 1000
SPACE_EM = fnt.getlength(" ") / 1000
_ns = {"math": math, "np": np, "TX": TX, "XH_EM": XH_EM, "EM_PER_H": EM_PER_H, "ASPECT": ASPECT}
for node in ast.parse(open(os.path.join(HERE, "mark_optimizer.py"), encoding="utf8").read()).body:
    names = [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else []
    if (isinstance(node, ast.FunctionDef) and node.name in ("geometry", "place", "zone", "mark_state")) or \
            set(names) & {"BASE", "th", "SHAPES", "VOWELS", "DIPH", "MEDIALS", "CONFIGS"}:
        exec(compile(ast.Module([node], []), "mark_optimizer.py", "exec"), _ns)
place, zone, mark_state, CONFIGS = _ns["place"], _ns["zone"], _ns["mark_state"], _ns["CONFIGS"]
# headline signs (user, 2026-12-08: vowel / -n signs on the implicit headline, restricted inventory, headline_signs.py):
# VOWEL_CODE = out/vowel_code{TAG}.json (searched; SIGN_TICK picks a size) or HAND_SIGNS=1 (the hand design). The
# block's vowel and -n are drawn from headline_signs on the line above the letter instead of mark_optimizer's marks;
# the canvas zone grows to hold them (one layout per size: mark rows only give the line pitch)
import headline_signs as HS                                # noqa: E402
SIGNS = None
if os.environ.get("VOWEL_CODE"):
    _vc = json.load(open(os.environ["VOWEL_CODE"], encoding="utf8"))
    _sz = os.environ.get("SIGN_TICK", min(_vc["sizes"], key=lambda k: _vc["sizes"][k]["best"]["cost"]))
    HS.TICK, HS.CARET_W = float(_sz), 1.36 * float(_sz)
    SIGNS = (_vc["sizes"][_sz]["best"]["signs"], _vc["sizes"][_sz]["best"]["n"])
elif os.environ.get("HAND_SIGNS") == "1":
    SIGNS = ({"a": None, **HS.HAND["signs"]}, HS.HAND["n"])
if SIGNS and os.environ.get("HS_SIGNS"):          # vowel sign variants: {"i": "dot-L", ...} (headline_signs kinds + dot)
    SIGNS[0].update(json.loads(os.environ["HS_SIGNS"]))
if SIGNS and os.environ.get("HS_N"):              # the -n sign above the line: dot (pen) / blob / tick / caret
    SIGNS = (SIGNS[0], os.environ["HS_N"])
if os.environ.get("ZONE_MIN") and not SIGNS:              # test: the mark layouts on a taller canvas
    _zone0, _zmin = zone, float(os.environ["ZONE_MIN"])
    zone = lambda h, scale: max(_zmin, _zone0(h, scale))   # noqa: E731
if SIGNS:
    _Z_SIGN = HS.LIFT + HS.TICK + .06
    zone = lambda h, scale: _Z_SIGN                        # noqa: E731
    print(f"headline signs: {SIGNS[0]}, -n {SIGNS[1]} (tick {HS.TICK:g}); zone {_Z_SIGN:.2f}", flush=True)
# Side medials (user, 2026-12-08, from the v2 design: "very simple shapes for the medials"): the medial as a one-stroke
# sign in its own slot right of the onset, inside the letter zone, hanging from the top line, height = bits(medial) /
# bits(onset) = 1.89 / 4.11 of the letter (bit sizes measured for v2); vowel marks keep their places. A block with a
# medial is 1 + SIDE_MED_W letter widths wide. Signs in the slot's unit box (x over the slot, y over its height):
# r rising tick, l falling tick (l/r: 1 minimal pair), y chevron vs w ring (the heaviest medial pair: open vs closed).
SIDE_MED_W = float(os.environ.get("SIDE_MED_W", .35))
SIDE_MED_H = float(os.environ.get("SIDE_MED_H", 1.89 / 4.11))
SIDE_MED = {"r-": [[(.15, 1.), (.85, 0.)]], "l-": [[(.15, 0.), (.85, 1.)]], "y-": [[(0., 1.), (.5, 0.), (1., 1.)]],
            "w-": [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)]]}
# SIDE_MED_SET (2026-12-09, user: medials have restricted options): shared = two shapes only, r = y (rising tick) and
# l = w (ring): slot_entropy.py finds r/y and l/w never in competition in the lexicon (the word decides); hand = above
if os.environ.get("SIDE_MED_SET") == "shared":
    SIDE_MED["y-"], SIDE_MED["l-"] = SIDE_MED["r-"], SIDE_MED["w-"]
elif os.environ.get("SIDE_MED_SET") == "clean":     # 2026-12-28 (user: better-looking letters): r bar, y chevron, l slash, w ring; do not set MED_MARKERS
    SIDE_MED.update({"r-": [[(0., .5), (1., .5)]], "y-": [[(0., 0.), (.5, 1.), (1., 0.)]], "l-": [[(.1, 1.), (.9, 0.)]]})
if os.environ.get("MED_MARKERS"):                  # medial signs chosen by block_code.py (feature codes on the slot frame)
    import feature_params as _FPm
    _mm = json.load(open(os.environ["MED_MARKERS"], encoding="utf8"))["medial_markers"]
    for _m, _code in _mm["markers"].items():
        SIDE_MED[_m + "-"] = [[tuple(p) for p in l] for l in _FPm.realize(_code, {"round": float(_mm.get("round", True))})]
if os.environ.get("SIGN_SET"):                     # medials (and vowel signs, headline_signs.py) chosen by sign_search.py; overrides SIDE_MED_SET
    SIDE_MED.update({_m + "-": [[tuple(p) for p in l] for l in _ls]
                     for _m, _ls in json.load(open(os.environ["SIGN_SET"], encoding="utf8")).get("medials", {}).items()})
CONFIGS = dict(CONFIGS)
CONFIGS["vowels + -n + side medials"] = CONFIGS["vowels + -n"] + list(SIDE_MED)


# STACK=1 (user 2026-12-09): a block with a medial AND a coda (l r m s, -n) has the coda in the medial's column, the
# medial stacked above it (same horizontal position); the coda pushes the medial up into the vowel-marker band
# (headline_render MED_LIFT) so the two never overlap; one glyph (marks "c:<coda>"), no separate coda advance. The slot is as
# wide as the wider of the medial slot and the coda (the -n dot is narrow: it takes the medial's width).
STACK = os.environ.get("STACK", "0") == "1"
import feature_params as _FPs                       # noqa: E402
FP_SLOT_SEP = _FPs.SLOT_SEP                         # coda -> medial clearance


def stack_w(coda):
    if coda == "n" and DISC_MODE:
        return max(SIDE_MED_W, DOT_SLOT_W)
    return SIDE_MED_W if coda == "n" else max(SIDE_MED_W, RWF * (N_MED_W if coda == "n" else 1.))


SLOT_GAP = float(os.environ.get("SLOT_GAP", 0))           # clear space (letter widths) between the onset and its medial / coda column (2026-12-28)


# SLOT_CLEAR (letter heights; 2026-12-28, dense blocks): least white between the onset's ink and the ink of its medial / coda column. The column
# moves right only where the shapes need it (right stems: nyor, byen, fran), never closer than SLOT_GAP. 0 = the fixed gap
SLOT_CLEAR = float(os.environ.get("SLOT_CLEAR", 0))
STACK_MED_H = float(os.environ.get("STACK_MED_H", SIDE_MED_H))   # height of a medial that stands above a coda
SLOT_PEN = .115                                          # pen width, letter heights (script_sheet.py)
_GAPS = {}


def _ink(lines, w, y0=0., yh=1., x0=0.):
    """Points every .02 letter heights along strokes given in a box w letter widths wide; x, y in letter heights."""
    o = []
    for l in lines:
        for (ax, ay), (bx, by) in zip(l, l[1:]):
            a, b = ((x0 + ax * w) * ASPECT, y0 + ay * yh), ((x0 + bx * w) * ASPECT, y0 + by * yh)
            o.append(np.linspace(a, b, max(2, int(math.dist(a, b) / .02) + 1)))
    return np.concatenate(o)


def slot_push(stk):
    """How far the coda stk lifts the medial above it (letter heights), before the limit of the vowel zone."""
    top = min((l[0][1] - HR.blob_radius(l)) if HR.is_blob(l) else min(yy for _, yy in l)
              for l in (n_lines(stack_w(stk)) if stk == "n" and DISC_MODE else CODA[stk]))
    return max(0., STACK_MED_H - (top - FP_SLOT_SEP))


def slot_gap(key):
    """Letter widths between the onset's box and its medial / coda column."""
    if not SLOT_CLEAR:
        return SLOT_GAP
    if key not in _GAPS:
        stk = next((m[2:] for m in key[1] if m.startswith("c:")), None)
        med = next((m for m in key[1] if m in SIDE_MED), None)
        col = [_ink(CODA[stk], stack_w(stk))] if stk else []
        if med:
            h, up = (STACK_MED_H, slot_push(stk)) if stk else (SIDE_MED_H, 0.)
            col.append(_ink(SIDE_MED[med], .76 * SIDE_MED_W, -up, h, .12 * SIDE_MED_W))
        wl, gap = LET_W.get(key[0], 1.), SLOT_GAP
        if col:
            on, col = _ink(LET[key[0]], wl), np.concatenate(col)
            dy = on[:, None, 1] - col[None, :, 1]
            dx = (wl * ASPECT + col[None, :, 0]) - on[:, None, 0]      # at gap 0
            need = (SLOT_CLEAR + SLOT_PEN) ** 2 - dy ** 2
            hit = need > 0
            if hit.any():
                gap = max(gap, float((np.sqrt(need[hit]) - dx[hit]).max()) / ASPECT)
        _GAPS[key] = gap
    return _GAPS[key]


def block_w(key):
    """Width of a block type in letter widths (narrow onsets narrower; wider with a side medial)."""
    wl = LET_W.get(key[0], 1.)
    if any(m.startswith("c:") for m in key[1]) and SIDE_CFG[0]:
        return wl + slot_gap(key) + stack_w(next(m[2:] for m in key[1] if m.startswith("c:")))
    return wl + slot_gap(key) + SIDE_MED_W if any(m in SIDE_MED for m in key[1]) and SIDE_CFG[0] else wl


SIDE_CFG = [False]                                       # set per table build: side medials on for this config

ORIENT = {"": "r0", "turned 90° right": "r90", "turned 180°": "r180", "turned 90° left": "r270", "mirrored": "m0",
          "mirrored + 90°": "m90", "flipped": "m180", "mirrored + 270°": "m270"}
OMAP = {"r0": lambda x, y: (x, y), "r90": lambda x, y: (1 - y, x), "r180": lambda x, y: (1 - x, 1 - y),
        "r270": lambda x, y: (y, 1 - x), "m0": lambda x, y: (1 - x, y), "m90": lambda x, y: (y, x),
        "m180": lambda x, y: (x, 1 - y), "m270": lambda x, y: (1 - y, 1 - x)}
ES = TE.load()


def shape_lines(name):
    m = re.match(r"(?:old )?(vowel [a-z]|[a-z<])(?: \((.*)\))?$", name)
    base, o = m[1], ORIENT[m[2] or ""]
    ls = [[(1., 0.), (0., .5), (1., 1.)]] if base == "<" else \
        ES[("vowel_" + base[-1]) if base.startswith("vowel") else "consonant_" + base]["lines"]
    return [[OMAP[o](x, y) for x, y in l] for l in ls]


_letters = lambda tag: next((p for p in (os.path.join(OUT, f"{n}{tag}.json") for n in ("print_letters", "tejameskri_v3_qap")) if os.path.exists(p)), os.path.join(OUT, f"print_letters{tag}.json"))
qap = json.load(open(_letters(os.environ.get('QAP_TAG', '')), encoding="utf8"))   # QAP_TAG: other letter set
LET = ({c: [[tuple(p) for p in l] for l in ls] for c, ls in qap["lines"].items()} if "lines" in qap   # bitstream sets
       else {c: shape_lines(n) for c, n in qap["assignment"].items()})
CODA = {c: f["lines"] for c, f in qap["coda"]["forms"].items()}
# -n in the coda slot (user, 2026-12-09: "-n goes in the coda slot, but much thinner when the block has no medial").
# N_CODA=1: a block's final -n is a coda glyph instead of a mark; it never shares the slot with l r m s (a block has
# one final). Shape (own choice): one vertical stem over the coda zone (y .4..1, as the l r m s codas), the fewest
# strokes of the coda alphabet; distinct from every coda by whole strokes, not fine features. -m / -n may sit at that
# minimum: no word of the word list relies on a -m / -n contrast (slot_entropy.py; user rule). Widths, as fractions of
# the coda width RWF: N_THIN_W without a medial, N_MED_W with one (outer-loop variables scored by saccades).
N_CODA = os.environ.get("N_CODA", "0") == "1"
N_THIN_W, N_MED_W = float(os.environ.get("N_THIN_W", .35)), float(os.environ.get("N_MED_W", 1.))
# N_SHAPE: the -n sign drawn in the coda slot (user 2026-12-09: a thin MARK-like sign, not a coda codeword): stem (first
# test), bar / caret / dot (the mark shapes of mark_optimizer, in the coda zone y .55..1). N_OVERLAP=1: in a block
# without a medial the -n is drawn over the block's own right side (zero extra advance, mark "-nc", width N_THIN_W *
# RWF letters, inside the block canvas); with a medial it stays a separate coda glyph of normal width (N_MED_W).
N_SHAPE = os.environ.get("N_SHAPE", "stem")
N_OVERLAP = os.environ.get("N_OVERLAP", "0") == "1"
N_SHAPES = {"stem": [[(.5, .4), (.5, 1.)]], "bar": [[(0., .78), (1., .78)]], "caret": [[(0., 1.), (.5, .55), (1., 1.)]],
            "dot": [[(.5, .78)]]}
# N_DOT_R (letter heights; user 2026-12-09: the -n dot must be FATTER and spaced further from its neighbours): the dot is
# a filled disc of that radius (concentric rings DISC_STEP apart + the centre, so the rasteriser and the reader see a
# filled disc, not a pen-width spot), N_DOT_GAP clear of its own onset (separate coda glyph) and N_DOT_TRAIL before the
# next glyph (default = the gap); the slot is (gap + 2R + trail) wide, which overrides N_THIN_W; stacked under a medial it
# is centred in max(medial slot, that width). 0 = the old pen-width dot.
N_DOT_R = float(os.environ.get("N_DOT_R", 0))
N_DOT_GAP = float(os.environ.get("N_DOT_GAP", .08))
N_DOT_TRAIL = float(os.environ.get("N_DOT_TRAIL", N_DOT_GAP))
DISC_STEP = .045
DISC_MODE = bool(N_DOT_R) and N_SHAPE == "dot"
DOT_SLOT_W = (N_DOT_GAP + 2 * N_DOT_R + N_DOT_TRAIL) / ASPECT          # letter widths


def disc_lines(cx_w, slotw, cy=.78):
    """Solid disc of radius N_DOT_R letter heights centred cx_w letter widths into a slot slotw wide (unit coords): ONE blob
    line (n identical points, radius (n - 2) / 100; human_reader.split_blobs), read as an isotropic blob, not rings."""
    return [[(cx_w / slotw, cy)] * (round(N_DOT_R * 100) + 2)]


def n_lines(slotw, centred=True):
    """-n sign lines in the unit box of a slot slotw letter widths wide."""
    if DISC_MODE:
        return disc_lines(slotw / 2 if centred else (N_DOT_GAP + N_DOT_R) / ASPECT, slotw)
    return N_SHAPES[N_SHAPE]


if DISC_MODE:
    N_THIN_W = DOT_SLOT_W / RWF
if N_CODA:
    CODA["n"] = CODA["n_thin"] = N_SHAPES[N_SHAPE]
    if DISC_MODE:
        CODA["n_thin"] = n_lines(DOT_SLOT_W, centred=False)
        CODA["n"] = n_lines(RWF * N_MED_W)
CODA_WF = lambda t: RWF * (N_THIN_W if t == "n_thin" else N_MED_W if t == "n" else 1.)
LET_W = qap.get("widths", {})                            # letter widths / standard width (narrow onsets)
MARK_ROWS = [r for r in json.load(open(os.path.join(OUT, "mark_optimizer.json"), encoding="utf8"))["runs"]
             if r.get("feasible", True)]

# ---- running text (Doxo, Globasa)
tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
glb = re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S)).lower())
ALLOWED = set(LET) | set("aeiou")
_TOKENS = [w for w in B.WORD_RE.findall(glb) if set(w) - {"-"} <= ALLOWED]
WORDS = [w.replace("-", "") for w in _TOKENS]            # both scripts
WITH_HYPHEN = {w: t for w, t in zip(WORDS, _TOKENS) if w != t}     # the reader's lexicon splits these words as the text does
PARSES = B.load_parses()
ELEMS = [B.word_elements(w, PARSES)[0] for w in _TOKENS]   # with the hyphen: a syllable never crosses it (imanu-neniblemo)


def element_glyphs(els, K):
    """Glyphs of blockgram elements under mark set K: (kind, type key, Latin letters)."""
    seq = []
    for e in els:
        if True:
            if e[0] == "H":
                seq.append(("full", (e[1], ("zero",)), 1))
            elif e[0] == "B":
                on, med, v, fin = e[1] or "∅", e[2], e[3], e[4]
                marks, _ = mark_state((med, v, fin if fin in (("y", "w") if N_CODA else ("n", "y", "w")) else ""), K)
                if N_CODA and N_OVERLAP and fin == "n" and not med and v != "zero":
                    marks = tuple(sorted(marks + ("-nc",)))
                stacked = bool(STACK and med and v != "zero" and (fin in CODA or (N_CODA and fin == "n")) and fin not in ("y", "w"))
                if stacked:
                    marks = tuple(sorted(marks + ("c:" + fin,)))
                n_vowel = 1 + stacked + ("-n" in marks) + ("-nc" in marks) + (fin in ("y", "w") and "a" + fin in marks)
                if med and med + "-" not in K:          # medial as its own letter: it carries the block's marks
                    seq.append(("full", (on, ("zero",)), on != "∅"))
                    seq.append(("full", (med, marks), 1 + n_vowel))
                else:
                    seq.append(("full", (on, marks), (on != "∅") + bool(med) + n_vowel))
                if fin in ("y", "w") and "a" + fin not in marks:
                    seq.append(("full", (fin, ("zero",)), 1))
                if stacked or (N_CODA and fin == "n" and "-nc" in marks):
                    pass
                elif N_CODA and fin == "n":
                    seq.append(("coda", "n" if med else "n_thin", 1))
                elif fin in CODA:
                    seq.append(("coda", fin, 1))
    return seq


def stems(kind, t, side):
    """Vertical stem intervals (y in the letter zone, 0..1) of a glyph's letter on its left (0) or right (1) edge."""
    ls = CODA[t] if kind == "coda" else LET[t[0]]
    out = []
    for l in ls:
        for (x0, y0), (x1, y1) in zip(l, l[1:]):
            if abs(x0 - side) < .02 and abs(x1 - side) < .02 and abs(y1 - y0) > .02:
                out.append((min(y0, y1), max(y0, y1)))
    return out


def overlap(ia, ib):
    return sum(max(0., min(a1, b1) - max(a0, b0)) for a0, a1 in ia for b0, b1 in ib)


def joinable(g1, g2):
    """Two neighbouring glyphs can share a stem: the first's right stem overlaps the second's left stem."""
    return overlap(stems(g1[0], g1[1], 1.), stems(g2[0], g2[1], 0.)) > .02


# STEM_KERN (letter heights; 2026-12-28): extra space where two upright strokes face each other inside a word (b + h in rubahe, the -n bar + d
# in jandan): without it they read as one double stem
STEM_KERN = float(os.environ.get("STEM_KERN", 0))


def facing(g1, g2):
    """Two neighbouring glyphs (kind, type) with upright strokes facing over at least half a letter height. A block with a slot medial / stacked
    coda ends in that slot, not in its onset's right stem; the thin -n bar counts as a stem on both sides."""
    bar = lambda g: g[0] == "coda" and g[1] in ("n", "n_thin")
    slot = g1[0] == "full" and any(m.startswith("c:") or m in SIDE_MED for m in g1[1][1])
    r = [(.4, 1.)] if bar(g1) else [] if slot else stems(g1[0], g1[1], 1.)
    return overlap(r, [(.4, 1.)] if bar(g2) else stems(g2[0], g2[1], 0.)) >= .5


def ligate(gs):
    """Runs of joinable glyphs as ligatures ("lig", ((kind, type), ...), letters); other glyphs unchanged."""
    out, run = [], [gs[0]] if gs else []
    for g in gs[1:]:
        if joinable(run[-1], g):
            run.append(g)
        else:
            out.append(run)
            run = [g]
    if run:
        out.append(run)
    return [r[0] if len(r) == 1 else ("lig", tuple((k, t) for k, t, _ in r), sum(n for _, _, n in r)) for r in out]


def morph_joins(m, K):
    """Stem joins a ligature of morpheme m would make under mark set K."""
    gs = element_glyphs(B.blocks_of_morph(m), K)
    return sum(joinable(a, b) for a, b in zip(gs, gs[1:]))


def word_glyphs(w, els, K, ligs=frozenset()):
    """Glyphs of one word (elements els) under mark set K; morphemes in `ligs` with shared-stem ligatures."""
    seq = []
    if True:
        morphs = [m for m, _ in PARSES.get(w, ((w, "root"),))]
        chunks, cur = [], []
        for e in els:
            if e[0] == "|":
                chunks.append(cur)
                cur = []
            else:
                cur.append(e)
        chunks.append(cur)
        if ligs and len(chunks) == len(morphs):
            for m, ch in zip(morphs, chunks):
                gs = element_glyphs(ch, K)
                seq += ligate(gs) if m in ligs or "*" in ligs else gs
        else:
            seq += element_glyphs(els, K)
    return seq


def derivative_text(K, ligs=frozenset()):
    """Glyph sequence of the Doxo text under mark set K: per glyph (kind, type key, Latin letters), word ends.
    Morphemes in `ligs` are written with shared-stem ligatures ("lig", parts, letters): still phonetic."""
    seq, ends = [], []
    for w, els in zip(WORDS, ELEMS):
        seq += word_glyphs(w, els, K, ligs)
        ends.append(len(seq))
    return seq, ends


TW_TURNED = [t for _, t in HR.line_transforms([[(0., 0.), (1., 1.)]])]   # rongorongo: 180 deg weighted 2
TW_UPRIGHT = [1., 1.] + TW_TURNED[2:]                                     # read in one direction: 180 deg = 1
if os.environ.get("ONE_WAY") == "1":                                       # trial (user, 2026-12-28): the script read left to right only
    TW_TURNED = list(TW_UPRIGHT)
FAST = HR._fast()


def transformed(lines):
    """The reader's six transforms of a glyph (order of human_reader.line_transforms)."""
    return [t for t, _ in HR.line_transforms(lines)]


DIST_CACHE = OrderedDict()                         # (glyph list id, canvas, sizes) -> (glyph list, D)
DIST_CACHE_MB = float(os.environ.get("DIST_CACHE_MB", 1500))


YF_OF = {}                                         # id(glyph list) -> letter height / box height (HR.Y_FRAC)


class _yfrac:
    """Set HR.Y_FRAC for a glyph list's reader calls (blocks on a zoned canvas), restored after."""
    def __init__(self, glyphs):
        self.v = YF_OF.get(id(glyphs), 1.)

    def __enter__(self):
        self.old, HR.Y_FRAC = HR.Y_FRAC, self.v

    def __exit__(self, *a):
        HR.Y_FRAC = self.old


def reader_dists(glyphs, sizes, gw, gh):
    """(6, n, n) float32 distances |desc(i) - desc(transform_t(j))| on a common gw x gh canvas: the reader's
    confusion at any noise follows in closed form (reader_conf), so descriptors are computed once per size.
    Cached (LRU, DIST_CACHE_MB) so reader tables and word scoring share them; descriptors of all glyphs and
    transforms in one parallel Rust call (globasa_fast.reader_descs) when built."""
    key = (id(glyphs), len(glyphs), float(gw), float(gh), hash(tuple(map(tuple, sizes))), YF_OF.get(id(glyphs), 1.))
    hit = DIST_CACHE.get(key)
    if hit is not None and hit[0] is glyphs:
        DIST_CACHE.move_to_end(key)
        return hit[1]
    with _yfrac(glyphs):
        D = _reader_dists(glyphs, sizes, gw, gh)
    DIST_CACHE[key] = (glyphs, D)
    while sum(v[1].nbytes for v in DIST_CACHE.values()) > DIST_CACHE_MB * 2 ** 20 and len(DIST_CACHE) > 1:
        DIST_CACHE.popitem(last=False)
    return D


def _reader_dists(glyphs, sizes, gw, gh):
    pr = HR._params()
    if hasattr(FAST, "reader_descs"):
        flat, d = FAST.reader_descs([HR._tuples(g) for g in glyphs], [(float(w), float(h)) for w, h in sizes],
                                    float(gw), float(gh), pr, 6)
        A = np.asarray(flat, np.float32).reshape(6, len(glyphs), d)
        for gi, g in enumerate(glyphs):                  # blobs (solid dots) are added in Python: isotropic energy
            if any(HR.is_blob(l) for l in g):
                for t, tg in enumerate(transformed(g)):
                    A[t, gi] += HR.blob_vec(HR.split_blobs(tg)[1], sizes[gi][0], sizes[gi][1], gw, gh)
        s2 = (A[0] * A[0]).sum(1)
        return np.stack([np.sqrt(np.maximum(s2[:, None] + (A[t] * A[t]).sum(1)[None, :] - 2 * A[0] @ A[t].T, 0))
                         for t in range(6)])
    desc = lambda ls, w, h: HR.desc_with_blobs(FAST, ls, w, h, gw, gh, pr)
    S = np.stack([desc(g, w, h) for g, (w, h) in zip(glyphs, sizes)])
    s2 = (S * S).sum(1)
    tr = [transformed(g) for g in glyphs]
    out = []
    for t in range(6):
        T = np.stack([desc(tg[t], w, h) for tg, (w, h) in zip(tr, sizes)])
        d2 = s2[:, None] + (T * T).sum(1)[None, :] - 2 * S @ T.T
        out.append(np.sqrt(np.maximum(d2, 0)))
    return np.stack(out)


def reader_conf(D, cx, noise, tw):
    """human_reader.confusion from precomputed distances: M_ij = sum_t w_t Phi(-D_tij / (2 noise sqrt((cx_i +
    cx_j) / 2))); diagonal zeroed."""
    cx = np.asarray(cx, np.float32)
    nz = 2 * noise * np.sqrt((cx[:, None] + cx[None, :]) / 2)
    M = sum(w * scipy.special.ndtr(-D[t] / nz) for t, w in enumerate(tw) if w)
    np.fill_diagonal(M, 0)
    return M.astype(np.float64)


def confusion_to_p(M, tw):
    """Reader confusion (diagonal zeroed) -> P(j|i). Small misreads: P(j|i) ~ M_ij (the reader's union bound).
    The weight of the right answer grows from 1 to the saturated pairwise value .5 x transform weights as the
    row's confusion saturates, so at infinite noise every row is uniform (chance), not below chance."""
    n = len(M)
    c = .5 * sum(tw)
    sat = np.clip(M.sum(1) / (c * max(n - 1, 1)), 0, 1)
    self_w = 1 + (c - 1) * sat
    den = self_w + M.sum(1)
    P = M / den[:, None]
    P[np.arange(n), np.arange(n)] = self_w / den
    return P


# ---- reader tables: per glyph type, info transmitted and P(correct) over effective size x noise
READER_CACHE = os.environ.get("READER_CACHE", "1") == "1"
READER_CACHE_DIR = os.path.join(HERE, "cache", "reader_tables")
_CODE_HASH = None


def _code_hash():
    """Source of everything the tables depend on beyond their arguments: this file's reader-table functions, the
    Python reader (human_reader.py) and the Rust reader / tables (reader.rs, crowd.rs)."""
    global _CODE_HASH
    if _CODE_HASH is None:
        import hashlib
        import inspect
        h = hashlib.sha1()
        for f in (reader_tables, _reader_tables, _reader_dists, reader_conf, confusion_to_p):
            h.update(inspect.getsource(f).encode())
        for path in (os.path.join(HERE, "human_reader.py"),
                     os.path.join(ROOT, "rust", "globasa_fast", "src", "reader.rs"),
                     os.path.join(ROOT, "rust", "globasa_fast", "src", "crowd.rs")):
            if os.path.exists(path):
                h.update(open(path, "rb").read())
        _CODE_HASH = h.hexdigest()
    return _CODE_HASH


def reader_tables(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw):
    """glyphs at unit size; sizes/gw/gh are multiplied by each grid value. Returns info, pc: (len(grid), len(M), n).
    Cached on disk (cache/reader_tables/<sha1>.npz, READER_CACHE=0 off) by all arguments, the reader's parameters
    and noise, the noise grid and the source of the reader code, so a repeated layout or script costs nothing."""
    if not READER_CACHE:
        return _reader_tables(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw)
    with _yfrac(glyphs):
        return _reader_tables_cached(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw)


def _reader_tables_cached(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw):
    import hashlib
    h = hashlib.sha1()
    h.update(json.dumps([[[[round(float(x), 6), round(float(y), 6)] for x, y in l] for l in g] for g in glyphs]).encode())
    h.update(np.asarray(sizes, np.float64).tobytes())
    for a in (gw, gh, cx, prior, scale_grid, tw, M_GRID, HR._params(), HR.HUMAN_NOISE):
        h.update(np.asarray(a, np.float64).tobytes())
    h.update(_code_hash().encode())
    path = os.path.join(READER_CACHE_DIR, h.hexdigest() + ".npz")
    if os.path.exists(path):
        with np.load(path) as z:
            return z["info"], z["pc"]
    info, pc = _reader_tables(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw)
    os.makedirs(READER_CACHE_DIR, exist_ok=True)
    tmp = path + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, info=info, pc=pc)
    os.replace(tmp, path)                          # atomic: parallel runs never read a half-written file
    return info, pc


def _reader_tables(glyphs, sizes, gw, gh, cx, prior, scale_grid, tw):
    n = len(glyphs)
    info = np.zeros((len(scale_grid), len(M_GRID), n), np.float32)
    pc = np.zeros_like(info)
    q0 = np.asarray(prior, float) / np.sum(prior)
    rust = hasattr(FAST, "info_tables")
    if not rust and not getattr(reader_tables, "warned", False):
        print("  (fallback: numpy reader tables, globasa_fast has no info_tables: rebuild the extension)", flush=True)
        reader_tables.warned = True
    for a, s in enumerate(scale_grid):
        D = reader_dists(glyphs, [(w * s, h * s) for w, h in sizes], gw * s, gh * s)
        if rust:                                   # same computation in Rust, rows in parallel (crowd.rs)
            i_, p_ = FAST.info_tables(np.ascontiguousarray(D, np.float32), [float(c) for c in cx], list(map(float, tw)),
                                      [float(HR.HUMAN_NOISE * m) for m in M_GRID], [float(v) for v in prior])
            info[a], pc[a] = i_.reshape(len(M_GRID), n), p_.reshape(len(M_GRID), n)
            continue
        for b, m in enumerate(M_GRID):
            M = reader_conf(D, cx, HR.HUMAN_NOISE * m, tw)
            P = confusion_to_p(M, tw)
            q = q0 @ P
            with np.errstate(divide="ignore", invalid="ignore"):
                info[a, b] = np.nansum(np.where(P > 0, P * np.log2(P / q[None]), 0), 1)
            pc[a, b] = np.diag(P)
    return info, pc


def lookup(tab, grid, eff, m, types):
    """Bilinear lookup in (log effective size, log noise multiplier) for arrays eff, m, types."""
    ge, gm = np.log(grid), np.log(M_GRID)
    fe = np.clip(np.interp(np.log(np.maximum(eff, 1e-6)), ge, np.arange(len(ge))), 0, len(ge) - 1.001)
    fm = np.clip(np.interp(np.log(m), gm, np.arange(len(gm))), 0, len(gm) - 1.001)
    i0, j0 = fe.astype(int), fm.astype(int)
    u, v = fe - i0, fm - j0
    return ((1 - u) * (1 - v) * tab[i0, j0, types] + u * (1 - v) * tab[i0 + 1, j0, types]
            + (1 - u) * v * tab[i0, j0 + 1, types] + u * v * tab[i0 + 1, j0 + 1, types])


def complexity(lines, w, h, ref=1., yf=None):
    """Perimetric complexity of the drawn glyph; blobs (solid dots) are painted as filled discs (radius in letter
    heights = R h yf, yf = letter height / canvas height)."""
    pen = max(1, int(round(TX.LATIN_STROKE * XH_EM * 128)))
    plain, blobs = HR.split_blobs(lines)
    img = TE.draw(plain, False, w=int(round(w)), h=int(round(h)), pen=pen, m=12)
    if blobs:
        dr = ImageDraw.Draw(img)
        yf = HR.Y_FRAC if yf is None else yf
        for x, y, r in blobs:
            rp = r * h * yf
            dr.ellipse([12 + x * w - rp, 12 + y * h - rp, 12 + x * w + rp, 12 + y * h + rp], fill=0)
    ink = np.asarray(img) < 128
    return TX.perimetric(ink) / ref if lines else 1.


def amp_matrix(cx):
    """Flanker weight A(cx_f) x similarity(cx_t, cx_f), (target, flanker)."""
    cx = np.asarray(cx, float)
    A = (1 + C50) * cx / (cx + C50)
    return A[None, :] * 2. ** -np.abs(np.log2(cx[:, None] / cx[None, :]))


def crit(phi):
    return np.sqrt((B_RAD * phi) ** 2 + S_FOV_DEG ** 2), np.sqrt((B_TAN * phi) ** 2 + S_FOV_DEG ** 2)


def edge(d, s):
    return 1 / (1 + (d / s) ** EDGE_P)


# ---- Latin: skeletons, complexity, calibration on Legge's trigram span
LAT_SK = HR.latin_skeleton_lines(screen=16)        # (lines, w px, h px) at 16 px/em
LAT_K = "abcdefghijklmnopqrstuvwxyz"
LAT_REF_CX = float(np.mean([complexity(l, w * 8, h * 8) for l, w, h in LAT_SK]))
LAT_CX = np.array([complexity(l, w * 8, h * 8, LAT_REF_CX) for l, w, h in LAT_SK])
LAT_ADV = np.array([fnt.getlength(c) / 1000 for c in LAT_K])     # em
LAT_GW, LAT_GH = max(w for _, w, _ in LAT_SK), max(h for _, _, h in LAT_SK)
LAT_SIZES = [(w, h) for _, w, h in LAT_SK]
LAT_GRID = EFF_GRID / 16                           # table scale factors relative to the 16 px/em skeletons
lat_text = Counter(c for w in WORDS for c in w if c in LAT_K)
LAT_PRIOR = np.array([lat_text[c] + .5 for c in LAT_K])
print("Latin reader tables...", flush=True)
LAT_INFO_U, LAT_PC_U = reader_tables([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH, LAT_CX,
                                     np.ones(26), LAT_GRID, TW_UPRIGHT)
LAT_INFO, LAT_PC = reader_tables([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH, LAT_CX, LAT_PRIOR, LAT_GRID,
                                 TW_UPRIGHT)
LAT_AMP = amp_matrix(LAT_CX)
LAT_INNER = None                     # set after glyph_parts is defined (INNER_CROWD=1)


def trigram_bits(kappa, n=3000):
    """Legge's visual span (bits over slots -6..6) of uniform Latin trigrams, monospaced, 1 deg x-height."""
    ppem = LEGGE_XH_DEG / DEG_PER_PX / XH_EM
    adv_deg = .602 * ppem * DEG_PER_PX                    # DejaVu Sans Mono advance: standard spacing
    acc = Counter()
    cnt = Counter()
    for c in range(-LEGGE_SLOTS + 1, LEGGE_SLOTS):
        T = rng.integers(0, 26, (n, 3))
        for k in range(3):
            slot = c + k - 1
            phi = abs(slot) * adv_deg
            s_r, _ = crit(phi)
            L = np.zeros(n)
            for k2 in range(3):
                if k2 != k:
                    L += edge(abs(k2 - k) * adv_deg, s_r) * LAT_AMP[T[:, k], T[:, k2]]
            eff = np.full(n, ppem / (1 + phi / E2_DEG) / 16)
            p = lookup(LAT_PC_U, LAT_GRID, eff, np.sqrt(1 + kappa * L), T[:, k])
            acc[slot] += p.sum()
            cnt[slot] += n
    bits = {s: -.036996 + 4.6761 * acc[s] / cnt[s] for s in cnt}
    return sum(bits.values()), bits


def trigram_mi(kappa, n=3000):
    """The same trigram span in the model's own unit: mutual information of uniform letters (LAT_INFO_U) summed
    over slots -6..6 (independent letters: the per-slot sum is the exact joint information)."""
    g = np.random.default_rng(11)
    ppem = LEGGE_XH_DEG / DEG_PER_PX / XH_EM
    adv_deg = .602 * ppem * DEG_PER_PX
    acc, cnt = Counter(), Counter()
    for c in range(-LEGGE_SLOTS + 1, LEGGE_SLOTS):
        T = g.integers(0, 26, (n, 3))
        for k in range(3):
            slot = c + k - 1
            phi = abs(slot) * adv_deg
            s_r, _ = crit(phi)
            L = np.zeros(n)
            for k2 in range(3):
                if k2 != k:
                    L += edge(abs(k2 - k) * adv_deg, s_r) * LAT_AMP[T[:, k], T[:, k2]]
            eff = np.full(n, ppem / (1 + phi / E2_DEG) / 16)
            acc[slot] += lookup(LAT_INFO_U, LAT_GRID, eff, np.sqrt(1 + kappa * L), T[:, k]).sum()
            cnt[slot] += n
    bits = {s: acc[s] / cnt[s] for s in cnt}
    return sum(bits.values()), bits


# calibrations cached by the constants they depend on (RECALIBRATE=1 forces a rerun)
CAL_FILE = os.path.join(OUT, "saccade_calibration.json")
CAL_KEY = json.dumps([VIEW_CM, B_RAD, B_TAN, S_FOV_DEG, EDGE_P, C50, E2_DEG, LEGGE_BITS, LEGGE_SLOTS, LEGGE_XH_DEG,
                      EXT_DEG, FLANK_K, FLANK_LINES, N_FIX, LATIN_PITCH, float(HR.HUMAN_NOISE), float(LAT_REF_CX),
                      list(EFF_GRID), list(M_GRID)] + ([KAPPA_CAL] if KAPPA_CAL != "accuracy" else []))
_span = trigram_mi if KAPPA_CAL == "mi" else (lambda k: trigram_bits(k))
_cal_all = json.load(open(CAL_FILE, encoding="utf8")) if os.path.exists(CAL_FILE) else {}
_cal = {} if os.environ.get("RECALIBRATE") == "1" else _cal_all.get(CAL_KEY, {})
lo, hi = 0., 50.
b0, _ = _span(0.)
print(f"Latin trigram span without crowding: {b0:.1f} bits (acuity only; {KAPPA_CAL}); Legge: {LEGGE_BITS}", flush=True)
if b0 < LEGGE_BITS:
    KAPPA = 0.
    print("(fallback: acuity alone already below Legge's span; KAPPA = 0)", flush=True)
elif "kappa" in _cal:
    KAPPA = _cal["kappa"]
    print(f"(KAPPA from {os.path.basename(CAL_FILE)})", flush=True)
else:
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _span(mid)[0] > LEGGE_BITS else (lo, mid)
    KAPPA = (lo + hi) / 2
CAL_BITS, CAL_SLOTS = trigram_bits(KAPPA)
CAL_MI, CAL_MI_SLOTS = trigram_mi(KAPPA)
print(f"KAPPA {KAPPA:.3f} (fitted on {KAPPA_CAL}): trigram span {CAL_BITS:.1f} bits by Legge's accuracy line, "
      f"{CAL_MI:.1f} bits as the model's mutual information; per slot "
      + " ".join(f"{s}:{v:.2f}/{CAL_MI_SLOTS[s]:.2f}" for s, v in sorted(CAL_SLOTS.items())), flush=True)

# ---- Hangul vs Latin calibration against published data (user, 2026-12-09; SECTIONS=...,hangul). Published targets:
# (1) Wang, He & Legge 2014 (J Vis): visual span ~10.5 slots for Latin lowercase, ~4.5 for complex Chinese characters,
#     crowding the main limit; (2) He, Baek & Legge 2018 (Vision Res): maximum reading speed falls central -> periphery
#     by x6.5 for Korean, x2.8 for English, attributed to crowding inside each stacked block; (3) Korean J Cogn Sci
#     (JAKO201622341792261): syllable recognition falls with complexity (V, CV, CVC, CVCC). Model: Legge's trigram
#     method (uniform random trigrams, slots -6..6 at standard spacing; accuracy per slot from the reader tables at the
#     slot's eccentricity, effective size and crowding load); span size = width of the accuracy profile >= 80% (slots);
#     span bits = summed mutual information. Central: on the horizontal meridian. Peripheral: the trigram line 10 deg
#     in the lower field (flankers tangential: b_tan), print magnified by 1 + 10 / E2 so acuity does not limit (maximum
#     reading speed is measured above the critical print size). Reading speed ~ span (Legge et al. 2007), so the
#     central / peripheral ratio of span bits is compared with (2). Glyphs: Noto Sans CJK (KR face for Hangul, TC for
#     Chinese) skeletons, full-width; Latin DejaVu. Character size: Latin x-height 1 deg; CJK em 1 deg (assumed).
#     Complex Chinese: 26 common traditional characters of >= 15 strokes (chosen here, not the paper's list).
#     INNER_CROWD (env, default 1): crowding between the parts of one glyph (its connected skeleton pieces), with the
#     same Bouma law in the direction joining the parts, added to the load (applies to Hangul jamo, derivative marks).
def _skel(chars, index, px=64, screen=16):
    import hashlib
    font = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    h_ = hashlib.sha1(json.dumps([font, index, px, screen, list(chars)]).encode()).hexdigest()[:16]
    path = os.path.join(HERE, "cache", f"cjk_skeletons_{h_}.json")
    if os.path.exists(path):
        return [([[tuple(p) for p in l] for l in ls], w, h) for ls, w, h in json.load(open(path, encoding="utf8"))]
    import pixel_lib as PL
    from PIL import Image, ImageDraw
    f = ImageFont.truetype(font, px, index=index)
    asc, desc = f.getmetrics()
    out = []
    for ch in chars:
        im = Image.new("L", (px, asc + desc), 0)
        ImageDraw.Draw(im).text((0, 0), ch, fill=255, font=f)
        out.append((PL.skeleton_lines(PL.zhang_suen(np.asarray(im) > 127)), screen, (asc + desc) * screen / px))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w", encoding="utf8"))
    return out




def glyph_parts(lines, w, h, tol=2.5 / 64):
    """Connected pieces of a skeleton (box fractions; box w x h px at 16 px/em; pieces within `tol` em of each other
    are one part): their centres in em."""
    pts = [np.asarray(l, float) * (w / 16., h / 16.) for l in lines if len(l) >= 1]
    n = len(pts)
    par = list(range(n))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if np.min(np.hypot(*(pts[i][:, None, :] - pts[j][None, :, :]).transpose(2, 0, 1))) < tol:
                par[f(i)] = f(j)
    groups = {}
    for i in range(n):
        groups.setdefault(f(i), []).append(pts[i])
    return [np.concatenate(g).mean(0) for g in groups.values()]


def bouma_dir(v, pos, s_r, s_t):
    """Critical spacing along direction v at visual-field position pos (deg; x right, y down): Bouma ellipse."""
    d, ph = math.hypot(*v), math.hypot(*pos)
    if ph < 1e-9 or d < 1e-12:
        return s_r
    r = min(1., abs(v[0] * pos[0] + v[1] * pos[1]) / d / ph)
    return 1 / math.sqrt((r / s_r) ** 2 + ((1 - r * r) ** .5 / s_t) ** 2)


if INNER_CROWD:                      # Latin part pairs, in em (Latin's size unit is px per em)
    LAT_INNER = CF.inner_pairs([glyph_parts(l, w, h) for l, w, h in LAT_SK])


if "hangul" in SECTIONS:
    L_IDX, V_IDX = [0, 2, 3, 5, 6, 7, 9, 12, 18], [0, 4, 8, 13, 18, 20]       # common onsets; a eo o u eu i
    T_IDX, TT_IDX = [1, 4, 8, 16, 17, 21], [3, 5, 9, 10, 11, 18]             # simple / double codas
    syl = lambda l, v, t: chr(0xAC00 + (l * 21 + v) * 28 + t)
    g_ = np.random.default_rng(3)
    HTYPES = {"V": [syl(11, v, 0) for v in V_IDX],                         # null onset ieung + vowel
              "CV": [syl(l, v, 0) for l in L_IDX for v in V_IDX],
              "CVC": [syl(l, v, t) for l in L_IDX for v in V_IDX for t in T_IDX],
              "CVCC": [syl(l, v, t) for l in L_IDX for v in V_IDX for t in TT_IDX]}
    HSET, HKIND = [], []
    for k_, n_k in (("V", 6), ("CV", 20), ("CVC", 20), ("CVCC", 20)):
        ch_ = list(g_.choice(HTYPES[k_], n_k, replace=False)) if n_k < len(HTYPES[k_]) else HTYPES[k_]
        HSET += ch_
        HKIND += [k_] * len(ch_)
    HKIND = np.array(HKIND)
    CHN = list("體聽議護讓變邊鐵壓應響顯藥輕職識蘭歡縣難麗讀環營觀聲")
    alph = {"latin": ([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH)}
    for nm, chars, idx in (("hangul", HSET, 1), ("chinese", CHN, 3)):          # Noto Sans CJK: 1 = KR, 3 = TC
        sk = _skel(chars, idx)
        alph[nm] = ([l for l, _, _ in sk], [(w, h) for _, w, h in sk], 16., max(h for _, _, h in sk))
    out_h = {"targets": {"span_latin_slots": 10.5, "span_complex_chinese_slots": 4.5,
                         "central_over_peripheral_reading_speed": {"latin": 2.8, "korean": 6.5},
                         "syllable_accuracy_order": "V > CV > CVC > CVCC"}, "inner_crowd": INNER_CROWD, "model": {}}
    ECC_P = float(os.environ.get("HANGUL_ECC", 10.))
    # peripheral print size relative to the central 1 deg: "auto" = acuity scaling 1 + ECC / E2 (removes acuity and,
    # with it, nearly all crowding along the line); numbers = fixed magnifications (assumed; the papers' print sizes
    # are above the critical print size, which grows less than acuity scaling with eccentricity)
    MAGS = [m_ for m_ in os.environ.get("HANGUL_MAGS", "1,2,4,auto").split(",") if m_]
    for nm, (gl, sz, gw, gh) in alph.items():
        cx = np.array([complexity(l, w * 8, h * 8, LAT_REF_CX) for l, (w, h) in zip(gl, sz)])
        print(f"  {nm}: reader tables for {len(gl)} glyphs...", flush=True)
        pc_u = LAT_PC_U if nm == "latin" else reader_tables(gl, sz, gw, gh, cx, np.ones(len(gl)), EFF_GRID / 16,
                                                             TW_UPRIGHT)[1]
        amp = amp_matrix(cx)
        parts_ = [glyph_parts(l, w, h) for l, (w, h) in zip(gl, sz)]
        if nm == "latin":
            ppem = LEGGE_XH_DEG / DEG_PER_PX / XH_EM
            adv_em = .602
        else:
            ppem = 1. / DEG_PER_PX                         # CJK em = 1 deg (assumed), full-width advance
            adv_em = 1.
        em_deg = ppem * DEG_PER_PX
        res_nm = {}
        for cond, ecc, mag in [("central", 0., 1.)] + [
                (f"peripheral_{ECC_P:g}deg_lower_x{m_}", ECC_P, 1 + ECC_P / E2_DEG if m_ == "auto" else float(m_))
                for m_ in MAGS]:
            acc, cnt, by_kind, n_ = Counter(), Counter(), {}, 3000
            for c in range(-LEGGE_SLOTS + 1, LEGGE_SLOTS):
                T = g_.integers(0, len(gl), (n_, 3))
                for k in range(3):
                    slot = c + k - 1
                    pos = (slot * adv_em * em_deg * mag, ecc)
                    phi = math.hypot(*pos)
                    s_r, s_t = crit(phi)
                    s_line = bouma_dir((1., 0.), pos, s_r, s_t)
                    Lx = np.zeros(n_)
                    for k2 in range(3):
                        if k2 != k:
                            Lx += edge(abs(k2 - k) * adv_em * em_deg * mag, s_line) * amp[T[:, k], T[:, k2]]
                    if INNER_CROWD:
                        for gi in np.unique(T[:, k]):
                            pc_ = parts_[gi]
                            li = 0.
                            for a_ in range(len(pc_)):
                                for b_ in range(a_ + 1, len(pc_)):
                                    v = (pc_[b_] - pc_[a_]) * em_deg * mag
                                    d = math.hypot(*v)
                                    if d > 1e-9:
                                        li += 2 * edge(d, bouma_dir(v, pos, s_r, s_t))
                            Lx[T[:, k] == gi] += li / max(len(pc_), 1)    # per part: mean load
                    eff = np.full(n_, ppem * mag / (1 + phi / E2_DEG) / 16)
                    p = lookup(pc_u, EFF_GRID / 16, eff, np.sqrt(1 + KAPPA * Lx), T[:, k])
                    acc[slot] += p.sum()
                    cnt[slot] += n_
                    if nm == "hangul" and abs(slot) in (1, 2):
                        for kk in ("V", "CV", "CVC", "CVCC"):
                            by_kind.setdefault(kk, []).extend(p[HKIND[T[:, k]] == kk])
            sl_ = sorted(cnt)
            prof = np.array([acc[q] / cnt[q] for q in sl_])
            bits = sum(-.036996 + 4.6761 * x for x in prof)
            fine = np.linspace(sl_[0], sl_[-1], 2401)
            above = np.interp(fine, sl_, prof) >= .8
            width = float(above.sum() * (fine[1] - fine[0])) + (1. if above.any() else 0.)
            res_nm[cond] = {"span_slots_80": round(width, 2), "span_bits_legge_line": round(bits, 2),
                            "accuracy_profile": {int(q): round(float(x), 3) for q, x in zip(sl_, prof)}}
            if by_kind:
                res_nm[cond]["syllable_accuracy_slots_1_2"] = {kk: round(float(np.mean(v)), 3)
                                                               for kk, v in by_kind.items()}
            print(f"  {nm:8} {cond:22}: span {width:5.2f} slots (>= 80%), {bits:5.1f} bits; profile "
                  + " ".join(f"{x:.2f}" for x in prof)
                  + ("; syllables at slots +-1,2: " + " ".join(f"{kk} {np.mean(v):.3f}" for kk, v in by_kind.items())
                     if by_kind else ""), flush=True)
        res_nm["central_over_peripheral_bits"] = {
            kp: round(res_nm["central"]["span_bits_legge_line"] / max(v["span_bits_legge_line"], 1e-9), 2)
            for kp, v in res_nm.items() if kp != "central"}
        res_nm["complexity_vs_latin"] = round(float(cx.mean()), 3)
        res_nm["parts_per_glyph"] = round(float(np.mean([len(p_) for p_ in parts_])), 2)
        out_h["model"][nm] = res_nm
        print(f"  {nm}: central / peripheral span bits {res_nm['central_over_peripheral_bits']}, complexity "
              f"{res_nm['complexity_vs_latin']} x Latin, {res_nm['parts_per_glyph']} parts per glyph", flush=True)
    json.dump(out_h, open(os.path.join(HERE, "out", f"hangul_calibration{'_inner' if INNER_CROWD else ''}.json"),
                          "w", encoding="utf8"), indent=1, ensure_ascii=False)


    if SECTIONS == {"hangul"}:
        sys.exit(0)




# ---- one fixation model for any line of glyphs
GAP_FRAC = None                                    # word gap seen if >= GAP_FRAC x critical spacing (calibrated)
PREVIEW_LATIN = 15                                 # Latin word-length preview, letters right (McConkie & Rayner)
FIX_SEED = 5
ENV_CROWD = float(os.environ.get("ENV_CROWD", .25))   # word shape: share of crowding on the coarse outline (assumed)
WORD_SAMPLES = 8                                   # misread samples per word for the word-identification criterion
LEXICON = set(WORDS) | {w.strip().lower() for w in __import__("pandas").read_csv(
    os.path.join(ROOT, "word-list.csv"), usecols=["Word"])["Word"].dropna().astype(str) if w.strip().isalpha()}


import freq_blend
BLEND = freq_blend.load()["weights"]


class Decoder:
    """Context resolves confusions (user, 2026-12-08). The reader decodes a misread word: among lexicon words of the
    same glyph count, the MAP word under prior x reader likelihood, prod_k P(read_k | glyph_k) at each glyph's size and
    noise cell. Prior: Witten-Bell bigram on the text's previous unit (taken as read right: it was fixated before),
    backing off to a unigram that mixes the text's counts with a base distribution (freq_blend for Globasa, so words
    absent from Doxo keep mass). All text counts are leave-one-out: the token being read is removed from its own
    unigram and bigram counts, so the test text does not leak into its prior."""

    def __init__(self, units, lex_types, base=None, env_of=None, env_conf=None):
        self.env_of, self.env_conf = (None if env_of is None else np.asarray(env_of)), env_conf
        self.units = list(units)
        self.uni = Counter(self.units)
        self.N = len(self.units)
        self.big = Counter(zip(self.units, self.units[1:]))
        self.prev_n = Counter(self.units[:-1])
        self.n_follow = Counter(p for p, _ in self.big)
        groups = {}
        for w, t in lex_types.items():
            groups.setdefault(len(t), []).append((w, t))
        self.groups, self.where = {}, {}
        for L, items in groups.items():
            ws = [w for w, _ in items]
            W = np.array([t for _, t in items], np.int64).reshape(len(items), L)
            cnt = np.array([self.uni.get(w, 0) for w in ws], float)
            if base:
                p0 = np.array([base.get(w, 0.) for w in ws], float) + 1e-9
            else:
                p0 = np.ones(len(ws))
            self.groups[L] = (ws, W, cnt, p0 / p0.sum() * (len(ws) / len(lex_types)))
            self.where.update({w: (L, k) for k, w in enumerate(ws)})
        self.fol = {}

    def followers(self, prev, L):
        key = (prev, L)
        if key not in self.fol:
            ws = self.groups[L][0]
            ix = {w: k for k, w in enumerate(ws)}
            ks = [(ix[w], c) for (p, w), c in self.big.items() if p == prev and w in ix] if prev in self.prev_n else []
            self.fol[key] = (np.array([k for k, _ in ks], np.int64), np.array([c for _, c in ks], float))
        return self.fol[key]

    def log_prior(self, L, pos):
        ws, W, cnt, p0 = self.groups[L]
        true = self.units[pos]
        cnt = cnt.copy()
        k_true = self.where.get(true, (None, None))[1] if self.where.get(true, (None,))[0] == L else None
        if k_true is not None:
            cnt[k_true] -= 1
        n = self.N - 1
        p_uni = (cnt + n * p0) / (2 * n)
        prev = self.units[pos - 1] if pos > 0 else None
        if prev is not None and prev in self.prev_n:
            ks, cs = self.followers(prev, L)
            cs = cs.copy()
            if k_true is not None:
                cs[ks == k_true] -= 1
            c_prev = self.prev_n[prev] - 1
            lam = c_prev / (c_prev + self.n_follow[prev]) if c_prev > 0 else 0.
            p = (1 - lam) * p_uni
            if c_prev > 0:
                np.add.at(p, ks, lam * np.maximum(cs, 0) / c_prev)
        else:
            p = p_uni
        return np.log(np.maximum(p, 1e-300))

    def decode(self, R, cells, conf, pos, E=None, env_cells=None):
        """R: (samples, L) read glyph types -> decoded words (None if no lexicon word has L glyphs); with E (samples,
        L) read envelope classes also the word-shape likelihood. Returns (letters + context, + word shape)."""
        L = R.shape[1]
        if L not in self.groups:
            return [None] * len(R), [None] * len(R)
        ws, W, _, _ = self.groups[L]
        sc = self.log_prior(L, pos)[:, None] + np.zeros((1, len(R)))
        for k, c in enumerate(cells):
            P = conf(c)
            sc += np.log(np.maximum(P[W[:, k][:, None], R[:, k][None, :]], 1e-300))
        out = [ws[i] for i in sc.argmax(0)]
        if E is None:
            return out, out
        EW = self.env_of[W]
        for k, c in enumerate(env_cells):
            P = self.env_conf(c)
            sc += np.log(np.maximum(P[EW[:, k][:, None], E[:, k][None, :]], 1e-300))
        return out, [ws[i] for i in sc.argmax(0)]


def envelope_key(lines, zones, q=4):
    """Coarse outline of a glyph: per zone (y0, y1) the x extent of its ink, quantised to 1/q (None: empty)."""
    pts = [(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) for l in lines for (x0, y0), (x1, y1) in zip(l, l[1:])
           for t in np.linspace(0, 1, 9)] + [p for l in lines for p in l]
    out = []
    for z0, z1 in zones:
        xs = [x for x, y in pts if z0 - 1e-6 <= y <= z1 + 1e-6]
        out.append(None if not xs else (math.floor(min(xs) * q) / q, math.ceil(max(xs) * q) / q))
    return tuple(out)


def envelope_glyph(key, zones):
    """Outline boxes of an envelope key (canvas units)."""
    return [[(a, z0), (b, z0), (b, z1), (a, z1), (a, z0)] for (z0, z1), e in zip(zones, key) if e
            for a, b in [(e[0], max(e[1], e[0] + .05))]]


def envelope_alphabet(keys, widths, prior, gw, gh, grid, tw, zones):
    """Envelope classes of glyph types (keys + width) -> (class of each type, conf over classes)."""
    cls = sorted(set(zip(keys, widths)), key=repr)
    ix = {c: i for i, c in enumerate(cls)}
    env_of = np.array([ix[c] for c in zip(keys, widths)])
    glyphs = [envelope_glyph(k, zones) for k, _ in cls]
    sizes = [(gw * w_, gh) for _, w_ in cls]
    cx = [complexity([[(x, y) for x, y in l] for l in g], 8 * gw * w_, 8 * gh, LAT_REF_CX) for g, (_, w_) in
          zip(glyphs, cls)]
    return env_of, make_conf([(glyphs, sizes, gw * max(widths), gh, cx, grid, tw)]), len(cls)


def word_outcome(types, cells, spell, conf, lexicon, decoder=None, pos=None, env_cells=None):
    """Shares of samples where a word's glyphs read as the word, another real word, or a non-word.
    cells: per glyph (size index, noise index) of the reader tables; conf(cell) -> P(j|i) matrix."""
    true = "".join(spell[t] for t in types)
    ok = real = 0
    draws = []                                     # all samples of a glyph at once (inverse CDF)
    for t, c in zip(types, cells):
        cum = np.cumsum(conf(c)[t])
        draws.append(np.minimum(np.searchsorted(cum, rng.random(WORD_SAMPLES) * cum[-1], side="right"), len(cum) - 1))
    for k in range(WORD_SAMPLES):
        w = "".join(spell[d[k]] for d in draws)
        ok += w == true
        real += w != true and w in lexicon
    out = [ok / WORD_SAMPLES, real / WORD_SAMPLES, 1 - (ok + real) / WORD_SAMPLES]
    if decoder is not None:
        E = None
        if decoder.env_of is not None:             # word shape: envelope classes read with little crowding
            E = []
            for t, c in zip(types, env_cells):
                cum = np.cumsum(decoder.env_conf(c)[decoder.env_of[t]])
                E.append(np.minimum(np.searchsorted(cum, rng.random(WORD_SAMPLES) * cum[-1], side="right"),
                                    len(cum) - 1))
            E = np.stack(E, 1)
        dec_l, dec_s = decoder.decode(np.stack(draws, 1), cells, conf, pos, E, env_cells)
        unit = decoder.units[pos]
        for dec in (dec_s, dec_l):
            out += [sum(d == unit for d in dec) / WORD_SAMPLES,
                    sum(d is not None and d != unit for d in dec) / WORD_SAMPLES]
    return out


def fixation_scores(x, wd, types, letters, info_t, pc_t, grid, size_px, amp, ends, pitch_px, eff_of,
                    degrade=(1., 1.), spell=None, conf=None, lexicon=LEXICON, decoder=None, info_idx=None):
    """Mean over N_FIX fixations (word centres): bits, letters read and glyphs >= 80% correct, bits by degree;
    with spell/conf also word identification (fixated word, next word as preview) and word-boundary preview.
    x, wd: glyph centres / widths px; eff_of(size_px, phi) -> table scale; degrade = (acuity factor, noise
    factor) for the robustness criterion; info_idx: per token, its column of info_t (INFO_MODE=word: the token's
    (word prefix, glyph) pair; default its glyph type)."""
    n = len(x)
    words = np.random.default_rng(FIX_SEED).choice(np.arange(1, len(ends) - 1), size=min(N_FIX, len(ends) - 2),
                                                   replace=False)        # same words for every layout and script
    starts = np.concatenate([[0], ends[:-1]])
    ctx = CF.context(MODEL, x, wd, types, ends, pitch_px, size_px, eff_of)   # flanker table (Rust when built)
    L_all = CF.load(MODEL, ctx, amp, np.asarray(types))
    acc = Counter()
    prof = np.zeros(int(EXT_DEG))
    ge, gm = np.log(grid), np.log(M_GRID)
    for wi, r0, r1 in zip(words, ctx.offs[:-1], ctx.offs[1:]):
        a, b = starts[wi], ends[wi] - 1
        xf = (x[a] - wd[a] / 2 + x[b] + wd[b] / 2) / 2
        idx = ctx.tok[r0:r1].astype(np.int64)
        lo_ = int(idx[0]) if len(idx) else 0
        phi = ctx.phi[r0:r1].astype(float)
        L = L_all[r0:r1]                                # own-line Bouma flankers + neighbouring lines (crowd_fast)
        eff = eff_of(size_px, phi) * degrade[0]
        m = np.sqrt(1 + KAPPA * L) * degrade[1]
        i_ = lookup(info_t, grid, eff, m, types[idx] if info_idx is None else info_idx[idx])
        p_ = lookup(pc_t, grid, eff, m, types[idx])
        acc["bits"] += i_.sum()
        prof += np.bincount(np.minimum(phi, EXT_DEG - 1e-6).astype(int), i_, len(prof))
        acc["letters"] += (p_ * letters[idx]).sum()
        acc["glyphs_80"] += (p_ >= .8).sum()
        ahead = 0.
        for wj in range(wi + 1, min(wi + 12, len(ends) - 1)):  # letters ahead up to the first gap too small to see
            ga, gb = ends[wj] - 1, ends[wj]                     # last glyph of word wj, first of the next
            gap = (x[gb] - wd[gb] / 2) - (x[ga] + wd[ga] / 2)
            phi_g = abs((x[gb] - wd[gb] / 2 + x[ga] + wd[ga] / 2) / 2 - xf) * DEG_PER_PX
            if gap * DEG_PER_PX < GAP_FRAC * crit(phi_g)[0] / degrade[0]:
                break
            ahead += letters[starts[wj]:ends[wj]].sum()
        acc["boundary_preview_letters"] += ahead
        if spell is None:
            continue
        ci = np.clip(np.rint(np.interp(np.log(np.maximum(eff, 1e-6)), ge, np.arange(len(ge)))), 0, len(ge) - 1)
        cj = np.clip(np.rint(np.interp(np.log(m), gm, np.arange(len(gm)))), 0, len(gm) - 1)
        m_env = np.sqrt(1 + ENV_CROWD * KAPPA * L) * degrade[1]
        cje = np.clip(np.rint(np.interp(np.log(m_env), gm, np.arange(len(gm)))), 0, len(gm) - 1)
        for key, pos, (wa, wb) in (("fixated", wi, (a, b + 1)), ("next", wi + 1, (ends[wi], ends[wi + 1]))):
            sel = np.arange(wa, wb) - lo_
            sel = sel[(sel >= 0) & (sel < len(idx))]
            if len(sel) < wb - wa:                     # word partly outside the span: no context decoding
                continue
            r = word_outcome(types[idx[sel]], list(zip(ci[sel].astype(int), cj[sel].astype(int))), spell, conf,
                             lexicon, decoder, pos, list(zip(ci[sel].astype(int), cje[sel].astype(int))))
            for k_, v in zip(("right", "other_word", "nonword", "ctx_right", "ctx_other_word", "ctx_letters_right",
                              "ctx_letters_other_word"), r):
                acc[f"{key}_{k_}"] += v
    k = len(words)
    out = {key: round(v / k, 4) for key, v in acc.items()}
    out["bits_by_degree"] = [round(v, 2) for v in prof / k]
    return out


def degraded(score_fn):
    """Robustness: bits per fixation with half the acuity (blur, older eyes) and with noise x 1.4 (low contrast)."""
    return {"half_acuity_bits": score_fn(degrade=(.5, 1.))["bits"],
            "low_contrast_bits": score_fn(degrade=(1., 1.4))["bits"]}


# ---- INFO_MODE=word: the within-word chain rule (see INFO_MODE at the top)
_bl_pos = [v for v in BLEND.values() if v > 0]
LEX_FLOOR = min(_bl_pos) / 10                      # lexicon words outside the blend keep a small weight


def word_contexts(types, ends, lex, n):
    """Prefix contexts of every text token: (Pi, pairs, tok_pair, stats). Pi[c] = P(next glyph | word prefix c, the
    word goes on) from the lexicon trie (lex: word -> glyph type sequence, weights freq_blend + LEX_FLOOR), mixed
    CTX_EPS with the unigram glyph prior u of the text (sparse part returned separately: Pi = (1 - eps) S + eps u);
    pairs = distinct (context, glyph) of the text; tok_pair = each token's pair. Text words missing from lex are
    added with their own spelling (a word the reader knows)."""
    from scipy.sparse import csr_matrix
    starts = np.r_[0, ends[:-1]]
    lex = dict(lex)
    for w, s, e in zip(WORDS, starts, ends):
        lex.setdefault(w, tuple(int(t) for t in types[s:e]))
    cont = {}
    for w, seq in lex.items():
        p = BLEND.get(w, 0.) + LEX_FLOOR
        for k in range(len(seq)):
            d = cont.setdefault(seq[:k], {})
            d[seq[k]] = d.get(seq[k], 0.) + p
    ctx_id, pair_id = {}, {}
    tok_pair = np.empty(len(types), np.int64)
    for s, e in zip(starts, ends):
        for j in range(s, e):
            ci = ctx_id.setdefault(tuple(int(t) for t in types[s:j]), len(ctx_id))
            tok_pair[j] = pair_id.setdefault((ci, int(types[j])), len(pair_id))
    r, c, v = [], [], []
    for pre, ci in ctx_id.items():
        d = cont[pre]                              # every text prefix is in the trie (text words were added)
        tot = sum(d.values())
        for x, p in d.items():
            r.append(ci)
            c.append(x)
            v.append(p / tot)
    S = csr_matrix((v, (r, c)), shape=(len(ctx_id), n))
    u = np.bincount(types, minlength=n).astype(float)
    u /= u.sum()
    if CTX_TEST:                                   # check: no context -> must equal the unigram tables
        S = csr_matrix(np.tile(u, (len(ctx_id), 1)))
    pairs = np.array(list(pair_id), np.int64).reshape(-1, 2)
    eps = 1. if CTX_TEST else CTX_EPS
    # sanity: the chain rule read perfectly = the word's surprisal given that it goes on, in bits per token
    Pi_tok = (1 - eps) * np.asarray(S[pairs[:, 0], pairs[:, 1]]).ravel() + eps * u[pairs[:, 1]]
    stats = {"contexts": len(ctx_id), "pairs": len(pair_id), "lexicon": len(lex),
             "perfect_bits_per_token": float(-np.log2(Pi_tok[tok_pair]).mean()),
             "unigram_bits_per_token": float(-np.log2(u[types]).mean())}
    return (S, u, eps), pairs, tok_pair, stats


def ctx_info_tables(parts, grid, prior, pairs):
    """info[a, b, pair] = D(P(. | x) || q_c) with q_c = Pi_c P: the specific information of glyph x read in word
    context c, at table scale grid[a] and noise M_GRID[b]. parts: alphabets laid out one after another (block-
    diagonal P, as make_conf): (glyphs, sizes, gw, gh, cx, grid, tw)."""
    S, u, eps = prior
    n = sum(len(p[0]) for p in parts)
    ci, xi = pairs[:, 0], pairs[:, 1]
    info = np.zeros((len(grid), len(M_GRID), len(pairs)), np.float32)
    for a, s_ in enumerate(grid):
        Ds = [reader_dists(g, [(w * s_, h * s_) for w, h in sz], gw * s_, gh * s_)
              for g, sz, gw, gh, *_ in parts]
        for b, m in enumerate(M_GRID):
            P = np.zeros((n, n))
            o = 0
            for (g, sz, gw, gh, cx, _, tw), D in zip(parts, Ds):
                k = len(g)
                P[o:o + k, o:o + k] = confusion_to_p(reader_conf(D, cx, HR.HUMAN_NOISE * m, tw), tw)
                o += k
            Q = (1 - eps) * (S @ P) + eps * (u @ P)[None, :]
            if CTX_TEST:                           # the unigram tables' priors: per alphabet (blocks | codas)
                o, Qp = 0, np.zeros((len(parts), n))
                for k_, p_ in enumerate(parts):
                    up = np.zeros(n)
                    up[o:o + len(p_[0])] = u[o:o + len(p_[0])] / u[o:o + len(p_[0])].sum()
                    Qp[k_] = up @ P
                    o += len(p_[0])
                Q = Qp[np.searchsorted(np.cumsum([len(p_[0]) for p_ in parts]), np.arange(n), side="right")]
                ci = xi                            # each pair looks up its glyph's own alphabet row
            with np.errstate(divide="ignore", invalid="ignore"):
                LP = np.where(P > 0, np.log2(np.where(P > 0, P, 1.)), 0.)
            negH = (P * LP).sum(1)
            LQ = np.log2(np.maximum(Q, 1e-300))
            cross = np.empty(len(pairs))
            for s0 in range(0, len(pairs), 4096):
                sl = slice(s0, s0 + 4096)
                cross[sl] = np.einsum("ij,ij->i", P[xi[sl]], LQ[ci[sl]])
            info[a, b] = negH[xi] - cross
    return info


# ---- confusion matrices on demand (word-identification sampling)
CONF_CACHE = 12
def make_conf(parts):
    """parts: [(glyphs, sizes, gw, gh, cx, grid, tw)] alphabets laid out one after another (block-diagonal P);
    returns conf((size index, noise index)) -> P(j|i), cached."""
    cache = {}
    n = sum(len(g) for g, *_ in parts)

    def conf(cell):
        if cell not in cache:
            if len(cache) >= CONF_CACHE:                 # bounded: P is n x n float64 (35 MB at 2109 glyphs)
                cache.pop(next(iter(cache)))
            P = np.zeros((n, n))
            o = 0
            for pi, (glyphs, sizes, gw, gh, cx, grid, tw) in enumerate(parts):
                k = len(glyphs)
                s_ = grid[cell[0]]
                D = reader_dists(glyphs, [(w * s_, h * s_) for w, h in sizes], gw * s_, gh * s_)   # cached
                M = reader_conf(D, cx, HR.HUMAN_NOISE * M_GRID[cell[1]], tw)
                P[o:o + k, o:o + k] = confusion_to_p(M, tw)
                o += k
            cache[cell] = P
        return cache[cell]
    return conf


# ---- Latin text
lat_ends = np.cumsum([len(w) for w in WORDS])
LT = np.array([LAT_K.index(c) for w in WORDS for c in w])
LAT_CONF = make_conf([([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH, LAT_CX, LAT_GRID, TW_UPRIGHT)])


LAT_ZONES = [(0., 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1.)]     # ascender, x-height, descender
_asc, _desc = set("bdfhklt"), set("gjpqy")
_wq = np.quantile(LAT_ADV, [1 / 3, 2 / 3])
LAT_ENV_KEYS = [((0., 1.) if c in _asc else None, (0., 1.), (0., 1.) if c in _desc else None) for c in LAT_K]
LAT_ENV_W = [float(.6 + .2 * int(np.searchsorted(_wq, a))) for a in LAT_ADV]   # narrow / normal / wide
_lat_env, _lat_env_conf, _ = envelope_alphabet(LAT_ENV_KEYS, LAT_ENV_W, None, LAT_GW, LAT_GH, LAT_GRID, TW_UPRIGHT,
                                               LAT_ZONES)
LAT_DEC = Decoder(WORDS, {w: tuple(LAT_K.index(c) for c in w) for w in LEXICON if w and set(w) <= set(LAT_K)},
                  BLEND, _lat_env, _lat_env_conf)


LAT_INFO_IDX, LAT_INFO_UNI = None, LAT_INFO
if INFO_MODE == "word":
    _lat_prior, _lat_pairs, LAT_INFO_IDX, _lat_ctx_stats = word_contexts(
        LT, lat_ends, {w: tuple(LAT_K.index(c) for c in w) for w in LEXICON if w and set(w) <= set(LAT_K)}, 26)
    LAT_INFO = ctx_info_tables([([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH, LAT_CX, LAT_GRID, TW_UPRIGHT)],
                               LAT_GRID, _lat_prior, _lat_pairs)
    print(f"INFO_MODE=word, Latin: {_lat_ctx_stats}", flush=True)


def latin_scores(ppem, degrade=(1., 1.), words=False, uni=False):
    global INNER_TAB
    INNER_TAB = LAT_INNER
    adv = LAT_ADV[LT] * ppem
    gaps = np.zeros(len(LT))
    gaps[lat_ends[:-1]] = SPACE_EM * ppem
    left = np.cumsum(adv + gaps) - adv
    x = left + adv / 2
    return fixation_scores(x, adv, LT, np.ones(len(LT)), LAT_INFO_UNI if uni else LAT_INFO, LAT_PC, LAT_GRID, ppem,
                           LAT_AMP, lat_ends,
                           LATIN_PITCH * ppem, lambda s, phi: s / (1 + phi / E2_DEG) / 16, degrade,
                           list(LAT_K) if words else None, LAT_CONF, decoder=LAT_DEC if words else None,
                           info_idx=None if uni else LAT_INFO_IDX)


def line(r):
    return (f"{r['bits']:6.1f} bits, {r['letters']:5.1f} letters, {r['glyphs_80']:4.1f} glyphs >= 80%"
            + (f"; fixated word right {r['fixated_right']:.3f} / other word {r['fixated_other_word']:.4f}, "
               f"next word right {r['next_right']:.3f} / other word {r['next_other_word']:.4f}, "
               f"boundaries seen {r['boundary_preview_letters']:.1f} letters ahead" if "fixated_right" in r else "")
            + (f"; in context: fixated {r['fixated_ctx_right']:.3f} (letters only {r['fixated_ctx_letters_right']:.3f})"
               f", next {r['next_ctx_right']:.3f} ({r['next_ctx_letters_right']:.3f}), wrong word left "
               f"{r['fixated_ctx_other_word']:.4f} / {r['next_ctx_other_word']:.4f}" if "fixated_ctx_right" in r else ""))


res = {"method": "see header of print_script/saccade_info.py",
       "constants": {"view_cm": VIEW_CM, "deg_per_px": DEG_PER_PX, "bouma_b_radial": B_RAD,
                     "bouma_b_tangential": B_TAN, "foveal_critical_spacing_deg": S_FOV_DEG, "edge_power": EDGE_P,
                     "complexity_c50": C50, "acuity_E2_deg": E2_DEG, "kappa": KAPPA, "n_fixations": N_FIX,
                     "word_samples": WORD_SAMPLES},
       "calibration": {"legge_bits": LEGGE_BITS, "model_bits": round(CAL_BITS, 2),
                       "slot_bits": {int(s): round(v, 3) for s, v in sorted(CAL_SLOTS.items())},
                       "acuity_only_bits": round(b0, 2), "kappa_fitted_on": KAPPA_CAL,
                       "model_mi_bits": round(CAL_MI, 2),
                       "slot_mi_bits": {int(s): round(v, 3) for s, v in sorted(CAL_MI_SLOTS.items())}},
       "info_mode": INFO_MODE, "ctx_eps": CTX_EPS if INFO_MODE == "word" else None,
       "latin": [], "derivative": []}
if "gap_frac" in _cal and _cal.get("kappa") == KAPPA:
    GAP_FRAC = _cal["gap_frac"]
else:
    lo, hi = 1e-3, 1.
    for _ in range(25):
        GAP_FRAC = math.sqrt(lo * hi)
        lo, hi = (GAP_FRAC, hi) if latin_scores(16)["boundary_preview_letters"] > PREVIEW_LATIN else (lo, GAP_FRAC)
    GAP_FRAC = math.sqrt(lo * hi)
    _cal_all[CAL_KEY] = {"kappa": KAPPA, "gap_frac": GAP_FRAC}
    with open(CAL_FILE, "w", encoding="utf8") as fh:
        json.dump(_cal_all, fh, indent=1)
res["constants"]["gap_fraction_of_critical_spacing"] = round(GAP_FRAC, 4)
print(f"word gap seen at >= {GAP_FRAC:.3f} x critical spacing (Latin preview {PREVIEW_LATIN} letters at 16 px/em)",
      flush=True)
print("Globasa in Latin lowercase:", flush=True)
for ppem in (LAT_LADDER if "latin" in SECTIONS else []):
    r = latin_scores(ppem, words=True)
    r.update(degraded(lambda degrade: latin_scores(ppem, degrade)))
    if INFO_MODE == "word":
        r["bits_unigram"] = latin_scores(ppem, uni=True)["bits"]
    res["latin"].append({"px_per_em": ppem, **r})
    print(f"  {ppem:2} px/em: {line(r)}; half acuity {r['half_acuity_bits']:.1f}, low contrast "
          f"{r['low_contrast_bits']:.1f}; bits by degree " + " ".join(f"{v:.1f}" for v in r["bits_by_degree"]),
          flush=True)


# ---- the derivative
VOWEL_MARKS = {"i", "e", "o", "u"}


def spell(key):
    """Latin spelling of a block type (onset, marks): onset + medial + vowel + coda n / y / w."""
    c, marks = key
    on = "" if c == "∅" else c
    if "zero" in marks:
        return on
    med = "".join(m[0] for m in marks if m.endswith("-") and m != "-n")
    v = next((m for m in marks if m in VOWEL_MARKS or m in ("ay", "aw")), "a")
    return on + med + v + ("n" if "-n" in marks or "-nc" in marks else "") + "".join(m[2:] for m in marks if m.startswith("c:"))


def block_glyph(key, h, scale):
    """Lines of a block type (onset letter + marks) on the block canvas, in canvas units."""
    c, marks = key
    z = zone(h, scale)
    rows = 1 + 2 * z
    u, wl, gap = block_w(key), LET_W.get(c, 1.), slot_gap(key)
    tr = lambda ls: [[(x * wl / u, (y + z) / rows) for x, y in l] for l in ls]
    out = tr(LET[c])
    sign_out = []
    if SIGNS:                                     # headline signs for the vowel / -n; slot medials, codas, -nc still drawn below
        v = next((m for m in marks if m in ("i", "e", "o", "u", "zero")), "a")
        sign_out = tr(HS.sign_lines(SIGNS[0].get(v), SIGNS[1] if "-n" in marks else None, ASPECT * wl))
    stk = next((m[2:] for m in marks if m.startswith("c:")), None)
    if stk:                                           # coda in the medial's column, medial pushed up over it
        cw = stack_w(stk)
        push = min(slot_push(stk), z - .005)              # the zone above the letter holds it
    for mk in marks:
        if SIGNS and mk in ("i", "e", "o", "u", "zero", "-n", "ay", "aw"):
            continue                              # drawn as headline signs
        if mk.startswith("c:"):
            out += [[((wl + gap + x * cw) / u, (y + z) / rows) for x, y in l]
                    for l in (n_lines(cw) if mk == "c:n" and DISC_MODE else CODA[mk[2:]])]
        elif stk and mk in SIDE_MED and SIDE_CFG[0]:
            out += [[((wl + gap + .12 * SIDE_MED_W + .76 * SIDE_MED_W * x) / u, (y * STACK_MED_H - push + z) / rows) for x, y in l]
                    for l in SIDE_MED[mk]]
        elif mk == "-nc":                               # -n over the block's right side, coda zone (N_OVERLAP)
            out += [[((wl - N_THIN_W * RWF + x * N_THIN_W * RWF) / u, (y + z) / rows) for x, y in l] for l in n_lines(N_THIN_W * RWF)]
        elif mk in SIDE_MED and SIDE_CFG[0]:
            out += [[((wl + gap + .12 * SIDE_MED_W + .76 * SIDE_MED_W * x) / u, (y * SIDE_MED_H + z) / rows) for x, y in l]
                    for l in SIDE_MED[mk]]
        else:
            out += tr(place(*MARKS[mk], h, scale, 0))
    return out + sign_out


# SHEET_DUMP=path.json (user, 2026-12-28: "The results should include the whole script including vowels, medials and codas"): the
# scored geometry of a running text and of the script's key, for script_sheet.py; then stop. Lines in letter heights (y down, 0 =
# letter top), advance in letter heights
if os.environ.get("SHEET_DUMP"):
    SIDE_CFG[0] = True
    _K = CONFIGS["vowels + -n + side medials"]
    _h, _z = 13, zone(13, 1.0)

    def _draw(kind, t):
        if kind == "coda":
            return [[(x * CODA_WF(t) * ASPECT, y) for x, y in l] for l in CODA[t]], CODA_WF(t) * ASPECT
        u_ = block_w(t)
        return [[(x * u_ * ASPECT, y * (1 + 2 * _z) - _z) for x, y in l] for l in block_glyph(t, _h, 1.0)], u_ * ASPECT

    def _word(w, els):
        g = [(k, t, l) for k, t, l in word_glyphs(w, els, _K, frozenset())]
        o = [dict(zip(("lines", "adv"), _draw(k, t)), kind=k, key=repr(t), latin=l) for k, t, l in g]
        for a, b, d_ in zip(g, g[1:], o):
            d_["adv"] += STEM_KERN * facing(a[:2], b[:2])
        return {"word": w, "glyphs": o}

    _txt = [_word(w, e) for w, e in list(zip(WORDS, ELEMS))[:int(os.environ.get("SHEET_WORDS", 70))]]
    # the preview text keeps headings, paragraphs and punctuation (user, 2026-12-28): SHEET_TEXT = a Markdown page (Doxo), about SHEET_WORDS
    # words in whole paragraphs; a token = (punctuation before, word, punctuation after). Emphasis marks are dropped
    _md = open(os.environ.get("SHEET_TEXT", os.path.join(ROOT, "doxo-pages-grav/02.lilhikaye/03.hikaye-fal-vanege/default.eng.md")), encoding="utf8").read()
    _fm = re.match(r"---\n(.*?)\n---\n", _md, re.S)
    _ti = re.search(r"^title: *['\"]?(.*?)['\"]? *$", _fm[1], re.M) if _fm else None
    _raw = ([("title", _ti[1])] if _ti else []) + [("heading", q.lstrip("# ")) if q.startswith("#") else ("line" if k else "para", " ".join(q.split()))
            for p in re.split(r"\n\s*\n", _md[_fm.end() if _fm else 0:].strip()) if p.strip() and not re.match(r"[<!|\[]|-{3}", p.strip())
            for k, q in enumerate(re.split(r" {2,}\n|\\\n|<br\s*/?>", p.strip())) if q.strip()]     # "line" = after a hard line break in a paragraph
    _blocks, _nw, _skipped = [], 0, []
    for _kind, _p in _raw:
        if _nw >= int(os.environ.get("SHEET_WORDS", 130)):
            break
        _toks = []
        for _t in re.sub(r"[*_]", "", _p).split():
            _m = re.match(r"^(\W*)(.*?)(\W*)$", _t)
            _h = _m[2].lower()
            _c = _h.replace("-", "")
            _names = dict(x.split("=") for x in os.environ.get("SHEET_LATIN", "vanege=vaneje").split(",") if x)   # words that stay in Latin
            _keep = _names.get(_c)                  # script = their reading in Globasa spelling (user, 2026-12-28: Vanege, pronounced Vaneje)
            if _keep or set(_c) - ALLOWED:
                if not _keep:
                    _skipped.append(_t)             # digits, foreign letters: shown in Latin type
                _toks.append({"word": "", "pre": "", "post": "", "latin": _t, "glyphs": [],
                              "reading": _word(_keep, B.word_elements(_keep, PARSES)[0])["glyphs"] if _keep else []})
                continue
            _toks.append(dict(_word(_c, B.word_elements(_h, PARSES)[0]) if _c else {"word": "", "glyphs": []}, pre=_m[1], post=_m[3], latin=_t))
        _nw += len(_toks)
        _blocks.append({"kind": _kind, "tokens": _toks})
    if _skipped:
        print(f"(fallback: no letters in the script) shown in Latin type: {_skipped}", flush=True)
    _count, _ex = Counter(), {}
    for w, e in zip(WORDS, ELEMS):
        for k, t, l in word_glyphs(w, e, _K, frozenset()):
            _count[k, t] += 1
            if (k, t) not in _ex or len(w) < len(_ex[k, t][0]):
                _ex[k, t] = (w, l)
    def _med_box(k, t):
        """Box of the medial sign (x, y, width, height in letter heights) or None; for sign_search.py."""
        if k == "coda" or not any(m in SIDE_MED for m in t[1]):
            return None
        s_ = next((m[2:] for m in t[1] if m.startswith("c:")), None)
        up, hh = (min(slot_push(s_), _z - .005), STACK_MED_H) if s_ else (0., SIDE_MED_H)
        return [(LET_W.get(t[0], 1.) + slot_gap(t) + .12 * SIDE_MED_W) * ASPECT, -up, .76 * SIDE_MED_W * ASPECT, hh]

    _glyphs = [dict(zip(("lines", "adv"), _draw(k, t)), kind=k, med_box=_med_box(k, t), onset=t[0] if k != "coda" else None, marks=list(t[1]) if k != "coda" else [t],
                    latin=_ex[k, t][1], word=_ex[k, t][0], n=n) for (k, t), n in _count.most_common()]
    _on = [dict(zip(("lines", "adv"), _draw("full", (c, ()))), onset=c) for c in LET]
    # SHEET_EXTRA=specs.json (flash_test.py): blocks to draw whether or not they occur in the corpus, each a list of (kind, type) set as in a
    # word; "near" = the commonest blocks (no loose codas: ka + r = kar), which stand beside them, with the extra stem space on either side
    _extra, _near = [], [kt for kt, _ in _count.most_common() if kt[0] != "coda"][:40]
    for _spec in json.load(open(os.environ["SHEET_EXTRA"])) if os.environ.get("SHEET_EXTRA") else []:
        _seq = [(k, t if k == "coda" else (t[0], tuple(sorted(t[1])))) for k, t in _spec]
        _ls, _x = [], 0.
        for _i, _g in enumerate(_seq):
            _l, _a = _draw(*_g)
            if _i:
                _x += (.1 + BEARINGS[0]) / EM_PER_H + STEM_KERN * facing(_seq[_i - 1], _g)
            _ls += [[(x + _x, y) for x, y in l] for l in _l]
            _x += _a
        _extra.append({"lines": _ls, "adv": _x, "kern_l": [STEM_KERN * facing(f, _seq[0]) for f in _near],
                       "kern_r": [STEM_KERN * facing(_seq[-1], f) for f in _near]})
    json.dump({"tag": os.environ.get("QAP_TAG", ""), "text": _txt, "blocks": _blocks, "glyphs": _glyphs, "onsets": _on, "extra": _extra, "near_kern": [[STEM_KERN * facing(a, b) for b in _near] for a in _near] if _extra else [],
               "gap": (.1 + BEARINGS[0]) / EM_PER_H, "space": SPACE_EM / EM_PER_H}, open(os.environ["SHEET_DUMP"], "w"))
    print(f"wrote {os.environ['SHEET_DUMP']}: {len(_glyphs)} block types", flush=True)
    sys.exit(0)

DER_CACHE = {}


def lig_width(parts):
    return sum(CODA_WF(t) if k == "coda" else block_w(t) for k, t in parts)


def lig_glyph(parts, h, scale):
    """Shared-stem ligature: the parts' own glyphs (with their marks) side by side with no bearing between them;
    where a right stem meets the next left stem the second stem is dropped (drawn once). Canvas units of the
    ligature (x over its whole width)."""
    z = zone(h, scale)
    rows = 1 + 2 * z
    tot, off, out, prev = lig_width(parts), 0., [], None
    for k, t in parts:
        u = CODA_WF(t) if k == "coda" else block_w(t)
        ls = [[(x, (y + z) / rows) for x, y in l] for l in CODA[t]] if k == "coda" else block_glyph(t, h, scale)
        if prev is not None:                                 # trim this part's left-stem pieces covered by the shared stem
            cover = [((a0 + z) / rows, (a1 + z) / rows) for a0, a1 in stems(*prev, 1.)]
            kept = []
            for l in ls:
                for p0, p1 in zip(l, l[1:]):
                    if abs(p0[0]) < .02 and abs(p1[0]) < .02 and abs(p1[1] - p0[1]) > .02:
                        lo, hi = sorted((p0[1], p1[1]))
                        pieces = [(lo, hi)]
                        for c0, c1 in cover:
                            pieces = [q for a_, b_ in pieces for q in ((a_, min(b_, c0)), (max(a_, c1), b_))
                                      if q[1] - q[0] > .01]
                        kept += [[(0., q0), (0., q1)] for q0, q1 in pieces]
                    else:
                        kept.append([p0, p1])
            ls = kept
        out += [[((off + x * u) / tot, y) for x, y in l] for l in ls]
        off += u
        prev = (k, t)
    return out


def derivative_tables(config, marks_spec, h, scale, ligs=()):
    """Types, reader tables, complexity, flanker weights and spelling of a mark layout (cached by layout)."""
    SIDE_CFG[0] = config.endswith("side medials")
    key = (config, tuple(sorted(marks_spec.items())), scale, tuple(sorted(ligs)))   # geometry size-free
    if key in DER_CACHE:
        return DER_CACHE[key]
    K = CONFIGS[config]
    seq, ends = derivative_text(K, frozenset(ligs))
    stypes = sorted({t for kind, t, _ in seq if kind == "lig"})
    blocks = Counter(t for kind, t, _ in seq if kind == "full")
    codas = Counter(t for kind, t, _ in seq if kind == "coda")
    btypes, ctypes = sorted(blocks), sorted(codas)
    z = zone(h, scale)
    gh_rel = 1 + 2 * z
    glyphs = [block_glyph(t, h, scale) for t in btypes]
    unit_h = 16 * EM_PER_H                                 # tables at h = 12.48 px, scaled by the grid
    w_u = unit_h * ASPECT
    ref_h = 16 * EM_PER_H * 8                              # complexity at Latin's drawing scale (8 px per px)
    bws = [block_w(t) for t in btypes]
    # glyphs are in canvas fractions: drawn as they are on the ref_h x gh_rel canvas (a former y x gh_rel stretched
    # letters by gh_rel^2 and clipped them, so a taller blank zone lowered complexity and crowding)
    cx_b = [complexity(g, ref_h * ASPECT * u_, ref_h * gh_rel, LAT_REF_CX, yf=1. / gh_rel) for g, u_ in zip(glyphs, bws)]
    grid = np.geomspace(2.5, 1.05 * max(H_LADDER) / EM_PER_H, N_SIZES) / 16
    sg = [lig_glyph(t, h, scale) for t in stypes]
    lw = [lig_width(t) for t in stypes]
    cx_b += [complexity(g, ref_h * ASPECT * u, ref_h * gh_rel, LAT_REF_CX, yf=1. / gh_rel) for g, u in zip(sg, lw)]
    scount = Counter(t for kind, t, _ in seq if kind == "lig")
    gw_b = w_u * max([1.] + lw + bws)
    b_part = (glyphs + sg, [(w_u * u_, unit_h * gh_rel) for u_ in bws] + [(w_u * u, unit_h * gh_rel) for u in lw],
              gw_b, unit_h * gh_rel, cx_b, grid, TW_TURNED)
    YF_OF[id(b_part[0])] = 1. / gh_rel                    # the reader measures in letter heights, not canvas units
    info_b, pc_b = reader_tables(*b_part[:5], [blocks[t] for t in btypes] + [scount[t] for t in stypes], grid,
                                 TW_TURNED)
    cg = [CODA[c] for c in ctypes]
    cx_c = [complexity(g, ref_h * ASPECT * CODA_WF(c), ref_h, LAT_REF_CX) for g, c in zip(cg, ctypes)]
    c_part = (cg, [(w_u * CODA_WF(c), unit_h) for c in ctypes], w_u * max([RWF] + [CODA_WF(c) for c in ctypes]), unit_h, cx_c, grid, TW_TURNED)
    info_c, pc_c = reader_tables(*c_part[:5], [codas[t] for t in ctypes], grid, TW_TURNED)
    n_s = len(btypes) + len(stypes)
    tidx = {("full", t): i for i, t in enumerate(btypes)} | {("lig", t): len(btypes) + i for i, t in enumerate(stypes)} \
        | {("coda", t): n_s + i for i, t in enumerate(ctypes)}
    types = np.array([tidx[(kind, t)] for kind, t, _ in seq])
    cx = np.array(cx_b + cx_c)
    sp = [spell(t) for t in btypes] + ["".join(t_[0] if k == "coda" else spell(t_) for k, t_ in t) for t in stypes] \
        + [c[0] for c in ctypes]
    wf = np.array(bws + lw + [CODA_WF(c) for c in ctypes])
    bad = sum("".join(sp[t] for t in types[s_:e_]) != w for s_, e_, w in zip(np.r_[0, ends[:-1]], ends, WORDS))
    if bad:
        print(f"  (spelling check: {bad} of {len(WORDS)} words do not round-trip under {config})", flush=True)
    out = {"ends": np.array(ends), "types": types, "letters": np.array([l for _, _, l in seq], float),
           "wf": wf, "info": np.concatenate([info_b, info_c], 2), "n_ligs": len(stypes),
           "pc": np.concatenate([pc_b, pc_c], 2), "cx": cx, "amp": amp_matrix(cx), "grid": grid,
           "btypes": btypes, "stypes": stypes, "ctypes": ctypes, "z": z, "spell": sp, "conf": make_conf([b_part, c_part]),
           "tidx": tidx, "K": K, "ligs": frozenset(ligs), "parts": (b_part, c_part)}
    if INNER_CROWD:                       # part centres in letter heights (the derivative's size unit)
        out["inner"] = CF.inner_pairs(
            [glyph_parts(g, ASPECT * u_ * 16, gh_rel * 16) for g, u_ in zip(glyphs + sg, bws + lw)]
            + [glyph_parts(g, ASPECT * CODA_WF(c) * 16, 16) for g, c in zip(cg, ctypes)])
    if INFO_MODE == "word":
        prior, pairs, out["info_idx"], st = word_contexts(types, np.array(ends), derivative_lex(out), len(cx))
        out["info_ctx"] = ctx_info_tables([b_part, c_part], grid, prior, pairs)
        out["ctx_stats"] = st
        if CTX_TEST:
            dif = np.abs(out["info_ctx"] - out["info"][:, :, pairs[:, 1]])
            print(f"  CTX_TEST: |word tables - unigram tables| max {dif.max():.2e}, mean {dif.mean():.2e}", flush=True)
        print(f"  INFO_MODE=word tables ({config}, x{scale}): {st}", flush=True)
    if os.environ.get("DIAG"):                      # per-type diagnostics of the -n dot blocks / codas (tables only)
        dec = derivative_decoder(out) if os.environ.get("DIAG") == "2" else None
        print("DIAG types:", len(cx), "n_envelopes:", out.get("n_envelopes"), flush=True)
        names = [("blk", t) for t in btypes] + [("lig", t) for t in stypes] + [("coda", t) for t in ctypes]
        for i, (k_, t_) in enumerate(names):
            if "n" in str(t_) and (k_ == "coda" or "n" in str(t_)):
                print(f"DIAG {k_} {t_}: cx {cx[i]:.3f} wf {out['wf'][i]:.3f} pc_mean {out['pc'][:, :, i].mean():.4f}"
                      f" info_mean {out['info'][:, :, i].mean():.4f}", flush=True)
        print(f"DIAG overall: mean pc {out['pc'].mean():.4f} mean info {out['info'].mean():.4f}", flush=True)
        if os.environ.get("DIAG_EXIT"):
            os._exit(0)
    DER_CACHE[key] = out
    return out


def derivative_lex(T):
    """Lexicon words (LEXICON) as glyph type sequences of a layout; words the block grammar cannot segment, or
    with a glyph type the text never uses, are left out (as the decoder does)."""
    if "lex" not in T:
        lex = {}
        for w in LEXICON:
            if not set(w) <= ALLOWED:
                continue
            try:
                gl = word_glyphs(w, B.word_elements(WITH_HYPHEN.get(w, w), PARSES)[0], T["K"], T["ligs"])
            except Exception:                      # a lexicon word the block grammar cannot segment
                continue
            ts = [T["tidx"].get((kind, t)) for kind, t, _ in gl]
            if ts and None not in ts:
                lex[w] = tuple(ts)
        T["lex"] = lex
    return T["lex"]


def derivative_decoder(T):
    """Context + word-shape decoder of a derivative layout (built once per tables, on first word scoring)."""
    if "decoder" not in T:
        lex = derivative_lex(T)
        (bg, bsz, *_), (cg, csz, *_) = T["parts"]
        z = T["z"]
        rows = 1 + 2 * z
        zones = [(0., z / rows), (z / rows, (1 + z) / rows), ((1 + z) / rows, 1.)]
        coda_canvas = [[[(x, (y + z) / rows) for x, y in l] for l in g] for g in cg]
        keys = [envelope_key(g, zones) for g in bg] + [envelope_key(g, zones) for g in coda_canvas]
        widths = list(np.round(T["wf"], 3))
        prior = np.bincount(T["types"], minlength=len(keys))
        env_of, env_conf, n_env = envelope_alphabet(keys, widths, prior, bsz[0][0], bsz[0][1], T["grid"], TW_TURNED,
                                                    zones)
        T["decoder"] = Decoder(WORDS, lex, BLEND, env_of, env_conf)
        T["n_envelopes"] = n_env
    return T["decoder"]


FAST_CTX = {}                                       # crowd_fast contexts by geometry (token widths, bearing, pitch)
FAST_CTX_MAX = 6


def fast_ctx(T, h, x, wd, pitch_px, eff_of, key):
    if key not in FAST_CTX:
        if len(FAST_CTX) >= FAST_CTX_MAX:
            FAST_CTX.pop(next(iter(FAST_CTX)))
        FAST_CTX[key] = CF.context(MODEL, x, wd, T["types"], T["ends"], pitch_px, h, eff_of)
    return FAST_CTX[key]


def stem_gaps(T, h):
    """Extra px after every glyph of the text (0 at word ends)."""
    if not STEM_KERN:
        return 0.
    names = [("full", t) for t in T["btypes"]] + [("lig", t) for t in T["stypes"]] + [("coda", t) for t in T["ctypes"]]
    M = np.array([[facing(a, b) for b in names] for a in names])
    g = np.zeros(len(T["types"]))
    g[:-1] = M[T["types"][:-1], T["types"][1:]] * STEM_KERN * h
    g[T["ends"] - 1] = 0
    return g


def derivative_scores(T, h, bearing_em, pitch_em, info=None, amp=None, degrade=(1., 1.), words=False, fast=False):
    """fast: crowd_fast scorer (bits, letters, glyphs >= 80% only; geometry cached), for screening and search."""
    global INNER_TAB
    INNER_TAB = T.get("inner")
    em = h / EM_PER_H
    w = h * ASPECT
    wd = w * T["wf"][T["types"]]
    adv = wd + bearing_em * em + .1 * em                   # .1 em: the bearing used by the mark optimiser layout
    gaps = np.zeros(len(wd))
    gaps[T["ends"][:-1]] = SPACE_EM * em
    gaps[1:] += np.broadcast_to(stem_gaps(T, h), len(wd))[:-1]              # gaps[k] = space before glyph k
    left = np.cumsum(adv + gaps) - adv
    x = left + wd / 2
    unit_h = 16 * EM_PER_H
    eff_of = lambda s, phi: s / (1 + phi / E2_DEG) / unit_h
    info_idx = T.get("info_idx") if info is None else None     # INFO_MODE=word: the token's context column
    if info is None:
        info = T["info_ctx"] if INFO_MODE == "word" else T["info"]
    if fast and not words:
        key = (h, bearing_em, pitch_em, T["wf"][T["types"]].tobytes(), T["ends"].tobytes(), STEM_KERN)
        ctx = fast_ctx(T, h, x, wd, pitch_em * em, eff_of, key)
        return CF.score(MODEL, ctx, T["amp"] if amp is None else amp, info, T["pc"], T["grid"], T["letters"], degrade,
                        T["types"], info_idx=info_idx)
    return fixation_scores(x, wd, T["types"], T["letters"], info, T["pc"], T["grid"],
                           h, T["amp"] if amp is None else amp, T["ends"], pitch_em * em,
                           lambda s, phi: s / (1 + phi / E2_DEG) / unit_h, degrade,
                           T["spell"] if words else None, T["conf"], decoder=derivative_decoder(T) if words else None,
                           info_idx=info_idx)


eng_doxo_ratio = sum(len(re.findall(r"[A-Za-z][A-Za-z'’-]*", re.sub(r"<[^>]+>", " ", seg)))
                     for seg in re.findall(r'xml:lang="en">\s*<seg>(.*?)</seg>', tmx, re.S)) / sum(
    len(w.replace("-", "")) for w in B.WORD_RE.findall(glb))         # English words per Globasa letter (Doxo)
TIE_EPS, TIE_TOP = .02, 3                          # word-misread tie-breaker among layouts within 2% of the best
MARKS = {}
best_by_h = {}
print("Derivative (letter height h px; layouts = feasible mark_optimizer rows):", flush=True)
rows_by_layout = {}
for r in MARK_ROWS:
    if SIGNS and (r["config"] != "vowels + -n" or any(k[0] == r["config"] and k[3] == r["h"] for k in rows_by_layout)):
        continue                                           # signs: one layout per size (marks unused)
    rows_by_layout.setdefault((r["config"], r["side"], r["scale"], r["h"]), r)
spec_of = lambda r: {mk: (s.split()[0], tuple(s.split()[1].split("-"))) for mk, s in r["marks"].items()}
if os.environ.get("SIDE_MEDIALS") == "1":     # medials in their own thin slot (SIDE_MED) instead of full letters
    for k_, r_ in list(rows_by_layout.items()):
        if k_[0] == "vowels + -n":
            rows_by_layout[("vowels + -n + side medials",) + k_[1:]] = dict(r_, config="vowels + -n + side medials")
if os.environ.get("ONLY_SIDE") == "1":              # score the side-medial layout only (stacked / slot geometry tests)
    rows_by_layout = {k_: r_ for k_, r_ in rows_by_layout.items() if "side medials" in k_[0]}
if os.environ.get("FIX_SCALE"):                    # one mark scale for every candidate: the bits-based layout pick jumped between
    rows_by_layout = {k_: r_ for k_, r_ in rows_by_layout.items() if abs(k_[2] - float(os.environ["FIX_SCALE"])) < 1e-9}   # x1.0 and x1.5 (saccades differ by ~6) as the dot size changed (2026-12-09)
for h in H_LADDER:
    near = min({x[3] for x in rows_by_layout}, key=lambda v: abs(v - h))
    scored = []
    for r in (r for (_, _, _, hh), r in rows_by_layout.items() if hh == near):
        MARKS.clear()
        MARKS.update(spec_of(r))
        T = derivative_tables(r["config"], r["marks"], h, r["scale"])
        if os.environ.get("DEBUG_T"):
            print(f"  DEBUG z {T['z']:.3f}: info mean {float(np.mean(T['info'])):.4f}, cx mean {float(np.mean(T['cx'])):.3f}, "
                  f"amp mean {float(np.mean(T['amp'])):.3f}", flush=True)
        for be in BEARINGS:
            sc = derivative_scores(T, h, be, r["line_pitch_em"], fast=FAST_SCREEN)
            row = {"h": h, "px_per_em": round(h / EM_PER_H, 1), "config": r["config"], "side": r["side"],
                   "scale": r["scale"], "marks": r["marks"], "extra_bearing_em": be,
                   "line_pitch_em": r["line_pitch_em"], **sc}
            res["derivative"].append(row)
            scored.append((row, r, T))
    scored.sort(key=lambda t: -t[0]["bits"])
    top = scored[0][0]["bits"]
    ties = [t for t in scored if t[0]["bits"] >= (1 - TIE_EPS) * top][:TIE_TOP]
    for row, r, T in ties:
        MARKS.clear()
        MARKS.update(spec_of(r))
        wsc = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"], words=True)
        if FAST_SCREEN:
            row["fast_bits"] = row["bits"]
        row.update({k: v for k, v in wsc.items() if FAST_SCREEN or k not in row
                    or k.startswith(("fixated", "next", "boundary"))})
    row, r, T = min(ties, key=lambda t: (t[0]["fixated_ctx_other_word"] + t[0]["next_ctx_other_word"],
                                         -t[0]["bits"]))      # real-word misreads context cannot repair
    MARKS.clear()
    MARKS.update(spec_of(r))
    row.update(degraded(lambda degrade: derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"],
                                                          degrade=degrade)))
    row["chosen"] = True
    if INFO_MODE == "word":                               # the old measure of the same row, for comparison
        row["bits_unigram"] = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"], info=T["info"],
                                                fast=True)["bits"]
        row["ctx_stats"] = T["ctx_stats"]
    best_by_h[h] = (row, spec_of(r), T)
    print(f"  h {h:2} ({row['px_per_em']} px/em): {line(row)}; half acuity {row['half_acuity_bits']:.1f}, low "
          f"contrast {row['low_contrast_bits']:.1f} | {row['config']}, {row['side']}, x{row['scale']}, bearing "
          f"+{row['extra_bearing_em']} em ({len(ties)} layouts within {TIE_EPS:.0%})", flush=True)


# ---- shared-stem ligatures (user, 2026-12-08: the script stays phonetic; ligatures simplify common morphemes)
# Inside a chosen morpheme, neighbouring glyphs whose right and left stems overlap are joined into one glyph with
# that stem drawn once: one stroke and one inter-glyph bearing fewer per join, every letter still visible with its
# marks. Morphemes ranked by blended probability (freq_blend: Doxo + Esperanto + Tatoeba, so Doxo story words do
# not win by topic; morpheme probability = sum over the words whose parse contains it) x joins. K = "*": every
# joinable pair in every morpheme (cursive-like upper case). The reader learns each ligature as its own glyph, so
# confusion between ligatures and with single blocks is in the model.
LIG_KS = [0, 20, 50, 100, "*"]
LIG_HS = [h for h in (16, 13, 11) if h in H_LADDER]
import freq_blend
BLEND = freq_blend.load()["weights"]
morph_p = Counter()
for w_, p_ in BLEND.items():
    for m, _ in PARSES.get(w_, ((w_, "root"),)):
        morph_p[m] += p_
res["ligatures"] = []
for h in (LIG_HS if "ligatures" in SECTIONS else []):
    row, spec, T0 = best_by_h[h]
    MARKS.clear()
    MARKS.update(spec)
    K = CONFIGS[row["config"]]
    ranked = sorted(((p_ * j, m) for m, p_ in morph_p.items() if m.isalpha() and set(m) <= ALLOWED
                     for j in [morph_joins(m, K)] if j), reverse=True)
    for k in LIG_KS:
        ligs = ["*"] if k == "*" else [m for _, m in ranked[:k]]
        T = derivative_tables(row["config"], row["marks"], h, row["scale"], ligs)
        sc = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"], words=True)
        em_line = (ASPECT * EM_PER_H * T["wf"][T["types"]] + .1 + row["extra_bearing_em"]).sum() \
            + SPACE_EM * (len(WORDS) - 1)
        nb = len(T["btypes"])
        lig_tok = int(((T["types"] >= nb) & (T["types"] < nb + T["n_ligs"])).sum())
        out = {"h": h, "k": k, "ligature_types": T["n_ligs"], "ligature_tokens": lig_tok,
               "morphemes": ligs[:k] if k != "*" else "*",
               "mean_complexity": round(float(T["cx"][T["types"]].mean()), 3),
               "em_per_letter": round(float(em_line / T["letters"].sum()), 4),
               "english_words_per_fixation": round(float(sc["letters"] * eng_doxo_ratio), 3), **sc}
        res["ligatures"].append(out)
        print(f"  ligatures h {h} K {k!s:>3} ({T['n_ligs']} types, {lig_tok} tokens): {line(sc)}; "
              f"{out['em_per_letter']:.3f} em per letter, complexity {out['mean_complexity']:.2f}", flush=True)
    print("  top morphemes:", " ".join(m for _, m in ranked[:30]), flush=True)


# ---- saccades to read the text (user, 2026-12-09: the deciding measure; rational_reader.py). SECTIONS=...,saccades
# Latin at the same px/em as the derivative's letter height; the derivative at each ladder height with its chosen
# layout and the SAC_TOP best layouts by bits per fixation (the proxy prunes, the saccade count decides).
# SAC_CRIT: identification criterion (posterior); SAC_CRITS: a ladder of criteria for the Latin calibration;
# SAC_SEEDS: Monte Carlo seeds pooled; SAC_CHUNKS: cap on held-out chunks (default all).
def cell_P(parts, grid):
    """Reader P(read | glyph) on every (size, noise) cell, block-diagonal over the parts: (na, nb, n, n) float32."""
    n = sum(len(p[0]) for p in parts)
    out = np.zeros((len(grid), len(M_GRID), n, n), np.float32)
    for a, s_ in enumerate(grid):
        o = 0
        for g, sz, gw, gh, cx, _, tw in parts:
            k = len(g)
            D = reader_dists(g, [(w * s_, h * s_) for w, h in sz], gw * s_, gh * s_)
            for b, m in enumerate(M_GRID):
                out[a, b, o:o + k, o:o + k] = confusion_to_p(reader_conf(D, cx, HR.HUMAN_NOISE * m, tw), tw)
            o += k
    return out


if "saccades" in SECTIONS:
    import rational_reader as RR
    SAC_CRIT = float(os.environ.get("SAC_CRIT", .95))   # calibrated on Latin: inter-word regressions 11.6% (human 10-15%)
    SAC_CRITS = [float(v) for v in os.environ.get("SAC_CRITS", "").split(",") if v]
    SAC_SEEDS = int(os.environ.get("SAC_SEEDS", 2))
    SAC_CHUNKS = int(os.environ.get("SAC_CHUNKS", 0)) or None
    SAC_TOP = int(os.environ.get("SAC_TOP", 3))     # the proxy (bits per fixation) only prunes: the saccade count picks among the SAC_TOP best (user 2026-12-09)
    res["saccades"] = {"method": "rational_reader.py (header)", "crit": SAC_CRIT, "seeds": SAC_SEEDS,
                       "latin": [], "derivative": []}

    # SAC_ENGINE: rust (default when globasa_fast.rr_passages is built), python (the reference, per-passage random tapes) or
    # legacy (the original loop with its own random stream, older runs). SAC_PARITY=N: first compare python and rust on N passages.
    SAC_ENGINE = os.environ.get("SAC_ENGINE") or ("rust" if getattr(HR._fast(), "rr_passages", None) else "legacy")
    if SAC_ENGINE == "legacy" and not os.environ.get("SAC_ENGINE"):
        print("(fallback: globasa_fast.rr_passages not built) saccade scoring in Python, slow", flush=True)
    SAC_PARITY = int(os.environ.get("SAC_PARITY", 0))

    def sac_eval(sd, crit_p):
        if SAC_PARITY and SAC_ENGINE == "rust":
            a = RR.evaluate(MODEL, sd, crit_p, seed=0, chunks=SAC_PARITY, engine="python")["rows"]
            b = RR.evaluate(MODEL, sd, crit_p, seed=0, chunks=SAC_PARITY, engine="rust")["rows"]
            keys = ("saccades", "words", "regressions", "interword_regressions", "forced", "wrong")
            bad = [(i, k_, ra[k_], rb[k_]) for i, (ra, rb) in enumerate(zip(a, b)) for k_ in keys if ra[k_] != rb[k_]]
            damp = max(abs(ra["amp_chars"] - rb["amp_chars"]) for ra, rb in zip(a, b))
            print(f"  PARITY crit {crit_p}: {len(a)} passages, {sum(r['saccades'] for r in a):.0f} saccades (python) vs "
                  f"{sum(r['saccades'] for r in b):.0f} (rust); count mismatches {len(bad)} {bad[:6]}; max |amp diff| {damp:.2e}", flush=True)
        eng = None if SAC_ENGINE == "legacy" else SAC_ENGINE
        rs = [RR.evaluate(MODEL, sd, crit_p, seed=k, chunks=SAC_CHUNKS, engine=eng) for k in range(SAC_SEEDS)]
        out = {k: float(np.mean([r[k] for r in rs])) for k in ("saccades_per_100_words", "regression_share",
                                                               "forced_per_100_words", "misidentified_per_100_words")}
        out["ci95"] = [float(np.mean([r["ci95"][0] for r in rs])), float(np.mean([r["ci95"][1] for r in rs]))]
        out["by_seed"] = [round(r["saccades_per_100_words"], 2) for r in rs]
        out["chunks"], out["crit"] = rs[0]["chunks"], crit_p
        if eng is not None:                  # per passage (same random tapes for every set): paired differences between sets
            out["per_passage_by_seed"] = [[round(v, 3) for v in r["per_passage"]] for r in rs]
            out["engine"] = eng
        return out

    lat_parts = [([l for l, _, _ in LAT_SK], LAT_SIZES, LAT_GW, LAT_GH, LAT_CX, LAT_GRID, TW_UPRIGHT)]
    LAT_CELLP = cell_P(lat_parts, LAT_GRID)
    _lat_ibar = np.tensordot(LAT_INFO_UNI, LAT_PRIOR / LAT_PRIOR.sum(), axes=([2], [0]))
    _lat_lex = {w: tuple(LAT_K.index(c) for c in w) for w in LEXICON if w and set(w) <= set(LAT_K)}
    for h in (H_LADDER if os.environ.get("SAC_LATIN", "1") == "1" else []):   # SAC_LATIN=0: derivative only
        ppem = h / EM_PER_H
        adv = LAT_ADV[LT] * ppem
        gaps = np.zeros(len(LT))
        gaps[lat_ends[:-1]] = SPACE_EM * ppem
        x = np.cumsum(adv + gaps) - adv / 2
        sd = {"x": x, "wd": adv, "types": LT, "ends": lat_ends, "words": WORDS, "cellP": LAT_CELLP, "grid": LAT_GRID,
              "eff_of": lambda s_, phi: s_ / (1 + phi / E2_DEG) / 16, "size_px": ppem, "amp": LAT_AMP,
              "pitch_px": LATIN_PITCH * ppem, "ibar": _lat_ibar, "lex": _lat_lex, "base": BLEND,
              "floor": LEX_FLOOR, "char_deg": float(LAT_ADV[LT].mean() * ppem * DEG_PER_PX), "inner": LAT_INNER}
        if os.environ.get("SAC_DUMP"):                 # debugging: the Latin reader inputs + model constants
            import pickle
            pickle.dump({"sd": {k: v for k, v in sd.items() if k != "eff_of"}, "unit": 16.,
                         "const": {k: globals()[k] for k in ("DEG_PER_PX", "EXT_DEG", "FLANK_K", "FLANK_LINES", "KAPPA",
                                                             "M_GRID", "B_RAD", "B_TAN", "S_FOV_DEG", "EDGE_P",
                                                             "E2_DEG")}}, open(os.environ["SAC_DUMP"], "wb"))
        for cp in (SAC_CRITS or [SAC_CRIT]):
            r = sac_eval(sd, cp)
            res["saccades"]["latin"].append({"h": h, "px_per_em": round(ppem, 1), **r})
            print(f"  saccades, Latin {ppem:.1f} px/em, crit {cp}: {r['saccades_per_100_words']:.1f} per 100 words "
                  f"(CI {r['ci95'][0]:.1f}-{r['ci95'][1]:.1f}; seeds {r['by_seed']}), regressions "
                  f"{r['regression_share']:.2f}, forced {r['forced_per_100_words']:.2f}, wrong "
                  f"{r['misidentified_per_100_words']:.2f}", flush=True)
    if "derivative" in SECTIONS or True:
        for h in H_LADDER:
            rows_h = sorted([rw for rw in res["derivative"] if rw["h"] == h], key=lambda rw: -rw["bits"])
            picks, seen = [], set()
            for rw in [best_by_h[h][0]] + rows_h:
                k_ = (rw["config"], rw["side"], rw["scale"], rw["extra_bearing_em"])
                if k_ not in seen and len(picks) < SAC_TOP:
                    seen.add(k_)
                    picks.append(rw)
            for rw in picks:
                mk = next(r for r in MARK_ROWS if r["config"] == rw["config"].replace(" + side medials", "")
                          and r["side"] == rw["side"]
                          and r["scale"] == rw["scale"] and r["marks"] == rw["marks"])
                MARKS.clear()
                MARKS.update(spec_of(mk))
                T = derivative_tables(rw["config"], rw["marks"], h, rw["scale"])
                em, w_ = h / EM_PER_H, h * ASPECT
                wd = w_ * T["wf"][T["types"]]
                adv = wd + rw["extra_bearing_em"] * em + .1 * em
                gaps = np.zeros(len(wd))
                gaps[T["ends"][:-1]] = SPACE_EM * em
                gaps[1:] += np.broadcast_to(stem_gaps(T, h), len(wd))[:-1]
                x = np.cumsum(adv + gaps) - adv + wd / 2
                if "cellP" not in T:
                    T["cellP"] = cell_P(list(T["parts"]), T["grid"])
                u_ = np.bincount(T["types"], minlength=T["info"].shape[2]).astype(float)
                lex = dict(derivative_lex(T))
                for w, s0, e0 in zip(WORDS, np.r_[0, T["ends"][:-1]], T["ends"]):
                    lex.setdefault(w, tuple(int(t) for t in T["types"][s0:e0]))
                sd = {"x": x, "wd": wd, "types": T["types"], "ends": T["ends"], "words": WORDS, "cellP": T["cellP"],
                      "grid": T["grid"], "eff_of": lambda s_, phi: s_ / (1 + phi / E2_DEG) / (16 * EM_PER_H),
                      "size_px": h, "amp": T["amp"], "pitch_px": rw["line_pitch_em"] * em,
                      "ibar": np.tensordot(T["info"], u_ / u_.sum(), axes=([2], [0])), "lex": lex, "base": BLEND,
                      "floor": LEX_FLOOR, "char_deg": float(LAT_ADV[LT].mean() * em * DEG_PER_PX),
                      "inner": T.get("inner")}
                if os.environ.get("SAC_LOG"):          # what the reader is torn between, on the training chunks; no scoring
                    import time as _tm
                    t0_ = _tm.time()
                    lk_, cx_, nl_, nw_ = RR.doubt_log(MODEL, sd, SAC_CRITS or [SAC_CRIT], int(os.environ.get("SAC_LOG_SEED", 0)),
                                                      int(os.environ.get("SAC_LOG_CHUNKS", 0)) or None)
                    np.savez_compressed(f"{os.environ['SAC_LOG']}_h{h}.npz", look=lk_, ctx=cx_, looks=nl_, words=nw_,
                                        onset=np.array([str(t[0]) for t in T["btypes"]] + ["coda"] * (len(lk_) - len(T["btypes"]))),
                                        rest=np.array([repr(t[1:]) for t in T["btypes"]] + [repr(t) for t in T["ctypes"]]))
                    print(f"  doubt log h {h}: {nl_} further looks on {nw_} words, {_tm.time() - t0_:.0f} s", flush=True)
                    continue
                for cp in (SAC_CRITS or [SAC_CRIT]):
                    r = sac_eval(sd, cp)
                    res["saccades"]["derivative"].append({"h": h, "config": rw["config"], "side": rw["side"],
                                                          "scale": rw["scale"], "bearing": rw["extra_bearing_em"],
                                                          "bits": rw["bits"], **r})
                    print(f"  saccades, derivative h {h} ({rw['config']}, {rw['side']}, x{rw['scale']}, +"
                          f"{rw['extra_bearing_em']} em; {rw['bits']:.1f} bits), crit {cp}: "
                          f"{r['saccades_per_100_words']:.1f} per 100 words (CI {r['ci95'][0]:.1f}-{r['ci95'][1]:.1f};"
                          f" seeds {r['by_seed']}), regressions {r['regression_share']:.2f}, forced "
                          f"{r['forced_per_100_words']:.2f}, wrong {r['misidentified_per_100_words']:.2f}",
                          flush=True)
        if os.environ.get("SAC_LOG"):
            sys.exit(0)
        for cp in (SAC_CRITS or [SAC_CRIT]):               # the saccade count decides the layout (not bits per fixation)
            for h in H_LADDER:
                cands = [d for d in res["saccades"]["derivative"] if d["h"] == h and d["crit"] == cp]
                if len(cands) > 1:
                    b_ = min(cands, key=lambda d: d["saccades_per_100_words"])
                    print(f"  saccades, derivative h {h}, crit {cp}: BEST of {len(cands)} layouts by saccade count "
                          f"{b_['saccades_per_100_words']:.1f} per 100 words ({b_['config']}, {b_['side']}, x{b_['scale']}; "
                          f"others {[round(d['saccades_per_100_words'], 1) for d in cands if d is not b_]})", flush=True)


if "reference" not in SECTIONS:                   # no Classical / logographic references, no summary
    with open(os.path.join(OUT, f"saccade_info{TAG}.json"), "w", encoding="utf8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print(f"wrote out/saccade_info{TAG}.json (sections {','.join(sorted(SECTIONS))})", flush=True)
    sys.exit(0)


# ---- Classical Chinese reference (user goal: compete with Classical Chinese in information density)
# Text: Daodejing, received (Wang Bi) edition from zh.wikisource, commentary lines dropped; content currency: English
# words of James Legge's 1891 translation (Project Gutenberg #216), with and without his parenthetical insertions;
# Globasa content via the English side of the same Doxo passages. Glyphs: Noto Sans CJK TC skeletons, full-width,
# line pitch 1.7 em, read upright; fixations land on characters (no spaces); a misread character is always another
# character, so there is no non-word signal and no word-boundary preview.
CC_DIR = os.path.join(HERE, "cache", "classical_chinese")
CC_FONT = ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 3)
CC_PITCH = 1.7
CC_LADDER = [24, 20, 18, 16, 14, 12]
CC_PUNCT = set("，。；：、？！「」『』《》（）﹑")


def daodejing_text():
    out, in_chapter = [], False
    for ln in open(os.path.join(CC_DIR, "wangbi_raw.txt"), encoding="utf8"):
        ln = ln.strip()
        if ln.startswith("="):                       # only the 81 chapter sections (no postfaces, no glosses)
            in_chapter = bool(re.fullmatch(r"==[^=]*章==", ln))
            continue
        if not in_chapter or not ln or ln[0] in ":{|*}[　":
            continue
        out.append(re.sub(r"\{\{.*?\}\}|\[\[.*?\]\]|-\{|\}-", "", ln))
    return "".join(ch for ch in "".join(out) if "\u4e00" <= ch <= "\u9fff" or ch in CC_PUNCT)


def legge_words():
    t = open(os.path.join(CC_DIR, "legge_daodejing.txt"), encoding="utf8").read()
    t = t[t.index("PART 1."):t.index("*** END OF THE PROJECT")]
    t = re.sub(r"\bCh\.\s*\d+\.|\bPART\s+[0-9I]+\.|^\s*\d+\.", " ", t, flags=re.M)
    words = lambda x: len(re.findall(r"[A-Za-z][A-Za-z'’-]*", x))
    return words(t), words(re.sub(r"\([^)]*\)", " ", t))


def cc_skeletons(chars, px=64, screen=16):
    """Thinned skeletons of Han characters, cached on disk (cache/cc_skeletons_<hash>.json: font, size, chars)."""
    import hashlib
    h_ = hashlib.sha1(json.dumps([CC_FONT[0], CC_FONT[1], px, screen, list(chars)]).encode()).hexdigest()[:16]
    path = os.path.join(HERE, "cache", f"cc_skeletons_{h_}.json")
    if os.path.exists(path):
        return [([[tuple(p) for p in l] for l in ls], w, h) for ls, w, h in json.load(open(path, encoding="utf8"))]
    out = _cc_skeletons(chars, px, screen)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf8") as fh:
        json.dump(out, fh)
    return out


def _cc_skeletons(chars, px=64, screen=16):
    import pixel_lib as PL
    from PIL import Image, ImageDraw
    f = ImageFont.truetype(CC_FONT[0], px, index=CC_FONT[1])
    asc, desc = f.getmetrics()
    out = []
    for ch in chars:
        im = Image.new("L", (px, asc + desc), 0)
        ImageDraw.Draw(im).text((0, 0), ch, fill=255, font=f)
        out.append((PL.skeleton_lines(PL.zhang_suen(np.asarray(im) > 127)), screen, (asc + desc) * screen / px))
    return out


def cc_scores(ppem, degrade=(1., 1.), words=False):
    adv = np.full(len(CT), float(ppem))
    x = np.cumsum(adv) - adv / 2
    return fixation_scores(x, adv, CT, CC_LETTERS, CC_INFO, CC_PC, CC_GRID, ppem, CC_AMP, CC_ENDS,
                           CC_PITCH * ppem, lambda s, phi: s / (1 + phi / E2_DEG) / 16, degrade,
                           CC_TYPES if words else None, CC_CONF, set(CC_TYPES), decoder=CC_DEC if words else None)


cc_text = daodejing_text()
CC_TYPES = sorted(set(cc_text))
cc_count = Counter(cc_text)
n_han = sum(n for ch, n in cc_count.items() if ch not in CC_PUNCT)
eng_legge, eng_legge_bare = legge_words()
eng_doxo = sum(len(re.findall(r"[A-Za-z][A-Za-z'’-]*", re.sub(r"<[^>]+>", " ", seg)))
               for seg in re.findall(r'xml:lang="en">\s*<seg>(.*?)</seg>', tmx, re.S))
glb_letters_all = sum(len(w.replace("-", "")) for w in B.WORD_RE.findall(glb))
print(f"Classical Chinese: Daodejing {n_han} characters ({len(CC_TYPES)} glyph types incl. punctuation); Legge "
      f"{eng_legge} English words ({eng_legge_bare} without his parentheses): {eng_legge / n_han:.2f}-"
      f"{eng_legge_bare / n_han:.2f} words per character. Globasa: {glb_letters_all / eng_doxo:.2f} letters per "
      f"English word (Doxo)", flush=True)
CC_SK = cc_skeletons(CC_TYPES)
CC_CX = np.array([complexity(l, w * 8, h * 8, LAT_REF_CX) for l, w, h in CC_SK])
cc_prior = np.array([cc_count[c] for c in CC_TYPES], float)
print(f"  Han complexity {np.average(CC_CX, weights=cc_prior):.2f} x Latin lowercase (token-weighted); reader "
      f"tables for {len(CC_TYPES)} glyphs...", flush=True)
CC_GRID = np.geomspace(2.5, 1.05 * max(CC_LADDER), N_SIZES) / 16
cc_part = ([l for l, _, _ in CC_SK], [(w, h) for _, w, h in CC_SK], 16., max(h for _, _, h in CC_SK), CC_CX,
           CC_GRID, TW_UPRIGHT)
CC_INFO, CC_PC = reader_tables(*cc_part[:5], cc_prior, CC_GRID, TW_UPRIGHT)
CC_CONF = make_conf([cc_part])
CC_AMP = amp_matrix(CC_CX)
CC_DEC = Decoder(list(cc_text), {c: (i,) for i, c in enumerate(CC_TYPES)})   # character bigram; square: no shape
CT = np.array([CC_TYPES.index(c) for c in cc_text])
CC_LETTERS = np.array([0. if c in CC_PUNCT else 1. for c in cc_text])
CC_ENDS = np.arange(1, len(CT) + 1)
res["classical_chinese"] = {"characters": n_han, "glyph_types": len(CC_TYPES),
                            "complexity_vs_latin": round(float(np.average(CC_CX, weights=cc_prior)), 3),
                            "english_words_per_character": [round(eng_legge_bare / n_han, 3),
                                                            round(eng_legge / n_han, 3)],
                            "globasa_letters_per_english_word": round(glb_letters_all / eng_doxo, 3),
                            "line_pitch_em": CC_PITCH, "ladder": []}
for ppem in CC_LADDER:
    r = cc_scores(ppem, words=True)
    r.update(degraded(lambda degrade: cc_scores(ppem, degrade)))
    res["classical_chinese"]["ladder"].append({"px_per_em": ppem, **r})
    print(f"  {ppem:2} px/em: {r['bits']:6.1f} bits, {r['letters']:5.1f} characters, {r['glyphs_80']:4.1f} glyphs "
          f">= 80%; fixated character right {r['fixated_right']:.3f}, next {r['next_right']:.3f}; half acuity "
          f"{r['half_acuity_bits']:.1f}, low contrast {r['low_contrast_bits']:.1f}", flush=True)


# ---- logographic Globasa (user: how much can a phonetic script beat the compactness of logograms, same language)
# One Han character per Globasa morpheme (LexiliAsel parses; unparsed words are one root), assigned by frequency
# rank: the n-th most frequent Doxo morpheme gets the n-th most frequent character of a Classical corpus (Daodejing,
# Analects, Mencius, Zhuangzi from zh.wikisource), so frequent morphemes get the simple frequent characters, as in
# Chinese. Same reader, crowding, fonts and pitch as the Classical Chinese reference; written without spaces (as
# Chinese) or with a quarter-em word space (keeps word-boundary preview). Content = Globasa letters of each morpheme.
LOGO_SPACE_EM = .25
WIKI_MARKUP = re.compile(r"\{\{.*?\}\}|<[^>]+>|'{3}.*?'{3}|\[\[.*?\]\]")


def classical_char_ranking():
    c = Counter(ch for ch in cc_text if ch not in CC_PUNCT)
    folder = os.path.join(CC_DIR, "corpus")
    for f in sorted(os.listdir(folder)):
        for ln in open(os.path.join(folder, f), encoding="utf8"):
            ln = ln.strip()
            if not ln or ln[0] in "{|}*<[=:":
                continue
            c.update(ch for ch in WIKI_MARKUP.sub("", ln) if "一" <= ch <= "鿿")
    return [ch for ch, _ in c.most_common()]


morph_seq = [[m for m, _ in PARSES.get(w, ((w, "root"),))] for w in WORDS]
morph_count = Counter(m for ms in morph_seq for m in ms)
MORPHS = [m for m, _ in sorted(morph_count.items(), key=lambda kv: (-kv[1], kv[0]))]
HAN = classical_char_ranking()
assert len(HAN) >= len(MORPHS), f"{len(HAN)} characters for {len(MORPHS)} morphemes"
LOGO_SK = cc_skeletons(HAN[:len(MORPHS)])
LOGO_CX = np.array([complexity(l, w * 8, h * 8, LAT_REF_CX) for l, w, h in LOGO_SK])
mprior = np.array([morph_count[m] for m in MORPHS], float)
print(f"Logographic Globasa: {len(MORPHS)} morphemes -> the {len(MORPHS)} most frequent of {len(HAN)} Classical "
      f"characters; complexity {np.average(LOGO_CX, weights=mprior):.2f} x Latin (token-weighted); reader tables...",
      flush=True)
LOGO_GRID = CC_GRID
logo_part = ([l for l, _, _ in LOGO_SK], [(w, h) for _, w, h in LOGO_SK], 16., max(h for _, _, h in LOGO_SK),
             LOGO_CX, LOGO_GRID, TW_UPRIGHT)
LOGO_INFO, LOGO_PC = reader_tables(*logo_part[:5], mprior, LOGO_GRID, TW_UPRIGHT)
LOGO_CONF = make_conf([logo_part])
LOGO_AMP = amp_matrix(LOGO_CX)
mi = {m: i for i, m in enumerate(MORPHS)}
LG = np.array([mi[m] for ms in morph_seq for m in ms])
LOGO_LETTERS = np.array([len(MORPHS[t]) for t in LG], float)
LOGO_ENDS = np.cumsum([len(ms) for ms in morph_seq])
LOGO_DEC = Decoder(WORDS, {w: tuple(mi[m] for m, _ in PARSES.get(w, ((w, "root"),))) for w in LEXICON
                           if all(m in mi for m, _ in PARSES.get(w, ((w, "root"),)))}, BLEND)  # square: no shape


def logo_scores(ppem, spaced, degrade=(1., 1.), words=False):
    adv = np.full(len(LG), float(ppem))
    gaps = np.zeros(len(LG))
    if spaced:
        gaps[LOGO_ENDS[:-1]] = LOGO_SPACE_EM * ppem
    left = np.cumsum(adv + gaps) - adv
    x = left + adv / 2
    return fixation_scores(x, adv, LG, LOGO_LETTERS, LOGO_INFO, LOGO_PC, LOGO_GRID, ppem, LOGO_AMP, LOGO_ENDS,
                           CC_PITCH * ppem, lambda s, phi: s / (1 + phi / E2_DEG) / 16, degrade,
                           MORPHS if words else None, LOGO_CONF, decoder=LOGO_DEC if words else None)


res["logographic_globasa"] = {"morphemes": len(MORPHS), "classical_characters": len(HAN),
                              "complexity_vs_latin": round(float(np.average(LOGO_CX, weights=mprior)), 3),
                              "space_em": LOGO_SPACE_EM, "no_spaces": [], "spaced": []}
for spaced in (False, True):
    for ppem in CC_LADDER:
        r = logo_scores(ppem, spaced, words=True)
        r.update(degraded(lambda degrade: logo_scores(ppem, spaced, degrade)))
        res["logographic_globasa"]["spaced" if spaced else "no_spaces"].append({"px_per_em": ppem, **r})
        print(f"  {'spaced' if spaced else 'no spaces'} {ppem:2} px/em: {line(r)}; half acuity "
              f"{r['half_acuity_bits']:.1f}, low contrast {r['low_contrast_bits']:.1f}", flush=True)


def plateau(rows, size_key, val="letters"):
    """Plateau of content read per fixation (letters / characters x accuracy) and the smallest size reaching 95%:
    bits stay flat while only partial information about many glyphs remains (Classical Chinese 24 -> 12 px/em)."""
    top = max(r[val] for r in rows)
    ok = sorted((r[size_key] for r in rows if r[val] >= .95 * top))
    return top, ok[0] if ok else None


def at_plateau(rows, size, key="px_per_em"):
    return min(rows, key=lambda r: abs(r[key] - size))


lat_top, lat_cps = plateau(res["latin"], "px_per_em")
der_rows = [best_by_h[h][0] for h in H_LADDER]
der_top, der_cps = plateau(der_rows, "px_per_em")
la, de = at_plateau(res["latin"], lat_cps), at_plateau(der_rows, der_cps)
CRIT = ["bits", "letters", "glyphs_80", "fixated_right", "fixated_other_word", "next_right", "next_other_word", "fixated_ctx_right",
        "fixated_ctx_letters_right", "fixated_ctx_other_word", "next_ctx_right", "next_ctx_letters_right", "next_ctx_other_word",
        "boundary_preview_letters", "half_acuity_bits", "low_contrast_bits"]
cc_rows = res["classical_chinese"]["ladder"]
cc_top, cc_cps = plateau(cc_rows, "px_per_em")
cc_ = at_plateau(cc_rows, cc_cps)
w_per_glb_letter = eng_doxo / glb_letters_all
w_per_char = (eng_legge_bare / n_han, eng_legge / n_han)
content = {
    "latin": {"px_per_em": la["px_per_em"],
              "english_words_per_fixation": round(float(la["letters"] * w_per_glb_letter), 2)},
    "derivative": {"px_per_em": de["px_per_em"],
                   "english_words_per_fixation": round(float(de["letters"] * w_per_glb_letter), 2)},
    "classical_chinese": {"px_per_em": cc_["px_per_em"],
                          "english_words_per_fixation": [round(float(cc_["letters"] * v), 2) for v in w_per_char]}}
m16 = {"latin": at_plateau(res["latin"], 16), "derivative": at_plateau(der_rows, 16),
       "classical_chinese": at_plateau(cc_rows, 16)}
for k, r in m16.items():
    v = [r["letters"] * u for u in w_per_char] if k == "classical_chinese" else [r["letters"] * w_per_glb_letter]
    content[k]["at_16_px_per_em"] = {"px_per_em": r["px_per_em"], "bits": r["bits"],
                                     "english_words_per_fixation": [round(float(u), 2) for u in v]}
for variant in ("no_spaces", "spaced"):
    rows_ = res["logographic_globasa"][variant]
    top_, cps_ = plateau(rows_, "px_per_em")
    r_ = at_plateau(rows_, cps_)
    em_per_letter = (len(LG) + (LOGO_SPACE_EM * (len(WORDS) - 1) if variant == "spaced" else 0)) / LOGO_LETTERS.sum()
    r16 = at_plateau(rows_, 16)
    content[f"logographic_globasa_{variant}"] = {
        "px_per_em": cps_, "english_words_per_fixation": round(float(r_["letters"] * w_per_glb_letter), 2),
        "px2_per_english_word": round(float(em_per_letter * cps_ ** 2 * CC_PITCH / w_per_glb_letter), 1),
        "at_16_px_per_em": {"px_per_em": r16["px_per_em"], "bits": r16["bits"],
                            "english_words_per_fixation": [round(float(r16["letters"] * w_per_glb_letter), 2)]},
        **{k: r_.get(k) for k in CRIT}}
# language vs script: Globasa morphemes per English word (LexiliAsel parses), the ceiling of a one-glyph-per-
# morpheme Globasa script read like Classical Chinese characters (same characters per fixation)
glb_morphs = sum(len(PARSES.get(w, ((w, "root"),))) for w in WORDS)
morph_per_eng = glb_morphs / len(WORDS) * len(B.WORD_RE.findall(glb)) / eng_doxo   # per word x words per Eng word
content["globasa_morpheme_script_ceiling"] = {
    "globasa_morphemes_per_english_word": round(morph_per_eng, 3),
    "classical_chinese_characters_per_english_word": [round(n_han / eng_legge, 3), round(n_han / eng_legge_bare, 3)],
    "english_words_per_fixation_at_cc_glyph_rate": round(float(cc_["letters"] / morph_per_eng), 2)}
# page area per English word at each script's 95% size (px^2): advance x line pitch
lat_em_per_letter = (sum(LAT_ADV[LT]) + SPACE_EM * (len(WORDS) - 1)) / len(LT)
content["latin"]["px2_per_english_word"] = round(float(lat_em_per_letter) * lat_cps ** 2 * LATIN_PITCH / w_per_glb_letter, 1)
hb = best_by_h[min(best_by_h, key=lambda h: abs(h / EM_PER_H - der_cps))]
Tb = hb[2]
em_b = hb[0]["h"] / EM_PER_H
der_em = ((ASPECT * EM_PER_H * Tb["wf"][Tb["types"]]).sum() + (.1 + hb[0]["extra_bearing_em"])
          * len(Tb["types"]) + SPACE_EM * (len(WORDS) - 1))
content["derivative"]["px2_per_english_word"] = round(float(der_em) / glb_letters_all * em_b ** 2 * hb[0]["line_pitch_em"]
                                                      / w_per_glb_letter, 1)
content["classical_chinese"]["px2_per_english_word"] = [round(cc_cps ** 2 * CC_PITCH / v, 1) for v in w_per_char]
res["summary"] = {"content_in_english_words": content, "classical_chinese_plateau_characters": cc_top,
                  "classical_chinese_95pct_px_per_em": cc_cps, "latin_plateau_letters": lat_top,
                  "latin_95pct_px_per_em": lat_cps,
                  "derivative_plateau_letters": der_top, "derivative_95pct_px_per_em": der_cps,
                  "at_95pct_size": {k: {"latin": la[k], "derivative": de[k], "classical_chinese": cc_.get(k)}
                                    for k in CRIT},
                  "best_by_h": der_rows}
print(f"Plateau (content read): Latin {lat_top:.1f} letters/fixation (95% from {lat_cps} px/em), derivative "
      f"{der_top:.1f} "
      f"(95% from {der_cps} px/em), Classical Chinese {cc_top:.1f} characters (95% from {cc_cps} px/em). At those "
      f"sizes, Latin vs derivative:", flush=True)
for k in CRIT:
    print(f"  {k:26} {la[k]:9.4f} {de[k]:9.4f}  (Classical Chinese {cc_.get(k, float('nan')):9.4f})", flush=True)
print("Content in English-word units (Classical Chinese: without / with Legge's parentheses):", flush=True)
for k, v in content.items():
    print(f"  {k:18} {v}", flush=True)

# ---- which letters to simplify: gain when one letter's complexity drops 15% (at the chosen layout near 13 px)
if GRAD:
    h = 13 if 13 in best_by_h else H_LADDER[len(H_LADDER) // 2]
    row, spec, T = best_by_h[h]
    MARKS.clear()
    MARKS.update(spec)
    base = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"])["bits"]
    grad = {}
    nb = len(T["btypes"])
    lm = np.log(M_GRID)
    for c in sorted(LET):
        sel = [i for i, (cc, _) in enumerate(T["btypes"]) if cc == c] + \
              [nb + i for i, cc in enumerate(T["ctypes"]) if cc == c]
        if not sel:
            continue
        cx2 = T["cx"].copy()
        cx2[sel] *= .85
        # own reader noise ~ sqrt(complexity) (Pelli): info at noise m becomes the old info at m x sqrt(.85)
        info2 = T["info"].copy()
        for i in sel:
            for a in range(info2.shape[0]):
                info2[a, :, i] = np.interp(lm + .5 * math.log(.85), lm, T["info"][a, :, i])
        amp2 = amp_matrix(cx2)
        crowd = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"], amp=amp2)["bits"]
        both = derivative_scores(T, h, row["extra_bearing_em"], row["line_pitch_em"], info=info2, amp=amp2)["bits"]
        grad[c] = {"bits_gain_total": round(both - base, 3), "of_which_crowding": round(crowd - base, 3)}
        print(f"  simplify {c}: +{both - base:.3f} bits/fixation (crowding share {crowd - base:+.3f})", flush=True)
    res["simplify_gain_15pct"] = {"h": h, "base_bits": round(base, 2), "letters": grad}

with open(os.path.join(OUT, f"saccade_info{TAG}.json"), "w", encoding="utf8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=1)
print(f"wrote out/saccade_info{TAG}.json", flush=True)
