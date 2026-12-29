# Print script: progress while unattended

Plan: `~/.claude/plans/mossy-dreaming-bentley.md`. One entry per milestone, newest last.

## M0 Memory safety (done)
- **Freeze root cause:** a run with an 8,998-glyph pool needed about 10–14 GB:
  - K×K tables for 5 slots (D, Q, rotated, close, strict), reduction tables with K×K `uint64` and float64 temporaries built on import, and a Rust copy of every stacked table per rule combination;
  - `memlimit.py` caps at 40% of total RAM (12.4 GB), ignores the ~10 GB already in use, and can't stop native code at once.
- **New `print_script/membudget.py`:**
  - the budget is min(40% of RAM, MemAvailable − 3 GB);
  - every heavy stage prints its estimated peak and stops *before* allocating if over budget;
  - RLIMIT_DATA backstop (budget + 1 GB), so oversized allocations fail at once instead of swapping.
- **Lower peaks:**
  - reduction tables are lazy (only `assign.py` uses them), built in row blocks in float32;
  - Rust `anneal_slot` borrows the numpy buffers (zero copy; C-contiguous required and checked);
  - `pool_max` is back to 5,500.
- **Verified:** glyph_pool estimated 1.9 GB, measured peak 2.4 GB, 80 s. All 5 Rust-vs-Python search tests pass.

## M2 Statistics (computed; not yet wired into the search)
`print_script/slot_info.py` → `out/slot_info.json`. Choice when the slot is filled, Miller–Madow (95% bootstrap interval over the 24 sources), NSB, effective alternatives, and choice given the first consonant:

| Slot | bits | interval | NSB | alternatives | given first consonant |
|---|---|---|---|---|---|
| first consonant | 4.05 | 4.00–4.07 | 4.05 | 16.5 | — |
| final | 2.40 | 2.35–2.42 | 2.40 | 5.5 | 1.93 |
| vowel | 2.28 | 2.27–2.29 | 2.28 | 4.9 | 2.12 |
| r/l/y/w mark | 1.91 | 1.86–1.94 | 1.90 | 3.7 | **1.08** |

- **The estimators agree within 0.06 bits,** so the corpus is large enough for these quantities.
- **Layout implications:**
  - the r/l/y/w mark is clearly the low-choice part, especially given the first consonant (*tr pr kr bl*), so it should be small or marginal;
  - a filled final carries slightly more choice than a vowel.
- **Surendran–Niyogi functional load** ranks pairs much as the current misreading measure does (Spearman 0.93 first consonant, 0.96 vowel, 0.86 final, 1.0 mark). Kept the current measure; the comparison is recorded here.
- **Top biphones:** *tr pr kr sy bl* (first consonant + mark), *ka li ta ma sa*, *en an in on ul*.

## M1 Pending work stabilised (done)
- **Full pipeline on the hand-made block layout** with the new strokes (sweeps, hooks, ticks), at most 2 segments and 2 pen strokes per glyph, and consonants filling their slot. Pool 5,500 shapes.
  - Without the tengwaritis cap, 11 of 20 consonants use the stem template, since a stem is an easy way to fill a slot both ways. The cap (4) costs 8% (λ ≈ 0.09).
  - Memory: rule search estimated 2.3 GB, peak 2.0 GB.
- **Commits:** `5b91b9c` (zero-copy Rust), `0d75c8b` (memory safety, strokes, two-stroke glyphs, slot fill), `21ec88f` (slot information).

## M3/M4 Layout search by dynamic programming (done)
`layout_search.py` → `out/layouts.json`, using `layout_dp.py` (checked against brute force: 13 tests pass).
- **Slot cost tables:** a reduced pool of 2,000 shapes, rendered in zones of every size on a 1/8-em grid (64 sizes, cached). One observer scale for all sizes. The Rust search runs per slot and stroke style (square, square + arcs, full), with the hard constraints and letter frequencies given filled. Takes 7 min, peak 1.9 GB.
- **First run exposed two missing constraints** (now added):
  1. **Minimum zone size, 2 grid steps (0.25 em).** A 1/8-em zone leaves 1/16 em after the gutter, less than the pen, and letters there differ only by blob position. The DP had built four vertical strips per block.
  2. **Zone proportions by choice:** at most 1:2 for the first consonant, 1:4 for vowel and final, unrestricted for the r/l/y/w mark, so only the low-choice part may become a thin marginal band.
