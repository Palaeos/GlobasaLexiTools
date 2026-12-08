# Word frequencies for the print-script statistics that compensate for the small size of the Doxo corpus.
# Doxo running text (Doxo_passages.tmx, 24 sources weighted evenly, as in block_stats.py) is blended with an
# estimate from Esperanto: the Tekstaro rank list ("EO 15000 Tekstaro filtered with ESPDIC.txt", lemmas in rank
# order) weighted 1 / (rank + 2.7) as in TekstaroFrequencyGuesser.py, mapped to Globasa through the word list's
# TranslationEpo glosses. An Esperanto word with several Globasa equivalents shares its weight equally among them
# (the older guesser gave each the full weight). Mixing p = (1 - lam) p_doxo + lam q_epo (Jelinek-Mercer), with
# lam chosen by leave-one-source-out log-likelihood over the Doxo sources: each source is predicted from the
# others, so the Esperanto share is as large as it helps predict unseen Globasa text, and no larger.
# A third component, q_tri, extrapolates from English-Spanish-Esperanto sentence triples (freq_triplets.py,
# Tatoeba): p = a p_doxo + b q_epo + c q_tri, the three weights chosen on a grid by the same leave-one-source-out
# test.
# Use: import freq_blend; weights = freq_blend.load()["weights"]  (word -> probability, sums to 1).
# Writes print_script/out/freq_blend.json (weights, chosen lam, held-out perplexities, coverage).
import collections
import csv
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out", "freq_blend.json")
TEKSTARO = os.path.join(ROOT, "EO 15000 Tekstaro filtered with ESPDIC.txt")
LAMBDAS = [0, .02, .05, .1, .15, .2, .3, .4, .5, .6, .8]
GRID = [i / 20 for i in range(21)]               # 0.05 steps for the three-way mixture
FLOOR = 1e-8                                    # probability of a word neither source knows (names, typos)
WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*")
TU_RE = re.compile(r"<tu\b.*?</tu>", re.S)
CTX_RE = re.compile(r'x-context">(.*?)<')
SEG_RE = re.compile(r'xml:lang="glb">\s*<seg>(.*?)</seg>', re.S)
TAG_RE = re.compile(r"<[^>]+>")


def doxo_sources():
    """{source: [tokens]} with Pilpil episodes as one source (as block_stats.py)."""
    with open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8") as fh:
        tmx = fh.read()
    by = collections.defaultdict(list)
    for tu in TU_RE.findall(tmx):
        seg = SEG_RE.search(tu)
        if seg:
            ctx = CTX_RE.search(tu)
            src = ctx[1] if ctx else "?"
            by["Pilpil" if src.startswith("Pilpil") else src] += WORD_RE.findall(TAG_RE.sub(" ", seg[1]).lower())
    return by


def evenly(sources):
    """Token distribution with every source weighted equally."""
    p = collections.Counter()
    for toks in sources.values():
        for t in toks:
            p[t] += 1 / len(toks) / len(sources)
    return p


