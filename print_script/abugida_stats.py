# Position statistics for an abugida (Tejameskri v2 critique): onsets by word position, vowel-initial
# blocks, codas by position, viramas saved by coda signs. Text = Doxo TMX (sources evenly weighted, as
# block_stats.py); lexicon = lowercase word-list.csv entries once; proper = capitalised entries (name parts). Writes print_script/out/abugida_stats.json.
import collections, csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blockgram as B

TU_RE = re.compile(r"<tu\b.*?</tu>", re.S)
CTX_RE = re.compile(r'x-context">(.*?)<')
SEG_RE = re.compile(r'xml:lang="glb">\s*<seg>(.*?)</seg>', re.S)
TAG_RE = re.compile(r"<[^>]+>")
parses = B.load_parses()
with open(os.path.join(B.ROOT, "Doxo_passages.tmx"), encoding="utf8") as fh:
    tmx = fh.read()
by_src = collections.defaultdict(list)
for tu in TU_RE.findall(tmx):
    seg = SEG_RE.search(tu)
    if seg:
        ctx = CTX_RE.search(tu)
        src = ctx[1] if ctx else "?"
        by_src["Pilpil" if src.startswith("Pilpil") else src] += B.WORD_RE.findall(TAG_RE.sub(" ", seg[1]).lower())
del tmx
doxo = collections.Counter()
for ws in by_src.values():
    for w in ws:
        doxo[w] += 1 / len(ws)
# running text = Doxo blended with the Esperanto-based estimate (freq_blend.py); raw Doxo kept as "doxo"
import freq_blend
text = collections.Counter(freq_blend.load()["weights"])
# the triplet extrapolation alone (freq_triplets.py, Tatoeba eng-spa-epo), for comparison in the report
import freq_triplets
triplets = collections.Counter(freq_triplets.load()["weights"])
with open(os.path.join(B.ROOT, "word-list.csv"), encoding="utf-8") as fh:
    wl = list(csv.DictReader(fh))
lex = collections.Counter(r["Word"] for r in wl if r["Word"].isalpha() and r["Word"].islower())
# proper nouns (capitalised entries), each part of a multi-word name counted once
proper = collections.Counter(t for r in wl if r["Word"][:1].isupper() for t in re.findall(r"[a-z]+", r["Word"].lower()))
del wl


def analyse(weights):
    C = collections.defaultdict(collections.Counter)
    for w, m in weights.items():
        els, _ = B.word_elements(w, parses)
        blocks = [e for e in els if e[0] in "BH"]
        nb = len(blocks)
        C["tokens"]["n"] += m
        # vowel-initial morphemes after the first (suffixes such as -ismo, -ista; compound components): their
        # first vowel is not attached to the preceding consonant (the block grammar never crosses a boundary)
        for i_m, (morph, kind) in enumerate(parses.get(w, ((w, "root"),))):
            if i_m and morph[:1] in B.VOWELS:
                first = B.blocks_of_morph(morph)[0]
                vc = first[0] == "B" and bool(first[4])
                C["vinit_morph_kind"][kind] += m
                C["vinit_morph_shape"][("VC" if vc else "V") + " " + kind] += m
                C["vinit_morph"][("-" if kind == "suffix" else "") + morph] += m
        C["word_initial_letter"][w[0]] += m
        C["word_final_letter"][w[-1]] += m
        # words with a coda outside n l r m s y w (pahna), with two coda consonants (dekart), and those
        # whose two codas follow a diphthong (froyd: y + d)
        pairs = list(zip(els, els[1:]))
        stacked = [(a, b) for a, b in pairs if b[0] == "H" and (a[0] == "H" or (a[0] == "B" and a[4]))]
        C["words"]["other_coda"] += m * any(e[0] == "H" for e in els)
        C["words"]["stacked_coda"] += m * bool(stacked)
        C["words"]["stacked_after_diphthong"] += m * any(a[0] == "B" and a[4] in "yw" for a, b in stacked)
        # unit sizes for justification: syllables per word, morphemes per word, syllables per morpheme
        C["word_syll"][str(len(blocks))] += m
        morph_sizes, cur = [], 0
        for e in els:
            if e[0] == "|":
                morph_sizes.append(cur)
                cur = 0
            else:
                cur += 1
        morph_sizes.append(cur)
        C["word_morphs"][str(len(morph_sizes))] += m
        for k in morph_sizes:
            C["morph_syll"][str(k)] += m
        # coda + next onset inside a word: what a conjunct (ligature per pair) system would have to cover
        for a, b in zip(blocks, blocks[1:]):
            coda = a[4] if a[0] == "B" else a[1]
            if coda and b[0] == "B" and b[1]:
                C["junction"][coda + "+" + b[1]] += m
        if blocks and blocks[0][0] == "H":
            C["initial_half_words"][w] += m
        after_boundary = True
        for i, e in enumerate(els):
            if e[0] == "|":
                after_boundary = True
                continue
            bi = blocks.index(e) if False else None
            first = e is blocks[0]
            last = e is blocks[-1]
            pos = "word_initial" if first else ("after_morph_boundary" if after_boundary else "word_internal")
            after_boundary = False
            C["blocks"]["n"] += m
            if e[0] == "H":
                C["half"][e[1]] += m
                C["half_" + ("wordfinal" if last else "internal")][e[1]] += m
                C["half_pos"][pos] += m
                continue
            _, on, med, vow, fin = e
            C["onset_" + ("initial" if first else "noninitial")][on or "∅"] += m
            C["onset_all"][on or "∅"] += m
            C["vowel"][vow] += m
            # v2 writes a vowel after a consonant as a mark (a = no mark), a vowel with no onset as a standalone letter
            C["vowel_after_consonant" if on else "vowel_no_onset"][vow] += m
            if med:
                C["medial"][med] += m
                C["onset_medial"][on + med] += m
                if fin:                       # a medial and a coda in one syllable (stacked half-height coda)
                    C["medial_with_coda"][fin] += m
            C["final_" + ("wordfinal" if last else "internal")][fin or "∅"] += m
            C["final_all"][fin or "∅"] += m
            if fin in ("y", "w"):
                C["diphthong"][vow + fin] += m
            if not on:
                C["null_onset_pos"][pos] += m
                C["null_onset_shape"]["V" + ("C" if fin else "")] += m
                if fin:
                    C["null_onset_VC"][vow + fin] += m
                    C["null_onset_VC_pos"][pos] += m
                    if first:
                        C["word_initial_VC"][vow + fin] += m
            C["shape"][("C" if on else "") + ("C" if med else "") + "V" + ("C" if fin else "")] += m
    return C


