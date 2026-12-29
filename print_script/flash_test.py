"""Test page for real readers (user, 2026-12-28: "Build that test page"). Default (user: "A better test would
assess how long it takes to answer"): a large shape, then a small block between two neighbours; same or different? The answer time is the
result. Second, no time limit: three blocks stay on screen, one is asked
about, and the size falls until about 79% of the answers are right (user, of the flashes: "I do not think that I will be able to answer
accurately at all given speed"). Timed modes: three blocks flash at 9 or 11 px, a mask
covers them, and only then a cue says which of the three to report (user, 2026-12-28: "I may end up being somewhat selective with my
attention"); the reader picks what they saw from up to six blocks. Nobody has to know the script. Writes one self-contained HTML file.
Alternatives: vowels, medials, codas = every sign of the slot on the same letter; onsets and medial + coda stacks = the three the simulated
reader takes most for the target, and two others at random. The page also carries that reader's likeness, to compare people with it.
Usage: flash_test.py [out.html] [onset set tag]   (default out/flash_test.html _n50xyC1_c; signs as in runs/sac2.sh: SIGN_SET, SLOT_GAP ...)"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import scipy.stats

HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "out", "flash_test.html")
tag = sys.argv[2] if len(sys.argv) > 2 else "_n50xyC1_c"
sys.path.insert(0, HERE)
import human_reader as HR          # noqa: E402  (changes the cwd: absolute paths only below)

SIZES = (9, 11)                                    # letter heights, CSS px (DECISIONS: 9 main, 11 support)
Z = .7                                             # room above and below the letter, letter heights (dense_blocks.py)
ONSETS = "∅tsmdklnfbhprygjxcwvz"
VOWELS = {"a": (), "i": ("i",), "e": ("e",), "o": ("o",), "u": ("u",), "-": ("zero",)}

# the blocks, in groups; the alternatives of a block are the other blocks of its set
stim, spec = [], []


def add(group, choice, name, seq):
    stim.append({"g": group, "s": choice, "n": name})
    spec.append(seq)


for v, m in VOWELS.items():
    for c in ONSETS:
        if (c, v) != ("∅", "-"):
            add("onset", "o" + v, c.replace("∅", "") + v if c + v != "∅a" else "a", [("full", (c, m))])
for c in "tkpbsfgd":
    for m in ("", "r", "l", "y", "w"):
        add("medial", "m" + c, c + m + "a", [("full", (c, (m + "-",) if m else ()))])
for c in "tkpsnmbd":
    for f in ("", "n", "l", "r", "m", "s"):
        add("coda", "c" + c, c + "a" + f, [("full", (c, ()))] + ([("coda", "n_thin" if f == "n" else f)] if f else []))
for c in "spk":
    for m in "rlyw":
        for f in "nlrms":
            add("stack", "k" + c, c + m + "a" + f, [("full", (c, ("c:" + f, m + "-")))])

with tempfile.TemporaryDirectory() as tmp:
    extra, dump = os.path.join(tmp, "extra.json"), os.path.join(tmp, "dump.json")
    json.dump(spec, open(extra, "w"))
    subprocess.run([os.path.join(HERE, "runs", "sac2.sh"), tag, "_flash", "1"], check=True,
                   env=dict(os.environ, SHEET_DUMP=dump, SHEET_EXTRA=extra, BEARINGS=".06", SHEET_WORDS="5"))
    d = json.load(open(dump))
assert len(d["extra"]) == len(stim)

# how alike the simulated reader finds two blocks, both upright (its turned and mirrored comparisons belong to running text)
W = max(e["adv"] for e in d["extra"])
unit = [[[(x / W, (y + Z) / (1 + 2 * Z)) for x, y in l] for l in e["lines"]] for e in d["extra"]]
HR.Y_FRAC = 1 / (1 + 2 * Z)
like = {}
for h in SIZES:
    w_, h_ = W * h, (1 + 2 * Z) * h
    S = np.stack([HR.struct_desc(l, w_, h_, w_, h_) for l in unit]).reshape(len(stim), -1)
    like[h] = lambda i, j, S=S: float(scipy.stats.norm.cdf(-np.linalg.norm(S[i] - S[j]) / (2 * HR.HUMAN_NOISE)))

sets, same_letter = {}, {}
for i, s in enumerate(stim):
    sets.setdefault(s["s"], []).append(i)
    if s["g"] == "onset":                          # the vowel trials: same letter, another sign
        same_letter.setdefault(spec[i][0][1][0], []).append(i)
r3 = lambda ls: [[[round(x, 3), round(y, 3)] for x, y in l] for l in ls]
for i, (s, e) in enumerate(zip(stim, d["extra"])):
    s.update(l=r3(e["lines"]), w=round(e["adv"], 3), kl=[round(k, 3) for k in e["kern_l"]], kr=[round(k, 3) for k in e["kern_r"]],
             r={str(j): [round(like[h](i, j), 5) for h in SIZES] for j in sets[s["s"]] + (same_letter[spec[i][0][1][0]] if s["g"] == "onset" else []) if j != i})
near = [{"l": r3(g["lines"]), "w": round(g["adv"], 3), "n": g["n"]} for g in [g for g in d["glyphs"] if g["onset"]][:40]]
data = {"set": tag, "signs": os.path.basename(os.environ.get("SIGN_SET", "sign_set_h1.json")), "sizes": SIZES, "gap": round(d["gap"], 4),
        "stim": stim, "near": near, "nk": [[round(k, 3) for k in r] for r in d["near_kern"]]}
html = open(os.path.join(HERE, "flash_test_template.html"), encoding="utf8").read()
assert html.count("/*DATA*/null") == 1
open(out, "w", encoding="utf8").write(html.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":"))))
print(f"wrote {out}: {len(stim)} blocks, {os.path.getsize(out) / 1e3:.0f} kB")