def esperanto_estimate():
    """Globasa word -> probability estimated from Tekstaro ranks through TranslationEpo glosses."""
    epo2glb = collections.defaultdict(set)
    with open(os.path.join(ROOT, "word-list.csv"), encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            w = row["Word"]
            if not (w.isalpha() and w.islower()):
                continue
            for part in (row["TranslationEpo"] or "").split(";"):
                part = re.sub(r"\(_.*?_\)", "", part.split(":", 1)[-1])
                for g in part.split(","):
                    g = g.strip()
                    if g and " " not in g:
                        epo2glb[g].add(w)
    q = collections.Counter()
    mapped = 0
    with open(TEKSTARO, encoding="utf8") as fh:
        for rank, line in enumerate(fh):
            e = line.strip()
            if e in epo2glb:
                mapped += 1
                share = 1 / (rank + 2.7) / len(epo2glb[e])
                for w in epo2glb[e]:
                    q[w] += share
    tot = sum(q.values())
    return {w: v / tot for w, v in q.items()}, mapped


def heldout_loglik(sources, q, lam):
    """Mean log2-probability per token of each source predicted from the other sources (sources equal)."""
    total = 0.
    for held, toks in sources.items():
        rest = {s: t for s, t in sources.items() if s != held}
        p = evenly(rest)
        ll = sum(math.log2(max((1 - lam) * p.get(t, 0) + lam * q.get(t, 0), FLOOR)) for t in toks)
        total += ll / len(toks)
    return total / len(sources)


def heldout_mix(sources, q, r):
    """Leave-one-source-out mean log2-probability for every (b, c) on GRID with a = 1 - b - c >= 0."""
    import numpy as np
    per_source = []
    for held, toks in sources.items():
        p = evenly({s: t for s, t in sources.items() if s != held})
        arr = np.array([[p.get(t, 0), q.get(t, 0), r.get(t, 0)] for t in toks])
        per_source.append(arr)
    scores = {}
    for b in GRID:
        for c in GRID:
            a = 1 - b - c
            if a < -1e-9:
                continue
            w = np.array([max(a, 0), b, c])
            scores[(round(max(a, 0), 2), b, c)] = float(np.mean(
                [np.log2(np.maximum(arr @ w, FLOOR)).mean() for arr in per_source]))
    return scores


def build():
    import freq_triplets
    sources = doxo_sources()
    q, mapped = esperanto_estimate()
    tri = freq_triplets.load()
    r = tri["weights"]
    scores = {lam: heldout_loglik(sources, q, lam) for lam in LAMBDAS}      # Doxo + Esperanto only, for reference
    mix = heldout_mix(sources, q, r)
    a, b, c = max(mix, key=mix.get)
    lam = b + c
    p = evenly(sources)
    words = set(p) | set(q) | set(r)
    weights = {w: a * p.get(w, 0) + b * q.get(w, 0) + c * r.get(w, 0) for w in words}
    tot = sum(weights.values())
    weights = {w: v / tot for w, v in weights.items() if v > 0}
    best2 = max(scores, key=scores.get)
    result = {"lambda": lam, "mixture": {"doxo": a, "esperanto": b, "triplets": c},
              "heldout_perplexity_mixture": round(2 ** -mix[(a, b, c)], 1),
              "heldout_perplexity_doxo_esperanto_best": round(2 ** -scores[best2], 1),
              "heldout_perplexity_doxo_triplets_best": round(2 ** -max(v for (a_, b_, c_), v in mix.items() if b_ == 0), 1),
              "triplets": {k: tri[k] for k in ("triples", "full_triangles", "globasa_words", "tokens_counted")},
              "heldout_perplexity": {str(k): round(2 ** -v, 1) for k, v in scores.items()},
              "doxo_tokens": sum(len(t) for t in sources.values()), "doxo_types": len(p),
              "doxo_sources": len(sources), "esperanto_lemmas_mapped": mapped, "globasa_words_from_esperanto": len(q),
              "blend_types": len(weights), "weights": weights}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf8") as fh:
        json.dump(result, fh, ensure_ascii=False)
    return result


def load():
    """Cached blend; rebuilt when an input is newer than the cache."""
    inputs = [os.path.join(ROOT, "Doxo_passages.tmx"), os.path.join(ROOT, "word-list.csv"), TEKSTARO, __file__,
              os.path.join(HERE, "freq_triplets.py"), os.path.join(HERE, "out", "freq_triplets.json")]
    if os.path.exists(OUT) and all(os.path.getmtime(OUT) >= os.path.getmtime(f) for f in inputs):
        with open(OUT, encoding="utf8") as fh:
            return json.load(fh)
    return build()


if __name__ == "__main__":
    r = build()
    print(f"mixture {r['mixture']}  held-out perplexity {r['heldout_perplexity_mixture']} (Doxo + Esperanto best "
          f"{r['heldout_perplexity_doxo_esperanto_best']}, Doxo + triplets best {r['heldout_perplexity_doxo_triplets_best']}, "
          f"Doxo alone {r['heldout_perplexity']['0']})")
    print(f"Doxo {r['doxo_tokens']} tokens / {r['doxo_types']} types in {r['doxo_sources']} sources; "
          f"Esperanto lemmas mapped {r['esperanto_lemmas_mapped']} -> {r['globasa_words_from_esperanto']} Globasa words; "
          f"blend {r['blend_types']} types")
