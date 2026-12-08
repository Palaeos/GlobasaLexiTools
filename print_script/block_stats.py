# Corpus statistics for the Globasa print script under the block grammar (print_script/blockgram.py).
# Sources: Doxo_passages.tmx (all Globasa running text, sources weighted evenly, Pilpil ji Karote as
# one, as in shorthand_word_stats.py) blended with an Esperanto-based estimate to make up for the small corpus
# (freq_blend.py: Tekstaro ranks through TranslationEpo, share chosen by leave-one-source-out prediction), and
# word-list.csv (every lowercase entry once).
# Per slot: symbol rates (occurrences per block of text) and the misreading cost FL(x, y): the share of
# word mass that would become another real word if x and y looked alike in that slot (token text and
# lexicon mixed 50/50, like ERR_LEXICON_SHARE in shorthand_optimizer.py).
# Writes print_script/out/block_stats.json and prints a summary.
import collections
import csv
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blockgram as B

OUT = os.path.join(B.ROOT, "print_script", "out")
LEXICON_SHARE = .5
SLOTS = ("onset", "medial", "vowel", "final", "half")
TU_RE = re.compile(r"<tu\b.*?</tu>", re.S)
CTX_RE = re.compile(r'x-context">(.*?)<')
SEG_RE = re.compile(r'xml:lang="glb">\s*<seg>(.*?)</seg>', re.S)
TAG_RE = re.compile(r"<[^>]+>")

parses = B.load_parses()

# ---- running text, sources weighted evenly ----
with open(os.path.join(B.ROOT, "Doxo_passages.tmx"), encoding="utf8") as fh:
    tmx = fh.read()
words_by_source = collections.defaultdict(list)
for tu in TU_RE.findall(tmx):
    seg = SEG_RE.search(tu)
    if seg:
        ctx = CTX_RE.search(tu)
        source = ctx[1] if ctx else "?"
        words_by_source["Pilpil" if source.startswith("Pilpil") else source] += \
            B.WORD_RE.findall(TAG_RE.sub(" ", seg[1]).lower())
del tmx
doxo_tokens = collections.Counter()
for ws in words_by_source.values():
    for w in ws:
        doxo_tokens[w] += 1 / len(ws)
# running-text weights: Doxo blended with the Esperanto (Tekstaro) estimate, mixing share chosen by
# leave-one-source-out prediction (freq_blend.py), to make up for the small size of Doxo
import freq_blend
BLEND = freq_blend.load()
tokens = collections.Counter(BLEND["weights"])

with open(os.path.join(B.ROOT, "word-list.csv"), encoding="utf-8") as fh:
    lexicon = collections.Counter(r["Word"] for r in csv.DictReader(fh)
                                  if r["Word"].isalpha() and r["Word"].islower())
known = set(lexicon)

# ---- elements, slot rates, boundary rates ----
elements = {w: B.word_elements(w, parses)[0] for w in set(tokens) | set(lexicon)}
rates = {s: collections.Counter() for s in SLOTS}
boundaries = collections.Counter()
blocks_total = 0.
block_types = collections.Counter()
unparsed_mass = sum(m for w, m in tokens.items() if not all(p in known for p in w.split("-")))
for w, mass in tokens.items():
    for e in elements[w]:
        if e[0] == "B":
            blocks_total += mass
            block_types["".join(e[1:])] += mass
            for slot, sym in zip(SLOTS, e[1:]):
                rates[slot][sym or "∅"] += mass
        elif e[0] == "H":
            blocks_total += mass        # a half block takes a position in the line too
            rates["half"][e[1]] += mass
        else:
            boundaries[e[1]] += mass
for c in rates.values():
    for k in c:
        c[k] /= blocks_total


# ---- misreading cost per slot ----
def functional_load(weights, slot_index, half=False):
    """{(x, y): share of mass misread if x and y looked alike in the slot}"""
    groups = collections.defaultdict(collections.Counter)
    total = sum(weights.values())
    for w, mass in weights.items():
        els = elements[w]
        for i, e in enumerate(els):
            if half and e[0] == "H":
                groups[(els[:i], els[i + 1:])][e[1]] += mass
            elif not half and e[0] == "B":
                key = (els[:i], e[:slot_index] + e[slot_index + 1:], els[i + 1:])
                groups[key][e[slot_index] or "∅"] += mass
    fl = collections.Counter()
    for c in groups.values():
        if len(c) > 1:
            items = sorted(c.items())
            for a in range(len(items)):
                for b in range(a + 1, len(items)):
                    fl[(items[a][0], items[b][0])] += min(items[a][1], items[b][1])
    return {k: 100 * v / total for k, v in fl.items()}


lex_weights = {w: 1. for w in lexicon}
fl = {}
for n, slot in enumerate(SLOTS):
    half = slot == "half"
    t = functional_load(tokens, n + 1, half)
    lx = functional_load(lex_weights, n + 1, half)
    fl[slot] = {f"{a} {b}": (1 - LEXICON_SHARE) * t.get((a, b), 0) + LEXICON_SHARE * lx.get((a, b), 0)
                for a, b in set(t) | set(lx)}


def entropy(c):
    t = sum(c.values())
    return -sum(v / t * math.log2(v / t) for v in c.values() if v)


stats = {
    "sources": f"Doxo_passages.tmx, {len(words_by_source)} sources weighted evenly, blended with the Esperanto "
               f"(Tekstaro) estimate at share {BLEND['lambda']} (freq_blend.py); word-list.csv "
               f"{len(lexicon)} lowercase entries; misreading = {1 - LEXICON_SHARE:.0%} text + "
               f"{LEXICON_SHARE:.0%} lexicon",
    "rates_per_block": {s: dict(rates[s].most_common()) for s in SLOTS},
    "misreading_pct": fl,
    "boundaries_per_token": {k: v / sum(tokens.values()) for k, v in boundaries.items()},
    "elements_per_token": blocks_total / sum(tokens.values()),
    "letters_per_token": sum(len(w) * m for w, m in tokens.items()) / sum(tokens.values()),
    "top_blocks": [b for b, _ in block_types.most_common(200)],
    "unparsed_token_share": unparsed_mass / sum(tokens.values()),
}
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "block_stats.json"), "w", encoding="utf8") as fh:
    json.dump(stats, fh, ensure_ascii=False, indent=1)

print(stats["sources"])
print(f"elements/token {stats['elements_per_token']:.2f}, letters/token {stats['letters_per_token']:.2f}")
print("(fallback: not in word list, written as one root) token share "
      f"{stats['unparsed_token_share']:.1%}")
print("boundaries per token:", {k: round(v, 3) for k, v in stats["boundaries_per_token"].items()})
for s in SLOTS:
    c = rates[s]
    top = " ".join(f"{k}{100 * v:.1f}" for k, v in c.most_common(12))
    worst = sorted(fl[s].items(), key=lambda kv: -kv[1])[:6]
    print(f"{s:6} H={entropy(c):.2f} bits  {top}\n       worst pairs: "
          + ", ".join(f"{k} {v:.2f}" for k, v in worst))
