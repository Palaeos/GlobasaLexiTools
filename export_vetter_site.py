# Static web sense vetter for the site (Palaeos/globasa-tools, folder vetter/).
#
# Tier: script. The page (sense_vetter_web/) needs no server: a vetter loads their own copy of the
# senses sheet (GLB_ENG_WiktionarySenses.xlsx), scores in it and downloads it again. This export
# writes what the page needs beside it:
#   site_build/vetter/index.html, *.mjs, vetter.css      the page (copied from sense_vetter_web/)
#   site_build/vetter/vendor/exceljs.min.js (+ licence)  ExcelJS, pinned in sense_vetter_web/package.json
#   site_build/vetter/data/owner_scores.json   the owner's (Paleos) scores from the repository:
#        vetted_senses.load_rows() = vetted_senses.tsv + sense_vetting.jsonl, Source en, as
#        push_owner_scores() would write them into the sheet ([glb, eng, pos, vt, sense, score]; a
#        null row blocks the VerbType-empty fallback exactly where push_owner_scores' dict would)
#   site_build/vetter/data/words.json          word-list glosses (en/eo/es + the ranking languages),
#        LexiliAsel, WordClass, Tags: {"columns": [...], "words": {word: [values]}}
#   site_build/vetter/data/usages/<site_key(word)>.json   EVERY usage of the word in the corpus
#        (Doxo_passages.tmx, tagged by globasa_pos as the PoS viewer does): [glb, en, context, [PoS
#        tags], [surfaces]], English-paired first, the LLM-assisted text after the others, shorter first
#   site_build/vetter/data/contexts.json, meta.json
# Copyrighted texts (export_word_viewer_site.SITE_EXCLUDE_CONTEXTS: the Christie and Paul Graham
# works) are left out, and the audit fails the build if any of their names reaches vetter/.
#
# Run after export_word_viewer_site.py (it wipes site_build/); deploy_site.sh runs both.
#   venv/bin/python export_vetter_site.py
#   VETTER_SYNC=1   read the shared sheet into vetted_senses.tsv first (vetted_senses.sync); off by
#                   default so a site build never rewrites the repository's vetting files
import ast
import collections
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import csv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SITE_DIR = os.path.join(BASE_DIR, "site_build")
SITE_MARKER = ".site_build"
OUT_DIR = os.path.join(SITE_DIR, "vetter")
PAGE_DIR = os.path.join(BASE_DIR, "sense_vetter_web")
PAGE_FILES = ["index.html", "vetter.mjs", "model.mjs", "sheet.mjs", "rank.mjs", "vetter.css"]
EXCELJS_DIR = os.path.join(PAGE_DIR, "node_modules", "exceljs")
EXCELJS_FILES = {"dist/exceljs.min.js": "vendor/exceljs.min.js", "LICENSE": "vendor/exceljs.LICENSE.txt"}
TMX_FILE = os.path.join(BASE_DIR, "Doxo_passages.tmx")
WORD_LIST = os.path.join(BASE_DIR, "word-list.csv")
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
LLM_AUTHORED = "Thirty Short Stories in Globasa"  # as sense_vetter.py orders usages
WORD_COLUMNS = ["WordClass", "TranslationEng", "TranslationEpo", "TranslationSpa", "Tags", "LexiliAsel",
                "TranslationFra", "TranslationDeu", "TranslationRus", "TranslationZho", "TranslationHin",
                "TranslationAra"]


def from_word_viewer_export(*names):
    """Constants and functions of export_word_viewer_site.py (a script that runs on import), taken
    from its source so the exclusions and file naming have one definition."""
    path = os.path.join(BASE_DIR, "export_word_viewer_site.py")
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    wanted = [node for node in tree.body
              if (isinstance(node, ast.FunctionDef) and node.name in names)
              or (isinstance(node, ast.Assign) and any(getattr(t, "id", None) in names for t in node.targets))]
    namespace = {}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), path, "exec"), namespace)
    missing = [n for n in names if n not in namespace]
    if missing:
        sys.exit(f"export_word_viewer_site.py no longer defines {missing}")
    return [namespace[n] for n in names]


