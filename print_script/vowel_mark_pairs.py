"""Vowel minimal pairs and Tejameskri v2 / alt vowel-mark layouts (user, 2026-12-08: "the vowel marker tweak should be
the minimum to avoid minimal pairs"). Lexicon: Doxo (freq_blend) + word list, letter names and Doxo-only proper names
excluded (as bit_budget.py). Two marks on the same side differ only by dot vs line (the minimal tweak): the split of
i e o u into sides should put that tweak on the vowel pairs with the least minimal-pair weight; same shape on
opposite sides is reported second. Run from the repo root: venv/bin/python print_script/vowel_mark_pairs.py
"""
import os, re, sys
from collections import Counter, defaultdict
import itertools
import pandas as pd
sys.path.insert(0, "print_script")
import freq_blend
ROOT = "."
BLEND = freq_blend.load()["weights"]
wl = pd.read_csv("word-list.csv", usecols=["Word", "TranslationEng"])
wordlist = {str(w).strip().lower() for w in wl["Word"]}
letter_names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
tmx = open("Doxo_passages.tmx", encoding="utf8").read()
raw = re.findall(r"[A-Za-z]+", re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S))))
names = {t.lower() for t in raw if t[0].isupper()} - {t for t in raw if t.islower()} - wordlist
lex = ({w for w in BLEND if w.isalpha()} | {w for w in wordlist if w.isalpha()}) - names - letter_names
p = {w: BLEND.get(w, 0.) for w in lex}
fl = min(v for v in p.values() if v > 0) / 10
p = {w: v or fl for w, v in p.items()}
V = "aeiou"
n, wt, ex = Counter(), Counter(), defaultdict(list)
for w in lex:
    for i, ch in enumerate(w):
        if ch in V:
            for b in V:
                if b > ch:
                    o = w[:i] + b + w[i + 1:]
                    if o in lex:
                        k = ch + b
                        n[k] += 1; wt[k] += min(p[w], p[o])
                        if len(ex[k]) < 6: ex[k].append(f"{w}/{o}")
for k in sorted(wt, key=lambda k: -wt[k]):
    print(f"{k[0]}/{k[1]}: {n[k]:4} pairs, weight {wt[k]:.2e}  {' '.join(ex[k])}")
W = lambda a, b: wt["".join(sorted(a + b))]
print("\nsplits of i e o u into two sides (marks on one side differ only by dot vs line):")
rows = []
for pair in (("ie", "ou"), ("io", "eu"), ("iu", "eo")):
    same = sum(W(*s) for s in pair)
    rows.append((same, pair))
for same, pair in sorted(rows):
    print(f"  sides {pair[0]} | {pair[1]}: same-side minimal-pair weight {same:.2e} (counts {n[''.join(sorted(pair[0]))]} + {n[''.join(sorted(pair[1]))]})")
print("\nshape pairs across sides (same shape, other side) for each split + shape choice:")
for pair in (("ie", "ou"), ("io", "eu"), ("iu", "eo")):
    for top_dot in pair[0]:
        top_line = pair[0].replace(top_dot, "")
        for bot_dot in pair[1]:
            bot_line = pair[1].replace(bot_dot, "")
            cross = W(top_dot, bot_dot) + W(top_line, bot_line)
            print(f"  {pair[0]}|{pair[1]} dots {top_dot},{bot_dot} lines {top_line},{bot_line}: same-shape-across weight {cross:.2e}")