def coda_n_stats(weights, vocab):
    """Coda n in running text, and what a misread mark costs. For every occurrence of a mark, the share of
    occurrences in which the misreading turns the word into another word of the word list (per-occurrence
    misreading rate, running-text weighted):
      n sign lost (n -> nothing), n sign read as another coda (n -> m, l, r, s, y, w),
      a vowel mark lost (e/i/o/u -> inherent a), the zero circle lost (coda C -> C + a)."""
    C = collections.defaultdict(collections.Counter)
    tot_blocks = 0.
    for w, m in weights.items():
        els, _ = B.word_elements(w, parses)
        blocks = [e for e in els if e[0] in "BH"]
        tot_blocks += m * len(blocks)
        if "-" in w:
            continue
        # character offsets of each block, to rebuild variants of the word
        pos, offs = 0, []
        for e in els:
            if e[0] == "|":
                continue
            text_ = "".join(e[1:]) if e[0] == "B" else e[1]
            offs.append((e, pos, pos + len(text_)))
            pos += len(text_)
        if pos != len(w):
            continue
        last_b = blocks[-1] if blocks else None
        for e, a, b in offs:
            if e[0] != "B":
                continue
            _, on, med, vow, fin = e
            vpos = a + len(on) + len(med)
            if vow != "a" and on:                       # a vowel mark after a consonant, lost -> a
                C["vowel_mark_lost_occ"][vow] += m
                if w[:vpos] + "a" + w[vpos + 1:] in vocab:
                    C["vowel_mark_lost_word"][vow] += m
            if fin:
                fpos = b - 1
                C["coda_occ"][fin] += m
                if w[:fpos] + w[fpos + 1:] in vocab:             # coda mark lost
                    C["coda_lost_word"][fin] += m
                if w[:b] + "a" + w[b:] in vocab:                 # zero circle lost: C -> C a
                    C["circle_lost_word"][fin] += m
                if fin == "n":
                    C["n_position"]["word-final" if e is last_b else "inside a word"] += m
                    C["n_after_vowel"][vow] += m
                    C["n_words"][w] += m
                    for alt in "mlrsyw":
                        if w[:fpos] + alt + w[fpos + 1:] in vocab:
                            C["n_read_as_word"][alt] += m
    n_occ = C["coda_occ"]["n"]
    res = {"n_per_100_syllables": round(100 * n_occ / tot_blocks, 2),
           "n_position_pct": {k: round(100 * v / n_occ, 1) for k, v in C["n_position"].items()},
           "n_after_vowel_pct": {k: round(100 * v / n_occ, 1) for k, v in C["n_after_vowel"].most_common()},
           "n_top_words_pct": {k: round(100 * v / n_occ, 1) for k, v in C["n_words"].most_common(12)},
           "n_lost_pct": round(100 * C["coda_lost_word"]["n"] / n_occ, 2),
           "n_read_as_pct": {k: round(100 * v / n_occ, 2) for k, v in C["n_read_as_word"].most_common()},
           "vowel_mark_lost_pct": {v: round(100 * C["vowel_mark_lost_word"][v] / C["vowel_mark_lost_occ"][v], 2)
                                   for v in "eiou" if C["vowel_mark_lost_occ"][v]},
           "circle_lost_pct_all_codas": round(100 * sum(C["circle_lost_word"].values()) / sum(C["coda_occ"].values()), 2),
           "circle_lost_pct_n": round(100 * C["circle_lost_word"]["n"] / n_occ, 2),
           "coda_lost_pct": {c: round(100 * C["coda_lost_word"][c] / C["coda_occ"][c], 2)
                             for c in "nlrmsyw" if C["coda_occ"][c]}}
    return res