- **Results:**
  - **The square style is infeasible everywhere:** straight lines alone can't give 20 distinct consonants that fill their zones.
  - **The best square block (cell 1.0 em, full style) is Hangul-like:** first consonant on the left (0.5 × 0.75 em), the r/l/y/w mark as a thin band above it (0.5 × 0.25), vowel top-right and final bottom-right (0.5 × 0.5 each). It follows the statistics: the low-choice mark is marginal, and the final, with as much choice as the vowel, gets an equal zone. Legibility 5.98, area 1.60 per syllable.
  - **Linear layouts are more compact at equal legibility,** because they only spend width on the parts a syllable has and use Latin's tighter line pitch (1.35 against 1.6 em, working values). The best within the budget: linear, square + arcs, x-height 1.0 em, first consonant 0.625 em, mark 0.25, vowel 0.375, final 0.25. Legibility 5.78, area 1.39.
  - **The hand-made layout is infeasible under the new minimum:** its r/l/y/w zone is only 0.16 em tall, so the current marks were too small. **Decision** (for review): the legibility budget now refers to the best square block.
- **The slot cost tables aren't perfectly monotone in zone size** (search noise; 6–30 cells per slot). The DP uses a monotone envelope for every part except the first consonant, whose letters must fill their zone.

## M5 Finalists through the full pipeline (done)
`finalists.py` → `out/layout_<n>.json`, `out/finalists.json`, and three runs on `review.html` (`2026-11-29_164710`, `_165219`, `_165741`). Total 15.5 min, peak 2.4 GB.

| # | Layout | Final cost | Tengwaritis cap |
|---|---|---|---|
| 2 | most legible block: cell 1.25 em; first consonant left (0.625 × 1); mark band top-right; final and vowel side by side below it | 4.152 | met (λ 0.08) |
| 1 | **square block, Hangul-like:** mark band above the first consonant; vowel over final on the right | **3.989** | met (λ 0.09) |
| 0 | linear, square + arcs: four full-height letters in a row | 7.114 | **not met** (5 letters even at λ 10) |

- **The linear finalist is the most compact** and looks like a compact alphabetic script. But with only lines and arcs, its full-height zones leave too few non-stem shapes for 20 consonants: the tengwaritis cap can't be met there, and that drives its high final cost.
- **The square block reads like an abugida,** with small vowel marks top right; its texture is airier and less even.
- **For your review:** compare the samples on `review.html`. The layout search favours linear on area and the square block on final cost once the coupling between first-consonant and reduced forms is included.
- **Note:** `out/` and the cache now hold finalist 0 (it ran last). A plain `make -C print_script` (no layout) rebuilds the hand-made layout's tables first (~1.5 min).

## M6 Pixel-first glyphs (binary done; SDF running)
`pixel_glyphs.py` → `out/pixel_glyphs.json`, `out/pixel_key.png`. Layout: the Hangul-like square block from the DP, at 16 px per em. Zones: first consonant 7×11 px, mark 7×3, vowel and final 7×7.
- **Constraints (all hard):**
  - 1-px strokes, one connected shape, at most 2 strokes, open counters;
  - easy to write: at most 4 corners, no near-retrace sharper than 20° (sharp *A*-like apexes allowed, your request);
  - first consonants fill their zone; no 180° twins; strict pairs kept apart.
  - Geometry from **digital straight segments**, and complexity measured on the rendered traced form, so staircases count as no detail (your question on assessing shapes cleanly on a grid).
- **Results** (same observer and cost; all glyphs valid, no constraint broken):

| Slot | Pixel font | Traced print form | Current stroke alphabet |
|---|---|---|---|
| first consonant | **5.28** | 6.87 | 8.85 |
| r/l/y/w mark | **1.23** | 1.27 | 1.45 |
| vowel | **2.07** | 2.78 | 2.72 |
| final | **1.89** | 2.05 | 2.34 |

- **The pixel font looks like a genuine sprite script.** The marks became the simplest shapes (a tick, two corners, a small box), as low choice predicts. The traced print forms are angular, because the straight-segment tracing has no curves yet. A few first consonants still look scribbly.
- **Bug found and fixed:** invalid rasterised starts were "repaired" by random pixel flips, which leaves noise; such starts are now seeded from other valid pool shapes (`.wolf/buglog.json`).

