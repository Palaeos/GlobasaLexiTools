# Globasa word frequencies extrapolated from English-Spanish-Esperanto sentence triples (Tatoeba, CC BY 2.0 FR).
# Every Esperanto sentence linked to both an English and a Spanish translation is one triple (full triangles,
# where the English and Spanish are also linked, preferred). The three sides are lemmatised with the monolingual
# Apertium analysers in GlobasaTranslation/ (all lemma readings kept). Each Esperanto word token goes to the
# Globasa entries whose TranslationEpo gloss contains one of its lemmas; when several entries compete, the
# English and Spanish sides decide: an entry scores one point if one of its TranslationEng glosses occurs in the
# English sentence and one if one of its TranslationSpa glosses occurs in the Spanish sentence, and the token is
# shared among the best-scoring entries (evenly when none agrees). Grammar that Esperanto marks by endings
# (Globasa le, na, ...) gets no count here; freq_blend.py mixes this estimate with Doxo, which has it.
# Data: /media/paleos/Warehouse2/Language/Claude/tatoeba (per-language exports of 2026-12-06).
# Writes print_script/out/freq_triplets.json: {"weights": word -> probability, diagnostics}.
import bz2
import collections
import csv
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out", "freq_triplets.json")
TATOEBA = "/media/paleos/Warehouse2/Language/Claude/tatoeba"
ANALYSER = {lang: os.path.join(ROOT, "GlobasaTranslation", f"apertium-{lang}", f"{lang}.automorf.bin")
            for lang in ("eng", "spa", "epo")}
UNIT_RE = re.compile(r"\^([^$]*)\$")
NOTE_RE = re.compile(r"\(_.*?_\)|\(.*?\)")


def links(name):
    m = collections.defaultdict(list)
    with bz2.open(os.path.join(TATOEBA, name), "rt", encoding="utf8") as fh:
        for line in fh:
            a, b = line.rstrip("\n").split("\t")[:2]
            m[a].append(b)
    return m


