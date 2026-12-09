# Shorthand alphabet: information-theory audit and re-optimisation (2026-12-09)

Scope: the alphabet only (letter to stroke). The abbreviation layer is a plan (section 8), not built. The user's decisions are in `docs/shorthand/DECISIONS.md` (source of truth; this file does not edit it). All `shorthand_*` files are untracked on purpose; only this handover is committed.

Files: `shorthand_infotheory.py` (objective), `shorthand_it_search.py` (Dinkelbach + tabu + exact 2-letter LNS + Gilmore-Lawler bound), `shorthand_it_kappa.py`, `shorthand_it_regimes.py`, `shorthand_it_freesigns.py`, `shorthand_it_feasibility.py`, `shorthand_practice_sheet_it.py`; results `shorthand_candidates_it.json`, `shorthand_it_kappa.json`, `shorthand_it_regimes.json`, `shorthand_it_freesigns.json`; sheet `shorthand_practice_sheet_it.pdf` (new file; `shorthand_candidates.json` and `shorthand_practice_sheet.pdf` untouched). Rust kernel: `rust/globasa_fast/src/pair_search.rs` (class `PairProblem`, commit 4719ca5).

## 1. Audit of the old objective (shorthand_optimizer.py, shorthand_word_stats.py, shorthand_bound.py)

