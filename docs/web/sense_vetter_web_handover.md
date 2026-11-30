# Web sense vetter: handover (Project B, 2026-11-30)

A static page (no server) for the site's `vetter/` folder. A vetter loads their own copy of
`GLB_ENG_WiktionarySenses.xlsx`, chooses a pseudonym, scores senses 1 to 5 with the local
vetter's keys and hints, and downloads the revised sheet. You read returned sheets as before
(`vetted_senses.sync()` / extender 3); nothing changed on that side.

Commits (local, not pushed): `bbcc14b` page, `b44ec86` export, `90d5e1c` deploy hook,
`86b86bf` tests, plus this handover.

## What was built

| Path | What it is |
|---|---|
| `sense_vetter_web/index.html`, `vetter.css`, `vetter.mjs` | The page. Start screen: load the xlsx (or resume the one kept in this browser), pick a column. Cards as in `sense_vetter.html`: keys 1–5, Y/N/M = 4/2/3, P peek (score from the peek), J/S next, K back, W/Q next/previous word, U undo, Esc. Views: all (sheet order = ranking), words not scored yet (per part of speech), unsure/undecided, by tag, one word; "Hide scored"; "Prioritise others". Download button. |
| `sense_vetter_web/sheet.mjs` | ExcelJS read/write, no DOM. Mirrors `vetted_senses`: `vetter_columns`, exact row keys, `score_value`, `suggestion_letters`, `push_owner_scores` matching. |
| `sense_vetter_web/model.mjs` | Sheet rows → senses (grouped as the local page does: word + label across glosses) with each vetter's scores, the owner overlay, the ranking. |
| `sense_vetter_web/rank.mjs` | JS port of `sense_ranking` (`score_row`, `score_against_siblings`, `rank`, `judged_key`, helpers) for the `why` chips. |
| `export_vetter_site.py` | Builds `site_build/vetter/` (page, vendored ExcelJS, data) and audits it. |
| `deploy_site.sh` | Runs `export_vetter_site.py` after the Word Viewer export; refuses to deploy without `site_build/vetter/index.html`. |
| `sense_vetter_web/test/` | `run.sh` (all), `rank_parity.py`, `roundtrip.mjs`, `check_roundtrip.py`, `ui_smoke.mjs`. |

### How the page behaves

- **Your column.** An existing vetter column receives your scores. A new pseudonym takes the first blank
  header between Decision and `|`; if there is none it inserts a column before `|` (labelled
  "(fallback: the sheet has no free vetter column)" in the download message). Names are checked: not
  Paleos (any case), not a sheet column name, no "note"/"comment" (those columns are not read as vetters).
- **Scores.** You score a *sense* (word + Wiktionary label); the score goes into every row of that sense
  (all its glosses), as the local page's log does. Rows you did not touch keep their cells. Clear writes a
  blank.
- **Others' scores** show on every card with the mean and decision recomputed (mean ≥ 4 accepted, ≤ 2
  rejected; an "expert" suggestion decides outright). The machine's Suggestion is a grey chip.
- **Prioritise others**: tick vetters; senses any of them scored 5 come first, then 4, then the rest, each
  group in sheet order, so a word's senses stay together.
