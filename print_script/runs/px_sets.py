"""Finalists of sign_search_px.py as sign sets for runs/sac2.sh (out/sign_set_NAME.json; medials as in v7m3). usage: px_sets.py"""
import json
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out")
found, base = json.load(open(f"{OUT}/sign_px.json"))["sets"], json.load(open(f"{OUT}/sign_set_v7m3.json"))
pick = {"p0": ("same kinds, other sizes, present heights", {}), "p1": ("same kinds, other sizes", {}),
        "p2": ("i and no vowel free", {"i": "dots0.10/0.15^^", "zero": "tick0.40x0.20_"}), "p3": ("same kinds, only i free", {"i": "slope0.10/0.12"}),
        "p4": ("i and no vowel free", {"i": "tick0.40x0.20_", "zero": "slope0.10/0.12"}), "p5": ("all free, e round", {"i": "dot0.18^", "u": "dash0.47^^"})}
fine = json.load(open(f"{OUT}/sign_px_fine.json"))["sets"]
found += [dict(f, run="fine: " + f["run"]) for f in fine]
pick |= {"f1": ("fine: same kinds, other sizes", {}), "f2": ("fine: same kinds, dots of i low", {}), "f3": ("fine: same kinds, moved .08 at most", {}),
         "f4": ("fine: same kinds, other sizes, present heights", {})}
for name, (run, want) in pick.items():
    f = next(s for s in found if s["run"] == run and all(s["signs"][v] == n for v, n in want.items()))
    lines = {v: [l if isinstance(l[0], list) else [l[:2]] * (round(l[2] * 100) + 2) for l in ls] for v, ls in f["lines"].items()}
    json.dump({"vowels": lines, "medials": base["medials"], "names": {**base["names"], **f["signs"]}}, open(f"{OUT}/sign_set_{name}.json", "w"))
    print(name, f["signs"], [round(e, 3) for e in f["errors"]])
