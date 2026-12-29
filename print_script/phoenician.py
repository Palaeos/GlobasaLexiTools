"""Tie-breaker (user, 2026-12-28: "look like it descends from the Phoenician script like most alphabets as a tie breaker"; "Also consider the
aramaic derived scripts"): how far a codeword is from the forms its sound's Phoenician letter took. Three branches, straightened to strokes by
us from general knowledge of the scripts, not traced from inscriptions: P = Phoenician, G = Greek / Latin / Cyrillic, A = Aramaic / Hebrew /
Arabic, B = Brahmi (its descent from Aramaic is the common view, not certain). Sound -> ancestor is our reading. distance(codes, letters) -> letters x codes, 0 = the form itself, 1 = nothing shared.
A mirrored form counts at MIRROR (the scripts changed direction)."""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import quad_frame as Q       # noqa: E402

P = dict(zip("abcdefghi", [(x, y) for y in (0, .5, 1) for x in (0, .5, 1)]))
FORMS = {   # strokes between the nine grid points; "form name: strokes"
    "∅": {"P ayin O": "ac ci ig ga", "P aleph": "cd di bh", "G A": "gb bi df", "A alef": "ai ce eg"},       # the vowel carrier (2026-12-29)
    "t": {"P taw +": "bh df", "P taw x": "ai cg", "G T": "ac bh", "A taw": "ac ci ag", "A Arabic ta": "ag gi ic"},
    "s": {"G S": "ca ai ig", "G sigma": "ca ae eg gi", "P shin W": "ag ge ei ic", "P samekh": "ac df gi bh", "A shin": "ag gi ic be eh", "A samekh": "ac cg ag"},
    "z": {"P zayin I": "ac bh gi", "G Z": "ac cg gi", "A zayin": "ac bh"},
    "m": {"P mem M": "ga ae ec ci", "A final mem": "ac ci ig ga", "A mem": "gb bi df"},
    "d": {"P dalet": "bg gi ib", "G D": "ag af fg", "A dalet": "ac ci"},
    "k": {"P kaf K": "ag ce ei", "G K": "ag cd di", "A kaf": "ac ci ig", "A final kaf": "ac ch"},
    "l": {"P lamed L": "ag gi", "G lambda": "gb bi", "A lamed": "ad df fh", "A Arabic lam": "ci ig"},
    "n": {"P nun N": "ga ai ic", "A nun": "bc ci ih", "A Arabic nun": "ag gi ic"},
    "f": {"G digamma F": "ac ag df", "P pe": "ca ag", "G phi": "bh df fb bd", "A fe": "ec cf fd ci"},
    "p": {"P pe": "ca ag", "G pi": "ga ac ci", "G P": "ga ac cf fd", "A pe": "ac ci ig ad"},
    "b": {"P bet": "ci ca af", "G B": "ag ac cf fd fi ig", "G Cyrillic be": "ca ag gi if fd", "A bet": "ac ci ig"},
    "h": {"P het": "ag ci df", "P he E": "ca ag df gi", "A het": "ga ac ci", "A he": "ac ci dg"},
    "r": {"P resh": "ca af ci", "G P/R": "ga ac cf fd", "G R": "ga ac cf fd ei", "A resh": "ac ci", "A Arabic ra": "cg"},
    "y": {"P yod": "ca ae eg de", "P waw Y": "ae ec eh", "G Y": "ae ce eh", "A yod": "gb bi", "A Arabic ya": "ca ae eg gi"},
    "w": {"P waw Y": "ae ec eh", "G W": "ag ge ei ic", "A waw": "bc ci", "A Arabic waw": "ec cf fd fh"},
    "v": {"G V": "ah hc", "P waw Y": "ae ec eh", "A waw": "bc ch"},
    "g": {"P gimel": "gb bi", "G gamma": "ca ag", "G C": "cd di", "A gimel": "ae gc"},
    "j": {"P gimel": "gc ci", "G J": "ci ig", "G Cyrillic zhe": "ai cg bh", "A Arabic jim": "ac cd di", "A yod": "gb bi"},
    "x": {"G S": "ca ai ig", "P shin W": "ag ge ei ic", "G Cyrillic sha": "ag bh ci gi", "G sigma": "ca ae eg gi", "A shin": "ag gi ic be"},
    "c": {"P tsade": "ag ac ce ei", "G Cyrillic che": "ad df ci", "A tsade": "ai ce gi", "A final tsade": "ai ce"},
}
BRAHMI = {  # Ashokan Brahmi letter of the same sound (user, 2026-12-28: "Also consider Brahmic scripts"); no z; w and v share va; s left out (its
    # curls do not survive straight strokes)
    "k": "bh df", "g": "gb bi", "t": "be eg ei", "n": "bh gi", "p": "ag gi if", "b": "ac ci ig ga", "d": "bd dh", "m": "ae ce eg ei gi",
    "r": "bh", "l": "ci ig gd", "y": "bh dg gi if", "v": "be eg ei gi", "w": "be eg ei gi", "h": "ag gi if fe", "c": "bh ed dg gh",
    "j": "ca ag gi df", "x": "bh gb bi", "f": "ag gi if fe"}