| # | file:line | claim | why wrong or fine | fix |
|---|---|---|---|---|
| 1 | optimizer:55 `SIMILAR_MS_PER_PCT = 1000` and :355 `SIM_COST = 1000 * (ERR + RISK)` | a misread costs 1000 ms per % of tokens | information (misread tokens) and time (ms) mixed with no exchange rate; the implied rate is arbitrary. The implied exchange rate was checked against the channel equivocation in a scratch script and is far from any measured value | objective is a rate, bits per ms; any weight on legibility is an explicit kappa with its ms-per-bit exchange rate reported (section 3) |
| 2 | optimizer:148-166 `merge_error`, `ERR` | % misreading if two letters looked **identical** (full merger), context-free majority vote | (a) a similar pair is not a full merger: the real confusion probability eps is small; (b) the error rate P(error) is not the equivocation H(W given readback): Fano only bounds one by the other, and the minority mass ignores how the posterior splits; (c) the ranking by lexicon words needs the lexicon prior, here the lexicon is the decoder | channel `EPS[a,b]` per sign pair; exact H(W given readback) with lexicon decoding (`exact_equivocation`, 2-error enumeration, tail mass reported) |
| 3 | optimizer:184, :346, :350 (`SAME_SIGN_DIST`, `SIMILAR_DIST`, `SIM_PAIR`) | similar = binary tier by distance | a threshold, not a noise channel; two pairs at distance .15 and .01 cost the same | eps from a Gaussian writer error (sd sigma = .033 units) for shape distance; flat eps for topology, size and circle-sense features (ASSUMED, no writer data; sensitivity given) |
| 4 | optimizer:31-32, :37 `MERGING_MS = 400`, `RETRACE_MS = 1000`, `TOP_JOIN_VIOLATION_MS = 2000` | lost distinctness priced as ms | information loss priced as time: no basis | time terms are the real time to keep a join distinct (merge mark 60 ms, retrace avoided by a pen lift 150 ms, assumed); the top-50 rule is a hard rule |
| 5 | optimizer:44 `LOOKALIKE_BANNED_MS = 5000` | identical signs penalised in ms | a hard rule of the user (no shared sign except folds) | hard ban (`CONF` mask) |
| 6 | optimizer:100 `FOLD` (s/z, i/y, u/w) | fold loss unmeasured | never measured | measured: 0.0518 bits per word (all but ~0 in the dictionary, nearly all in names and new words decoded letter by letter), constant over alphabets |
| 7 | optimizer:93 `ERR_LEXICON_SHARE = .5` | half the weight on the full word list | arbitrary; the list counts each word once | source mix `IT_LEX_SHARE` = .1 (text) / .5 sensitivity row (all alphabets drop about 7%, order unchanged) |
| 8 | whole file | no rate | the optimiser minimised ms, not bits per ms | objective rate I / T (section 2) |
| 9 | optimizer:60-62, :78 `DRIFT_WEIGHT`, `HEIGHT_WEIGHT`, `EXCURSION_MS` | per-letter line adherence | contradicts the user's 2026-12-09 decision (no line adherence, words drift) | off by default (`IT_LINE=free`); word-level pitch rule instead; `IT_LINE=old` restores them |
| 10 | shorthand_bound.py | GLB bound on the old cost | bounds ms cost, not a rate; loose (landscape not flat is not proven) | bound on J_rho and a rate bound from it (section 7) |
| 11 | shorthand_infotheory.py `exact_equivocation` | max_err = 2 enumeration | truncates the readback posterior; tail mass is reported (checked, fine) | checked, fine |
| 12 | shorthand_infotheory.py `pair_equivocation` | first-order (pairwise) equivocation used in search | underestimates the exact value by about 10% (new .160 vs exact .176 bits/word in the first runs; old .077 vs .089), the same on every alphabet; every reported rate is exact | checked, fine as search surrogate; documented |
| 13 | shorthand_infotheory.py `build_source` | decoder = unigram lexicon posterior | no sentence context, so equivocation is overstated for running text (conservative); names and new words are decoded with a letter prior | checked, fine, conservative |
| 14 | shorthand_it_search.py (previous version) `optimise` | first Dinkelbach round with rho = None | the T+E-only minimiser had negative rate; the next round used rho below 0 and inverted the info weight (full3.log: rate -1.83) | first rho = best positive start rate (fixed, this session) |
| 15 | shorthand_it_kappa.py, shorthand_it_regimes.py (previous version) | kappa 10 to 1000 | R_kappa = (H - fold - kappa Eq) / (T + E) goes **negative** above kappa about 60 (H is 2.4 bits per letter, Eq .037 bits per letter): the kappa 100 and 1000 runs and all regime scores built on them were meaningless | kappa 1 to 20; regime kappas notes 3 / cursive 5 / board 10 / exams 15 (assumed) |
| 16 | shorthand_it_search.py `contact_w = 1e5` | adjacent-contact penalty in ms | an arbitrary weight standing for the user's hard "no contact" rule, which has no solution together with the others (CP-SAT and tabu both stop at 3 identical-sign pairs, `shorthand_it_feasibility.py`); labelled "(fallback: rules jointly unsatisfied)"; contact is priced, sweep in section 5 | priced, reported as % of joins |
| 17 | shorthand_it_regimes.py (previous version) | ranked all alphabets together | the old candidates break the user's hard rules (section 5), so their rates are not comparable; they topped every regime | rule-compliant alphabets ranked separately |
| 18 | search pitch check on the 2000 commonest forms | proxy for the exact all-words pitch rule | 2000 forms cover 91% of word mass; the rest are longer, so the proxy passes alphabets the exact rule rejects (IT 1 first version: 5.08% against the 5% tolerance) | tolerance x .5 in the proxy (`IT_PITCH_MARGIN`); the final alphabet passes the exact check (3.46%); `IT_PITCH_EXACT=1` uses all forms (5x slower) |

## 2. Objective

rate = (H(W) - H(W given readback)) / E[writing time], reported as bits per second.

