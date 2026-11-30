# Web Word Selector: handover (Project C, 2026-11-30)

A static version of the Word Selector ("Word Selector.py" + `word_selection/` +
`word_selector.html`) that runs in the browser: Pyodide runs `word_selection/` unchanged on a
shard backend, the page is `word_selector.html` with a fetch adapter in front, and the data
lives in a Hugging Face dataset. Built and tested here; **not uploaded, not deployed, not pushed.**

## Commits (local, main)

| Commit | What |
|---|---|
| 8fd581e | Tie orders independent of the hash seed (collision minimal pairs, cluster etym-link roots, contrast cores / Globasa coverage) |
| 93e5054 | Data backend: `word_selection/backend.py` + `shard_store.py`; every cursor scan behind a method both backends have |
| ce97141 | Web profile's labelled fallbacks: Camel Morph / KaamelDict, MeCab for Japanese, Wikidata `origin=*` |
| fe5b69b | `word_selection/api.py`; "Word Selector.py" routes as thin wrappers |
| b287ac3 | `web_selector/build_shards.py` + `web_selector/test_parity.py` |
| 3c40fb4 | Page: `web_selector/build.sh`, `site/{adapter.js,worker.js,engine.mjs}`, `py/ws_worker.py`, `test/smoke.mjs`, `LICENSE.md`, `shards.json` |
| 14f9806, 8c3263e | `upload_shards.py` (HF dataset upload + pin), `dataset_card.md`, `deploy.sh` (into `selector/`) |

## How it works

- **Backend switch** (`word_selection/backend.py`): `WS_BACKEND=lmdb` (default, native path
  unchanged) or `shards`. Shards hold the LMDB value bytes unchanged, so the same decoders run.
  `WS_WEB_PROFILE=1` runs the browser's reduced paths on the LMDBs (for parity tests).
- **Shards** (`build_shards.py`): `<family>/<hh>/<n>.msgpack.gz`, n = crc32(group key) % shards;
  `word\0pos` tables grouped by word so `headword_pos` / an edition's PoS list is one shard.
  Whole files in `files/` (word list, methodology docs, xwexi phonotactics page, Sinosphere
  table, ja/zh gloss tables, per-language listed words, dialect tags, filtered Doxo TMX,
  precedent models + coda table as tagged JSON: never pickle).
- **Page**: `adapter.js` replaces `window.fetch` for `/api/*`; a module worker runs Pyodide
  (`engine.mjs`, shared with the Node test) and `ws_worker.py`, which calls `word_selection/api.py`
  (the same functions the Flask routes now wrap). `/api/progress` comes from worker messages;
  `/api/override` and `/api/save` go to IndexedDB; dossiers and Reddit posts are downloaded;
  "Export decisions / renderings" in the banner gives the `.jsonl` files back.

## Tests and results

- **Parity, native LMDB vs shards** (`nice venv/bin/python web_selector/test_parity.py`, 20 concepts
  water … telephone, both sides web profile, PYTHONHASHSEED=0): **187/187 calls identical**
  (senses 20, run 20, dossier 20, check 20, reddit 20, entry 80, contrasts 3, expand, field ja:妖怪,
  de senses Topf, methodology). Report: `web_selector/parity_report.json` (git-ignored).
- **Fallback effect** (native full profile vs shards): run 4/20 identical, dossier 10/20, check 18/20,
  reddit 11/20; everything else identical. Causes: Persian vowels from Wiktionary instead of KaamelDict
  (کتاب ketab → kitab, ستاره setare → sitara, …; 6 concepts) and Japanese words without a
  romanization read by MeCab IPAdic (河流 karyuu → kawa ryuu, 房屋 fusaya → bo ya). **Top-3 proposals
  equal in 18/20**; book and star swap ranks 2–3 (ketabu/vitabu, setara/sitara).
- **cutlet vs MeCab IPAdic** on LexiliAsel's 1575 Japanese etymons: 97.7% the same Globasa letters
  (spaces ignored), 93.7% with spaces.
- **Node + Pyodide smoke** (`python3 web/test/capped.py ~/.nvm/versions/node/v24.14.0/bin/node
  web_selector/test/smoke.mjs tea|river|book`): every read route returns 200; **/api/run identical to
  the CPython shard side** for tea, river (needs MeCab: loaded through the retry path) and book; the
  adapter in a fake window gives the same /api/run JSON and handles progress / override / save /
  reddit / entry (no IndexedDB: the save reports its fallback). Startup 8 s, peak 0.5–0.7 GB.
- **Data per request** (local reads counted in the Node test): a run of *tea* ≈ 46 shard files
  (1.9 MB); run + dossier + check + field + expand + contrasts ≈ 200 files (16 MB) for tea,
  380 (28 MB) for river (contrasts read the de/fr senses). Pyodide /api/run 1.1–1.5 s once loaded.
- Native unit tests: word_selection/tests 10 passed, 1 failed — `test_t_coda_stats_count_only_blended_codas`
  fails on **HEAD too** (checked in a `git archive HEAD` copy): the word list of 2026-11-29 gives
  -t → -tu 4 of 9 roots (test wants ≥ 0.5). Pre-existing, not touched.
  `tests/test_globasa_fast.py` passes (it needs the Rust extension: run without GLOBASA_FAST=0).
- Not testable here: a real browser (Chromium cannot start in the sandbox), Hugging Face serving
  (not uploaded), Wikidata/Wikipedia calls through pyodide_http (network).

## Shard sizes (real, /media/paleos/Warehouse2/Language/Claude/word_selector_shards)