def sentences(lang, ids):
    out = {}
    with bz2.open(os.path.join(TATOEBA, f"{lang}_sentences.tsv.bz2"), "rt", encoding="utf8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if p[0] in ids:
                out[p[0]] = p[2]
    return out


def triples():
    """[(epo_id, eng_id, spa_id)]: one triple per Esperanto sentence, a full triangle when there is one."""
    eo_en, eo_es, en_es = links("epo-eng_links.tsv.bz2"), links("epo-spa_links.tsv.bz2"), links("eng-spa_links.tsv.bz2")
    out, triangles = [], 0
    for e in eo_en:
        if e not in eo_es:
            continue
        pair = next(((a, b) for a in eo_en[e] for b in eo_es[e] if b in set(en_es.get(a, ()))), None)
        if pair:
            triangles += 1
        else:
            pair = (eo_en[e][0], eo_es[e][0])
        out.append((e, *pair))
    return out, triangles


def lemmatise(lang, texts):
    """Per sentence: list of tokens, each a set of lowercase lemma readings (surface form when unknown)."""
    esc = [re.sub(r"([\[\]^$/\\@<>{}])", r"\\\1", t.replace("\n", " ")) for t in texts]
    res = subprocess.run(["lt-proc", ANALYSER[lang]], input="\n".join(esc) + "\n", capture_output=True,
                         text=True, check=True).stdout
    lines = res.split("\n")
    out = []
    for line in lines[:len(texts)]:
        toks = []
        for unit in UNIT_RE.findall(line):
            parts = unit.split("/")
            readings = parts[1:]
            # the surface form always counts too: the analysers lemmatise personal pronouns to a placeholder
            # ("prpers"), so Esperanto vi, ni, lin or English you, we would otherwise never meet their glosses
            lem = {parts[0].lower()}
            if readings and not readings[0].startswith("*"):
                lem |= {r.split("<", 1)[0].lower() for r in readings} - {"prpers"}
            if any(ch.isalpha() for ch in parts[0]):
                toks.append(lem)
        out.append(toks)
    if len(out) != len(texts):
        raise RuntimeError(f"{lang}: analyser returned {len(out)} lines for {len(texts)} sentences")
    return out


def glosses(field):
    """Single-word glosses of one translation field ('pos: a, b (_note_); pos: c')."""
    out = set()
    for part in (field or "").split(";"):
        part = NOTE_RE.sub("", part.split(":", 1)[-1])
        for g in part.split(","):
            g = g.strip().lower()
            if g and " " not in g and g.isalpha():
                out.add(g)
    return out


def build():
    entries = {}
    with open(os.path.join(ROOT, "word-list.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            w = r["Word"]
            if w.isalpha() and w.islower():
                entries[w] = (glosses(r["TranslationEng"]), glosses(r["TranslationSpa"]), glosses(r["TranslationEpo"]))
    epo2glb = collections.defaultdict(set)
    for w, (_, _, epo) in entries.items():
        for g in epo:
            epo2glb[g].add(w)
    trip, triangles = triples()
    ids = {lang: {t[k] for t in trip} for k, lang in enumerate(("epo", "eng", "spa"))}
    text = {lang: sentences(lang, ids[lang]) for lang in ids}
    trip = [t for t in trip if t[0] in text["epo"] and t[1] in text["eng"] and t[2] in text["spa"]]
    lem = {lang: lemmatise(lang, [text[lang][t[k]] for t in trip]) for k, lang in enumerate(("epo", "eng", "spa"))}
    counts = collections.Counter()
    stats = collections.Counter()
    for i in range(len(trip)):
        eng_l = set().union(*lem["eng"][i]) if lem["eng"][i] else set()
        spa_l = set().union(*lem["spa"][i]) if lem["spa"][i] else set()
        for tok in lem["epo"][i]:
            stats["epo_tokens"] += 1
            cands = set().union(*(epo2glb.get(l, set()) for l in tok))
            if not cands:
                stats["no_globasa_entry"] += 1
                continue
            score = {g: (bool(entries[g][0] & eng_l)) + (bool(entries[g][1] & spa_l)) for g in cands}
            best = max(score.values())
            win = [g for g in cands if score[g] == best]
            stats[f"agreement_{best}"] += 1
            if len(cands) > 1:
                stats["ambiguous"] += 1
                stats["ambiguous_resolved_to_one" if len(win) == 1 else "ambiguous_tied"] += 1
            for g in win:
                counts[g] += 1 / len(win)
    tot = sum(counts.values())
    result = {"triples": len(trip), "full_triangles": triangles, "globasa_words": len(counts),
              "tokens_counted": round(tot), "diagnostics": dict(stats),
              "weights": {w: v / tot for w, v in counts.items()}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf8") as fh:
        json.dump(result, fh, ensure_ascii=False)
    return result


def load():
    inputs = [os.path.join(ROOT, "word-list.csv"), __file__] + [os.path.join(TATOEBA, f) for f in os.listdir(TATOEBA)]
    if os.path.exists(OUT) and all(os.path.getmtime(OUT) >= os.path.getmtime(f) for f in inputs):
        with open(OUT, encoding="utf8") as fh:
            return json.load(fh)
    return build()


if __name__ == "__main__":
    r = build()
    d = r["diagnostics"]
    print(f"{r['triples']} triples ({r['full_triangles']} full triangles); {d.get('epo_tokens', 0)} Esperanto tokens, "
          f"{d.get('no_globasa_entry', 0)} without a Globasa entry; {r['tokens_counted']} counted over "
          f"{r['globasa_words']} Globasa words")
    print(f"agreement: 2 languages {d.get('agreement_2', 0)}, 1 {d.get('agreement_1', 0)}, none {d.get('agreement_0', 0)};"
          f" ambiguous {d.get('ambiguous', 0)} -> resolved to one {d.get('ambiguous_resolved_to_one', 0)}")
    top = sorted(r["weights"].items(), key=lambda kv: -kv[1])[:25]
    print(" ".join(f"{w}:{100 * p:.2f}" for w, p in top))
