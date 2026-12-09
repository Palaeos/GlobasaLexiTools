"""Vowel mark cells (user 2026-12-09: the absence of the line is an extra bit). Cells = {line, no line} x {left, right}:
TL tick-L (line+tick left), TR tick-R, DL dot-L, DR dot-R. Pairs of vowels that compete most in context (words that differ
only in one vowel, freq_blend weights) should differ in BOTH bits (the diagonals TL-DR, TR-DL). Scores all 24 assignments of
cells to i e o u and prints them by cost sum_pairs w x (2 - bits apart); writes out/vowel_cells.json."""
import itertools
import json
import os
import sys
from collections import defaultdict

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import freq_blend  # noqa: E402

ROOT = os.path.dirname(HERE)
weights = freq_blend.load()["weights"]
wl = pd.read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
words = {w.strip().lower() for w in wl["Word"].dropna().astype(str) if w.strip().isalpha()} - names
V = "aeiou"
W = defaultdict(float)
for w in words:
    for i, ch in enumerate(w):
        if ch in V:
            for v in V:
                if v > ch:
                    o = w[:i] + v + w[i + 1:]
                    if o in words:
                        W[(ch, v)] += weights.get(w, 0.) + weights.get(o, 0.) + 2e-5
tot = sum(W.values())
CELLS = {"TL": (1, 0), "TR": (1, 1), "DL": (0, 0), "DR": (0, 1)}
rows = []
for perm in itertools.permutations(CELLS, 4):
    asg = dict(zip("ieou", perm))
    cost = sum(w * (2 - sum(a != b for a, b in zip(CELLS[asg[x]], CELLS[asg[y]]))) for (x, y), w in W.items()
               if x in asg and y in asg) / tot
    rows.append((cost, asg))
rows.sort(key=lambda r: r[0])
print("vowel pair weights (share): " + ", ".join(f"{a}/{b} {w / tot:.3f}" for (a, b), w in sorted(W.items(), key=lambda x: -x[1])))
for c, a in rows[:8]:
    print(f"cost {c:.3f} {a}")
print(f"worst {rows[-1][0]:.3f} {rows[-1][1]}")
json.dump({"weights": {f"{a}/{b}": w / tot for (a, b), w in W.items()}, "ranked": [[c, a] for c, a in rows]},
          open(os.path.join(HERE, "out", "vowel_cells.json"), "w"))
