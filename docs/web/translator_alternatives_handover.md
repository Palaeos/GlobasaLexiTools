# Browser translator: per-word alternatives — handover (2026-11-30)

Project A of `~/.claude/plans/i-have-some-projects-jolly-seal.md`, built while you were away.
Nothing is pushed or deployed.

## What was built

The Translation Aide's per-word choices, ported to JS for the browser translator (`web/`):

| File | What |
|---|---|
| `web/src/aide.mjs` (new) | JS ports of `Word Viewer.py` `_parse_biltrans`, `_apply_overrides`, `_finite_verbs`, `_suppress_tense_markers`, `_build_token_info`, and `translateWithChoices()` that wires them into the pipeline. The stream is scanned into unit / blank / `[[wordbound]]` segments and units are edited **in place**, so superblanks, quotes and line breaks survive (Word Viewer.py rebuilds the stream from bare units). |
| `web/src/pipeline.mjs` | `translate(mode, text, setvar, opts)`: optional `opts.hooks.afterBiltrans` / `beforeGen`. `splitPoints()` finds them by tool and arguments: after `lt-proc -b` (or after the `qgb-case.py mark` step right behind it, see below) and before the first `lt-proc -g` after it. No hooks → the old path, unchanged. |
| `web/site/worker.js` | Accepts `{overrides, articles, tenses}` with a translate request, answers with `words`, `gaps` (whitespace before each word, line breaks included), `interactions`, `mode`. Loads `glosses.json` (plain fetch, not the pair cache) for directions into Globasa. |
| `web/site/index.html` | Output as word spans: dotted words with ▾ open a menu of alternatives (with English glosses into Globasa); `un` / `nun` chips (eng→qgb); ∅/a/the article picker on nouns (qgb→eng). Keyboard: Enter/Space opens, Escape closes. Choices are kept when the same text is translated again in the same direction and cleared for new text or a new direction; "Undo all word choices" link; About section explains it. Fallback notes go into the notes box. |
| `web/build_glosses.py` (new) + `web/build.sh` | `dist/glosses.json`: Globasa word → short English gloss from `word-list.csv` (Word Viewer's `_get_gloss` rule: first `;` part without the PoS label; `_italics_` removed; cut at 60 chars). 9962 words, 285 kB (105 kB gzipped). |
| `web/test/aide.mjs`, `web/test/aide_ref.py`, `web/test/aide_page.mjs` (new) | Tests, see below. `web/deploy.sh` now runs both aide tests after parity. |

## Test results

All run niced under `web/test/capped.py` (Node 24 from ~/.nvm; the system `node` is v12 and cannot run the tests).

- **`web/test/parity.mjs`: all 15 modes identical** to native apertium (40 lines each; peak 0.95 GB). The hooks do not change the plain path.
- **`web/test/aide.mjs`: 464/464 checks passed** (peak 0.51 GB), on 15 eng-qgb, 15 qgb-eng, 14 spa-qgb, 14 epo-qgb sentences (3 hand-made + up to 12 gold dev lines each, `AIDE_N`):
  - no choices → output identical to `Translator.translate` (every sentence, every mode);
  - `_parse_biltrans` (Python) and `parseBiltrans` give identical tokens on the same bidix streams; `_build_token_info` and `buildTokenInfo` give identical interactions on the same output;
  - every alternative of every ambiguous word pinned in turn: eng-qgb 26/27 in the output, qgb-eng 48/48, spa-qgb 48/48, epo-qgb 13/13. The one miss (*by* → *yon* in "…sen ton se") is rewritten by a transfer rule; Word Viewer's flow loses it the same way;
  - line count unchanged by every pin; overridden units identical to `_apply_overrides` (spa/epo/qgb-eng; eng-qgb differs on purpose, decision 1);
  - Word Viewer's full `/api/translate` flow (native, its own mode halves, via `aide_ref.py`) vs the browser with the same override: 6/6 identical in words in every mode (exact: eng 6/6, qgb-eng 6/6, epo 6/6, spa 4/6 — the two spa differences are a `|` and quotes Word Viewer drops, decision 4 context);
  - multi-line ("…dog.⏎⏎She eats the apple.⏎He does not run.") keeps 4 lines with a pin; only line 1 changes;
  - chips: `un` → "Mi oko un day myaw."; switched off → default; `nun` on both verbs → "Mi nun oko … Te nun no pawbu."; qgb→eng the/a/∅ → "I eye the good cat." / "a good cat" / default;
  - `_suppress_tense_markers` vs `suppressTenseMarkers` on hand-made streams with `u<vbpr><pres>` / `<neg>` preverbs: identical streams and togglable sets for {}, {eats: nun}, {does: nun}.
- **`web/test/aide_page.mjs`: 20/20** — index.html's own script under a Node DOM shim with real pipeline results: line breaks rendered, ▾ menu lists *bwaw, manbwaw* with glosses "dog, Canidae" / "(male) dog", picking sends the override and the new output has *manbwaw*, un/nun chips send and render, Translate on the same text keeps choices, new text clears them, qgb→eng picker inserts *the*, Enter/Escape, "Undo all".
- Not tested: a real browser (sandbox has no Chromium) — see below.

## Decisions taken while AFK (all labelled in the code)

1. **No choices = the plain pipeline.** With no choices the hooks leave the stream as it is, so the page stays byte-identical to native apertium (parity). Word Viewer.py, by contrast, always drops every English article from the stream and turns the next noun's `<sg>` into `<sp>`; the browser does not touch an article you have not set.
   One exception, kept from Word Viewer.py: a *bare present-tense preverb* emitted by the transfer is dropped unless switched on. The current pairs emit none, so this changes nothing today.
2. **`un` and `nun` now actually work.** In Word Viewer.py both chips do nothing on the current eng-qgb pair: the rtx drops every article (`DP -> [articles]@det NNP`) and never adds `un` for a `<sg>` noun, and it emits no `u<vbpr><pres>` for the simple present, so the `nun` chip never even appears. The port puts the word into the generator's input instead:
   - `un`: `^un<num>$` (Globasa has no `un<det>` in the generator; `un<num>` generates "un") before the noun and any adjectives in front of it: *Mi oko un day myaw*.
   - `nun`: offered on every finite present verb except be/have (Word Viewer's own guard) and will/shall (they get `xa`); `^u<vbpr><pres>$` before the verb, or before its `no`/`si`: *Te nun no pawbu*.
   - The noun/verb is found in the generator input by lemma and occurrence count. If transfer renamed or merged it, nothing is inserted and the notes say `(fallback: ... not found after transfer; not inserted)`.
   - The `un` chip is offered after *any* English article (a/an/the), as in the Aide.
3. **qgb→eng article placement**: before the noun *and the adjectives/numerals before it* ("I eye the good cat"); Word Viewer.py inserts right before the noun ("I eye good the cat"). A noun with both an override and an article gets both (Word Viewer.py drops the article then).
4. **Hook after `qgb-case.py mark`.** That step (right after the bidix in eng/qgb-eng pairs) looks sentence-initial capitals up in the bidix again and restores every reading, which undid a pin on the first word of a sentence (found by the test: `Mon` → Part came out as Element). Word Viewer.py has the same problem; `Word Viewer.py` was not changed (reference only).
5. **Only exact `eng-qgb` / `qgb-eng`** get the chips, as in Word Viewer.py; every mode gets ▾ alternatives.
6. Word-to-interaction mapping in the page: Word Viewer's substring pass lets `.` claim the word `bwaw.`, which overwrote the dog's menu in the Aide; the page keeps the interaction that has choices. `buildTokenInfo` itself is a faithful port (identical output to Python, tested).
7. The article picker shows its current value (as in the Aide), so a chosen "the" appears once as output word and once as the picker label.
8. Glosses: first gloss only, not PoS-aware (as in the Aide), e.g. *funsyongi* shows "operation" in the verb menu. Could be made PoS-aware later.

## What you need to do

1. **Browser test** (Chromium cannot run in the sandbox): `web/build.sh --no-wasm`, serve `web/dist` (e.g. `python3 -m http.server -d web/dist 8000`), open it and try English → Globasa with "I see a big cat and the dog.⏎⏎He does not run." — click the ▾ on *bwaw*, the `un`/`nun` chips; Globasa → English "Mi oko bon myaw." with the ∅ picker. Check dark mode, a phone-width window, copy-paste of the output (chips are `user-select: none`).
2. Deploy when happy: `SKIP_WASM=1 web/deploy.sh` (builds, runs smoke + parity + aide tests, commits into `../globasa-tools/translator/`), then `SKIP_WASM=1 web/deploy.sh --push` once GlobasaLexiTools is pushed (write_sources.py `--check` requires the commits to be public).
3. Optional: decide whether `un` should be offered only after *a/an* (not *the*), and whether glosses should follow the alternative's PoS.

## Commits

- `b547e7c` web: per-word choices for the browser translator (aide.mjs, pipeline hooks)
- `fa9e1d9` web: word alternatives, un/nun chips and article picker in the translator page
- this handover (next commit)

Git here has no user identity configured in the session; commits used the author of the previous commit (as `web/deploy.sh` does).

## Update 2026-11-30: chips only where marking justifies them (user request)
- **un** is offered (and inserted) only for an English indefinite singular article (a/an, `<det><ind><sg>`) whose noun is singular (`<n>…<sg>`). No chip after "the", before plural or uncounted nouns; a forced "un" choice there is ignored. The interaction carries `noun_idx`, so the page puts the chip on exactly that noun.
- **nun** was already limited to English finite verbs tagged `<pres>` (not be/have/will/shall).
- Tests: aide.mjs 467/467 (new checks: no chip on the/plural/uncounted, forced un on "the" and on a plural is not inserted; the Word Viewer token-info reference gets the same filter), aide_page.mjs 20/20.
- **Later the same day (user):** un/nun/hin/den are never in the default output; they are offered only so a translator can keep information Globasa leaves unmarked. "the" now offers **hin** or **den** (as in Vanege's stories), inserted as `^hin<det>$` / `^den<det>$` before the noun and its adjectives only when chosen ("Mi oko hin day bwaw"). Interactions carry `options` (`["un"]` or `["hin","den"]`); `articleChoice()` replaces `unNoun()`. Tests: aide.mjs 471/471, aide_page.mjs 22/22, parity all 15 modes identical.
- **hin un / den un (user, 2026-11-30):** "the" before a singular noun also offers *hin un* and *den un* (demonstrative + number kept, "Mi oko hin un day bwaw"); before a plural noun only hin/den. Tests: aide.mjs 473/473, aide_page.mjs 22/22, parity 15/15 identical.