for _l, _s in BRAHMI.items():
    FORMS[_l]["B Brahmi"] = _s
MIRROR, H, W, SIG = .88, 32, 24, 2.6


def raster(segs):
    pts = np.concatenate([np.linspace(a, b, max(2, int(40 * math.dist(a, b)))) for a, b in segs])
    yy, xx = np.mgrid[0:H, 0:W]
    im = np.zeros((H, W))
    for x, y in pts:
        im = np.maximum(im, np.exp(-((xx - 2 - x * (W - 5)) ** 2 + (yy - 2 - y * (H - 5)) ** 2) / (2 * SIG ** 2)))
    im -= im.mean()
    return (im / np.linalg.norm(im)).ravel()


def distance(codes, letters):
    R = np.array([raster([(Q.PIECES[Q.IDX[f + "]"]]["pts"][0], Q.PIECES[Q.IDX[f + "]"]]["pts"][-1]) for f in c.rstrip("~").split("]") if f]) for c in codes])
    D, names = np.zeros((len(letters), len(codes))), {}
    for i, l in enumerate(letters):
        if l not in FORMS:
            continue
        S, nm = [], []
        for name, st in FORMS[l].items():
            seg = [(P[s[0]], P[s[1]]) for s in st.split()]
            S += [R @ raster(seg), MIRROR * (R @ raster([((1 - a[0], a[1]), (1 - b[0], b[1])) for a, b in seg]))]
            nm += [name, name + " mirrored"]
        S = np.array(S)
        D[i] = 1 - np.clip(S.max(0), 0, 1)
        names[l] = [nm[k] for k in S.argmax(0)]
    return D, names


# sounds that share a Phoenician ancestor are no wrong look-alikes of each other (shin s x; waw f v w y; pe p f; gimel g j; yod y j)
KIN = [set("sx"), set("fvwy"), set("pf"), set("gj"), set("yj")]
VOWELS = {"A": "gb bi df", "E": "ac ag df gi", "I": "ac bh gi", "I plain": "bh", "U": "ag gi ic"}      # Latin vowel letters: wrong for any consonant
WRONG_FROM = .8                       # likeness below this is no look-alike


def wrong(codes, letters):
    """Look-alikes from other sounds (user, 2026-12-29: "Add the small penalty"): letters x codes, 0 = none, 1 = exactly another sound's letter;
    only what goes beyond the likeness to the letter's own ancestors counts (t = X is an old taw, so no fault). Also the names."""
    R = np.array([raster([(Q.PIECES[Q.IDX[f + "]"]]["pts"][0], Q.PIECES[Q.IDX[f + "]"]]["pts"][-1]) for f in c.rstrip("~").split("]") if f]) for c in codes])
    own = 1 - distance(codes, letters)[0]
    rows = [(l, f"{l}: {n}", st) for l in FORMS for n, st in FORMS[l].items()] + [("", f"vowel {n}", st) for n, st in VOWELS.items()]
    S, src, nm = [], [], []
    for l, n, st in rows:
        seg = [(P[a[0]], P[a[1]]) for a in st.split()]
        S += [R @ raster(seg), MIRROR * (R @ raster([((1 - a[0], a[1]), (1 - b[0], b[1])) for a, b in seg]))]
        src += [l, l]
        nm += [n, n + " mirrored"]
    S = np.array(S)
    X, names = np.zeros((len(letters), len(codes))), {}
    for i, l in enumerate(letters):
        if l not in FORMS:
            continue
        ok = [k for k, o in enumerate(src) if o != l and (o or l != "∅") and not any(l in g and o in g for g in KIN)]
        X[i] = np.clip((S[ok].max(0) - np.maximum(own[i], WRONG_FROM)) / (1 - WRONG_FROM), 0, 1)
        names[l] = [nm[ok[k]] for k in S[ok].argmax(0)]
    return X, names