- **Owner sync.** On load the page fills/overwrites the Paleos column from `data/owner_scores.json`
  (exact key, then the key with VerbType empty, else blank: `push_owner_scores`' matching), creating the
  column on download if missing, and shows "Paleos scores as of <date> (latest score <date>)". Paleos cannot
  be chosen as a name, so the column is read-only for everyone; every download carries your current scores.
- **Corpus usages.** All usages of the word, fetched per word; the card shows those whose PoS (globasa_pos tag
  in that sentence) fits the sense's Prt of Sp, three at a time ("show all"), with a count "n of m usages as
  noun", plus the sense's own Wiktionary examples (Example 1–3). A Prt of Sp with no tag mapping shows all
  usages, labelled as a fallback.
- **Autosave.** The sheet file and the scores (per file + pseudonym, with the undo stack) are kept in
  IndexedDB; "Resume" on the start screen. If IndexedDB fails the page says so (fallback label).
- **Download.** Re-reads the original file, writes your column and the Paleos column, rewrites Mean and
  Decision as formulas **over the whole vetter block** with cached results (plus `fullCalcOnLoad`), one 1–5
  validation range over the block, autofilter over all columns; the fills, frozen panes, column widths and
  the "How to vet" sheet are kept. File name `<orig>_<name>_<YYYY-MM-DD>.xlsx`.

## Tests and results (on a copy of the shared sheet, 13.3 MB, 52,889 rows, 45,846 senses)

The copy: `/media/paleos/Warehouse2/Language/Claude/vetter_web_test/copy.xlsx` (md5 identical to the
original afterwards; the original was never opened for writing). Outputs are in the same folder.

| Test | Result |
|---|---|
| Ranking parity (`rank_parity.py` vs `rank.mjs`): score, why chips, gloss_pos per sense | **45,846 / 45,846 identical**, 0 missing either side |
| Round trip, existing name (Gunter, column S): 41 spread senses + one multi-row sense + one with a trailing-space Glb ("kabel "-type key) | 48 rows written, 0 wrong; `_sheet_records` reads all 44 scored keys back under Gunter; **1,692,448 other cells compared, 0 changed** |
| Round trip, new name (Tester): no spare column in this sheet → column T inserted before `|` | 48 rows, 0 wrong; 1,745,337 other cells, 0 changed |
| Sheet without a Paleos column (removed from a copy) + new name | Paleos inserted (S) and filled (7,893 cells), Tester inserted (T); 0 other cells changed |
| Paleos column vs `owner_scores.json` and vs **`push_owner_scores` run on a copy** (sync disabled) | 0 rows differ in all three outputs |
| Formulas / validation / look | Mean and Decision formulas on all 47,150 sense rows cover the block (R:S, R:T); one validation `R2:T52890` whole 1–5; frozen split (1,1) as in the copy; autofilter A1:AK52890; vetter headers FFF2CC; "How to vet" identical; sheets `Senses`, `How to vet` |
| `Paleos` as a vetter name | refused (writeSheet and the name picker) |
| jsdom smoke of the page (`ui_smoke.mjs`, fake IndexedDB) | all 18 checks pass: owner note, name picker, keys 5/Y/N/M/U/W/Q/P/Esc, usages panel, prioritise (5s first), session restored from IndexedDB, download has the new column |

Memory and time (node 24, niced, under `web/test/capped.py`, cap 12.5 GB):
read 5.2 s / RSS 1.18 GB; model + ranking 3 s / 1.2–1.25 GB; each download 16–17 s, RSS peak
1.9–3.5 GB (garbage not yet collected: the same read + write passes with a **1.5 GB heap**
(`--max-old-space-size=1536`, RSS 1.8 GB) and fails at 1 GB). Python check: 150 s, 0.8 GB.
In a browser expect ~2 GB for the tab while reading/downloading; 64-bit Chrome/Firefox allow that.

Sizes: `site_build/vetter/` 2,379 files, 8.4 MB: words.json 3.0 MB, owner_scores.json 0.55 MB
(8,241 scored rows), usages 2,367 files (~3.9 MB; largest `na.json` 110 KB), ExcelJS 0.86 MB.
Corpus: 3,527 Globasa sentences, 95 excluded (Christie 56 + Graham 39), 25,494 usages.

Run everything again:

    sense_vetter_web/test/run.sh /media/paleos/Warehouse2/Language/Claude/vetter_web_test/copy.xlsx \
        /media/paleos/Warehouse2/Language/Claude/vetter_web_test
    # node 24 from nvm: PATH=~/.nvm/versions/node/v24.14.0/bin:$PATH (system node is v12)

## Decisions taken while AFK

1. **ExcelJS 4.4.0, vendored**, not a CDN: the site loads nothing from CDNs; `export_vetter_site.py` copies
   `node_modules/exceljs/dist/exceljs.min.js` + its MIT licence into `vetter/vendor/` (needs `npm ci` in
   `sense_vetter_web/`; `node_modules/` is git-ignored).
2. **The workbook is read twice** (on load for the values, again on download from the kept file), so the
   ExcelJS model is not held while vetting. Costs ~16 s per download; saves ~1 GB during vetting.
3. **No spare column → insert one before `|`** (the shared sheet of 2026-11-29 has none: Paleos, Gunter, `|`).
   `push_owner_scores` refuses in that case; the page inserts and labels it as a fallback.
4. **Mean/Decision are rewritten over the whole vetter block.** In the current sheet `Mean` averages only
   the Paleos column (`AVERAGE(R2:R2)`), so Gunter's scores never counted in the sheet's own Mean. Python
   reads scores, not these formulas, so `sync()` is unaffected.
5. **One validation range** over the block instead of ExcelJS's per-cell merge (which wrote two overlapping
   ranges, R10:S… and R2:S…).
