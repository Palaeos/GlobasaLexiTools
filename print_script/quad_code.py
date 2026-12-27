"""Letter stream of the quadrant frames (FRAME=quad: 20 strokes, FRAME=quads: 28 strokes + the rounding bit @), step 4 of the
2026-12-10 plan. Python reference (the labelled fallback; the Rust version in rust/globasa_fast is not written yet).

stream(frame, tiers) yields every sharp letter of a tier exactly once as a bitmask over quad_frame.PIECES, simplest first
by tier (1 full strokes only incl. steep strokes, 2 + half strokes without their other half, 3 + short diagonals), and
stream_rounded() the letters of tier 4 (sharp stroke sets with at least one qualifying corner and an allowed rounding;
the bit is the only difference to their sharp twin). A letter fills the box, is one connected piece (shared grid
points) and is valid upright and turned 180 degrees. Cliques are found by recursion over the compatibility masks.
Run directly (no argparse): prints the counts per tier and the time of a chunk of the reader.  Env: FRAME (quads default).
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import quad_frame as Q                                    # noqa: E402

NP = Q.NP
COMP = [0] * NP                                          # strokes that may stand with i (upright and turned 180)
for i in range(NP):
    for j in range(NP):
        if i != j and all(Q.pair_ok(Q.SYMP[s][i], Q.SYMP[s][j]) for s in Q.ORI_QUAD):
            COMP[i] |= 1 << j
STEEP_MASK = sum(1 << i for i in Q.STEEP)
QUAD_MASK = ((1 << NP) - 1) & ~STEEP_MASK
LINES = [[Q.IDX[n] for n in l] for l in (["[ad]", "[dg]"], ["[be]", "[eh]"], ["[cf]", "[fi]"], ["[ab]", "[bc]"], ["[de]", "[ef]"],
                                           ["[gh]", "[hi]"], ["[ae]", "[ei]"], ["[ce]", "[eg]"])]
LINE_MASK = [sum(1 << i for i in l) for l in LINES]
SM = [p["sm"] for p in Q.PIECES]
VM = [p["vm"] for p in Q.PIECES]
bits = lambda m: [i for i in range(NP) if m >> i & 1]


def tier_of(m):
    """Tier of a sharp letter: 3 with a short diagonal, 2 with a half stroke whose other half is missing, else 1."""
    if any(Q.PIECES[i]["cls"] == "sdiag" for i in bits(m)):
        return 3
    cov = 0
    for lm in LINE_MASK:
        if m & lm == lm:
            cov |= lm
    return 2 if m & ~cov & ~STEEP_MASK else 1


def cliques(universe):
    """Every non-empty stroke set inside `universe` (bitmask) valid in the two orientations, as bitmasks."""
    out = []

    def rec(m, cand, start):
        for i in range(start, NP):
            if cand >> i & 1:
                nm = m | 1 << i
                out.append(nm)
                rec(nm, cand & COMP[i], i + 1)
    rec(0, universe, 0)
    return out


def letters(universe):
    """Sharp letters: box-filling, connected cliques."""
    for m in cliques(universe):
        s = 0
        for i in bits(m):
            s |= SM[i]
        if s == 15 and Q.connected_grid(bits(m)):
            yield m


def stream(frame="quads", tiers=(1, 2, 3)):
    uni = QUAD_MASK if frame == "quad" else (1 << NP) - 1
    for m in letters(uni):
        if tier_of(m) in tiers:
            yield m


def stream_rounded(frame="quads"):
    uni = QUAD_MASK if frame == "quad" else (1 << NP) - 1
    for m in letters(uni):
        ids = bits(m)
        if Q.has_corner(ids) and Q.rounding_verdict(ids)["ok"]:
            yield m


if __name__ == "__main__":
    frame = os.environ.get("FRAME", "quads")
    t0 = time.time()
    cnt = {1: 0, 2: 0, 3: 0}
    n_round = 0
    pens = {}
    for m in letters(QUAD_MASK if frame == "quad" else (1 << NP) - 1):
        cnt[tier_of(m)] += 1
    print(frame, "sharp letters", sum(cnt.values()), "by tier", cnt, f"{time.time() - t0:.0f} s", flush=True)