SITE_EXCLUDE_CONTEXTS, site_key = from_word_viewer_export("SITE_EXCLUDE_CONTEXTS", "site_key")


def write_json(rel_path, obj):
    path = os.path.join(OUT_DIR, rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def git(*args):
    return subprocess.run(["git", "-C", BASE_DIR, *args], capture_output=True, text=True).stdout.strip()


def fresh_out_dir():
    if not os.path.isdir(SITE_DIR):
        os.makedirs(SITE_DIR)
        open(os.path.join(SITE_DIR, SITE_MARKER), "w").close()
    elif not os.path.isfile(os.path.join(SITE_DIR, SITE_MARKER)):
        sys.exit(f"{SITE_DIR} exists but was not made by the site export; not writing into it.")
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR)


# ---------------------------------------------------------------- owner scores

def export_owner_scores():
    import vetted_senses
    owner = vetted_senses.OWNER
    rows = vetted_senses.load_rows(sync_first=bool(os.environ.get("VETTER_SYNC")))
    # push_owner_scores: mine = {key: owner score or None} over the Source en rows; a sheet row
    # takes mine.get(key, mine.get(key with VerbType "")).
    mine = {vetted_senses._key(r): r["scores"].get(owner) for r in rows if r["Source"] == "en"}
    out = []
    blockers = 0
    for key, score in mine.items():
        if score is not None:
            out.append([*key, score])
        elif key[3] != "" and mine.get(key[:3] + ("",) + key[4:]) is not None:
            out.append([*key, None])  # the exact key wins over the fallback even without a score
            blockers += 1
    out.sort(key=lambda r: r[:5])
    log_dates = [e.get("when", "") for e in vetted_senses.log_entries()
                 if (e.get("vetter") or owner) == owner and e.get("when")]
    write_json("data/owner_scores.json", {
        "vetter": owner,
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "latest_score": max(log_dates)[:10] if log_dates else "",
        "commit": git("rev-parse", "--short", "HEAD"),
        "uncommitted_vetting": bool(git("status", "--porcelain", "--", "vetted_senses.tsv", "sense_vetting.jsonl")),
        "rows": out,
    })
    print(f"  owner scores ({owner}): {len(out) - blockers} scored rows, {blockers} exact-key blanks")
    return owner


# ---------------------------------------------------------------- word list