### M6 SDF + dual contouring: first run (invalid comparison, fixed)
`sdf_glyphs.py`: start from the pixel font's distance fields; Adam, L-BFGS and Muon for 300 iterations each; outline by 2-D dual contouring.
- **Optimisers:** L-BFGS gave the lowest loss on first consonant, mark and vowel (2.19, 1.03, 1.58) but stalled on finals (line search). Adam was best on finals (1.29). **Muon was consistently second:** competitive, never best, which fits its design for weight matrices.
- **But the glyphs became ink blobs.** Perimetric complexity is lowest for filled shapes and nothing limited stroke thickness. Topology also broke (only 8–11 of 20 first consonants stayed valid). So those low outline scores are not a fair comparison.
- **Fix:** a thickness constraint (φ may not go deeper than half a stroke inside the ink). Rerun after the finalists. A differentiable topology term remains an open item.
- **Calibrated on real scripts** (your rule: constraints must let SDF versions of Latin, Kana etc. pass). `calibrate_sdf.py` → `out/sdf_calibration.json`, using DejaVu Sans (52 Latin), M+ 2c (92 Kana) and Nanum Gothic (28 Hangul) letters in the 7×11 px first-consonant zone.
  - Thickness ceiling = **1.62 px** (Latin's 95th percentile). My first guess, 0.75, would have rejected most Latin letters; a blob is ~3.5 px deep, so blobs stay excluded.
  - Up to **2 parts** (Latin 100%, Kana 91%, Hangul 89%). The pixel font's "one connected shape" rule is relaxed to match: Latin *i* *j* and Kana ハ ニ have two parts.
  - The Eikonal residual of real fields is ~0, which confirms that penalty.
  - Your design rules (at most 2 strokes, easy writing, slot fill) are deliberately not calibrated.
- **Reference sheet** (your request): `reference_sdf.py` → `out/reference_sdf.png`. Latin, Hiragana, Katakana and Hangul letters as low-resolution SDF fonts in the 7×11 px zone (16 px/em): their pixel sign pattern, and the shape dual-contoured from the field. They stay recognisable; notches remain only where strokes are about one pixel wide.
  - The first version showed **wedge artifacts** (C, D, O): greedy loop tracing joined the wrong loops at saddle cells. Fixed by reconstructing the shape as the union of dual quads (`sdf_lib.dual_quads`), now also used by `sdf_glyphs.py`.
  - **Better rendering** (your request): `sdf_lib.render_sdf` displays the fields as SDF fonts are actually rendered (Green 2007: bilinear field, one-pixel smoothstep). It's smoother than the dual-contoured shapes, especially on curves; the sheet now shows sign pattern, SDF rendering and dual-contoured shape. Single-channel SDFs round corners slightly; multi-channel SDFs (MSDF, Chlumský 2015) would keep them (not implemented).
  - **Typographic scaling** (your request): reference letters were stretched to fill the zone. They're now set at 16 px/em at their natural size and position: Latin on a shared baseline with x-height, ascenders, descenders and proportional advances; Kana and Hangul in their em squares. At this scale the SDF rendering looks like real text.
  - **Recalibrated at that scale** (half the thickest stroke, 5th/50th/95th percentile): Latin 0.75/0.90/1.01 px, Kana 0.88/1.08/1.23, Hangul 0.62/0.71/0.77. The SDF thickness ceiling is now **1.23 px** (the largest per-script 95th percentile); stretching had inflated it to 1.62. Parts ≤ 2: Latin 100%, Kana 91%, Hangul 89%.

## Generalised tengwaritis cap (your feedback: "too much tengwaritis")
- Template families come from each shape's strokes (stem-like, bar-like, where the other strokes sit, loop). The earlier linear finalist had 12 of 20 first consonants in one family.
- Cap: at most 4 per family, with one Lagrange multiplier per family (subgradient updates). Finalists rerun (`review.html` runs `2026-11-29_172227`, `_172747`, `_173311`):

| Finalist | Final cost | Template caps |
|---|---|---|
| square block (Hangul-like) | **3.761** (before 3.989) | met: largest family 4, 8 families |
| most legible block | 4.001 | met: largest family 4, 8 families |
| linear, square + arcs | 5.568 | not met: largest family 6, 6 families |

## Smallest comfortable size per script (your request)
`script_sizes.py` → `out/script_sizes.json`. An ideal observer in screen pixels: real pixel coverage at s px/em, eye blur 0.6 px, white pixel noise calibrated so Latin lowercase at 16 px/em has 1% identification error.
- **Results:** Latin lowercase 16 (anchor), capitals 14, Hiragana 11, Katakana 12, Hangul syllable blocks 17 px/em. These are relative estimates from one model and one calibration point.
- A first version used the cycles-per-em observer, which is nearly scale-invariant and gave Kana 8 px/em: the eye and the pixel grid must be physical.
- **This is the measure your goal needs:** a passage's pixels = area at 1 em × (comfortable px/em)². Our script's alphabets should be scored this way next.

## Your goal: fewest pixels per passage at comfortable reading (hybrid SDF + pixels)
`hybrid_glyphs.py` → `out/hybrid_glyphs.json`, `out/hybrid_key.png`, with `pixel_lib.py` (shared grid geometry).
- **Method:**
  - the SDF at 32 px/em holds topology (started from the pixel font; every step projected back: parts and counters unchanged, at most 2 strokes, writing rules, calibrated thickness, zone fill);
  - screen pixels at s px/em (coarser) judge distinctness through the calibrated screen-pixel ideal observer.
- **Result on the Hangul-like square block:**
  - **comfortable size 20 px/em,** set by the **r/l/y/w mark** (7×3 px at 16 px/em: 7.85% identification error; every other slot ≤ 1%);
  - **the six-sentence passage needs 175,000 px² against 95,800 px² in Latin letters at 16 px/em, i.e. 1.83× as many.** Causes: a full cell per syllable, block leading 1.6 against 1.35, and the mark forcing a larger size.
- **Flaws found:**
  1. The objective weights confusions by misreading cost, and the mark's costs are tiny, so the optimiser traded its distinctness away (5.8% → 7.85%). The objective must target the goal directly: the worst slot's identification error sets the size.
  2. The topology projection rejects almost every first-consonant step (5,940 of 6,000), mostly through the fill check on the finer grid.
- **Next (proposed), M7: optimise the goal metric end to end.** Pixels per passage at the comfortable size, set by the worst slot, inside the layout DP: zones sized by what each part needs to reach the comfort threshold (the mark small but not a bottleneck, or marginal), variable cell widths, each tradition's leading. Then the hybrid with a worst-slot objective and a looser fill check.

## Committed structure + same syllable in Latin (provisional: glyphs optimised 4 steps only)
- **Structure (your request):** `structures.py`. Glyphs commit to a **block** (cell guide lines) or a **baseline** (body band, per-letter advances, absent parts take no width). At every size the guide lines snap to whole pixels first (hinting); zones, advances and pitch come from the snapped lines. `hybrid_glyphs.py` takes `PRINT_SCRIPT_STRUCTURE=block|baseline`.
  - Objective now: the frequency-weighted identification error at 12–18 px/em (the goal metric), plus misreading and complexity. Zone fill is checked to one screen pixel, and rejected steps are counted by reason (now mostly thickness and writing rules, not fill).
  - Baseline starts are the block pixel font resampled (labelled as a fallback).
- **Same syllable in Latin (your request):** `latin_compare.py` → `out/latin_compare.json`. Every Doxo syllable in screen pixels (advance × line pitch, spacing left out), each script at its own comfortable size.
  - Latin is measured on Globasa's 25 letters, weighted by Globasa frequency: comfortable at **18 px/em** (not 16), because Globasa's frequent letters are Latin's confusable ones.
  - **Block 19 px/em: 565 px² per syllable against Latin 524, i.e. 1.08×.** Baseline 23 px/em: 715 px², 1.36× (its 3-pixel mark and final zones are the bottleneck).
- The full 1,000-step runs were stopped because the machine got hot; long runs are now capped at 2–4 threads with `nice`.

## Optimiser, cleaner shapes, genus, glance (your requests)
- **Optimiser:** L-BFGS (strong-Wolfe line search) on an augmented Lagrangian of the smooth rules (stroke thickness, zone fill, Eikonal), replacing Adam with rejected steps.
  - Topology is kept exactly by a **topology-preserving level set** (Han, Xu & Prince 2003): a pixel changes sign only at a simple point.
  - Each outer step is halved until the glyph passes the exact rules (≤ 2 strokes, corners, near-retrace); the field is then redistanced away from the outline.
  - About 360 objective evaluations per slot, under a minute per structure, at 2 threads and `nice`.
- **Cleaner shapes:** Euler's elastica energy ∫(1 + 4κ²) ds of each outline on the 32 px/em SDF (Chan, Kang & Shen 2002), weight 0.25. At 0.5 the baseline structure lost two size steps.
- **Genus ≤ 2** (one counter per stroke): `pixel_lib.MAX_GENUS` in `valid()`. `open_counters()` opens the smallest counters of a start by removing one rim pixel; *m*, *w* and *x* had 3.
- **At a glance:** a second observer keeping coarse shape only (Gaussian low-pass at 1.5 cycles/em, half the ~3 cycles/letter band of letter identification, Solomon & Pelli 1994), its noise calibrated so Latin lowercase at 16 px/em has 1% error. Its log error is in the objective (weight 0.03) and reported per slot.
- **Result (per syllable, each script at its comfortable size; Latin = the 25 Globasa letters at 18 px/em):**

  | | comfortable size | px² per syllable | vs Latin |
  |---|---|---|---|
  | baseline | 19 px/em | 494 | 0.94× |
  | block | 19 px/em | 565 | 1.08× |

  Baseline glance errors at 16 px/em: first consonant 0.07%, mark 3.5%, vowel 0%, final 0.05% (Latin 1% by calibration).
- **Open problem: the glyphs don't look good yet.** Baseline finals are smudges in their 4-pixel-wide zone, the vowels are weak, and the first consonants are crude. Topology is fixed by the starts, and the baseline starts are only the block pixel font resampled. Next: starts made for each structure (`pixel_glyphs.py` per structure, or the stroke library), and a minimum zone width so finals can't shrink into blobs.

## Checkpoint: stroke glyphs with a feature-based reader (before going back to the drawing board)
`stroke_glyphs.py` (experimental), `structures.py` (+ Brahmic structure). What it has:
- Letters as at most 2 B-spline strokes, a Latin-calibrated feature reader (line ends, junctions, oriented lines and curves; Pelli 2006, Fiset 2008) plus a glance reader. The screen-pixel reader only sets the size limit.
- Complexity minimised subject to error ≤ ε (mean and worst pair, scaled by functional load); pen 2 px at 16 px/em (early system fonts); the low-resolution rendering must show the same topology.
- Joint consonants: medial and final forms derived by one rule per position (squash / drop the stem).
- Frequency-ordered reassignment, simplification moves, a greedy frequency-ordered construction.

Results were not good enough: letters too similar and too complicated. The thin zones of every structure tested can't hold distinct letters with a 2 px pen, and the greedy construction's exact rules (fill all four edges, derived forms in 3-pixel zones) leave few or no admissible single strokes. Stopped here at your request to rethink letter generation.

## Survey: script principles and layouts to add to the spirit space (2026-11-29, not built yet)
Next session's starting point (`grammar_preview.py`, human feature reader, per-syllable-type layouts).
- **Ethiopic (fidel):** the vowel is a small modification of the consonant itself (a stroke at the mid-right, a foot at the right leg, a ring, a shortened/lengthened leg); 6th order = bare consonant (virama-like). → *Attached-vowel layout:* vowel signs as appendages at fixed anchor points ON the consonant (no bands, no extra height or width); the human reader judges the whole letter + appendage.
- **Burmese (Mon–Burmese):** onset medials *y r w h* are attached marks: *ya* hooks on the right, *ra* wraps around starting on the left, *wa*/*ha* hang below; up to three combine in a fixed order. → Globasa's *r l y w* medials map one-to-one onto this: *attached medial* positions (right bracket, enclosing stroke, below), searched per spirit.
- **Thai / Lao:** vowel signs sit in one of four positions (before, after, above, below) depending on the vowel; tone marks above. → *Vowel position per vowel* (position itself carries identity, as in Pollard), chosen by the optimiser per vowel instead of one band for all.
- **Pollard (Miao):** one vowel letter whose position relative to the consonant (above, upper right, right, lower right) changes the reading. → position-as-feature for reduced signs with a single mark shape.
- **Javanese / Balinese (pasangan), Tibetan, Brahmic conjuncts:** coda/cluster consonants as subjoined reduced forms stacked below. → kept; plus Tibetan-style vertical stacking as a variant.
- **Hangul:** block arrangement depends on the vowel's shape (vertical vowel → beside, horizontal → below) and a final row only when there is a final. → *variable blocks* (zones expand into unused parts), which the fixed blocks lacked.
- **Latin / Shavian / Quikscript:** letters on a body band with ascenders and descenders ("tall", "deep", "short" classes) for silhouette variety. → *extension classes* in the stroke frame (body + optional ascender/descender), costed by eye movement (line height).
- **Cross-script regularities to keep as priors:** cardinal dominance and no cardinal/oblique mixing, vertical symmetry (Morin 2018); junction-type frequencies of natural scenes (Changizi et al. 2006); frequent letters simpler (Han et al. 2022; Kelly et al. 2021).