- Source W: running text from Doxo_passages.tmx (23 sources, weighted evenly) mixed with the word list (each entry once, share .1). H(W) = 10.70 bits per word, 4.38 letters per word. Text words missing from the word list (share mu = 0.051) are decoded letter by letter.
- Channel: each letter's sign is read through EPS[a,b] (non-zero only for the optimizer's "similar" relation; Gaussian sigma = .033 for shape distance; flat .02 for topology and size; .03 for circle sense). The reader decodes with the lexicon and word frequencies (unigram MAP posterior). Folds s/z, i/y, u/w are written with one sign and their loss is part of the equivocation.
- Time: stroke time (Cao and Zhai power law plus speed-curvature) plus join times (blunt 60, rounded 15 ms, circle on a line 30, error-prone angle 10), the merge mark (60 ms) and the cost of avoiding a retrace (150 ms), soft runs 60 ms.
- Effective rate: I / (T + E), where E is the user's non-informational ergonomic terms in ms (variety, Latin tie-break, simplicity order, size order). The line terms are off (user, 2026-12-09).
- Legibility weight: R_kappa = (H - fold - kappa Eq) / (T + E). **Exchange rate:** at kappa 1 the alphabet pays 285 ms of effective writing time per bit per letter of information (kappa/rho); kappa 3: 880; kappa 10: 3250; kappa 20: 7700. A misread bit is therefore priced from "equal to a bit not read" (kappa 1) to 27 times that (kappa 20). The best alphabet does not change anywhere in kappa 1 to 20 (0 letters differ), so the choice of kappa only moves the scores, not the alphabet.
- Hard rules (the user's): no identical signs, the top-50 joins neither merge nor retrace, no ink contact between letters two apart (triples), words move right, word range within the pitch (5% mass tolerance), no lifts inside a word (every pair is joined). Adjacent-letter contact is priced, see 1 #16.
- Search: Dinkelbach outer loop around tabu (single-letter moves and swaps, incremental deltas, exact third-order terms on the 20 best moves) and the exact 2-letter LNS (all 148 x 148 sign pairs per letter pair, BSA-style order by cost contribution). **No annealing.** Hard rules: big-M ranking (1e9 per violation), exactly as the Python reference. Final reports use the exact evaluation.

## 3. Old versus new, per regime

Same objective, legibility-weighted R_kappa in bits per second (higher is better), channel and writing-time scaling per regime (notes: sigma .04, flat eps x1.5; exams: sigma .05 including an unfamiliar hand, eps x2, pitch 8.5 mm; board: 40 mm strokes, arm time scale, distance blur; cursive: default channel). Regime kappas (assumed): notes 3, exams 15, board 10, cursive 5.

| alphabet | rule violations | notes | exams | board | cursive | ms/letter (paper) | ms/letter (board) | Eq bits/word (cursive) |
|---|---|---|---|---|---|---|---|---|
| Old 1 (annealed) | 1 pair, 62 triples, pitch | 4.42 | 3.53 | 2.60 | 4.40 | 222 | 533 | .140 |
| Old 2 | 1 pair, 136 triples, pitch | 5.31 | 4.28 | 2.93 | 5.27 | 216 | 523 | .141 |
| **IT 1 (new)** | **none** | 3.32 | 1.98 | 1.99 | 3.29 | 227 | 533 | .212 |
| IT 2 (contacts x10) | none | 3.19 | 1.82 | 1.91 | 3.15 | 226 | 534 | .221 |

Default mix notes .4 / exams .25 / board .2 / cursive .15 (weighted geometric mean): among rule-compliant alphabets IT 1 2.63, IT 2 2.49. IT 1 is best under every mix tried (no exams, notes-heavy, exam-heavy, board-heavy, cursive-heavy, equal). The old alphabets score higher, but only because they break the user's hard rules (next section). **Proposed default mix** (not decided by the user): notes .4 / exams .25 / board .2 / everyday .15; the ranking does not depend on it.

Pure rate (no ergonomics, default channel): old 10.88 bits/s, new 10.57 bits/s, 3% lower; ergonomic ms 309 (old) versus 458 (new); old cost (the old objective) 6348 versus 6722.

Noise sensitivity of the effective rate (new / old): default 3.50 / 4.55; careful writer 3.53 / 4.57; sloppy 3.45 / 4.52; very sloppy 3.39 / 4.47; lexicon share .5 3.25 / 4.22; merge mark 120 and retrace 300 ms 3.46 / 4.48; merge mark 30 and retrace 75 ms 3.52 / 4.58. Re-optimising for contact weight 1e6 gives 3.37 (6 letters differ), for very sloppy 3.39 (0 differ): the alphabet is robust to noise.

## 4. The new alphabet (IT 1)

| letter | sign |
|---|---|
| a | line, small, start 0 deg |
| e | line, large, start 0 deg |
| i | line, large, start 45 deg |
| o | S-curve (-), large, start 315 deg |
| u | line, large, start 315 deg |
| t | semicircle (-), large, start 0 deg |
| s | S-curve (-), large, start 0 deg |
| m | semicircle (-), small, start 45 deg |
| l | S-curve (+), large, start 45 deg |
| r | S-curve (+), small, start 0 deg |
| k | S-curve (+), large, start 0 deg |
| g | semicircle (+), large, start 45 deg |
| d | hairpin (-), small, start 90 deg |
| n | semicircle (+), large, start 0 deg |
| p | loop (-), small, start 90 deg |
| b | loop (-), large, start 270 deg |
| f | semicircle (+), large, start 315 deg |
| v | circle (+), small, start 0 deg |
| j | hairpin (-), large, start 90 deg |
| c | line, large, start 90 deg |
| h | circle (-), small, start 0 deg |
| x | semicircle (-), large, start 45 deg |

(+/-: turning sense; z, y, w use the s, i, u signs.) Practice sheet: `shorthand_practice_sheet_it.pdf` (IT 1, IT 2, Old 1; 8 pages; print at 100%).

## 5. Why the old alphabet scores higher (resolved)

The interim finding: Old 1 reached an effective 4.55 bits/s against the search's 3.5 to 3.9. Causes, tested by relaxing the rules one class at a time (same search, same starts; `diagnostics_old_beats_new` in `shorthand_candidates_it.json`):

| run | eff rate bits/s | violations |
|---|---|---|
| Old 1 | 4.55 | 1 identical-sign pair, 62 triple contacts, pitch 11.3%, adjacent contact 3.6% of joins |
| all rules hard (IT 1) | 3.50 | none; contact 0.65% |
| triples, advance, pitch priced at 10 ms | 5.42 | 10 triples, pitch 11.8% |
| identical-sign and top-50 pair rules priced at 10 ms | 9.77 | 6 pair violations |

So: the search was not weaker. Old 1 is not a competing optimum; it is an infeasible point. It breaks the hard rules (the old optimizer priced them), and the rule-priced searches beat it (5.4 with the triple rule relaxed, 9.8 with the pair rule relaxed). The pair rule (no shared sign, top-50 joins clean) is the expensive one: it is worth +6 bits/s of effective rate. Mismatch between first-order and exact equivocation (about 10%) is not the cause: it is the same on both. A rule-obeying alphabet therefore cannot match Old 1 on effective rate. The pure rate loses only 3% (10.57 against 10.88 bits/s); the rest of the gap is the user's ergonomic terms (+150 ms per letter) and more similar sign pairs (Eq .176 against .089 bits/word).

## 6. Rust kernel and timing

`rust/globasa_fast/src/pair_search.rs` (class `PairProblem`, commit 4719ca5): per-letter-pair tables L x L x K x K, unary L x K, allowed mask, big-M hard rules, exact third-order and word-level terms (soft runs, triple contact, advance, pitch, drift) on the best candidate moves, tabu with incremental deltas, exact 2-letter LNS in BSA order, starts in parallel on a rayon pool capped at 2. The Python search calls it when present and prints "(fallback: globasa_fast has no pair_local_search [PairProblem]; Python reference search)" when not (`IT_RUST=0` forces the fallback). Costs are asserted equal on the three old alphabets, the descent start and three random ones.

Timing per Dinkelbach pass (14 starts x 6000 tabu iterations): Python above 20 minutes (10 starts on one thread each had not finished a pass after 20 minutes); Rust 66 to 68 s on 2 threads with the 2000-form pitch check, 306 s with all 10156 forms. Microbenchmark, 300 iterations plus LNS: Python 7.0 s, Rust 0.51 s (14x). The full sweeps (contact weight, relaxations, kappa, sensitivity re-optimisations) became possible with this.

## 7. Solver gap

Gilmore-Lawler bound on J (higher-order terms dropped): J incumbent 2691, bound 168: 93.8% gap. Rate bound over all rule-obeying alphabets: at most 14.6 bits/s effective (gap 76%), derived by dropping the pair terms. The GLB is useless at this size (all 148 signs stay in every domain). So optimality is **not** proven: the evidence for a good optimum is that different starts, kappa 1 to 20 and noise settings converge to one alphabet (kappa runs differ by 0 letters), and that the contact sweep (weights 1e4 and 1e5) finds neighbouring alphabets with 3.5 to 3.7 bits/s. A CP-SAT proof is not attempted.

## 8. Free signs and the abbreviation layer (plan)

Free signs (`shorthand_it_freesigns.json`, IT 1): the stroke inventory has 29 visible sign classes; the 22 letters use 22; **8 are free, none clean** (all lie within the writer-noise channel of a letter, eps .01 to .02): two large semicircles (215 ms), three hairpins (243 to 291 ms), two large circles of opposite sense, one more semicircle. All are slow (215 to 291 ms) and touch the common letters. So there is practically no room for new letter-sized strokes; the abbreviation layer must use other devices.

Plan (not built; information-theory criterion, standard and personal tiers kept apart):
1. Standard tier: contractions and frequent words/affixes fixed by the shorthand's definition; the examiner knows them. Criterion: an abbreviation a is worth it if its saved time exceeds its added equivocation priced at the regime exchange rate: gain = freq(a) * (T(full) - T(abbr)) - kappa/rho * freq(a) * dEq(a) > 0, with dEq from the same channel and lexicon decoder (abbreviation read in context). Greedy by gain per sign used, with an inventory budget.
2. Personal tier: the same criterion on the writer's own text; counted as unreadable in the exam regime (so zero gain there), self-readable in notes.
3. Devices that do not use the 8 free strokes: size (small/large already carries a 1-bit class), position relative to the previous letter, a short mark after a word (delayed marks only if they pay), and the weakly similar free classes only where context separates them (their eps is in the channel).
4. Measure: re-run `shorthand_it_search` with the abbreviation inventory as extra signs (each word class a source symbol), regime by regime.

## 9. Decisions applied (DECISIONS.md)

Alphabet, not blocks; orthic with vowels in the stream; cursive-like use (legibility weighted, kappa 1 to 20, normal writer is the main case); lecture regimes and exams (section 3) with one alphabet; no line adherence (line terms off, word-level pitch rule per regime 2.5 / 2.125 / 3.0 / 2.5 units); no lifts inside a word (`IT_JOIN=join`, the lift mode stays opt-in for comparison only); no connector hairlines, join-only loops or delayed strokes (none in the inventory); "never" pairs v/w, s/z, final m/n carry no extra floor; no annealing; no licensed resources. Not applied: the 2026-11-07 "50 commonest pairs may not merge" holds hard; adjacent contact priced (fallback, 1 #16).

## 10. Open questions for the user

1. Regime kappas (3 / 15 / 10 / 5) and the default mix are assumptions; the alphabet is the same for all of them.
2. Are the old "no contact between letters" and "no shared sign" rules to remain absolute? The pair rule costs about 6 bits/s of effective rate when relaxed (9.8 against 3.5): a relaxation to "similar" signs for rare letters might be worth a decision.
3. The 8 free strokes are all similar to existing letters: accept the abbreviation layer with size/position/mark devices, or free a few more strokes by merging a rare letter pair?
4. Channel parameters (sigma .033, flat eps .02, .03) are assumed; a small writing sample would calibrate them.
5. Whether the `shorthand_*` files and the Rust kernel's use go into git (the kernel is committed; the Python callers are not).
6. Proposed addition to DECISIONS.md: "regimes: weighted geometric mean of per-regime R_kappa; kappa 1 to 20; rule-violating alphabets are ranked separately".