def export_words():
    words = {}
    with open(WORD_LIST, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            # sense_ranking.load_glosses: key = Word stripped and lowercased, a later row wins.
            words[r["Word"].strip().lower()] = [(r.get(c) or "") for c in WORD_COLUMNS]
    write_json("data/words.json", {"columns": WORD_COLUMNS, "words": words})
    print(f"  word list: {len(words)} words")


# ---------------------------------------------------------------- corpus usages

def export_usages():
    """All usages of every word (by globasa_pos lemma) with the word's PoS tags in that sentence."""
    import globasa_pos
    contexts, context_index = [], {}
    usages = collections.defaultdict(list)
    sentences = excluded = 0
    for _, tu in ET.iterparse(TMX_FILE):
        if tu.tag != "tu":
            continue
        context = next(((p.text or "").strip() for p in tu.findall("prop") if p.get("type") == "x-context"), "")
        segs = {}
        for tuv in tu.findall("tuv"):
            seg = tuv.find("seg")
            if seg is not None and seg.text and seg.text.strip():
                segs[tuv.get(XML_LANG, "")] = seg.text.strip()
        tu.clear()
        if "glb" not in segs:
            continue
        if context.startswith(SITE_EXCLUDE_CONTEXTS):
            excluded += 1
            continue
        if context not in context_index:
            context_index[context] = len(contexts)
            contexts.append(context)
        sentences += 1
        tokens = globasa_pos.tokenize(segs["glb"])
        tags = globasa_pos.assign_pos(tokens)
        found = {}
        for (surface, lemma, trail), tag in zip(tokens, tags):
            if not lemma:
                continue
            word = surface[:-len(trail)] if trail and surface.endswith(trail) else surface
            entry = found.setdefault(lemma.lower(), ([], []))
            if tag not in entry[0]:
                entry[0].append(tag)
            if word not in entry[1]:
                entry[1].append(word)
        for lemma, (lemma_tags, surfaces) in found.items():
            usages[lemma].append([segs["glb"], segs.get("en", ""), context_index[context], lemma_tags, surfaces])
    total = 0
    for lemma, found in usages.items():
        found.sort(key=lambda u: (not u[1], contexts[u[2]] == LLM_AUTHORED, len(u[0])))
        write_json(f"data/usages/{site_key(lemma)}.json", found)
        total += len(found)
    write_json("data/contexts.json", contexts)
    print(f"  corpus: {sentences} Globasa sentences ({excluded} excluded), {len(usages)} words, {total} usages")


# ---------------------------------------------------------------- page

def export_page():
    for name in PAGE_FILES:
        shutil.copy(os.path.join(PAGE_DIR, name), OUT_DIR)
    if not os.path.isdir(EXCELJS_DIR):
        sys.exit(f"{EXCELJS_DIR} missing: run `npm ci` in sense_vetter_web/ (ExcelJS is pinned there)")
    for src, dst in EXCELJS_FILES.items():
        os.makedirs(os.path.dirname(os.path.join(OUT_DIR, dst)), exist_ok=True)
        shutil.copy(os.path.join(EXCELJS_DIR, src), os.path.join(OUT_DIR, dst))
    with open(os.path.join(EXCELJS_DIR, "package.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]
    write_json("data/meta.json", {
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": git("rev-parse", "HEAD"),
        "exceljs": version,
        "excluded_contexts": len(SITE_EXCLUDE_CONTEXTS),
    })


# ---------------------------------------------------------------- audit

def audit(owner):
    problems = []
    forbidden = list(SITE_EXCLUDE_CONTEXTS)
    # The repository author's name must never reach the page (only pseudonyms); checked, not printed.
    author = git("log", "-1", "--format=%an")
    if len(author) >= 4 and author != owner:
        forbidden.append(author)
    allowed_top = set(PAGE_FILES)
    for root, _, files in os.walk(OUT_DIR):
        rel_root = os.path.relpath(root, OUT_DIR)
        top = rel_root.split(os.sep)[0]
        for name in files:
            rel = os.path.normpath(os.path.join(rel_root, name))
            if rel_root == "." and name not in allowed_top:
                problems.append(f"unexpected file {rel}")
            elif top == "data" and not name.endswith(".json"):
                problems.append(f"non-JSON in data/: {rel}")
            elif top == "vendor" and rel not in {os.path.normpath(d) for d in EXCELJS_FILES.values()}:
                problems.append(f"unexpected vendor file {rel}")
            elif top not in (".", "data", "vendor"):
                problems.append(f"unexpected directory {rel}")
            if top in ("data", "."):
                with open(os.path.join(root, name), encoding="utf-8") as f:
                    text = f.read()
                for bad in forbidden:
                    if bad in text:
                        problems.append(f"{rel} contains a forbidden string ({'author name' if bad == author else bad!r})")
    if owner != "Paleos":
        problems.append(f"owner column is {owner!r}, expected the pseudonym Paleos")
    return problems


def report_size():
    total = files = 0
    for root, _, names in os.walk(OUT_DIR):
        for name in names:
            files += 1
            total += os.path.getsize(os.path.join(root, name))
    print(f"site_build/vetter/: {files} files, {total / 1e6:.1f} MB")


fresh_out_dir()
print("Exporting the web sense vetter...")
owner_name = export_owner_scores()
export_words()
export_usages()
export_page()
report_size()
found = audit(owner_name)
if found:
    print("AUDIT FAILED:")
    for p in found[:50]:
        print("  " + p)
    sys.exit(1)
print("Audit passed.")
