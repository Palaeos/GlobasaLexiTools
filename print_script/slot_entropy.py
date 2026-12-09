"""What each block slot must carry (user, 2026-12-09: "size each slot's code by what it must carry, not by the onset
scale"; vowels: "the vowels can be combined with any onset").

Block-grams of the lexicon (word list + freq_blend words, weights freq_blend + a floor, as bit_budget.py), blocks from
blockgram.word_elements. Slots of a block: onset O (∅ = empty), medial M (none r l y w), vowel V (a e i o u; a
half-block H = "zero", the virama), -n N (none / n), coda C (none l r m s: the reduced coda column), glide G (none y w).
For each slot, plug-in entropies in bits per block (the empty value is a symbol):
  H(X)                    unconditional
  H(X | block)            given the other slots of the same block
  H(X | block, neighbours) given the block, the previous block's vowel + coda and the next block's onset
  H(X | rest of word)     given everything else in the word (the lexicon decides; what the glyph itself must carry)
and for the vowel the onset share I(V; O) (should be ~0: any vowel follows any onset). Co-plausibility of two values
of a slot, C[a, b] = sum_ctx p(ctx) p(a | ctx) p(b | ctx) with ctx = the word with that slot masked: the pairs that
actually compete, and the pairs that never do (zero: shapes may coincide). Also the co-occurrence exclusions
(medial x onset, coda x vowel) that phonotactics enforce.
Writes out/slot_entropy.json.
"""
import json
import math
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import blockgram as B          # noqa: E402
import freq_blend              # noqa: E402

BLEND = freq_blend.load()["weights"]
PARSES = B.load_parses()
lex = {w for w in BLEND if w.isalpha()} | {w.strip().lower() for w in __import__("pandas").read_csv(
    os.path.join(ROOT, "word-list.csv"), usecols=["Word"])["Word"].dropna().astype(str) if w.strip().isalpha()}
floor = min(v for v in BLEND.values() if v > 0) / 10
SLOTS = "OMVNCG"
ALL_SLOTS = SLOTS + "K"     # K = coda slot with -n as a member (user, 2026-12-09); never two finals in a block


def blocks(w):
    try:
        els, _ = B.word_elements(w, PARSES)
    except Exception:
        return None
    out = []
    for e in els:
        if e[0] == "B":
            fin = e[4] or ""
            out.append({"O": e[1] or "∅", "M": e[2] or "-", "V": e[3], "N": "n" if fin == "n" else "-",
                        "C": fin if fin in ("l", "r", "m", "s") else "-", "G": fin if fin in ("y", "w") else "-",
                        "K": fin if fin in ("n", "l", "r", "m", "s") else "-"})
        elif e[0] == "H":
            out.append({"O": e[1], "M": "-", "V": "zero", "N": "-", "C": "-", "G": "-", "K": "-"})
    return out or None


words = {}
for w in lex:
    b = blocks(w)
    if b:
        words[w] = b
tot = sum(BLEND.get(w, 0.) + floor for w in words)
pw = {w: (BLEND.get(w, 0.) + floor) / tot for w in words}


def H(c):
    t = sum(c.values())
    return -sum(v / t * math.log2(v / t) for v in c.values() if v > 0) if t else 0.


def cond_H(pairs):
    """pairs: (ctx, value, weight) -> H(value | ctx) and the per-context counters."""
    by = defaultdict(Counter)
    for c, v, p in pairs:
        by[c][v] += p
    t = sum(sum(c.values()) for c in by.values())
    return sum(sum(c.values()) / t * H(c) for c in by.values()), by


