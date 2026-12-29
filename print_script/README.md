# Globasa print script

An optimiser for a compact, phonemic block script for Globasa. It turns corpus statistics and a model of
early vision into glyph choices, then renders a Doxo passage so you can judge the result by eye.

## Running it

From the repo root:

```
NOTE="what you changed" make -C print_script
```

This reruns only the stages whose inputs changed, renders `out/key.png` and `out/sample.png`, and saves the
run in `out/history/<time>/`. Open `print_script/out/review.html` in a browser to compare every run,
newest first, with its note, rules, cost and images.

| Command | What it does |
|---|---|
| `make -C print_script` | Full pipeline: statistics → pool and observer → search → render → snapshot |
| `make -C print_script free` | The older search, where reduced forms are chosen freely (minor-gated) instead of by rule |
| `make -C print_script test` | Rust vs Python search tests |
| `make -C print_script rust` | Rebuild the Rust search (in your own shell, with cargo on PATH) |
| `make -C print_script clean-cache` | Delete the observer tables (several GB); the next run rebuilds them |

Typical times on the CPU: observer tables about 2–4 min (only when `glyph_pool.py` or `topo.py` change),
search about 2–4 min (all rule combinations, Rust), render and snapshot a few seconds. Without the Rust
module the search falls back to Python, roughly 10× slower, and labels the run as a fallback.

`print_script/cache` is a symlink to `/media/paleos/Warehouse2/Language/Claude/print_script_cache`, because the repo disk is nearly full.

## Pipeline

| Stage | Script | Output |
|---|---|---|
| Block grammar and morpheme segmentation | `blockgram.py` (imported) | — |
| Corpus statistics | `block_stats.py` | `out/block_stats.json`: slot rates, per-slot misreading %, boundary rates |
| Glyph pool and observer | `glyph_pool.py` (+ `glyph_lib.py`, `topo.py`) | `cache/`: pool, complexity, blob and small flags, distance tables upright and rotated |
| Search | `assign_rules.py` (+ `problem.py`, `search.py`, Rust `globasa_fast.anneal_slot`) | `out/assignment.json`, `out/rule_combinations.json` |
| Render | `render_sample.py` | `out/sample.png`, `out/key.png` |
| Snapshot | `snapshot.py` | `out/history/<time>/`, `out/review.html` |
| Stroke coverage (on demand) | `stroke_coverage.py` | `out/stroke_coverage.png`: Katakana, Hiragana and Hangul letters drawn from the stroke vocabulary |

## Settings worth changing

Settings are constants at the top of each script, as elsewhere in the repo.

| Where | Setting | Effect |
|---|---|---|
| `glyph_lib.py` `PARAMS` | `boxes` | Slot layout inside a block (onset, medial, vowel, final, half) |
| | `pen`, `px` | Stroke width and render resolution |
| | `max_strokes`, `max_pen_strokes` | At most 2 segments and 2 pen strokes per glyph |
| | `sweeps`, `kana_hangul_strokes`, `sweep_bulge`, `hook_len`, `tick_len` | Stroke vocabulary: arcs, plus the sweeps, hooks and ticks of Katakana, Hiragana and Hangul |
| | `pool_max` | Cap on the pool (memory grows with its square); the earlier shapes and every single stroke are always kept |
| | `min_extent`, `small_max_strokes` | Full glyphs must span their slot; small marks and dots (vowels and reduced forms only) |
| | `min_counter_pens` | How open a loop must stay (bans ink-filled lenses) |
| | `cycles_per_block`, `orientations` | The Gabor observer |
| `problem.py` | `CONFUSION`, `TIE`, `FLOOR` | Weight of look-alikes against simplicity; tie-breaker (writing time); baseline risk for every pair |
| | `STRICT_PCT`, `STRICT_TAU` | Hard constraint: pairs with misreading ≥ `STRICT_PCT` % must be ≥ `STRICT_TAU`·τ apart (upright and rotated) |
| | `HARD_TAU`, `TAU_FACTOR` | Glyph pairs too alike to coexist at all; distance scale of the penalty |
| | `RESTARTS`, `STEPS`, `T0`, `T1` | Search effort and annealing schedule |
| `assign_rules.py` | `RULES`, `EXCEPTION` | Reduction rules tried per position; cost of a letter the rule can't reduce |
| | `SUBGRADIENT_ITERS`, `SUBGRADIENT_STEP` | Multiplier updates for the template caps (one Lagrange multiplier per family) |
| `problem.py` | `TEMPLATE_MAX` | Most first-consonant letters in any one template family (stems, bars, where other strokes sit, loop): generalised tengwaritis |
| `render_sample.py` | `MARKS` | The filled punctuation marks and compound separator |
| | `HAIRLINE`, `WORD_SPACE`, `BLOCK_GAP`, `MARGIN` | Spacing: affix and root boundaries, words, blocks, lines |
| | `SOURCE`, `SENTENCES`, `LINE_BLOCKS` | Which passage to render, and the line width |

