# Block grammar of the Globasa print script (design: .wolf/cerebrum.md, 2026-11-29).
#
# A word is written as a sequence of elements:
#   ("B", onset, medial, vowel, final)  full block: onset ("" = none), medial in r l y w, vowel a e i o u,
#                                       final in n l r m s y w (diphthongs are compositional: vowel + final
#                                       y/w, as Xwexi treats -y/-w as the syllable-final consonant)
#   ("H", consonant)                    half block: a consonant with no vowel (rare finals, clusters)
#   ("|", kind)                         boundaries: "affix" (affix and root) and "root" (two roots of a
#                                       solid compound, fatmin|doku) get the hairline gap; "hyphen"
#                                       (a compound the Latin spelling hyphenates, kroa-okone) gets the
#                                       separator mark (punctuation-style, not a letter)
# Blocks are cut at morpheme boundaries (komun|is|mo), never across them.
# Imported by block_stats.py and render_sample.py; no side effects on import.
import csv
import functools
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOWELS = set("aeiou")
CONSONANTS = "bcdfghjklmnprstvwxyz"
FINALS = set("nlrmsyw")
MEDIALS = set("rlyw")
# Second consonants that join the onset: any consonant + y/w, stops and f + r/l (Globasa clusters).
CLUSTER_R_L = set("pbtdkgf")
WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*")       # hyphenated compounds stay one token


def onset_ok(c):
    if len(c) <= 1:
        return True
    if len(c) == 2:
        a, b = c
        return b in "yw" or (b in "rl" and a in CLUSTER_R_L and not (a in "td" and b == "l"))
    return False


def _syllabify(m):
    """Blocks of one morpheme (no boundary inside)."""
    nuc = [i for i, ch in enumerate(m) if ch in VOWELS]
    if not nuc:
        return [("H", ch) for ch in m]
    out = []
    # consonants before the first vowel: longest legal onset, any surplus as half blocks
    pre = m[:nuc[0]]
    k = next(k for k in range(len(pre) + 1) if onset_ok(pre[k:]))
    out += [("H", ch) for ch in pre[:k]]
    onset = pre[k:]
    for n, i in enumerate(nuc):
        nxt = nuc[n + 1] if n + 1 < len(nuc) else len(m)
        cl = m[i + 1:nxt]
        if n + 1 < len(nuc):            # split the cluster: maximal legal onset for the next block
            k = next(k for k in range(len(cl) + 1) if onset_ok(cl[k:]))
            coda, next_onset = cl[:k], cl[k:]
        else:
            coda, next_onset = cl, ""
        vowel, rest = m[i], coda
        final = rest[0] if rest[:1] and rest[0] in FINALS else ""
        rest = rest[len(final):]
        out.append(("B", onset[:1], onset[1:], vowel, final))
        out += [("H", ch) for ch in rest]
        onset = next_onset
    return out


@functools.lru_cache(maxsize=None)
def blocks_of_morph(m):
    return tuple(_syllabify(m))


def load_parses():
    """{word: ((morph, kind), ...)} from LexiliAsel 'a + -b' entries, expanded recursively.
    kind: root, prefix or suffix. Words without such an entry are single roots."""
    raw = {}
    with open(os.path.join(ROOT, "word-list.csv"), encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            w, la = row["Word"], (row["LexiliAsel"] or "").split(". ")[0]      # "kopa + keke. Doycisa (Cupcake), ...": only the parts
            if not w.isalpha() or not w.islower() or " + " not in la or "(" in la:
                continue
            parts = [p.strip() for p in la.split(" + ")]
            if "".join(p.strip("-") for p in parts) == w:
                raw[w] = parts

    @functools.lru_cache(maxsize=None)
    def expand(w):
        out = []
        for p in raw.get(w, [w]):
            if p.startswith("-"):
                out.append((p.strip("-"), "suffix"))
            elif p.endswith("-"):
                out.append((p.strip("-"), "prefix"))
            elif p != w and p in raw:
                out += expand(p)
            else:
                out.append((p, "root"))
        return tuple(out)

    return {w: expand(w) for w in raw}


@functools.lru_cache(maxsize=None)
def _lexicon():
    """(parses, listed lowercase words, suffixes, prefixes) of the word list; ible and abil also act as suffixes (quasi-sfx)."""
    with open(os.path.join(ROOT, "word-list.csv"), encoding="utf-8") as fh:
        words = [row["Word"] for row in csv.DictReader(fh)]
    return (load_parses(), {w for w in words if w.isalpha() and w.islower()},
            {w[1:] for w in words if re.fullmatch(r"-[a-z]+", w)} | {"ible", "abil"}, {w[:-1] for w in words if re.fullmatch(r"[a-z]+-", w)})


@functools.lru_cache(maxsize=None)
def split_unlisted(w):
    """Morphemes of a derived word the word list lacks (neniblemo = nen|ible|mo; user, 2026-12-28: i-ma-nu-nen-ible): affixes are taken off
    only while a listed word remains, fewest pieces win; None = no such split (names, foreign words: written as one root)."""
    parses, listed, suffixes, prefixes = _lexicon()
    if w in listed:
        return parses.get(w, ((w, "root"),))
    cuts = [rest + ((w[i:], "suffix"),) for i in range(3, len(w) - 1) if w[i:] in suffixes and (rest := split_unlisted(w[:i]))]
    cuts += [((w[:i], "prefix"),) + rest for i in range(2, len(w) - 2) if w[:i] in prefixes and (rest := split_unlisted(w[i:]))]
    return min(cuts, key=len) if cuts else None


def word_elements(word, parses):
    """Elements of a lowercase word (hyphenated parts joined by a 'hyphen' boundary);
    second value False when a part had no parse (written as a single root)."""
    out, parsed = [], True
    for h, part in enumerate(word.split("-")):
        if h:
            out.append(("|", "hyphen"))
        morphs = parses.get(part) or split_unlisted(part)
        parsed &= bool(morphs) and (part in parses or len(morphs) > 1)
        morphs = morphs or ((part, "root"),)
        for n, (m, kind) in enumerate(morphs):
            if n:
                both_roots = kind == "root" and morphs[n - 1][1] == "root"
                out.append(("|", "root" if both_roots else "affix"))
            out += blocks_of_morph(m)
    return tuple(out), parsed