res = {"finals_per_block_max": 1, "blocks_per_word": sum(pw[w] * len(b) for w, b in words.items()), "slots": {}}
for s in ALL_SLOTS:
    oth = "OMVG" if s == "K" else "".join(x for x in SLOTS if x != s)     # K replaces N + C in its context
    un, blk, nb, word = [], [], [], []
    for w, bl in words.items():
        for k, b in enumerate(bl):
            v = b[s]
            p = pw[w]
            rest = tuple(b[x] for x in oth)
            prv = (bl[k - 1]["V"], bl[k - 1]["K"]) if k else ("#",)
            nxt = bl[k + 1]["O"] if k + 1 < len(bl) else "#"
            masked = tuple(tuple(sorted(x.items())) if i != k else rest for i, x in enumerate(bl)) + (
                k == len(bl) - 1,)
            un.append(((), v, p))
            blk.append((rest, v, p))
            nb.append((rest + prv + (nxt,), v, p))
            word.append((masked, v, p))
    h0, _ = cond_H(un)
    h1, _ = cond_H(blk)
    h2, _ = cond_H(nb)
    h3, byw = cond_H(word)
    vals = sorted({v for _, v, _ in un})
    C = defaultdict(float)
    for c in byw.values():
        t = sum(c.values())
        for a in c:
            for b in c:
                if a < b:
                    C[(a, b)] += c[a] * c[b] / t
    zc = sum(C.values()) or 1.
    pairs = sorted(((v / zc, f"{a}/{b}") for (a, b), v in C.items()), reverse=True)
    never = [f"{a}/{b}" for i, a in enumerate(vals) for b in vals[i + 1:] if C.get((a, b), 0.) == 0.]
    r = {"values": vals, "H": h0, "H|block": h1, "H|block,neighbours": h2, "H|rest_of_word": h3,
         "coplausible_pairs": [[n, round(v, 4)] for v, n in pairs[:12]], "never_compete": never}
    if s == "V":
        oc = [((b["O"],), b["V"], pw[w]) for w, bl in words.items() for b in bl]
        r["H|onset"] = cond_H(oc)[0]
        r["onset_share_I(V;O)"] = h0 - r["H|onset"]
    if s == "C":                                   # codas: the share the onset + vowel of the block carry
        oc = [((b["O"], b["V"]), b["C"], pw[w]) for w, bl in words.items() for b in bl]
        r["H|onset,vowel"] = cond_H(oc)[0]
        r["onset_vowel_share_I(C;O,V)"] = h0 - r["H|onset,vowel"]
    res["slots"][s] = r
    print(f"{s}: {len(vals)} values; H {h0:.3f}, |block {h1:.3f}, |block+neighbours {h2:.3f}, |rest of word {h3:.3f}"
          + (f"; I(V;O) {r['onset_share_I(V;O)']:.3f}" if s == "V" else "")
          + (f"; I(C;O,V) {r['onset_vowel_share_I(C;O,V)']:.3f}" if s == "C" else "")
          + f"; top competing {', '.join(n for _, n in pairs[:6])}; never compete {len(never)} of "
            f"{len(vals) * (len(vals) - 1) // 2} pairs", flush=True)
# -m / -n in the merged coda slot, word-final vs word-internal (user rule: word-final m/n is a never pair; no
# word may rely on it): co-plausibility given the rest of the word, and the words that rely on it internally
mn = {"final": [0., 0.], "internal": [0., 0.]}      # [C(m, n) mass, slot mass]
rely = {"final": [], "internal": []}
for w, bl in words.items():
    for k, b in enumerate(bl):
        if b["K"] not in ("m", "n"):
            continue
        pos = "final" if k == len(bl) - 1 else "internal"
        sw = "n" if b["K"] == "m" else "m"
        # the other word: same blocks with the final swapped, if it is in the lexicon
        key = tuple(tuple(sorted(x.items())) if i != k else tuple(sorted({**x, "K": sw, "N": "n" if sw == "n" else "-",
                                                                    "C": "m" if sw == "m" else "-"}.items()))
                    for i, x in enumerate(bl))
        mn[pos][1] += pw[w]
        rely[pos].append((key, w))
bykey = {tuple(tuple(sorted(x.items())) for x in bl): w for w, bl in words.items()}
for pos in mn:
    hits = sorted({tuple(sorted((w, bykey[key]))) for key, w in rely[pos] if key in bykey})
    mass = sum(min(pw[a], pw[b]) for a, b in hits)
    mn[pos] = {"m_n_slot_mass": mn[pos][1], "pairs_relying": len(hits), "examples": hits[:20],
               "coplausibility_C_mn": sum(2 * pw[a] * pw[b] / (pw[a] + pw[b]) for a, b in hits)}
    print(f"-m/-n {pos}: {len(hits)} word pairs rely on it ({', '.join('/'.join(h) for h in hits[:10])}); "
          f"C(m,n) {mn[pos]['coplausibility_C_mn']:.2e} of slot mass {mn[pos]['m_n_slot_mass']:.3f}", flush=True)
res["m_n_contrast"] = mn
# phonotactic exclusions: medial x onset, coda x vowel never seen together
co = defaultdict(Counter)
for w, bl in words.items():
    for b in bl:
        co[("M|O", b["O"])][b["M"]] += 1
        co[("C|V", b["V"])][b["C"]] += 1
res["exclusions"] = {
    "medial_after_onset": {o: sorted(set(res["slots"]["M"]["values"]) - set(c)) for (k, o), c in co.items()
                           if k == "M|O"},
    "coda_after_vowel": {v: sorted(set(res["slots"]["C"]["values"]) - set(c)) for (k, v), c in co.items()
                         if k == "C|V"}}
print("medials never after onset:", {o: x for o, x in res["exclusions"]["medial_after_onset"].items() if x})
print("codas never after vowel:", {o: x for o, x in res["exclusions"]["coda_after_vowel"].items() if x})
json.dump(res, open(os.path.join(HERE, "out", "slot_entropy.json"), "w", encoding="utf8"), indent=1,
          ensure_ascii=False)
print("wrote out/slot_entropy.json")
