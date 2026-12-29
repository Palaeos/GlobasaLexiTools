"""The two tie-breakers of the onset letters: awkwardness (letter_beauty, at the drawn width) and distance from the ancestral forms
(phoenician.py), per set, averaged half by frequency and half over the letters as in code_assign.py (AES_W, ANC_W).
usage: [NARROW=.375] tiebreak.py BASE.json SET.json ...   (code_assign results); letters changed against BASE are listed one by one."""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import letter_beauty as LB                     # noqa: E402
import phoenician as PH                        # noqa: E402

NARROW = float(os.environ.get("NARROW", .375))
sets = {os.path.basename(p)[12:-5]: json.load(open(p, encoding="utf8"))["results"][0]["letters"] for p in sys.argv[1:]}
base = next(iter(sets))
LET = list(sets[base])
_st = json.load(open(f"{HERE}/out/abugida_stats.json", encoding="utf8"))["text"]["onset_all"]["share_pct"]   # as code_assign.py
FREQ = {l: _st.get(l, 0.) for l in LET}
codes = sorted({c for s in sets.values() for c in s.values()})
D, NM = PH.distance(codes, LET)
des = lambda l, c: float(D[LET.index(l), codes.index(c)])
near = lambda l, c: NM[l][codes.index(c)] if l in NM else "-"
awk = {c: LB.of_code(c, .75, NARROW)[0] for c in codes}
w = {l: (FREQ[l] / sum(FREQ.values()) + 1 / len(LET)) / 2 for l in LET}
for t, s in sets.items():
    print(f"\n{t}: awkwardness {sum(w[l] * awk[s[l]] for l in LET):.2f}, ancestral distance {sum(w[l] * des(l, s[l]) for l in LET):.2f}, "
          f"narrow {sum(c.endswith('~') for c in s.values())}: {' '.join(l for l in LET if s[l].endswith('~'))}")
    for l in LET:
        if t == base or s[l] != sets[base][l]:
            print(f"  {l} {s[l]:42s} awkward {awk[s[l]]:.2f}  ancestry {des(l, s[l]):.2f} ({near(l, s[l])})"
                  + ("" if t == base else f"   was {awk[sets[base][l]]:.2f} / {des(l, sets[base][l]):.2f}"))
