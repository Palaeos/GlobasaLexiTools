# Short English glosses of Globasa words for the translator's word alternatives (into
# Globasa, the ▾ menu shows each candidate with its gloss): web/dist/glosses.json,
# {word: gloss}, from word-list.csv (TranslationEng).
#
# The gloss is the one Word Viewer.py _get_gloss shows in the Translation Aide: the first
# ";"-part of TranslationEng without its PoS label ("n: swallow (_bird_), martin" ->
# "swallow (_bird_), martin"); here the _italic_ marks are dropped and it is cut at 60
# characters to keep the file small. Run by web/build.sh.
import json
import os
import re

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
WORD_LIST = os.path.join(os.path.dirname(HERE), "word-list.csv")
OUT = os.path.join(HERE, "dist", "glosses.json")
LABEL_RE = re.compile(r"^[a-z./ ]+:\s*")
MAX = 60

wl = pd.read_csv(WORD_LIST, usecols=["Word", "TranslationEng"], dtype=str, keep_default_na=False)
glosses = {}
for word, eng in wl.itertuples(index=False):
    word, eng = word.strip(), eng.strip()
    if not word or not eng:
        continue
    short = LABEL_RE.sub("", eng.split(";")[0].strip()).replace("_", "")
    if len(short) > MAX:
        short = short[:MAX].rsplit(" ", 1)[0].rstrip(",") + "…"
    glosses.setdefault(word, short)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(glosses, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
print(f"glosses.json: {len(glosses)} words, {os.path.getsize(OUT) / 1e3:.0f} kB")