Changing `glyph_pool.py` (settings or code) rebuilds the observer tables. Changing `problem.py`,
`search.py` or `assign_rules.py` reruns only the search. Changing `render_sample.py` rerenders only.

## Design decisions behind it

These are recorded in `.wolf/cerebrum.md` (2026-11-29 entries). In short:
- **Blocks:** first consonant + r/l/y/w mark + vowel + final (*n l r m s y w*). Diphthongs are a vowel plus final *y/w*. Rare finals go in half blocks.
- **Morpheme boundaries:** blocks are cut at them. Affix and root boundaries get a hairline gap; Latin-hyphenated compounds get the separator mark.
- **Reading order:** rongorongo boustrophedon, with whole lines and blocks turned 180°.
- **Reduced forms** (mark, final, half block) follow from the first-consonant form by one rule per position, like human simplification. They may only remove or collapse features.
- **Hard constraints, not weights,** wherever a requirement is absolute: distinct glyphs, risky pairs kept apart, open loops, the reduction rules.
- **Punctuation and the separator** are a different visual language: solid filled marks.
- **No tengwaritis:** at most `TEMPLATE_MAX` letters in any template family, not only Tengwar's stem with an appendage.

## Rebuilding Rust

```
make -C print_script rust
make -C print_script test
```

`rust/build_fast.sh` uses `cargo` from PATH if there is one (rustup). Otherwise it uses a shared
toolchain in `../.rust`, next to the repo, which `rust/shared_toolchain.sh install` sets up without
root from the distribution's `rustc-1.84` packages. That is what lets Claude's sandboxed shell,
which cannot see `~/.cargo`, rebuild on its own. It builds into the repo venv, from a conda shell too.

## Known open points

- **Writing order** for `keep_start` and `collapse` is estimated top-left first (marked as a fallback). A pen-path generator would make it real.
- **Blocks are top-heavy**, so rotated lines look paired.
- **More human-like letters:** non-accidental-property penalties, Omniglot stroke statistics and an alphabet-coherence term.
- **A Lagrangian budget** for total misreading risk (bisection on `CONFUSION`).
- **A general tengwaritis cap:** with the stem template capped, arches (*n b h*) became the next common family. Cap the share of *any* template (topology plus layout class), not only Tengwar's.

## Layout search (choosing the structure)

The script first commits to a **layout structure** (slots for each part of a syllable), then the letters are optimised to fill it. The structure itself is chosen by discrete optimisation:

| Step | Script | Output |
|---|---|---|
| Choice per slot (literature-grounded estimators) | `slot_info.py` | `out/slot_info.json` |
| Slot cost tables and DP over layouts | `layout_search.py` (+ `layout_dp.py`) | `out/layouts.json` |
| Full pipeline on the best layouts | `finalists.py` | `out/layout_<n>.json`, `out/finalists.json`, runs on `review.html` |

- **`layout_search.py`:**
  - renders a reduced pool (~2,000 shapes) in zones of every size on a 1/8-em grid;
  - computes each slot's best alphabet cost per size and stroke style (square, square + arcs, full) under the hard constraints, with letter frequencies *given filled*;
  - runs a guillotine DP over the cell, where one partition holds all parts so each part keeps its place;
  - runs a 1-D DP for linear (Latin-like) layouts;
  - ranks by text area against legibility. The hand-made layout is scored the same way.
- **`layout_dp.py`** is tested against brute force (`tests/test_layout_dp.py`).
- **Running the pipeline on a layout:** `PRINT_SCRIPT_LAYOUT=print_script/out/layout_0.json make -C print_script`. Its tables are cached separately (the layout is part of the cache key); without the variable the hand-made layout is used.
- **Memory:** `membudget.py` checks every heavy stage before it allocates (budget = min(40% RAM, MemAvailable − 3 GB); `PRINT_SCRIPT_MEM_GB` overrides) and caps the data segment, so oversized runs fail instead of freezing the machine.
- **Smoke test:** `LAYOUT_SMOKE=1 venv/bin/python print_script/layout_search.py` runs a quick end-to-end check.