out = {}
for name, wts in (("text", text), ("doxo", doxo), ("triplets", triplets), ("lexicon", lex), ("proper", proper)):
    C = analyse(wts)
    nb, nt = C["blocks"]["n"], C["tokens"]["n"]
    res = {"blocks_per_token": nb / nt}
    for k, c in C.items():
        if k in ("blocks", "tokens"):
            continue
        tot = sum(c.values())
        res[k] = {"per_100_blocks": {s: round(100 * v / nb, 3) for s, v in c.most_common()},
                  "share_pct": {s: round(100 * v / tot, 2) for s, v in c.most_common()}}
        if k == "words":
            res[k] = {s: round(100 * v / nt, 2) for s, v in c.items()}
            continue
        if k in ("junction", "onset_medial"):
            tot_j, cum, n90 = sum(c.values()), 0, 0
            for _, v in c.most_common():
                cum += v
                n90 += 1
                if cum >= .9 * tot_j:
                    break
            res[k] = {"distinct": len(c), "cover_90pct": n90, "per_100_blocks": round(100 * tot_j / nb, 2),
                      "top": {s: round(100 * v / tot_j, 2) for s, v in c.most_common(15)},
                      "all_per_1000_blocks": {s: round(1000 * v / nb, 3) for s, v in c.most_common()}}
            continue
        if k == "initial_half_words":
            res[k] = {s: round(v, 4) for s, v in c.most_common(30)}
            continue
        if k.startswith("word_") and k.endswith("letter"):
            res[k] = {s: round(100 * v / nt, 2) for s, v in c.most_common()}
    # viramas in v2: every final + every half consonant
    fin = sum(v for s, v in C["final_all"].items() if s != "∅")
    half = sum(C["half"].values())
    n_fin = C["final_all"]["n"]
    yw = C["final_all"]["y"] + C["final_all"]["w"]
    lr = C["final_all"]["l"] + C["final_all"]["r"]
    res["virama_per_100_blocks"] = {"v2": round(100 * (fin + half) / nb, 2),
                                    "saved_by_n_sign": round(100 * n_fin / nb, 2),
                                    "saved_by_yw_diphthong_signs": round(100 * yw / nb, 2),
                                    "saved_by_l_r_signs": round(100 * lr / nb, 2)}
    # glyph rates as written in Tejameskri v2, per 100 syllables: a consonant letter wherever the consonant is
    # written in full (onset, coda and vowelless consonant: v2 writes codas as the letter + zero circle); the zero
    # circle wherever a consonant is not followed by a vowel (codas and vowelless consonants; a medial is a
    # superscript, not a circle); marks for vowels after a consonant; standalone letters for vowels with no onset
    g = collections.Counter()
    for c, v in C["onset_all"].items():
        if c != "∅":
            g["consonant_" + c] += v
    for c, v in C["final_all"].items():
        if c != "∅":
            g["consonant_" + c] += v
            g["mark_zero"] += v
    for c, v in C["half"].items():
        g["consonant_" + c] += v
        g["mark_zero"] += v
    for v_, v in C["vowel_after_consonant"].items():
        g["mark_" + v_] += v
    for v_, v in C["vowel_no_onset"].items():
        g["vowel_" + v_] += v
    for m_, v in C["medial"].items():
        g["medial_" + m_] += v
    res["v2_glyph_per_100_blocks"] = {k: round(100 * v / nb, 3) for k, v in g.most_common()}
    null = sum(v for s, v in C["onset_all"].items() if s == "∅")
    res["standalone_vowels_per_100_blocks"] = round(100 * null / nb, 2)
    res["standalone_vowels_per_100_tokens"] = round(100 * null / nt, 2)
    out[name] = res
out["coda_n"] = coda_n_stats(text, set(lex))
json.dump(out, open(os.path.join(B.ROOT, "print_script", "out", "abugida_stats.json"), "w"), ensure_ascii=False, indent=1)
for name, r in out.items():
    if name == "coda_n":
        continue
    print("==", name, "blocks/token", round(r["blocks_per_token"], 2))
    for k in ("onset_initial", "onset_noninitial", "vowel", "final_wordfinal", "final_internal", "null_onset_pos",
              "null_onset_shape", "null_onset_VC", "word_initial_VC", "diphthong", "medial", "half", "shape"):
        print(k, list(r[k]["share_pct"].items())[:14], "| per100", list(r[k]["per_100_blocks"].items())[:6])
    print("words %", r["words"], "initial half", list(r.get("initial_half_words", {}))[:15])
    print("word_initial_letter", list(r["word_initial_letter"].items())[:12])
    print("word_final_letter", list(r["word_final_letter"].items())[:10])
    print(r["virama_per_100_blocks"], r["standalone_vowels_per_100_blocks"], r["standalone_vowels_per_100_tokens"])
