"""Which vowels are costliest to confuse (user, 2026-12-29). Two parts, for a e i o u and - (no vowel):
  cost   from the language: words per 1,000 running words read as ANOTHER word if the two markers looked the same and the reader took the commoner
         word (one vowel slot changed; word list + phrases, frequencies of freq_blend; no help from the sentence)
  look   from the markers (SIGN_SET, letters of the qap file): chance that one is taken for the other at H px, pixel observer of compactness.py
  risk = cost x look, as a share of all vowel mix-ups.
usage: [H=8] vowel_cost.py out.png "SIGN_SET.json" "qap.json" ["OTHER_SIGN_SET.json" ...]"""
import csv
import itertools
import json
import os
import sys
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter
from scipy.special import ndtr

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import blockgram as B                          # noqa: E402
import freq_blend                              # noqa: E402

V, H = ["a", "e", "i", "o", "u", "-"], float(os.environ.get("H", 8))
wt, parses, words = freq_blend.load()["weights"], B.load_parses(), set()
with open(os.path.join(B.ROOT, "word-list.csv"), encoding="utf8") as fh:
    for r in csv.DictReader(fh):
        if not (r.get("TranslationEng") or "").startswith("n: letter "):
            words |= {w.strip("-") for w in r["Word"].lower().split() if not (w.startswith("-") or w.endswith("-")) and B.WORD_RE.fullmatch(w)}
frames, tot = defaultdict(lambda: defaultdict(list)), sum(wt.get(w, 0.) for w in words)
for w in words:
    try:
        els = [tuple(e) if e[0] == "B" else ("B", e[1], "", "zero", "") for e in B.word_elements(w, parses)[0] if e[0] in "BH"]
    except Exception:
        continue
    for k, e in enumerate(els):
        frames[tuple(els[:k]), e[:3] + e[4:], tuple(els[k + 1:])][{"": "a", "zero": "-"}.get(e[3], e[3])].append((1000 * wt.get(w, 0.) / tot, w))
C, N, EX = np.zeros((6, 6)), np.zeros((6, 6), int), defaultdict(list)
for f in frames.values():
    for a, b in itertools.combinations(sorted(f, key=V.index), 2):
        (pa, wa), (pb, wb) = max(f[a]), max(f[b])
        i, j = V.index(a), V.index(b)
        C[i, j] += min(pa, pb); N[i, j] += 1
        EX[i, j].append((min(pa, pb), wa, wb, pa, pb))
C, N = C + C.T, N + N.T
cfg = json.load(open(f"{HERE}/out/script_sizes.json"))
q = json.load(open(sys.argv[3], encoding="utf8"))
st = json.load(open(f"{HERE}/out/abugida_stats.json", encoding="utf8"))["text"]["onset_all"]["share_pct"]
S, PEN = 8, .115 * 1.1