6. **A score covers the whole sense** (all rows with the same word + label), as the local page's log does.
7. **"Hide scored" hides only your own scores** (default on); the local "Hide vetted" also hides senses
   others decided, which would hide exactly what "Prioritise others" is for.
8. **"Words you have not scored"** counts only your own scores (per word + gloss PoS), for the same reason.
9. **Owner scores without sync**: `export_vetter_site.py` calls `load_rows(sync_first=False)` so a site
   build never rewrites `vetted_senses.tsv` / `sense_vetting.jsonl`; `VETTER_SYNC=1` syncs first. "As of" =
   export date; `latest_score` = the newest owner log entry. The JSON also carries the HEAD commit and
   whether the vetting files had uncommitted changes (they did at this build).
10. **PoS mapping** sheet → globasa_pos tags: noun N; name N, PROPN; verb V; adj ADJ; adv ADV; pron PRON, POSS;
    det DET, POSS; prep PREP, POSTP; prep_phrase PREP; conj CONJ; prefix PFX; intj INTJ; num NUM;
    phrase PHRS; particle PAR. Usages are keyed by the tagger's lemma (so *nasyonlari* counts for *nasyon*).
11. **Word-list data**: the site's `data/glossary.json` is a phrase → tooltip table, not word-list rows, so
    the export writes its own `words.json` (Word, WordClass, Eng/Epo/Spa, Tags, LexiliAsel and the
    ranking's Fra/Deu/Rus/Zho/Hin/Ara).
12. **Single definitions**: `SITE_EXCLUDE_CONTEXTS` and `site_key` are taken from
    `export_word_viewer_site.py`'s source (ast), since that script runs on import.
13. **Audit**: besides the excluded texts, the export fails if the repository author's name (git `%an`)
    appears anywhere under `vetter/` (checked, never printed); the owner column must be "Paleos".
14. **Git identity**: the sandbox has none; commits use the author/committer of HEAD, as
    `deploy_site.sh` does.

## What you need to do

1. Open the page locally once in a real browser (Chromium is blocked in the sandbox):
   `venv/bin/python export_vetter_site.py` then
   `cd site_build && python3 -m http.server 8000` → <http://localhost:8000/vetter/>. Load a copy of the
   sheet, score a few senses, download.
2. Open a downloaded file in LibreOffice (e.g.
   `/media/paleos/Warehouse2/Language/Claude/vetter_web_test/new.xlsx`): check the yellow headers, the
   validation (type 7 in a vetter cell), Mean/Decision values, the frozen first row/column, "How to vet".
3. Deploy when ready (not done): `./deploy_site.sh` (builds both exports), then `./deploy_site.sh --push`
   or push from `../globasa-tools` yourself. Optionally link `vetter/` from the Word Viewer page.
4. Consider regenerating the shared sheet with extender 3 so it has spare columns and a Mean over all
   vetters again (decision 3/4); the page copes either way.
5. Push the repository commits listed above when you are happy.

## Not done / limits

- No real-browser test (jsdom only). Safari needs 16.4+ (regex lookbehind).
- The "A accept proposal", pivot, queue and rebuild features of the local page are not in the web page
  (they need the LMDBs and the server).
- A vetter who loads two different files keeps one resumable file (the latest); scores are kept per file
  name + pseudonym.

## Update 2026-11-30 (user requests)
- **Word list decoupled from your own progress.** The view "Words you have not scored yet (per part of speech)" dropped a whole word + PoS once you scored any one of its senses. It is replaced by "Senses you have not scored yet": every word and PoS stays listed; only the senses you scored drop out.
- **Hide rest once one fits** (checkbox, off by default, remembered per browser): once you score a sense 4 or 5 for a word + PoS, its other unscored candidates in that PoS are hidden. Undo brings them back.
- **Ambitransitive verbs:** a verb sense is split by VerbType (transitive / intransitive / intransitive (-cu) / echo-transitive), so each use is scored and hidden separately. Sense id = word + label + VerbType; a score goes only to that VerbType's rows. Cards show the VerbType. Scores autosaved before the split are applied to all of a sense's VerbTypes (labelled fallback in the restore note). Sibling ranking still counts a split sense once, so the ranking stays identical to Python.
- Tests: ranking parity 45,250 identical, 0 differ (1,193 split verb senses from 596 Python senses not compared); round trip PASSED, including an ambitransitive pair (absorbi transitive 5 / intransitive (-cu) 1) landing only on its own rows; UI smoke passed, including the unscored view and hide-rest checks.
- Not changed: the local sense_vetter.py still scores a sense across all its VerbTypes, so push_owner_scores writes the owner's one score to every VerbType row.
