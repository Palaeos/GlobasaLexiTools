"""Can the punctuation marks of script_sheet.py be taken for letters, codas or each other? Reader misreads (human_reader, rongorongo turns
included) at small sizes, every glyph at its place on the line. usage: punct_check.py sheet_dump.json"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import human_reader as HR
src = open(os.path.join(HERE, "script_sheet.py")).read()
ns = {"math": math}
exec(src[src.index("def _dot("):src.index("LATIN = ")], ns)                     # the marks as drawn
d = json.load(open(sys.argv[1]))
G = {}
for g in d["glyphs"]:
    if g["n"] >= 5:
        G[("-" if g["onset"] is None else "") + (g["onset"] or "") + "".join(m if len(m) < 3 else "(" + m + ")" for m in g["marks"])] = (g["lines"], g["adv"])
P = {k: (v[0], v[1]) for k, v in ns["PUNCT"].items() if k in ".,:;!?\u2026()\u2014-\"'"}
names, items = list(G) + ["PUNCT " + k for k in P], list(G.values()) + list(P.values())
z = .7
W = max(a for _, a in items)
box = [[[(x / W, (y + z) / (1 + 2 * z)) for x, y in l] for l in ls] for ls, _ in items]
HR.Y_FRAC = 1 / (1 + 2 * z)
for h in (9, 11):
    M = HR.confusion(box, [(W * h, (1 + 2 * z) * h)] * len(box), W * h, (1 + 2 * z) * h)
    np.fill_diagonal(M, 0)
    nl = len(G)
    base = np.sort(M[:nl, :nl].max(1))
    print(f"{h}px: worst misread of a block by another block: median {np.median(base):.3f}, 90% {np.quantile(base, .9):.3f}")
    for i in range(nl, len(names)):
        m = np.maximum(M[i], M[:, i])
        a, b = np.argsort(-m[:nl])[:2], nl + np.argsort(-m[nl:])[:2]
        print(f"   {names[i]:9s} blocks: " + ", ".join(f"{names[j]} {m[j]:.3f}" for j in a) + "   marks: " + ", ".join(f"{names[j][6:]} {m[j]:.3f}" for j in b))