def look(path):
    """Pair chance of a mix-up, averaged over the letters (by frequency) and four pixel positions."""
    sg = json.load(open(path))["vowels"]
    L = np.zeros((6, 6))
    for c, lines in q["lines"].items():
        w, share = q["widths"][c] * .75, st.get(c, 0) / 100
        for fx, fy in ((0, 0), (4, 0), (0, 4), (4, 4)):
            X = []
            for v in V:
                im = Image.new("L", (int((w + 1) * H + 4) * S, int(2.1 * H + 4) * S))
                d = ImageDraw.Draw(im)
                ls = [[(x * w, y) for x, y in l] for l in lines] + [[(w / 2 + x, y - .3) for x, y in l] for l in sg.get({"-": "zero"}.get(v, v), [])]
                for l in ls:
                    p = [((x + .5) * H * S + fx + S, (y + .85) * H * S + fy + S) for x, y in l]
                    if len(l) > 2 and all(z == p[0] for z in p):
                        r = (len(l) - 2) / 100 * H * S
                        d.ellipse((p[0][0] - r, p[0][1] - r, p[0][0] + r, p[0][1] + r), fill=255)
                    else:
                        d.line(p, fill=255, width=round(PEN * H * S), joint="curve")
                a = np.asarray(im, float) / 255
                a = a.reshape(a.shape[0] // S, S, a.shape[1] // S, S).mean((1, 3))
                X.append(gaussian_filter(a, cfg["eye_sigma_px"]).ravel())
            X = np.array(X)
            L += share / 4 * ndtr(-np.linalg.norm(X[:, None] - X[None], axis=2) / (2 * cfg["noise_sd"]))
    np.fill_diagonal(L, 0)
    return L


iu = list(itertools.combinations(range(6), 2))
print("pair  cost/1000 words  word pairs  examples")
for i, j in sorted(iu, key=lambda p: -C[p]):
    print(f"{V[i]}/{V[j]}  {C[i, j]:6.2f}  {N[i, j]:4d}  " + ", ".join(f"{a}/{b} ({x:.1f} | {y:.1f})" for _, a, b, x, y in sorted(EX[i, j], reverse=True)[:5]))
print("per vowel:", {V[i]: round(float(C[i].sum()), 1) for i in range(6)})
LK = {}
for p in [sys.argv[2]] + sys.argv[4:]:
    LK[p] = L = look(p)
    R = C * L
    print(f"\n{os.path.basename(p)} at {H:g} px: mix-ups per 1,000 words {sum(R[x] for x in iu):.3f}; " + ", ".join(f"{V[i]}/{V[j]} {100 * R[i, j] / sum(R[x] for x in iu):.0f}% (look {100 * L[i, j]:.2f}%)" for i, j in sorted(iu, key=lambda x: -R[x])[:8]))
json.dump({"values": V, "cost_per_1000_words": C.round(4).tolist(), "word_pairs": N.tolist(), "look": {os.path.basename(p): l.tolist() for p, l in LK.items()}, "px": H},
          open(f"{HERE}/out/vowel_cost.json", "w"), indent=1)

# picture: cost (left) and risk with the first sign set (right); one blue ramp, light to dark
SS, CELL = 3, 78
img = Image.new("RGB", (1180 * SS, 660 * SS), "#ffffff")
dr = ImageDraw.Draw(img)
font = lambda s, b="": ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf", s * SS)
INK, SUB, LO, HI = "#1c1c1a", "#5f5e5a", np.array([235, 243, 253]), np.array([16, 66, 129])
txt = lambda x, y, s, f, fill=INK, a="mm": dr.text((x * SS, y * SS), s, fill=fill, font=f, anchor=a)
sg = json.load(open(sys.argv[2]))["vowels"]
R = C * LK[sys.argv[2]]
R = 100 * R / R[np.triu_indices(6, 1)].sum()


def marker(v, x, y, h=46):
    for l in sg.get({"-": "zero"}.get(v, v), []):
        p = [((x + a * h) * SS, (y + (b + .11) * h) * SS) for a, b in l]
        if len(l) > 2 and all(z == p[0] for z in p):
            r = (len(l) - 2) / 100 * h * SS
            dr.ellipse((p[0][0] - r, p[0][1] - r, p[0][0] + r, p[0][1] + r), fill=INK)
        else:
            dr.line(p, fill=INK, width=round(.115 * h * SS), joint="curve")


for k, (M, t1, t2, f) in enumerate(((C, "How costly: words misread per 1,000", "if the two markers looked the same (language only)", "{:.1f}"),
                                    (R, f"How risky: share of vowel mix-ups, %", f"cost x how alike the markers look at {H:g} px", "{:.0f}"))):
    x0, y0 = 75 + 580 * k, 150
    txt(x0 - 50, 28, t1, font(17, "-Bold"), a="lm"); txt(x0 - 50, 54, t2, font(12), SUB, "lm")
    for i, v in enumerate(V):
        lab = "none" if v == "-" else v
        txt(x0 + CELL * (i + .5), 90, lab, font(15, "-Bold")); marker(v, x0 + CELL * (i + .5), 124)
        txt(x0 - 28, y0 + CELL * (i + .5) + 14, lab, font(15, "-Bold")); marker(v, x0 - 28, y0 + CELL * (i + .5) - 12)
        for j in range(6):
            t = 0 if i == j else (M[i, j] / M.max()) ** .7
            box = ((x0 + CELL * j + 1) * SS, (y0 + CELL * i + 1) * SS, (x0 + CELL * (j + 1) - 1) * SS, (y0 + CELL * (i + 1) - 1) * SS)
            dr.rectangle(box, fill=(241, 240, 236) if i == j else tuple(int(z) for z in LO + (HI - LO) * t))
            if i != j:
                txt(x0 + CELL * (j + .5), y0 + CELL * (i + .5), f.format(M[i, j]), font(15), "#ffffff" if t > .55 else INK)
txt(25, 638, "none = the bar that marks a consonant without a vowel. a has no marker. The sentence around the word is not used, so real readers will do better.", font(12), SUB, "lm")
img.resize((1180 * 2, 660 * 2), Image.LANCZOS).save(sys.argv[1])
print("wrote", sys.argv[1])