| family | keys | shards | gz MB |
|---|---:|---:|---:|
| concepts/entries | 1,679,877 | 4096 | 164.4 |
| concepts/reverse | 716,110 | 512 | 30.8 |
| concepts/translations | 117,182 | 256 | 16.9 |
| concepts/parts, etym_reverse, qid, trans_qid | | 165 | 11.0 |
| de/senses + translations | | 4352 | 94.8 |
| fr/senses + translations | | 2176 | 125.5 |
| es/senses + translations | | 1088 | 26.6 |
| ja + zh senses + translations | | 576 | 30.8 |
| kv/plurals, pronunciation_de/fr | | 896 | 48.8 |
| files/ (33 whole files) | | | 12.2 |
| **total** | | **14,150 files** | **561.7 MB** |

Build: 5 min 21 s, peak RSS 1.8 GB (the 66 MB pronunciation JSON is loaded whole, as the native
code does). Bundle (`web_selector/dist`, what Pages serves): 23 MB (Pyodide core 13 MB, wheels
9.3 MB, py.zip 156 kB). First visit downloads Pyodide + wheels + ~2 MB of whole files.

## Decisions taken while AFK (conservative, labelled)

1. **Synchronous XHR in the worker**, not per-request prefetch: the pipeline discovers its keys as it
   goes (entry → etymon → descendants → their entries), so a request cannot list its shards. LRU of
   decoded shards in Python (96 MB of compressed shards); the browser HTTP cache holds the rest.
2. **Shard size** ~192 kB raw (~40–60 kB gz) → 14,150 files: few enough for one HF dataset repo
   (≤ 4096 per family, spread over 256 sub-folders), a run touches ~50 of them.
3. **Route logic moved to `word_selection/api.py`** (one source of truth) instead of a copy in the
   worker; Flask behaviour unchanged (smoke-tested with the test client).
4. **Web profile also exists natively** (`WS_WEB_PROFILE=1`, own precedent pickles
   `precedent_web_*.pickle`) so parity is exact; the precedent models shipped to the browser are
   learned **without KaamelDict / Camel Morph** (no GPL-derived values in the data).
5. **No Camel Morph in v1** (even its 3 MB lemma index, CC BY 4.0) and **never KaamelDict**: Arabic /
   Persian words keep Wiktionary forms with a "(fallback: …)" flag.
6. **cutlet → MeCab IPAdic** (the translator's wasm MeCab and its Hugging Face pin), converted to
   cutlet-style wapuro Hepburn; loaded only when needed (NeedResource → worker loads → retry).
   `NeedResource` is a BaseException so `except Exception` fallbacks don't swallow it.
7. **Field sweep ja/zh only** (de/fr gloss tables are 300/220 MB); labelled in the API result and banner.
8. **Doxo TMX**: the 95 units of the works the tools site leaves out (Christie, Graham) are removed,
   read from `export_word_viewer_site.py`'s SITE_EXCLUDE_CONTEXTS (parsed, not imported).
9. **Pyodide wheels self-hosted** in the bundle (like the Pyodide core in web/), extracted from the
   GitHub release 314.0.7 (jsDelivr is blocked here); pypinyin, korean_romanizer (GPL-3.0) and
   transliterate (GPL-2.0/LGPL-2.1) from PyPI, shipped unmodified with their source (listed in
   `web_selector/LICENSE.md`; the deploy audit checks every wheel has a row).
10. **PYTHONHASHSEED=0 in Pyodide**, and hash-seed-dependent tie orders fixed in the native code
    (commit 8fd581e: only ties change order). Some contrast auto-pivot orderings still follow the seed
    natively (pre-existing; the browser is deterministic through the fixed seed).
11. Dataset repo name **`Paleos/globasa-word-selector-data`** (CC BY-SA 4.0 card), pinned in
    `web_selector/shards.json` (revision null until upload); MeCab pin reused from `web/models.json`.
12. Fonts: the page loads `../fonts/SourceSans3/…` (the tools site root's fonts folder).

## Not done / known gaps

- No upload, no deploy, no push (by the rules). No real-browser test.
- Rust cores (align/gestalt) for wasm32 from the phase-2 outline: not built; the pure-Python
  fallback is fast enough (run 1–1.5 s in Pyodide).
- Hugging Face anonymous rate limits are unknown for ~50–400 small files per request; if they bite,
  serve the shards from another static host (only `shards.json` / `hfBase` change).
- `dossier.build` adds fields (han, pairs) to the cached run result in place, so a later /api/run of
  the same concept returns them too (natively the same; the smoke test sidesteps it).
- Wikidata QIDs / Wikipedia articles / taxa in the browser go through pyodide_http (sync XHR,
  `origin=*`): untested here (no network to Wikimedia from the sandbox).
- The pre-existing `test_t_coda_stats_count_only_blended_codas` failure (word list change).

## What you need to run

```bash
# 1. upload the data (your own shell; ~560 MB, 14k files; resumable) and pin the revision
HF_HUB_DISABLE_XET=1 venv/bin/python web_selector/upload_shards.py            # dry run
HF_HUB_DISABLE_XET=1 venv/bin/python web_selector/upload_shards.py --upload   # upload + pin shards.json
# 2. rebuild and try it locally (Chrome/Firefox): the page loads the data from Hugging Face
web_selector/build.sh && python3 -m http.server -d web_selector/dist 8093     # http://localhost:8093
#    (before step 1, build.sh links dist/shards to the local shard folder: same test, no upload)
# 3. deploy into ../globasa-tools/selector/ (tests + audit), then push when happy
web_selector/deploy.sh            # commits in the site checkout
web_selector/deploy.sh --push
# rebuild the data after the LMDBs or the word list change
nice venv/bin/python web_selector/build_shards.py && nice venv/bin/python web_selector/test_parity.py
```

Commit `web_selector/shards.json` after pinning (a one-line revision change).
