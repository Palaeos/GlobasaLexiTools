# Print script as a bitstream: handover (AFK run, 2026-12-08)

## The idea

These rules come from the user, 2026-12-08:

- A letter is a codeword of visual features, one bit per feature.
- A feature's variants never separate a minimal pair.
- One bit means "practically hard to tell apart". Moving a bar or stem one position is a 1-bit step.
- Symmetries are bit permutations. A letter is symmetric exactly when its bitstream is invariant under that permutation.
- Simple letters are encouraged through Huffman code lengths.
- Marks share the bitstream: a mark's bit is reserved. A dot-above marker in Latin would break i and j.
- Medials carry few bits, so they get simpler markers.
- The virama exists because the vowel slot's empty codeword goes to a.

**Default base since 2026-12-29: letters _n50xyC1_c (n50x with a tidier y), signs out/sign_set_h1.json** (baseline out/saccade_infon50xyC1_h1.json; before: _w10bn6_c with sign_set_f1). Nothing of 2026-12-29 is committed. All results below are model results; adopted is only what DECISIONS.md lists.

## Pipeline (print_script/)

| Script | What it does | Output |
|---|---|---|
| feature_code.py | Sets up the code space and calibrates it against the reader (below) | out/feature_code.json |
| code_assign.py | Assigns codewords to the onset letters (below) | out/code_assign{TAG}.json, .png |
| block_code.py | Collision audit plus medial-marker search on the block canvas (below) | out/block_code.json |
| coda_code.py | Assigns coda codewords in the narrow coda slot (below) | out/coda_code.json |
| headline_render.py | Renders the passage with a code set (below) | out/fonts/headline_v5_code.png |

**feature_code.py**
- 9 stroke features: stems L C R, bars T M B, diagonals P (/) and N (\), ring O.
- The set is closed under the 8 symmetries of the square; each symmetry is a bit permutation, and the script asserts this.
- 495 connected letters with at least 2 features, plus the bare ring (null onset only). 125 orbits.
- Reader salience per flip gives the bits: side stroke 1.68, centre line 2.06, diagonal 1.98, ring 5.74. So sides, centre lines and diagonals are 1 bit each and the ring is 3.
- Bit distance = cheapest path through feature flips and 1-bit position moves.
- Rank correlation between bit distance and reader distance: .585.
- The main mismatch: a letter and its turned or mirrored twin look alike (likeness .47) but sit about 3 bits apart.

**code_assign.py**
- Assigns codewords to the 21 onset letters (20 consonants and ∅).
- Cost: reader misreads weighted by minimal pairs, plus Huffman excess (bits beyond the letter's Huffman length), plus crossings (`CROSS_W`), plus reserved bits (`RESERVED`, `RES_W`).
- Rules: minimal pairs at least 2 bits apart. With `SHAPE_MIN=2` they must also be 2 bits apart modulo symmetry, so no turned twins.
- Search: annealing restarts, then a steepest-descent polish.

**block_code.py**
- Implicit-headline layout; collision audit and medial-marker search on the block canvas.
- 1-bit level: likeness 2.42e-3. 2-bit level: 4.75e-5. Both are medians of sampled letter pairs.

**coda_code.py**
- Assigns coda codewords for l r m s in the narrow coda slot (4/9 of the letter width).
- 2-bit rule on coda minimal pairs; a soft term keeps each coda related to its letter.

**headline_render.py**
- New hooks: `CODE_ASSIGN`, `CODE_ROW`, `MED_MARKERS`, `MED_GAP`, `CODA_CODE`, `OUT_TAG`.

## Findings

1. **Headline vowel signs take no letter bit.** The dash, ticks and carets were tested at lifts .15, .3 and .45; none reads as a letter's own stroke. The implicit headline is safe.
2. **Dots collide.** The reader treats a dot as a stroke end, so the n dot and any dot marker take the M, B or L bit. Likeness is .004 against the 1-bit level of .0024. The n dot should become a short stroke, or move. No dot markers are used.
3. **Medial strokes collide when close.**
   - At a gap of .08 a medial stroke reads as the letter's middle bar. At a gap of .2 it is free.
   - In the bits-sized slot (.46 × .27 letter heights), one stroke is only about 1 bit from "no medial". No set of 4 markers keeps the medial minimal pairs 2 bits apart.
   - The smallest slot that works is .6 × .35, still inside the onset's height. .6 × .27 and .53 × .3 fail.
   - Markers:

     | Medial | Marker | Strokes (budget) |
     |---|---|---|
     | r | vertical + \ | 2 (1) |
     | y | top bar + ring | 2 (2) |
     | l | vertical + top bar + ring | 3 (3) |
     | w | top bar + / + \ | 3 (3) |

   - Misreads 1.5e-7. The 2-bit rule beats r's 1-stroke Huffman budget.
4. **Letters** (`_block`: shape rule, crossings .5, reserved M/B at .11). Full rows are in code_assign_block.json.

   | λ | Misreads | Bits per letter | Huffman excess |
   |---|---|---|---|
   | 1 | 4.0e-4 | 3.58 | 0.17 |
   | 3 | 7.2e-4 | 3.51 | 0.08 |

   - The Huffman budgets average 4.14 bits per letter.
   - No turned twins on minimal pairs.
   - Only 1 of 8 restarts reaches the best result, even after polishing, so the landscape has many near-equal optima.
5. **Codas.**
   - Fragments of the letter are infeasible for m (RT) and s (PO). A Huffman-simple letter has only single-stroke fragments, about 1 bit from "no coda", and m/none is the heaviest coda minimal pair (6.2e-2).
   - With the coda slot as its own small alphabet:

     | Coda | Codeword | Its letter | Relation |
     |---|---|---|---|
     | -l | LRP | LRPN | a real fragment |
     | -r | LCMP | LCTP | shares 3 strokes |
     | -m | RTO | RT | the letter plus a ring |
     | -s | PNO | PO | the letter plus a diagonal |

   - Misreads 4e-7. The m and s codas are not reductions. They are still not scaled copies, but this is a conflict: Huffman-simple letters leave nothing to reduce.
6. **The passage** (out/fonts/headline_v5_code.png, third column) reads by the model's standards but looks busy:
   - many full rings and X crossings;
   - full-box letters;
   - still a "sea of shapes".

   The 9-feature frame has only full-length strokes, and the reader model doesn't punish this kind of visual noise. A side effect: `MED_MARKERS` replaces the medial signs in the v2 and v5 columns too.

## Open decisions for the user

1. **2-bit rule vs Huffman for medials.** Keep r's 2-stroke marker, or accept 1 bit for r/none?
2. **Coda slot vs reduction.** Codas of simple letters (m, s) can't be both reductions and 2 bits from "no coda". Options:
   - let codas be their own alphabet, as now;
   - give m and s richer letters;
   - relax the 2-bit rule for codas.
3. **The n dot.** Replace it with a short stroke, since dots take letter bits.
4. **Letter-likeness.** Add half strokes (the spirit_variants.py frame: half bars, quarter rows), and a "busyness" term beyond crossings (count of rings, full boxes), before the next assignment run.

## How to rerun

```
cd print_script
nice ../venv/bin/python feature_code.py                     # ~5 min, RAYON_NUM_THREADS=4
SHAPE_MIN=2 LAMBDAS=1,3 RESTARTS=8 ITERS=200000 CROSS_W=.5 RESERVED=M:.11,B:.11 TAG=_block nice ../venv/bin/python code_assign.py   # ~40 min
nice ../venv/bin/python block_code.py                       # audit ~15 min; SKIP_AUDIT=1 MED_H=.6 SLOT_W=.35 for markers only
CODE_ASSIGN=$PWD/out/code_assign_block.json CODE_ROW=0 nice ../venv/bin/python coda_code.py
CODE_ASSIGN=$PWD/out/code_assign_block.json CODE_ROW=0 MED_MARKERS=$PWD/out/block_code.json MED_GAP=.2 \
  CODA_CODE=$PWD/out/coda_code.json OUT_TAG=_code nice ../venv/bin/python headline_render.py
```

Use absolute paths for `CODE_ASSIGN` and the other json paths: relative paths failed after cwd resets.

## Update: circles realize squares; anusvara clearance (2026-12-08, later)

- **No ring bit** (user: "circles should be a way of realizing a square"). feature_code.py has 8 features, 239 letters and 59 orbits.
  - Bits: sides 1, diagonals 1, centre lines 2. Rank correlation .424.
  - The reader sees circle vs square as far above a bit (likeness .002 vs the 1-bit level .021). The variant is a design rule: letters are compared in their square realization, and `ROUND=1` (or `both`) draws all-four-sides letters as circles.
- **`_square` chain:**

  | λ | Misreads | Bits per letter |
  |---|---|---|
  | 1 | 1.09e-3 (ring code 4.0e-4) | 4.22 (3.58) |
  | 3 | 2.1e-3 | 3.84 |

  - Without the cheap, salient ring, the search leans on the X (both diagonals) and boxes. The passage (out/fonts/headline_v5_square.png) is busier.
  - The round realization barely shows: only g and j have all four sides.
  - Medial markers: r = vertical + top bar, y = top bar + ring marker, l = vertical + top bar + ring marker, w = vertical + / + \.
  - Codas: -l MP, -r LRN, -m CMPN, -s LCRTP. Huffman excess 5, and they read as letters (.52).
- **Anusvara:** with -n the vowel sign ends at .55 w and the dot sits at .95 w (gap about 2 strokes; user: it overlapped the vowel marker).
- **Next:** half strokes, and a stronger busyness term (full X crossings, boxes) before trusting any assignment.

## Update: parameterized features (user: "make sure that the features are well parameterized")

feature_params.py is the single definition used by every script.

**Bits** (discrete parameters):
- axis: stem, bar, / or \;
- frame position: 0, .5, 1;
- span: full, or one half with `FRAME=half`, where a full stroke is both halves.

**Variants** (continuous parameters) are checked by feature_code.py against the 1-bit level of .021:

| Variant | Strength | Likeness to plain (median / worst) | Verdict |
|---|---|---|---|
| trim free ends | .15 | .32 / .001 | variant |
| inset from the box | .1 | .19 / .031 | variant |
| slant | .2 | .42 / .26 | variant |
| round (circle for square) | — | .002 | above one bit: a design rule only |

Trim's worst case shows some letters change too much; the per-letter check is still to do.

**Symmetries** are derived from the parameters as feature permutations.

**Regression:** the full frame reproduces 239 letters, 59 orbits and the same calibration, and the codas are unchanged.

**Medial markers** are now the same parameterized strokes on the slot's frame. A ring + top bar is just the square under circles-realize-squares, so the old y marker collapsed. New markers (slot .6 x .35, gap .2):

| Medial | Marker | Strokes (budget) |
|---|---|---|
| r | centre stem + top bar + \ | 3 (1) |
| y | centre stem + middle bar | 2 (2) |
| l | right stem + middle bar + bottom bar | 3 (3) |
| w | left stem + right stem + bottom bar | 3 (3) |

Misreads 2.7e-7.

**Not run yet:** `FRAME=half` with `MAX_FEATS`. It gives 2^16 feature sets, so the reader matrix needs a cap of about 5-6 half strokes and a sampled calibration first.

## Update: crowding, implicit in the bitstream

The user said "the coda and medial letters are too crowded" and "the bitstream should account for crowding implicitly".

**How it works.** `feature_params.slot_names(w, h)` gives every slot its own frame:
- positions per axis = floor(extent / 0.3) + 1, at most 3; 0.3 is .8 of the letters' smallest gap;
- diagonals only where they meet stems and bars at 30 degrees or more.

A crowded form can't be written, so a slot's bits are its capacity. `feature_params.crowding` (smallest gap, ink per area) is now only reported, not used as a filter. Letters keep all 8 features.

**Results:**
- Full-height codas: no slot width works. With frame L R T M B, only 6 of 26 forms are 2 bits from "no coda", all box-like.
- Short codas: `CODA_H` (standing on the baseline) at 5/9 w x .6 h has room for diagonals, and works:

  | Coda | Codeword |
  |---|---|
  | -l | TPN |
  | -r | LRM |
  | -m | MPN |
  | -s | LRTMB |

  Misreads 3.6e-6; read as a letter .27, down from .52. Output: out/coda_code_imp0.5556_0.6.json.
- Medials (.6 x .35, frame L R T M B P N):

  | Medial | Marker |
  |---|---|
  | r | TPN |
  | y | MP |
  | l | LRM |
  | w | LRB |

  Misreads 1.6e-7. Output: out/block_code_m.6_.35.json.
- Render: out/fonts/headline_v5_implicit.png.

**Earlier explicit-filter sweep, for reference:** codas needed 2/3 of the letter width; medials needed .6 x .55 or .75 x .45.

## Update: slot separation (user: crowding between medials and complex letters)

- **The rule.** Slots of a block stand `feature_params.SLOT_SEP` = GAP (.3 letter heights) apart, on both sides of a medial or coda.
  - The gaps were .2 (render: .08) for medials and .12-.15 for codas.
  - Also fixed: the medial unit width ignored the gap, so the slot reached into the next letter.
- **Searches redone at .3:**

  | Medial | Marker | | Coda | Codeword |
  |---|---|---|---|---|
  | r | LMN | | -l | TPN |
  | y | MN | | -r | LM |
  | l | RMB | | -m | MPN |
  | w | LRB | | -s | LRTMB |

  Medial misreads 1.7e-7, coda misreads 8.4e-6. Outputs: out/block_code_sep.json, out/coda_code_sep.json. Render: out/fonts/headline_v5_sep.png.
- **Open:** the letter-to-letter gap is still .154 h, so complex letters side by side crowd each other. The same rule would need .3 there, which makes lines wider.

## Update: complexity budget by shape capacity, crowding of frequent sequences (2026-12-08)

- **The linear budget could not be met.** The rule was min(5, 3 + slope × (Huffman − 3)). At slopes .5 and .75 it left 24–26 rule violations.
  - The 2-bit rule holds modulo symmetry, and shapes that keep it stay on one parity: codewords 1 bit apart cannot both be letters.
  - Within 6 bits the largest such set is 3 shapes of 2 bits + 9 of 4 + 11 of 6 = 23, plus the ring. Within 5 bits it is only 16 shapes plus the ring.
- **New default, CX_MODE=capacity.**
  - Going down the frequency list, each letter gets the lowest bit level that still leaves a feasible nested set.
  - A scipy milp program picks orbits pairwise ≥ 2 bits apart modulo symmetry, and ≥ 2 bits from the ring.
  - For every level L, at least as many orbits sit at ≤ L bits as there are letters budgeted ≤ L.
  - Settings: CX_TOP (default 6), CX_SLACK (default 0); CX_MODE=linear keeps the old rule. ∅ always keeps the ring.
  - Resulting budgets: t s m 2 · ∅ (ring) 4 · d k l n f b h p r 4 · y g j x c w v z 6. Huffman is 3 / 4 / 5 / 6–7, so roughly one bit lower.
- **Sequence crowding (SEQ_W, default 1e-3).**
  - BG = word-list adjacency of written letters at the letter gap. A morph boundary, a medial or a reduced coda breaks adjacency; -y and -w count as letters; with -n the letter itself stays the neighbour.
  - CRM[c1, c2] = Σ over facing stroke pairs of max(0, .3 − d)/.3, at LET_GAP .154 h, squares drawn round.
  - Cost = SEQ_W × Σ BGn·CRM. Most frequent adjacencies: ∅t, ∅m, ∅k, ∅f, ∅b, hr.
- **Results** (8 restarts × 200k; out/code_assign_nest_sq*.json, renders out/fonts/headline_v5_nest_sq*.png):

  | run | violations | misreads | crowding / adjacency | mean bits |
  |---|---|---|---|---|
  | nest, SEQ_W 0 | 0 | .0025 | 1.24 | 3.76 |
  | nest, SEQ_W 1e-3 | 0 | ≈.0026 (printed .0036 includes the seq term) | 0.98 | 3.76 |
  | old unbudgeted (_square) | 0 | .0011 | – | – |

  - With SEQ_W 1e-3: ∅ ring, t TN, s LT, m PN, d CM, k LCN, l LCT, n CPN, f LMN, b LRTN, h TBPN, p LRM, r RTPN, y LCRM, g CRTBN, j LRTBPN, x LCRTB, c LCMB, w CMBN, v LTMBN, z LRTMB.
  - Medials are unchanged (r LMN, y MN, l RMB, w LRB). Codas: -l LRMB, -r TPN, -m MN, -s LRTMN.
- **Open:**
  - Raise SEQ_W (frequent letters are pinned by the 2-bit capacity, so the term mostly moves rare letters).
  - Letter gap .3, and the busyness term.

## Update: curved / sharp corners as bits (2026-12-08)

- **Corner features.** feature_params.py adds 4 corner features (user: "vary between curved and sharp corners as extra bits"):
  - Named on the numpad: 7 top-left, 9 top-right, 3 bottom-right, 1 bottom-left.
  - Each is valid only with both of its sides (FP.valid).
  - Curved = a quarter arc of radius CORNER_R .5, and a diagonal ending in the corner stops on the arc. All four curved = the circle, so circles are now four corner bits and the round variant is dropped from the free variants.
  - Symmetries permute the corners like the strokes. CORNERS=0 turns them off. Medial and coda slots keep their own frames, without corners.
- **Letter space.** 239 → 735 letters, 156 orbits. Spearman of bit distance against the reader: .47 (was .42).
- **Calibration.** Salience per flip: side 1.66, centre 1.76, diagonal 1.70, corner 0.91.
  - The bit unit stays the stroke (the least salient stroke class), and corner bits round to halves: strokes 1 bit, corners ½ (centre lines are now 1, was 2).
  - Anchoring the unit to the least salient class made every stroke 2 bits and the budgets infeasible, so the unit stays fixed when classes are added.
- **Results** (out/code_assign_corner_sq*.json, renders out/fonts/headline_v5_corner_sq*.png; no ROUND in the render any more):

  | run | violations | misreads | crowding / adjacency | mean bits |
  |---|---|---|---|---|
  | SEQ_W 0 | 0 | .0015 | 1.57 | 3.45 |
  | SEQ_W 1e-3 | 1 | ≈.0017 | 1.02 | 3.41 |

  - Budgets: t s m d 2 · k l 3 · n…j 4 · x c 5 · w v z 6.
  - SEQ_W 1e-3 letters: ∅ circle (LRTB7931), t CN, s RB, m CM, d PN, k TBN, l LRM, n LCRT, f CRTN, b CRTP, h CMPN, p LRTB (sharp square), r CRTM, y RTPN, g RTB93, j LCRN, x CRPN, c CTBPN, w LRTBP91, v LCTBN71, z CRTN9.
  - Medials: r LN, y MN, l LMB, w LRB. Codas: -l LMN, -r RTM, -m MPN, -s LRTMB.
- **Open:**
  - The SEQ_W 1e-3 run kept 1 violation (k/j or v/z): more iterations or restarts.
  - f/z differ by one corner (½ bit; no minimal pair, so it is allowed). A ≥ 1-bit floor for all letter pairs is worth considering.

## Update: node frame, fine features, search without annealing, scored per saccade (2026-12-08)

- **Fine features** (user): quarter positions are optional (FINE_POS=1, off by default: unneeded complexity, misreads worse). Letters are never separated by fine features alone (COARSE_MIN 1 bit for all pairs). No close parallel strokes (FP.valid, gap .3) and no weight distinctions.
- **Node frame** (FRAME=node, user: replicate the Tejameskri letters): 28 node strokes, named [uv] over nodes a–i, plus the corners.
  - v2_node_replica.py: all 25 v2 letters valid; d, m and x snapped.
  - stroke_code.py: letters of ≤ 3 pen strokes (2,970, valid in all orientations), class bits by nnls, bit distance by scipy dijkstra over the pool.
- **Search** (user: Rust, no annealing): rust/globasa_fast/src/code_search.rs.
  - `code_local_search`: robust tabu search with incremental delta tables, exact branch-and-bound repair of every 3-letter subset swept to convergence, and a descent with joint two-letter moves.
  - `crowd_matrix`: the sequence-crowding table.
  - code_assign seeds the search from the capacity integer program under random objectives (CAP_STARTS); FAQ relaxation starts are optional (FAQ_STARTS, infeasible under the hinges). The Rust cost is asserted equal to the Python cost.
  - Node objective 0.006666, against 0.006933 from 8 × 300k annealing steps. Full frame: 5 of 6 starts reach the same optimum, 0.003576. Runtime under a minute (annealing took 10+ minutes).
- **Information per fixation** (saccade_info.py, derivative section, 13 px, 300 fixations; letter sets via bitstream_to_qap.py; saccade_info's own mark layouts):

  | set | bits / fixation | letters / fixation | half-acuity bits | next word right after context |
  |---|---|---|---|---|
  | v5 QAP (v2 shapes) | 48.7 | 13.97 | 32.8 | .945 |
  | bitstream, full frame + corners | 48.3 | 13.02 | 34.7 | .921 |
  | bitstream, node frame ≤ 3 strokes | 42.8 | 12.72 | 26.8 | .942 |

- **Reading of the results:** the node-frame letters are too simple (budgets of 1–2 bits from the shape capacity), so they lose about 12%.
- **Next:**
  - Choose the complexity / misread trade-off (lambda, CX_SLACK, the bit unit across frames) by information per fixation, not by the capacity rule alone.
  - A full saccade_info run (more fixations, the size ladder) for the finalists.

## 2026-12-08 evening session (uncommitted)

- **Reader fixes (all earlier bits-per-fixation figures were inflated):**
  - Y_FRAC (thresholds in letter heights);
  - complexity drawn unstretched (saccade_info);
  - quarter turns on the letter box;
  - descriptor grid padded 3 sigma past the box and anchored on its centre (Python + Rust reader.rs).
  - Canvas check: a taller blank zone now scores 44.6 vs 45.3 (it no longer earns bits).
- **bit_fit.py:** quadratic bit metric (delta^T G delta + symmetry costs). Held-out rank agreement with the reader: .82 / .86, against .52 for class bits and .06 for the stored distance.
- **code_assign modes:**
  - BIT_METRIC=fit, in class-equivalent units;
  - CX_COST=packing (linear frequency x complexity instead of Huffman excess);
  - COSET=1 (a letter = a cluster of same-stroke drawings).
- **Scores (crossing-free set, 13 px, 300 fixations):**
  - _gc 45.33 (class bits);
  - _gf 50.03 (fitted bits);
  - packing + COSET infeasible up to CX_TOP 8.
- **Next, in order:**
  1. Remove curved inner corners (INNER_CORNERS=0 → feature_code → bit_fit → code_assign with BIT_METRIC=fit; user preference).
  2. Packing without COSET.
  3. Rescore Latin and v5 on the fixed reader.
  4. The rest of "Do all 5": pixel-observer cross-check, sign size/position, joint letters + signs, word-level confusions.
  5. Contextual alternates by the typesetter.
  6. Tejameskri v2 reproducibility test in the node frame.

- **User idea for the next session (2026-12-09):** the anusvara (-n) mark goes in its own slot away from the vowel marks, like the reduced coda slot but much thinner, with little whitespace. The slot is held open for -n alone. Score it against the headline -n sign on the fixed reader.

## 2026-12-09: information-theory audit, saccades as the objective, block-aware search (AFK run)

**Objective (from the user, 2026-12-09):** minimise the saccades needed to read a body of text. Bits per fixation,
summed MI and capacity budgets are now pruning proxies only; every ranking below that decides something is by
saccades per 100 words (rational reader, held-out Doxo chunks, bootstrap CI).

### Audit (information theory)

| # | Where | Claim | Verdict | Correct form / fix | Effect |
|---|---|---|---|---|---|
| 1 | saccade_info.py header, `_reader_tables` info, fixation_scores | per-glyph MI summed over a fixation = bits per fixation | wrong: unigram specific information summed per glyph is an upper bound (memoryless channel); overcounts by script | chain rule Σ I(X_i;Y_i \| X_<i) with the word as context: `INFO_MODE=word` (ctx_info_tables, CTX_TEST equality to 1.4e-5) | Latin 50.6 → ~4.2 bits/token unigram vs 2.1 perfect-in-context; derivative 6.7 / 4.0; proxy only now |
| 2 | trigram_bits | Legge accuracy→bits line = model information | partly: line 50.6 vs model MI 48.5 (peripheral slots −11%) | `KAPPA_CAL=mi` variant; accuracy stays default | KAPPA 0.266 either way within 4% |
| 3 | code_assign HUF/cx_term, block_code:222, coda_code:67 | Huffman lengths as a shape budget | wrong: shapes are not prefix codes (Kraft 1.54 / 1.25 > 1), hinge left no price below the Huffman length | `CX_COST=packing` (linear cost) | z had 2 bits at no cost; packing reprices |
| 4 | 2-bit rule (MIN_BITS / SHAPE_MIN) | Hamming floor in class bits | checked, fine as design rule + pruning proxy; class bits concave in surprisal (5.4/7.6/8.5/9.0) | in fit mode it is a confusion floor | infeasible without inner corners at 2.0 (bracketed: 1.75 no, 1.5 yes at CX_TOP=11) → 1.5 used |
| 5 | bit_fit units | fitted d² comparable with Huffman bits | checked, fine internally (∝ discrimination information, Bhattacharyya d²/8, ≈ 4 bits/unit); not commensurable with Huffman lengths | — | — |
| 6 | frequency priors | | checked, fine (KL .004 bits) | — | — |
| 7 | bit_budget supply vs demand | I(slot;Y) vs H(slot\|word) | mixed conditioning overstates surplus (holds by inequality) | report only | not fixed |
| 8 | code_assign | bits int() | truncation bug | floats | fixed (b6525c1) |
| 9 | tie-breakers | | PYTHONHASHSEED-dependent order | PYTHONHASHSEED=0 in all runs | noted |
| 10 | code_assign sequence crowding | 1-D BG/CRM chain = block crowding | bug: chain cut at medials and codas, marks absent | `BLOCK_CROWD=1` from render geometry (66220c6) | 1-D under-counts ~1.85× (_gc 2.295 vs 1.243, _gf 2.238 vs 1.185 per adjacency); onset set changes (14 of 22 letters) |

### The saccade reader (print_script/rational_reader.py; saccade_info SECTIONS=saccades)

What follows the papers and what is ours (Zotero RKCF7P3X Legge, Klitz & Tjan 1997 Mr. Chips; MA9ZPSI2 Legge,
Hooven, Klitz, Mansfield & Tjan 2002 Mr. Chips 2002; 2NIDIDME Bicknell & Levy 2010; RTM7WNVT Bicknell 2012):

| Choice | Source |
|---|---|
| ideal observer: posterior over the lexicon from visual evidence × language model, updated across fixations | Mr. Chips 1997; Bicknell & Levy 2010 |
| saccade rule: minimise the expected remaining uncertainty of the current word, ties to the furthest right | Mr. Chips 1997 (entropy rule, tie rule) |
| landing noise sd = 0.87 + 0.084·\|amplitude\| characters | Bicknell & Levy 2010 (δ0, δ1; SWIFT) |
| expectation over landing positions (5-point Gauss-Hermite) | ours (Mr. Chips sums over the landing distribution; quadrature is ours) |
| identification criterion: posterior ≥ SAC_CRIT (.95) | Bicknell & Levy α/β thresholds (fitted α .88–.90); the value is ours, calibrated so Latin gives human-like regressions (11.6%, humans 10–15%) |
| language model: Witten-Bell bigram over training chunks, back-off to the Doxo frequency blend | ours (Mr. Chips: unigram; Bicknell & Levy: unsmoothed bigram) |
| visual evidence: our reader's confusion tables per eccentricity / effective size / crowding noise, sampled reads | ours (Mr. Chips: exact letters in a 9-slot window + low-res slots; B&L: Gaussian letter samples, Λ, asymmetric σ) |
| crowding: Bouma edge, flanker amplitude by complexity, neighbouring lines | ours (earlier in saccade_info) |
| score: saccades per 100 words incl. regressions, held-out (odd) 100-word chunks, bootstrap CI | ours (user's request) |

Latin criterion ladder (153 held-out chunks): .8 → 67.9 /100 words (inter-word regressions 6.4%, misread 4.9%),
.9 → 80.1 (9.4%, 2.7%), **.95 → 85.0 (11.6%, 1.4%)**, .99 → 98.9 (14.4%, .34%), .999 → 121.3 (14.7%, .08%). Mean
saccade ~6 characters (Mr. Chips 2002: 6.27; humans 7–9): the reader is a bit short-sighted, as Mr. Chips was.

### Calibration on published Latin / Hangul / Chinese data (saccade_info SECTIONS=hangul; out/hangul_calibration*.json)

Published data only (no self-testing). Legge trigram method on our reader: uniform random trigrams, slots −6..6,
span = width of the ≥ 80% accuracy profile, span bits by Legge's accuracy line. Glyphs: Noto Sans CJK (KR face: 66
syllables, 6 V + 20 each CV / CVC / CVCC of common jamo; TC face: 26 common traditional characters of ≥ 15 strokes,
our choice, not the paper's list); Latin DejaVu. The peripheral line is 10° in the lower field; its print
magnification is not given in the summaries we have, so it is swept (×1, ×2, ×4, acuity-scaled ×7.9 = 1 + 10/E2).

| Target (paper) | Published | Model, INNER_CROWD=0 | Model, INNER_CROWD=1 |
|---|---|---|---|
| visual span, Latin (Wang, He & Legge 2014) | ~10.5 slots | 8.8 slots | 8.8 (Latin skeletons are one part each: unchanged) |
| visual span, complex Chinese (same) | ~4.5 slots | 8.2 slots: **fails** (complexity alone barely narrows the span) | **4.9 slots** |
| Chinese / Latin span | .43 | .94 | .56 |
| central / peripheral speed loss, Korean vs English (He, Baek & Legge 2018) | ×6.5 vs ×2.8 (Korean 2.3× the English loss) | span-bit ratio at ×2 print: Hangul 1.29 vs Latin 1.13; span slots Hangul 5.6 → 0 vs Latin 8.8 → 5.4 | span bits Hangul 1.41 vs Latin 1.13 (×1 print: 2.40 vs 1.71); direction right, size about half the published ratio in bits; in span slots Hangul collapses (4.4 → 0) while Latin keeps 5.4 |
| syllable accuracy V > CV > CVC > CVCC (Korean J Cogn Sci, JAKO201622341792261) | monotone | central .79 / .89 / .92 / .88: fails | central .79 / .85 / .85 / .80 (CV ≥ CVC > CVCC; V low: the six ㅇ+vowel blocks only differ by the vowel stroke); periphery ×2: .64 / .56 / .49 / .45 = **monotone** |

Acuity-scaled peripheral print (×7.9) removes crowding along the line entirely and gives peripheral ≥ central for
every script: the wrong direction; any fixed magnification ≤ 2 gives the right one.

**Fix (behind `INNER_CROWD=1`):** crowding between the parts of one glyph (its connected skeleton pieces), the same
Bouma edge in the direction joining the parts (radial / tangential ellipse), mean over parts, added to the load. It is
in crowd_fast.load (fixation scores), rational_reader (saccades) and the calibration. Latin is unchanged (its letters
are one piece each), so KAPPA and the Latin numbers stand. **Recommendation: score block scripts with INNER_CROWD=1**
(the only setting that reaches the Chinese span target; the Korean syllable order holds in the periphery).

### What each slot must carry (print_script/slot_entropy.py → out/slot_entropy.json; c79b667)

Bits per block over the lexicon (word list + frequency blend, frequency-weighted; the empty value is a symbol):

| Slot | Values | H | H \| block | H \| block + neighbours | H \| rest of word | notes |
|---|---|---|---|---|---|---|
| onset | 22 | 4.11 | 3.35 | 1.58 | .40 | 21 of 231 pairs never compete |
| medial (r l y w) | 5 | .32 | .16 | .03 | .002 | never compete: l/w, l/y, r/y; competing w/y .41, −/r .24, −/l .12, r/w .09 |
| vowel | 6 | 2.37 | 1.78 | .69 | .12 | **onset share I(V;O) = .20 bits** (lexical, not ~0); competing a/o, e/o, a/e, i/u |
| -n (alone) | 2 | .50 | .30 | .07 | .016 | |
| coda l r m s | 5 | .84 | .51 | .12 | .022 | onset+vowel share I(C;O,V) = .28 |
| coda slot with -n (K: − n l r m s) | 6 | 1.31 | .82 | .20 | .041 | a block never has two finals (raw finals: '' 23224, n 3388, l 1397, r 1336, s 1054, m 822, y 634, w 226), so -n joins the coda alphabet without losing anything; competing −/n .39, −/m .27, m/s .09, −/r .09; **m/n is not among the top 12** |
| glide (y w) | 3 | .21 | .10 | .03 | .006 | |

**-m / -n (user rule, DECISIONS.md 2026-12-09):** word-final, 1 word pair relies on it in the corpus lexicon (tom/ton;
"tom" comes from the frequency blend, a name, not the word list); in the word list itself, none. Word-internal: 0
pairs. So the -n/-m pair may sit at the general minimum (distinct signs, fine features never alone); later runs must
not reintroduce a strong m/n separation.

Medials never seen after onsets: l/r after most consonants (only clusters like pl, kr, bl...), f never takes w; q, w,
∅ take none. Codas never follow the half-block (zero).

### Scores: saccades per 100 words (rational reader, crit .95, h 13 px letters = Latin 16.7 px/em, 153 held-out chunks)

Best layout by the bits proxy per alphabet, one seed unless noted (CI ±1.4–1.8). "Old measure" = bits per
fixation (unigram, before the audit).

| Set | Old measure (bits/fixation) | Saccades, INNER_CROWD=0 | **Saccades, INNER_CROWD=1 (recommended)** |
|---|---|---|---|
| Latin lowercase (same text, 16.7 px/em) | — | 87.3 (2 seeds, CI 85.5–89.3) | 86.8 (unchanged: one-piece letters) |
| _gc (class bits, 2026-12-08) | 45.33 | 55.5 (2 seeds; best of 2 layouts) | 68.6 |
| _gf (BIT_METRIC=fit, inner corners on) | 50.03 | 58.6 (2 seeds) | **64.8** |
| v5 (v2-shape QAP baseline) | — | 70.9 (2 seeds) | 73.5 |
| _nb2 (new: INNER_CORNERS=0, fit, coplaus, packing, BLOCK_CROWD, joint with codas) | — | 63.4 | 68.2 |
| samples INNER_CORNERS=0: nf0 / nf2 / np0 / np2 / ncf0 / ncf1 / ncf2 / ncp0 / ncp1 | — | — | 67.5 / 67.5 / 68.3 / 66.8 / 67.2 / 68.1 / 67.6 / 68.0 / 69.9 |

Findings:
- **Within-glyph crowding moves the block-script scores by +9 to +13 saccades/100 words** (the Hangul/Chinese
  calibration says it must be on); the block advantage over Latin shrinks from ~36% to ~21–25%.
- **_gf (with curved inner corners) is still the best set (64.8).** Every INNER_CORNERS=0 set lands at 66.8–69.9. The
  user's INNER_CORNERS=0 rule costs about 2–5 saccades/100 words on this reader (MIN_BITS had to drop to 1.5 to be
  feasible at all). Flagged as a result that conflicts with a decision; the decision stands until the user says so.
- **The search proxy does not rank like the saccade count:** Spearman ρ = −0.55 (p .10) over the 10 INNER_CORNERS=0
  alphabets (proxy = coplaus + packing + block crowding objective, eval with CODA_CODE=coda_code_nb2). ncp0 has the
  best proxy (.0401 vs ~.0420) and middling saccades; np2 the worst proxy and the fewest saccades. The spread (66.8–69.9)
  is near the single-seed CI, so finalists need 2+ seeds; but the proxy should not prune within ~5% of the best.
- The joint search (_nb1 → _nb2, converged at iteration 2) did not find ncp0, which beats it under its own objective
  (.0401 vs .0420): the tabu starts miss it (see remaining steps: START_FROM, certification).
- **1-D vs block crowding:** the 1-D chain under-counts sequence crowding ~1.85×; under BLOCK_CROWD 14 of 22 onset
  codewords change (nb2 vs ncp0) — but the saccade count of the two is the same within noise (68.2 vs 68.0).

### -n in the coda slot (user decision 2026-12-09; N_CODA=1)

-n is a member of the coda slot (never co-occurs with l r m s or a glide, so nothing is lost). Shape (ours): one
vertical stem over the coda zone (y .4–1), the fewest strokes of the coda alphabet; m/n at the general minimum only.
Width without a medial = N_THIN_W × coda width (5/9 letter); with a medial the normal coda width (N_MED_W = 1).
Saccades (_nb2, INNER_CROWD=1): headline -n mark 68.2; coda-slot -n at thin width .2 → 71.8, .35 → 71.9, .6 → 71.4,
1.0 → 72.6. **The coda-slot -n costs ~3.5 saccades/100 words against the -n mark** (an extra glyph per -n block: more
tokens, more crowding, more width), nearly independent of the thin width. Flagged as conflicting with the decision;
not changed. The thin slot is drawn as its own narrow glyph after the block (render geometry of the coda column),
which is the natural reading of "much thinner" in the current block grammar; if the user meant the -n to overlap
the block's right side (no extra advance), that variant is not yet scored.

### Medials (restricted slot r l y w)

The medial slot of the block grammar (headline_render: sign hanging from the headline right of the onset, .46 high,
.35 letter wide; saccade_info SIDE_MEDIALS=1) vs medials as full letters (saccade_info's earlier default, which is
NOT the block grammar):

| Medials | Shapes | Saccades (_nb2, INNER_CROWD=1) |
|---|---|---|
| full letters (old saccade_info default) | 4 | 68.2 |
| slot, hand set (r /, l \\, y chevron, w ring) | 4 | 68.2 |
| slot, shared set (r = y rising tick, l = w ring; never compete in the lexicon) | 2 | 70.2 (caveat: r/y and l/w collapse a few spellings; the reader's lexicon shrinks 10071 → 9799 forms) |

Sharing shapes saves 2 shape descriptions (4 → 2) but costs 2 saccades/100 words: rejected. The medial-slot
entropy is .32 bits per block (.002 given the word), so the four hand shapes stay.

### Vowel marks and codas (not re-optimised this run)

Mark layout used throughout: mark_optimizer "vowels + -n, both sides, ×1.0": i ring below-centre, e vee below-centre,
o vee below-left, u stem below-left, zero caret below-centre, -n bar above-centre. Codas of _nb2 (coda_code joint
with the onsets, block-aware): l = LRT, r = LRB, m = MPN, s = RBPN (feature codes). The full onset × mark and onset ×
vowel × medial × coda legibility grid with a worst-pair ceiling is a remaining step.

### Rust

All searches and the reader tables are in Rust (code_local_search, crowd_matrix, crowd_context, reader_conf,
info_tables). rational_reader.py is Python/numpy (vectorised over fixation points); one alphabet's full saccade run
(tables + 153 held-out chunks, one seed) takes ~4.5 min wall at 1 thread, of which the reader is the larger part.
**Not ported** to globasa_fast (no kernel; no fallback label needed yet). See remaining steps.

### Remaining steps (for the next agent; executable without this session's context)

Common environment (always): `cd print_script; export OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MKL_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0 INNER_CORNERS=0`, every run under `nice -n 19`, at most 2 jobs at once.
Absolute paths for every *.json env value (O=$PWD/out). Read docs/print_script/DECISIONS.md first.

Search env (the "final objective"): `CX_TOP=11 MIN_BITS=1.5 SHAPE_MIN=1.5 BIT_METRIC=fit LAMBDAS=1 SEQ_W=1e-3
WIDTH_W=.01 PEN_W=.01 JUNC_W=.01 INK_W=.01 X_W=.03 W_MODE=coplaus CX_COST=packing BLOCK_CROWD=1` (packing is now
the default, 06cec15). MIN_BITS/SHAPE_MIN 2.0 and 1.75 are infeasible with INNER_CORNERS=0.

Saccade scoring of an alphabet tag X (needs out/tejameskri_v3_qap$X.json — the legacy file name of the derivative's
letter set; it is the bitstream set, not a v2 permutation, except _v5):
`INNER_CROWD=1 QAP_TAG=$X TAG=_sacin$X LADDER=13 N_FIX=300 SECTIONS=saccades INFO_MODE=word SAC_TOP=1 SAC_SEEDS=1
SAC_LATIN=0 nice -n 19 ../venv/bin/python saccade_info.py` (~4.5 min; finalists: SAC_TOP=2 SAC_SEEDS=2; Latin:
SAC_LATIN=1). Result lines start "saccades, derivative h 13"; JSON in out/saccade_info_sacin$X.json.

Done: audit; INFO_MODE=word; KAPPA_CAL; packing; BLOCK_CROWD; rational reader + calibration of SAC_CRIT; Hangul /
Chinese calibration + INNER_CROWD; slot entropies; N_CODA sweep; medial-slot test; saccade scores above.

1. **Seed the joint search with ncp0** (half-done; the run was cancelled before it started):
   `CODA_CODE=$O/coda_code_nb2.json START_FROM=$O/code_assign_ncp.json TAG=_nb3 GLB=1 <search env> python
   code_assign.py`, then `CODE_ASSIGN=$O/code_assign_nb3.json CODE_ROW=0 CODA_W=.5556 CODA_H=.6 TAG=_nb3 python
   coda_code.py`, then `CODE_ASSIGN=... CODA_CODE=$O/coda_code_nb3.json TAG=_nb3 python bitstream_to_qap.py`, then
   score. Script: scratchpad chain4.sh of this session (copy the commands; the scratchpad may be gone).
2. **Certify the letter assignment** (user-approved 2026-12-09): prove the optimum or report a small gap instead of
   only searching faster. Dynamic sparsification (John & Karrenbauer 2019, "Dynamic Sparsification for Quadratic
   Assignment Problems"): linearise only letter pairs with significant co-plausibility W, add pairs while the bound
   moves, solve with CP-SAT / MILP (OR-Tools is in the venv on Warehouse2). Dominance pruning: per-letter
   Gilmore-Lawler bounds (code_assign GLB=1 has glb(); _nb2 objective .04196 vs GLB .01503 — a large gap), drop every
   codeword that cannot beat the incumbent, as shorthand_bound.py does (expect 735 → a few dozen per letter). Symmetry:
   one codeword per orbit (156 orbits; 99 with INNER_CORNERS=0 over 555 codes) where the cost is (nearly) invariant,
   residual exact. Extras: BSA-style move ordering in code_local_search (costliest letters first); optional exact
   4-letter subset repair via CP-SAT. Report the certified gap for the default settings (packing, coplaus,
   BLOCK_CROWD) and whether the incumbent changes. Because the proxy ranks inversely to saccades within 5%
   (ρ −.55), finalists from the certified neighbourhood must be re-ranked by saccades (2 seeds).
3. **Combined design space including Tejameskri v2's letters** (user-approved; after step 2): FRAME=node pool + the
   25 v2 letters (out/v2_node_replica.json) + their neighbourhoods (stroke edits, removals, additions within a few
   bits), merged with the full-frame codewords. Loosen MAX_POOL_BITS / CX_TOP / X_MAX just enough to admit every v2
   letter (b needs 10 features); report the settings; keep it tractable with step 2's pruning. One start = v2's own
   assignment. Keep the rules (fine features never alone, featural onsets, assigned slots, packing, saccades decide);
   where a v2 letter breaks a rule, flag rule + cost, don't drop it silently. Report saccades/100 words with renders
   in out/interim/: v2 as drawn, v2 after local edits, the best combined set, _gf, Latin; which v2 letters survive,
   change, and why. Naming: never "Tejameskri"/"v3" for the derivative; credit v2 to its author.
4. **Vowel marks** over the full onset × mark grid (frequency-weighted + worst-pair ceiling; uniform marks, assigned
   places). mark_optimizer / vowel_code exist; extend the scoring to all onset × mark pairs of the current set and
   rank finalists by saccades. Report H(V | context) (table above) and the onset share (.20 bits, lexical).
5. **Codas** like the vowel marks: legible with every onset/vowel/medial combination and next to every following
   onset (full grid, worst-pair ceiling); savings only from the small alphabet and word context. -n is a coda-slot
   member (N_CODA=1 in saccade_info; coda_code does not yet include it: add 'n' to its alphabet, frequency 3388 of
   ~8800 finals, m/n at the general minimum only). Slot positions stay as the block grammar has them (DECISIONS.md);
   only slot width/whitespace and the thin -n width may vary.
6. **INNER_CORNERS=0 cost:** _gf (inner corners on) 64.8 vs best INNER_CORNERS=0 set 66.8. Ask the user whether to
   keep the rule (decision stands meanwhile).
7. **-n in the coda slot costs ~3.5 saccades** vs the -n mark (68.2 → 71.4–72.6 over thin widths .2–1.0). Ask the
   user; also score the variant where the thin -n overlaps the block's right edge (no extra advance), which needs a
   new geometry option in element_glyphs (saccade_info N_CODA).
8. **Rust port of the reader** (only if runs get long): profile `RR.evaluate` (cProfile) on _gf; port the per-word
   likelihood over cells + posterior update (rational_reader.py, Reader.passage / likelihood loop ~line 231) to
   rust/globasa_fast with the Python path kept as reference (assert equal on one passage) and the label
   "(fallback: globasa_fast has no rational_reader kernel)". Not started.
9. **block_code.py / coda_code.py with default inputs fail** before the packing lines (main session, 2026-12-09):
   block_code KeyError 'v' in medial_lines line 98, coda_code KeyError 'O' in block line 134 (feature_params renamed
   features: ring 'O', marker 'v'). coda_code with CODE_ASSIGN=<code_assign json> CODE_ROW=0 still ran in this
   session (joint runs). Fix before using the defaults.
10. Interim renders: out/interim/ (NN_<stage>.png, latest.png, INDEX.md) via headline_render.py:
   `QAP_TAG=$X CODE_ASSIGN=$O/code_assign$X.json CODE_ROW=0 MED_MARKERS=$O/block_code_gf.json MED_GAP=.2
   CODA_CODE=$O/coda_code$X.json OUT_TAG=_interim python headline_render.py` → out/fonts/headline$X_interim.png;
   stack new over the _gf render. headline_render draws the -n as a dot (not yet the coda-slot -n) and has no key
   sheet; a key (onset × vowel + medial + coda + -n) renderer is still missing.

### Open decisions for the user
- Keep INNER_CORNERS=0 although it costs ~2–5 saccades/100 words against _gf?
- Keep -n in the coda slot although it costs ~3.5 saccades/100 words against the -n mark? Or try the overlapping thin -n?
- Score block scripts with INNER_CROWD=1 by default (recommended by the calibration)?
- SAC_CRIT .95 (Latin regressions 11.6%) or .99 (14.4%)? Both inside the human range; rankings at .95 only.

### Interim renders (untracked)
print_script/out/interim/01_nb2_joint_block.png (+ latest.png, INDEX.md): the _nb2 passage (line and mincho styles,
Latin at the same px/em) above the _gf headline render. Note: the _gf render needs INNER_CORNERS=1 (its codes use
inner-corner features such as "6'"; KeyError otherwise).

### Commits of this run (local, not pushed)
3f3c6c6, b6525c1 (audit fixes: INFO_MODE=word, KAPPA_CAL, coplaus, EVAL_FROM, GLB, float bits); 66220c6 BLOCK_CROWD;
6db447d slot_entropy.py; 927dc46 rational reader + saccades + Hangul calibration + INNER_CROWD + N_CODA + side
medials; 971e94e code_assign N_CODA namespace fix; this handover section.


## 2026-12-09 (afternoon): defaults, -n, packing codas, certification, interim renders, v2 as drawn

All scores: saccades per 100 words, h 13 (16.7 px/em), INNER_CORNERS=0, **INNER_CROWD=1 now the default** (saccade_info;
INNER_CROWD=0 reproduces older runs; Latin 86.8 is unchanged because the Latin runs already used it), criteria **.95 / .99**,
one seed (CI about +-1.4). Rank by .95 unless noted. Logs: out/logs__s_*.txt.

### Scores at both criteria

| Set | .95 | .99 | Note |
|---|---|---|---|
| Latin (16.7 px/em) | 86.8 | 98.7 | |
| _gf (curved inner corners, INNER_CORNERS=1) | 64.8 | 74.4 | best, breaks a decision |
| _pn2 (joint onsets + packing codas, from the ncp0 start; **new best rule-abiding set**) | 68.2 | 77.7 | codas l LRT, r LPN, m MP, s LRB |
| _pk4 (same iteration started from nb2) | 68.6 | 77.7 | codas l LP, r LN, m MPN, s RMB |
| _nb2 (old Huffman-cost codas) | 68.2 | 79.3 | codas l LRT, r LRB, m MPN, s RBPN |
| v2 as drawn in the block grammar (v2_sets.py _v2draw) | 69.1 | 80.8 | v2's 20 letters + ring, nb2's slots/marks/codas |

No disagreement between the criteria that changes a ranking among the rule-abiding sets except: nb2 vs pn2/pk4 tie at .95 and
the packing codas win by 1.6 at .99. _gf leads at both.

### Packing codas (coda_code under CX_COST=packing; the old nb2 codas were Huffman-cost)
coda_code_nb2p (codas for the nb2 onsets): l LN (2 bits), r RTM (3), m PN (2), s LRB (3), against nb2's l LRT 3, r LRB 3, m MPN 3,
s RBPN 4. The joint onset <-> coda iteration under packing (scratchpad joint2.sh; CODA_CODE = packing codas, never
coda_code_nb2.json) converged in 4 iterations from the nb2 start (_pk4: objective .04177, codas l LP 2, r LN 2, m MPN 3, s RMB 3 bits) and in
2 from the ncp0 start (_pn2: objective **.03992**, l LRT 3, r LPN 3, m MP 2, s LRB 3). The ncp0 start wins (the same
pattern as before: it finds the better basin). Files: out/code_assign_pn2.json, coda_code_pn2.json, tejameskri_v3_qap_pn2.json
(legacy file name). Packing did push the frequent l and r down (nb2 3, 3, 3, 4 -> pk4 2, 2, 3, 3; pn2 3, 3, 2, 3 bits) but
the best basin keeps l, r at 3 bits and simplifies m.

### -n (user decisions of 2026-12-09, in order)
All on nb2 (side-medial layouts need ONLY_SIDE=1 SIDE_MEDIALS=1; baseline -n = mark above):

| -n variant | .95 | .99 |
|---|---|---|
| mark above, medial as letters (headline) | 68.2 | 79.3 |
| medial slot (hand set), codas separate, -n mark above (stk0) | 68.2 | 78.5 |
| medial **stacked** over coda (STACK=1), -n mark above (stk1) | 68.9 | 78.5 |
| coda codeword (stem), earlier | 71.4-72.6 | - |
| overlap (zero advance) bar | 70.2 | 78.8 |
| overlap caret | 68.8 | **77.9** |
| thin separate bar .6 / caret .6 | 74.3 / 70.5 | 84.5 / 79.8 |
| **dot** in a narrow coda glyph (N_THIN_W .25, stacked under a medial) | 76.0 | 84.9 |
| dot, wider slot (.5) | 75.3 | 85.0 |
| dot overlapping the block's right side | 74.9 | 84.7 |

- **The dot costs +6 to +7 saccades/100 words against the stacked mark-above layout (68.9).** Conflicts with the user's dot
  decision. Cause in the model: a 1-point line is a pen-width spot; at 13 px (letter height) it is hardly seen (forced fixations
  1.8 -> 3.3 per 100 words). Not an artefact of the narrow slot (.5 is as bad). A caret overlapping the block's right side (no
  extra advance) is the best coda-position -n: +0.6 at .95 and **-0.6 at .99** against the mark above. Both criteria are within
  noise of each other, so I changed no default; open question for the user: dot (decided, costly) or caret?
- The medial stacked over the coda (the coda pushes the medial up into the vowel band, MED_LIFT) scores 68.9 vs 68.2 side by side:
  no gain in saccades (+0.7, noise), none lost.
- Implementation: saccade_info N_CODA / N_SHAPE (stem bar caret dot) / N_OVERLAP / STACK (marks "c:<coda>": one glyph, slot = the
  wider of medial and coda; -n takes the medial's width) / ONLY_SIDE / MED_MARKERS (block_code markers); headline_render
  N_SLOT (dot default in interim renders), N_DOT_W, N_OVERLAP. **BLOCK_CROWD in code_assign still models medials as
  full letters and codas as separate glyphs** (its glyph stream has STACK=False): the search objective does not yet see the stacked
  layout. A stacked-aware crowd model is open (needs element_glyphs with side medials in code_assign).

### Medials simplified (block_code under packing, pn2 onsets)
block_code fixed (bugs 418-421 in .wolf/buglog.json); MED_LEVEL=1 (>= 1 coarse bit, only competing pairs; the old 2-bit
requirement is infeasible on the slot frame CTBPN). Result: **r = T (top bar), y = B (bottom bar), l = CB, w = CN** (bits per medial
1, 1, 2, 2; frequency-weighted cost with MED_REL r 1.71 y .87 l .74 w .68 = **5.42**). The hand set (r /, l \, y chevron, w ring) costs
about 6.9 in the same units (1, 1, 2, 4 strokes). Saccades (pn2, stacked, -n mark above): new medials **69.6 / 79.0**, hand medials
69.3 / 79.1: equal within noise, 22% cheaper. Files: out/block_code_pn2.json. Caveats: y = B vs r = T differ by bar position (a
coarse 1-bit step between side bars, not a fine feature); medials were not re-run under crowding with the stacked layout.

### Certification (code_certify.py; code_assign CERTIFY=1 SEARCH_SKIP=1 START_FROM=...; run on _pn2)
- Branching bound (Gilmore-Lawler per fixed letter and codeword, iterated) .01541 and the plain GLB .01495 against the incumbent
  .03992: **certified gap .0245 (61%)**. Dominance pruning removed **no** codeword (every per-(letter, codeword) bound is far below
  the incumbent); orbit reduction not applied. The earlier "735 -> a few dozen" expectation does not hold for this objective: the
  bound is too weak (a QAP with 21 letters x ~500 codewords needs a far stronger relaxation, e.g. RLT-1 LP/Lagrangian).
- **Not a certificate:** sparsified CP-SAT over the 40 lowest-bound codewords per letter plus the incumbent's (dynamic sparsification, 12 -> 162 of
  210 letter pairs, each round solved OPTIMAL): the restricted problem's bound rises to .039894 against the incumbent .039917
  (.06% gap, labelled "(fallback: dominance left domains too large)"). So _pn2 is optimal, within the model's resolution, among assignments drawn from that
  neighbourhood; the full gap stays 61% by proof. out/code_certify_cert_pn2.json. BSA move ordering and exact 4-subset repair not done.

### Interim renders and keys (out/interim/, not committed)
interim_render.py TAG STAGE "settings" "sac" "note" [BASE]: Latin at the size where it is equally legible (the size at which the
script's fixated-word-read-right probability equals Latin's at 16 px/em, script_sizes' comfortable size; ladder run
out/saccade_info_leg{TAG}.json via SECTIONS=latin,derivative LADDER=8..16; fallback label "(fallback: equal-height scaling...)" if
the file is missing); ink area per 100 words under every column (inked rows x line width) and the ratio to Latin; a key sheet
NN_<stage>_key.png (onsets, vowel marks, medials, codas, stacked medial over coda, -n, example blocks; the same px/em as the
sample) + latest_key.png; one INDEX.md line naming both files. Equal-legibility ratios: _nb2 script 12.4 px/em vs Latin 16
(Latin drawn x1.29): ink area nb2 .74 of Latin; _gf 10.7 px/em (Latin x1.49), .51 of Latin. Images: 02_nb2_rerender (re-render of 01), 03_pn2_packing_codas,
04_pn2_new_medials. The sample's -n is drawn as a dot in the coda position (N_SLOT=dot; the user's decision), though the scores
above use the mark.

### v2 design space (step 3): only "v2 as drawn" done
v2 as drawn (v2_sets.py: v2's 20 letters at their sheet widths + the ring for the empty onset, the same slots/marks/medials/codas
as nb2): **69.1 / 80.8**, i.e. 0.9 behind nb2 at .95 and 1.5 behind at .99, 5 behind _gf; Latin 86.8 / 98.7. v2's letter set is
therefore already close to the best rule-abiding bitstream set in this grammar. NOT done: the merged search space
(FRAME=node pool + v2 neighbourhoods + full-frame codewords, v2 assignment as a start), v2 after local edits, the flagged
rule violations. Constraint found: out/stroke_code.json holds only <= 3-stroke letters (2970); v2's letters need up to 10 node
pieces (b), so the pool must be built from node pieces + a neighbourhood generator, with likeness/bit matrices computed for pool x pool
(feature_code.py with FRAME=node, MAX_FEATS raised); and with 21 letters x thousands of codewords the same weak-bound problem as
in certification applies to any "optimality" claim. Credit v2 to its author; never call the derivative Tejameskri.

### Not done / remaining steps (updated)
1. Stacked-layout-aware BLOCK_CROWD in code_assign (side medials + stacked coda in the glyph stream), then re-run the joint iteration
   from pn2 and pk4 and re-score (default -n = mark above until the user decides dot or caret).
2. Decide -n: dot (+6..7 saccades) vs caret overlap (equal at .95, -0.6 at .99) vs mark above. Dot size / weight: a heavier dot
   (a 2-3 pen-width spot) was not tried; it would still count as a variant, not a feature.
3. Certification: a real bound needs RLT-1 / Lagrangian (the GL bound is .0154 vs .0399). Restricted-domain optimality with 80-120
   codewords per letter would strengthen the evidence (CP-SAT scales: 162 pairs in 100 s at 40).
4. v2 combined space (above); v2 after local edits; rule flags.
5. Full legibility grids for vowel marks and codas (all onset x mark/coda, frequency weighted, worst-pair ceiling); -n in coda_code's alphabet.
6. Re-render with the reader's equal-legibility ratio for _pn2 (leg ladder for _pn2 not run; the pn2 renders reuse the "_pn2" fallback
   or missing-file label: check INDEX.md).
7. Rust port of the reader (only if bottlenecked): a saccade run (both criteria) takes ~9 min at 1 thread; the legibility ladder ~25 min.
8. Tried and rejected for equal legibility: 95%-of-plateau size (Latin's ladder ends at 12 px/em).

### Commits (local, not pushed)
51ffde0 saccade_info; 6bf7817 code_assign/code_certify; d94f999 headline_render/interim_render; 68140e6 v2_sets; bc70c20 block_code/coda_code fixes;
b9a898f interim_render INTERIM_MED; plus this handover.

### 2026-12-09 (evening): fat -n dot and vowel cells

Setup: _pn2, new medials, STACK=1, SIDE_MEDIALS, INNER_CROWD=1, one seed (CI about +-1.4). The disc is modelled as concentric rings (DISC_STEP .045) plus a centre point, which may overpenalise large discs (fallback: ring model, not a true filled-disc reader).

-n dot in the coda position, radius x gap (saccades per 100 words, .95 / .99). Comparison: caret overlap 68.5 / 77.8, mark above 69.6 / 79.0.

| R | gap | .95 | .99 |
|---|---|---|---|
| .05 | .15 | 71.5 | 81.0 |
| .07 | .08 | 71.7 | 82.0 |
| .07 | .15 | 71.8 | 82.1 |
| .07 | .30 | 72.7 | 81.6 |
| .09 | .15 | 76.2 | 87.8 |
| .10 | .08 | 78.5 | 89.9 |
| .14 | .08 | 77.6 | 91.0 |
| .14 | .15 | 76.8 | 88.2 |
| .18 | .08 | 76.1 | 88.7 |

A fatter dot is worse; a wider gap helps modestly. Best: R .05, gap .15, still about 3 saccades behind the caret.

Vowel marks as line bit (tick present / free dot) x side bit (L/R), headline-sign mode, -n dot R .05 gap .15, vowel dot R .10. Cells from vowel_cells.py (co-plausibility; 8 tied best assignments, cost .234).

| Variant | Signs | .95 | .99 |
|---|---|---|---|
| base | tick i/e, caret u/o (hand) | 70.2 | 80.9 |
| a | i dot-L, e dot-R | 81.7 | 96.5 |
| b | o dot-R, u dot-L | 71.6 | 83.3 |
| c1 | i tick-L, e tick-R, o dot-L, u dot-R | 71.7 | 81.7 |
| c2 | i tick-L, e dot-L, o tick-R, u dot-R | 71.7 | 82.4 |
| c3 | i dot-L, e tick-L, o dot-R, u tick-R | 70.4 | 80.7 |
| c4 | i dot-R, e tick-R, o dot-L, u tick-L | 70.9 | 81.1 |

No dot code beats the current marks; c3 ties them. Dots for i/e (a) are clearly bad (the fat dot is crowded by the onset). Radius bracketing of the vowel dot (.07/.14) was not run.

Confusion check (vowel_dot_check.py, V_DOT_R .10, all 21 onsets; 1-bit level 2.3e-3, 2-bit level 2.6e-5): dot vs no mark worst onset l 2.63e-5 (just at the 2-bit level, 0 onsets at 1-bit); line bit alone worst n 3.8e-4; both bits worst l 3.75e-5; tick vs no mark worst n 1.4e-3; vowel dot-R vs -n dot in the coda position worst l 5.3e-5 (clear). Side bit alone (dot-L vs dot-R) is at the 1-bit level for all 21 onsets (worst, the empty onset, 3.3e-2), as expected for a one-bit contrast. Not done: separate T/B-bar worst case beyond these per-onset maxima, and a key render of the best vowel variant or of the R .05 dot (headline_render lacks HS_SIGNS support).

### 2026-12-09 (night): solid-blob reader, rescored dots and vowel codes

**Reader fix (user decision: dots are solid blobs; the ring model was wrong).** A solid dot is one blob line (n identical points = radius (n - 2) / 100
letter heights; saccade_info.disc_lines, headline_signs.disc). human_reader.split_blobs takes it out of the stroke descriptor; blob_vec adds an isotropic,
energy-only response: equal weight in the 4 line-orientation channels at the centre (orientation-averaged centre-surround / DoG blob detection: Marr and
Hildreth 1980, Lindeberg 1998; Gabor-energy channels in letter models), no curve, termination or intersection features. Weight per channel = BLOB_NORM (.75) x ink
area / pen-dot area, so a blob the size of a pen-width dot has the norm of the old pen-width dot (a 1-point line, unchanged code path: the headline pen -n dot scores
as before). Linear in area, no saturation. The Rust reader gets the plain lines and the blob energy is added in Python (Rust untouched); HR.confusion uses the Python
reader when blobs are present; complexity() paints blobs as filled discs (rings had counted perimeter).
Sanity (reader alone, 9 x 13 px): distance from "no mark" rises monotonically with R (.147 / .288 / .588 / 1.15 / 1.91 for R .05 / .07 / .10 / .14 / .18); blob vs
a ring of the same size: confusion .015 of 3 (not read as C/O). Blob vs a small + and x of the same extent, a tick, a caret and the r / y medials: distance 3.6-4.3
noise units at R .05 (confusion <= 4e-4, between the 1- and 2-bit levels), 11-12 at R .10, >= 21 at R >= .14 (confusion 0). The blob's norm exceeds the strokes' (R .10: 9.0 vs 4.9
for a +), so it separates on energy; sharing the orientation channels does not make it look like a + or x. No separate channel needed.

**-n dot, solid (gap .15 unless stated), _pn2, new medials, STACK=1, mark-above layout; ring score for comparison (.95 / .99):**

| R | gap | ring | solid |
|---|---|---|---|
| .05 | .15 | 71.5 / 81.0 | 81.6 / 92.9 |
| .07 | .15 | 71.8 / 82.1 | 75.4 / 84.9 |
| .10 | .15 | (.10 gap .08: 78.5 / 89.9) | 82.0 / 92.9 |
| .14 | .15 | 76.8 / 88.2 | 80.8 / 92.1 |
| .18 | .15 | (.18 gap .08: 76.1 / 88.7) | 77.1 / 86.2 |
| .07 | .08 | 71.7 / 82.0 | 76.2 / 84.2 |
| .07 | .30 | 72.7 / 81.6 | 82.2 / 94.3 |

Caret overlap 68.5 / 77.8 and mark above 69.6 / 79.0 remain better. The solid dot is NOT monotone in R (noise about 1.4, but .07 and .18 stand out) and is worse than the rings at every R: the rings'
curve channels had made a small dot far more distinct than a pen dot; a solid R .05 dot (about 1.3 px^2, the pen dot's area) scores like the pen-width dot did. Best solid: R .07 gap .15 (gap .08 equal, .30 worse).

**Vowel codes, solid vowel dot R .10, -n dot R .05 gap .15, headline-sign mode (.95 / .99; ring in brackets):**

| Variant | Signs | solid | ring |
|---|---|---|---|
| base | hand ticks / carets | 75.7 / 84.5 | 70.2 / 80.9 |
| c3 | i dot-L, e tick-L, o dot-R, u tick-R | 71.8 / 78.9 | 70.4 / 80.7 |
| c4 | i dot-R, e tick-R, o dot-L, u tick-L | 71.0 / 78.5 | 70.9 / 81.1 |
| c1 | i tick-L, e tick-R, o dot-L, u dot-R | 71.0 / 80.9 | 71.7 / 81.7 |
| b | o dot-R, u dot-L | 72.4 / 80.5 | 71.6 / 83.3 |

With solid blobs the line-bit code beats the hand marks by 4 to 5 saccades (base 75.7 here is the hand signs with the weak R .05 -n dot). Vowel dot radius for c4:

| vowel dot R | .95 | .99 |
|---|---|---|
| .07 | 80.3 | 90.8 |
| .10 | 71.0 | 78.5 |
| .14 | **66.1** | **74.2** |

c4 with R .14 (66.1 / 74.2) is the best script score so far (_pn2 68.2 / 77.7; _gf 64.8 / 74.4). Strongly size dependent (R .07 is worse than the hand marks): a large solid vowel dot is a strong salient feature. One seed, CI about +-1.5; larger radii (.18) not run; the fat vowel dot costs ink and band height not counted here beyond complexity.

vowel_dot_check.py (blobs, int64 fix, out/vowel_dot_check_r{R}.json written, per-onset worst case for the 18 onsets with a T or B bar; likeness vs 1-bit 2.3e-3 / 2-bit 2.6e-5):
R .10: dot vs no mark worst s (RB) 2.4e-4 (between levels); line bit worst n (LTMB~) 1.3e-5; both bits worst n 8.8e-6; vowel dot-R vs -n dot worst s (RB) 1.8e-4. R .14: dot vs none 1.4e-11, line bit 8.5e-12, both bits 4.1e-12, dot vs -n dot 1.4e-10 (the -n dot is R .05, the vowel dot R .14: size differs). The side bit alone (L vs R) stays at the 1-bit level on all 21 onsets (worst, the empty onset, 3.3e-2), as for ticks. The worst onsets with T or B bars are s (RB) and n (LTMB~): both separate cleanly at R .14, nothing is confusable.
Keys: out/interim/05_pn2_solid_ndot(_key).png (solid -n R .07 gap .15) and 06_pn2_solid_vowels_c4(_key).png (c4, vowel dot R .14, -n dot R .05; not committed, images). headline_render now has HS_SIGNS / V_DOT_R support and draws blobs filled.

### 2026-12-09 (late night): why the solid -n dot scored erratically; -n above / coda; medials by shape

**Diagnosis of the erratic solid -n dot (answer: layout pick, not noise, not the blob).** Seed noise is small: R .07 gap .15 with 3 seeds [75.38, 75.37, 74.70]; R .14 [80.82, 81.25, 81.x] (81.3). The jumps come from saccade_info choosing ONE layout per size by bits per fixation among
the mark_optimizer rows (mark scale x1.0 / x1.25 / x1.5, one / both sides): the pick flips with the dot size and the x1.5 layouts score about 6 saccades worse. Log of each run: x1.5 at R .05 (81.6), .10 (82.0), .14 (80.8), gap .30 (82.2); x1.0 at
R .07 (75.4; 76.2 at gap .08) and R .18 (77.1). The ring sweep jumped to x1.5 from R .09 up for the same reason. Table level is monotone in R (the -n blocks' mean accuracy .050 / .062 / .088 / .115 / .133 for R .05 / .07 / .10 / .14 / .18; the coda dot's complexity
stays .20, one blob in the complexity and crowding terms, no ring left); block width grows with R and gap (1.53 -> 1.88 letter widths for R .05 -> .18; 1.99 at gap .30), a real but monotone advance cost. Headline-sign (HS) runs use one layout (one side, x1.0), so the vowel-code results are unaffected.
Fixes: `FIX_SCALE=1.0` (one mark scale for all candidates) and the default `SAC_TOP=3`: the proxy only prunes, the saccade count decides: the saccade stage scores the 3 best distinct layouts and prints "BEST of N layouts by saccade count" (user 2026-12-09: proxies prune, never decide). `DIAG=1 DIAG_EXIT=1` prints per-type table diagnostics (26 s).
Also found: envelope_key (word-decoder envelope classes) sees a blob as a point (width ignored); the earlier ring model had made its x extent R-dependent. Not changed (the envelope only enters the word-context decoder); noted as a known approximation.

**c4 vowel code (vowel dot R .14, headline-sign layout, new medials T/B/CB/CN unless stated, STACK=1, 2 seeds, .95 / .99; seeds in brackets):**

| Variant | .95 | .99 |
|---|---|---|
| (a) -n caret overlapping the coda (N_OVERLAP) | 59.7 [59.48, 59.93] | 67.4 |
| (b) -n tick above (x .9, vowel zone ends .55) | 60.3 [59.80, 60.75] | 69.5 |
| (b) -n blob above (R .08) | 61.2 | 70.9 |
| (b) -n pen dot above | 64.1 | 74.9 |
| (c) -n dot in the coda position R .05 | 66.4 | 74.5 |
| (c) R .07 | 65.5 | 73.8 |
| (c) R .10 | 65.7 | 73.5 |
| (c) R .14 | 66.1 | 73.7 |
| (d) vowel dot R .18, -n dot R .05 coda | 65.7 | 75.9 |

Everything here is far better than the previous best (_gf 64.8 / 74.4): c4 with the -n caret overlapping the coda reaches 59.7 / 67.4, and a -n tick above 60.3 / 69.5. The coda -n dot is the weakest -n option at every radius (65.5 to 66.4, a flat curve once the layout is fixed: monotone-ish noise, radius does not help); vowel dot R .18 is worse than .14 (65.7 vs 66.4 with the same -n dot).
Pairwise confusion (vowel_dot_check.py, vowel dot R .14, onsets x 21; 1-bit level 2.3e-3): the -n sign above the line is NOT separable from the vowel marks at block level: "-n above vs each vowel mark" and "-n + vowel vs another vowel, no -n" sit at the 1-bit level on all 21 onsets for the dot, tick and caret (-n tick: worst onset the empty one, 1.3e-2; dot 3.6e-2; caret 1.6e-2 / 3.3e-2 on s). Worst pairs: a bare -n tick (a + -n) vs the zero dash (1.3e-2) and vs tick-R / tick-L (6.5e-3, 5.4e-3); dash + -n vs tick-R 7.6e-4. So the clearance (vowel zone ends .55, -n at .9: .26 letter heights) does not make the sign distinct for the reader; the score is high because context decodes it. The coda dot is separated 1e-10 (R .14 vs .05). Trade-off for the user: -n caret overlapping the coda (best score, one coda-zone mark) vs a mark above (confusable with the vowel signs at the 1-bit level, cheaper in advance).
Not done: a dedicated min-clearance test with the -n above at several N_END values; the sign is fixed at x .9 (HS_N_END / HS_N_X env exist for it).

**Medials by shape (user 2026-12-09: two medials that are translations of each other, e.g. r = top bar vs y = bottom bar, are one shape class).** block_code.py: SHAPE_RULE=1 (default) forbids translation-equivalent markers together (canon()); medial likeness is the worst over vertical shifts SHIFTS "0,-.15,-.3" letter heights (JITTER=1; the coda pushes the medial up) so height is not trusted; set_eval() scores any medial set under the same jitter. Run: `TAG=_pn3 SKIP_AUDIT=1 MED_LEVEL=1 CODE_ASSIGN=out/code_assign_pn2.json` (packing, 1-bit level between competing pairs, stacked).
New set (out/block_code_pn3.json): r = B (bottom bar, the simplest), y = PN (chevron), l = CP, w = CN; complexity cost 6.29, misreads 2.3e-5.
Jittered pair likeness / 1-bit level (competing pairs ry, rl, rw, yw; < 1 = separated): new: ry .30, rl .42, rw .42, yw .78 (lw 41.7: not a minimal pair); current T/B/CB/CN set: ry 55.4 (translation-equivalent: height is the only cue), rl 9.8, yl 10.2, rw .42, yw .42, lw 6.3; hand set (r /, l \, y chevron, w ring): ry 18.9, rl 118.7 (mirror pair /, \), yl 18.9, rw 0, yw .01.
So both the current bars and the hand set had competing pairs that jitter makes confusable; the new set separates them all. Saccades with c4 + -n caret overlapping the coda, 2 seeds (.95 / .99): new 58.4 [58.16, 58.69] / 67.8; current T/B/CB/CN 59.7 / 67.4; hand 59.7 [60.28, 59.14] / 68.0: equal within noise (the saccade reader judges medials at a fixed slot height and does not model the jitter), so the shape rule costs nothing.
Keys: out/interim/07_pn3_c4_ncaret(_key).png (new medials, c4, -n caret; = latest / latest_key) and 08_pn2_c4_ntick_above(_key).png. The key now has a virama section (zero sign alone on k and t, rarer codas -k -t -p -b as letter + zero sign, one with a medial).

## 2026-12-27: Quadrant tier 1 scored by saccades, exhausted; tier-2 pruning built (tier-2 search not run)

User answers (2026-12-27): keep BIT_METRIC=reader; run AFK through tier 2. The session was cut short at bedtime after tier 1; tier 2 is staged (below).

**Setup.** Bar -n baseline: `N_CODA=1 N_SHAPE=stem N_THIN_W=.2`, c4 vowels (`HS_SIGNS` dot-R/tick-R/dot-L/tick-L, `V_DOT_R=.14`), `_pn3` medials, `STACK=1 SIDE_MEDIALS=1 ONLY_SIDE=1`, **`LADDER=13`** (without it saccade_info scores 7 sizes, 7x the time), Rust engine (rr_passages; `SAC_PARITY=3` gave 0 count mismatches vs Python at every size and both criteria). One 2-seed run = 2 min at 4 threads. Letter sets via `quad_to_qap.py` (codas and the null ring from _pn2). Earlier par1 / par2 / proftest / rrbase outputs were all _pn2 (engine tests), not finalists.

**Scores (saccades per 100 words, h 13, .95 / .99).**

| set | source | seeds | .95 | .99 | proxy objective |
|---|---|---|---|---|---|
| _pn2 (baseline) | | 6 (rrbase) | 61.0 | 69.1 | |
| _pn2 rerun | | 2 | 61.5 | 68.9 | |
| q1b | q1c run 12 (= q1b best) | 6 | **52.4** | 60.0 | .0345365 |
| q1a (ring substituted) | q1a best, searched WITHOUT NULL_RING | 6 | **52.4** | **59.1** | (.0262, other ∅; .035071 with the ring) |
| q1c | q1c best = q1f = q1g | 2 | 53.9 | 61.2 | .034533-.034535 |
| q1d | q1c run 3 | 2 | 53.9 | 61.6 | .034823 |
| q1e | q1c run 9 | 2 | 53.4 | 60.7 | .034851 |

Paired per-passage differences (same tapes, 6 seeds): q1b - _pn2 = -8.6 (95% -9.5..-7.7) / -9.1 (-10.1..-8.2), i.e. -14% / -13%; q1a - q1b = 0.0 (-0.7..+0.7) / -0.8 (-1.6..-0.0). Script: scratchpad paired.py (bootstrap over passages of the per-passage values).
Why so much better than _pn2: tier-1 letters carry 27% less ink (mean stroke length 2.91 vs 3.99 letter heights; steep diagonals, no curved-corner polylines), so less crowding; all letters are tier 1 and valid upright + turned 180 (checked).
Proxy vs saccades: the proxy's best (q1c) is ~1.5 behind q1a / q1b at .95; among q1b/c/d/e proxy order c<b<d<e, saccade order b<e<c=d. The proxy prunes, the count decides.

**Exhaustion (tier 1).** Two more searches (`SEARCH_SEED` 23 from q1a-with-ring, 37 from q1b; 4 capacity + 12 FAQ starts each, ~9 min at 2 threads) both return exactly the q1c letters (.034533). No new optimum, so tier 1 counts as exhausted. **Tier-1 best = q1b (52.4 / 60.0); q1a-ring is equal at .95 and 0.8 better at .99 but was searched without NULL_RING, so its rule checks against the ring (minimal pairs vs ∅) are still to be run via `EVAL_FROM=out/code_assign_q1a_ring.json:0`.**

**Tier-2 machinery (built, tested on tier 1, not yet run on tier 2).**
- `code_assign.py`: `SEARCH_SEED` (default 11 = old runs); `DUMP_TERMS=path.npz` writes LET / freq / W / MP / budgets and exits (out/terms_q1.npz).
- `quad_tier_prune.py`: streams a tier's reader data and keeps, per onset, the TOP_K best-response codewords against an incumbent (misreads + packing + minimal-pair hinges; crowding / naturalness / width left out, so K is generous) plus all cheaper than the incumbent's own. Tier-1 check: every frequent letter (t..l) is its own best response with equal cost; for rare letters the packing term dominates (r y g j x c could each drop 4 -> 3 bits alone). Tier 1 in 4 s; tier 2 (490k) estimated 6-7 min at 1 thread.
- `quad_feature_code.py`: `KEEP_FILE` (only the kept letters of the pruned tier enter), `BMAX` (drop letters whose drawings are all over BMAX bits; the ring stays), `BITS_FROM` (class bits for the coarse rule frozen from tier 1, no refit per tier). Tier 1 with BMAX=4: 578 codewords; code_assign plans identical budgets and the same 531 within-budget codewords as on the full 4,785.

**Remaining steps (tier 2), executable:**
1. `TIER=2 TOP_K=300 CODE_ASSIGN=out/code_assign_q1b.json TERMS=out/terms_q1.npz OUT=out/prune_t2.npz python quad_tier_prune.py` (also with the q1a-ring incumbent; union the masks).
2. `TIERS=1,2 KEEP_FILE=out/prune_t2.npz BMAX=4 BITS_FROM=$PWD/out/feature_code_quad_t1.json TAG=_t12 python quad_feature_code.py`.
3. Search as the tier-1 script (scratchpad search_t1.sh = the 2026-12-10 command + NULL_RING=1) with `FEATURE_CODE=out/feature_code_quad_t12.json START_FROM=out/code_assign_q1b.json`, 2-3 SEARCH_SEEDs; score the distinct finalists (2 seeds, best two 6 seeds, paired vs q1b).
4. Earn-its-place: each half-stroke letter swapped for its best tier-1 alternative (rest fixed); keep only if the swap costs more than seed noise.
5. Renders + key for q1b and the tier-2 final (interim_render / headline_render).
6. **Frequency-ranking caveat (user, 2026-12-27; see DECISIONS.md):** before adopting a set, check its robustness to the letter-frequency estimate (budgets follow the frequency order; f 4.21% vs b 4.19% sits on a 3 / 3.5-bit boundary).
7. **User decision 2026-12-27 (DECISIONS.md): budgets by relative frequency, not rank.** Do this FIRST next session: change code_assign CX_MODE=capacity so the budget levels come from the frequency values (shared level for near-equal frequencies), keep the MILP only as the feasibility check; then rerun the tier-1 search (q1b as a start) and rescore before the tier-2 steps, since budgets set which codewords each letter may take.
   User choice (2026-12-27): budget level read from the information content -log2 p. Current values (terms_q1.npz freq): t 3.17, s 3.49, m 3.53, d 3.74, k 3.83, l 4.11, n 4.32, f 4.57, b 4.58, h 4.67, p 4.79, r 4.89, y 4.93, g 5.04, j 5.10, x 5.21, c 5.30, w 6.44, v 6.98, z 8.20 bits (∅ keeps the ring). Pick the offset / slope (and half-bit rounding) so t lands on the simplest level, check feasibility with the MILP, report the levels before the rerun.
8. **User decisions 2026-12-27 (DECISIONS.md):** the simplest shapes are one pool shared across slots (bar for -n precludes a same-orientation bar for medial r: medial r must differ in orientation; the _pn3 bottom bar B already does); coda letters = simplified onset forms sharing some features. Implement in block_code / coda_code together with the -log2 p budgets, then rescore.
9. **Optional test (user question 2026-12-27): simpler medials because they matter little for telling words apart.** Rationale: H(medial) .32 bits (.25 given the onset), medials in 4.1% of blocks, the weighted confusions are medial vs none (r/none .0093, y/none .0046, w/none .0019), medial vs medial near 0 (r/y 0); a simpler medial also crowds its onset less. Caveats: -log2 p budgets (medials 5.8-7.2) are only a ceiling, simpler is a deliberate choice under it; presence must stay visible (r/none); the simplest shapes go first to -n in the shared pool, medials get the next ones in another orientation. Test: block_code with a lower budget / complexity cap for medials (or a presence-only likeness: separate each medial from none, medial pairs only at the 1-bit level), score against _pn3 with the saccade count (2 then 6 seeds, paired).

## 2026-12-28: need-driven letter search (CX_MODE=price); ring bug; small sizes decide

Read the 2026-12-28 entries in DECISIONS.md first. Scripts: print_script/runs/ (search_t1.sh, sac.sh with TH and LADDER, paired.py).

**Correction.** All quadrant scores before today (table of 2026-12-27) used _pn2's arch LRTM7~ as null onset, not the ring. quad_to_qap.py is fixed; `*_ring` sets are right. With the ring q1b is 54.4 / 62.7 at 13 px (2 seeds), not 52.4 / 60.0.

**code_assign.py, new settings** (defaults apply with CX_MODE=info or price; older modes unchanged): CX_MODE=price (no ceilings, CX_TOP = pool bound), CX_MODE=info (-log2 p ceilings, superseded), MP_BY=list (each minimal pair of the word list counts once, word-initial double), WHOLE_LIST (phrases, hyphenated, affixes against affixes), MP_GRADED (1 / 1.25 / 1.5 bits by count; COARSE_OTHER=2 strokes), TWINS_FREE (s/z, v/w: 1 stroke), ORDER (strict priority, not used), POOL_FROM, EARN_TEST (candidates for "every stroke earns its place" and swaps).

**13 px, 2 seeds (.95 / .99):** q1b 54.4 / 62.7; p05 (LAMBDAS=.5) 54.5 / 61.4; r025 (.25) 54.5 / 62.1; p1 56.8 / 63.9; p2 58.4 / 66.3; r05o (.5 + ORDER) 56.5 / 62.9; r05s (p05 shapes dealt by ORDER, breaks 1.4 bits of distance) 56.2 / 63.4; i9n (ceilings) 57.7 / 65.1.

**Small sizes, 6 seeds (.95 / .99):** 9 px: q1b 63.0 / 72.0, p05 63.8 / 74.0, r025 63.3 / 73.7. 11 px: q1b 57.6 / 66.4, p05 57.3 / 66.9, r025 57.3 / 66.4. p05 vs q1b: +1.2% (-.1..+2.5) / +2.7% (1.2..4.0) at 9 px, -.5% / +.7% (both noise) at 11 px. p05 and r025 differ only in z (3 vs 5.5 bits) and tie: **p05 recommended** (awaiting the user). q1b breaks today's rules (6 pairs one stroke apart). Simpler sets are slower at every size, also at 9 px.

**Not done / next.** (1) EARN_TEST candidates of p05 (v 4->3.5, z 3->2.5, swaps s/d, d/f, k/f) not scored by saccades. (2) Search convergence: each best was reached by 1 of 5 starts; run more seeds from p05. (3) Tier 2 (half strokes): quad_tier_prune.py still assumes budgets and the all-or-nothing MP; DUMP_TERMS writes W before the coplaus step, so update both first. (4) Medials / codas: shared simplest shapes, codas simplified from onsets. (5) headline / interim render for quads sets (needs CODA_CODE; only a letter chart exists: out/interim/quads_letters_2026-12-28.png). (6) The reader counts saccades, not fixation time.


## 2026-12-28 (later): reader-doubt cost, good looks, new signs (supersedes the p05 recommendation above)
- **Search cost**: `MIS_FROM` / `MIS_SET` / `MIS_LK` (doubts logged by the reader on even chunks). e20 vs q1b, 6 seeds, 9 + 11 px, old signs: -7.6% saccades (-8.8..-6.5), best in 97% of text resamples.
- **Looks** (user decision): `AES_W` x letter_beauty.py. e20 + AES_W .03 / .1 / .3 = sets b03 / b10 / b30. Same signs and new codas, 2 seeds: 9 px b03 +1.9% (+.5..+3.1), b10 +4.9%; 11 px b03 +.5% (-1.0..+2.0), b10 +3.8% vs e20. b30 (first version of the new signs, 9 px) +7.2%.
- **Vowels** (user decision: kind and number, not position): i dot, o two dots, u tick, e two ticks, centred (runs/sac2.sh; row .62, dot radii .14 / .09). With e20's letters and the old medials' replacement, 9 px, 2 seeds: +.8% (-.8..+2.3) vs the old position signs; front = dots / back = ticks cost +3.2%, with small marks +7.8%. The assignment was picked on the scoring chunks among 4: confirm with more seeds.
- **Medials** `SIDE_MED_SET=clean` (r bar, y chevron, l slash, w ring): +.3% (-.9..+1.6). **Codas** = shrunk onsets (quad_codas.py): +1.1% (-.2..+2.4).
- **Spacing**: +.06 em costs +2.5% (+1.3..+3.7), +.12 em (row .72) +5.7%. The sheets use +.06; scores above use +0.
- Sheets: out/interim/script_{b03,b10}_2026-12-28{,_soft}.png. The soft style is not scored.
- Open: y / w medials still touch letters with a right-hand stem (s, n); 6-seed confirmation; the user's choice of set, spacing and corner style.

### Ancestry, round e sign, rongorongo (2026-12-28, later still)
- **Ancestry** (`ANC_W`, phoenician.py; from b03): h03 / h10 / h20 = ANC_W .03 / .1 / .2, mean distance .39 / .21 / .15 (b03 .54). h20 vs b03: 6 seeds at 9 px -.5% (-1.3..+.3). h10 +4.3%, so one search result is partly luck. From h20 with AES_W .06 / .12 (j06 / j12): +4%, +7%. h20 with only x changed to h10's x (**k1**): +.3% (-1.0..+1.6), 9 px; changing y to j06's costs +5.9%, so y ([ab][bc][bg][cd]~, awkwardness 3.3) is still open.
- **e sign** (user: rounding). The reader scores round signs worse than the square bracket at 9 px: cup +3.6, cupflat (the bracket with corners rounded) +3.7, ring +2.8, cupbig +4.9%. human_reader counts each sharp corner as a full located feature whatever its size, so corners about 2 px tall earn credit that rounding deletes. Pixels (runs/sign_pixels.py): distance to the nearest other sign, 9 / 11 / 13 px: bracket 1.03 / 1.44 / 1.87, cup 1.13 / 1.65 / 2.15, **cupbig 1.23 / 1.75 / 2.26**, ring .78 / 1.23 / 1.67. Default = cupbig. The corner feature may also favour cornered LETTERS at small sizes: unchecked.
- **Rongorongo**: every derivative score already assumes it (180 deg weighted 2). ONE_WAY=1 (left to right only) saves .9% (-2.2..+.3) at 9 px and 1.5% (.3..2.7) at 11 px (h20, cup, 2 seeds). Return sweeps are not modelled, nor the skill of reading turned text.

### Reader check, y, medial gap (2026-12-28, last)
- **Corner feature** (`FEAT_INTER` = weight of corners / junctions, noise recalibrated; 9 px, 2 seeds, vs b03): weight 1.2 (default) k1 -1.3, e20 -2.1, j06 +1.4%; .6: k1 +2.0, e20 +.7, j06 +4.5%; 0: k1 +.6, e20 +.4, j06 +2.5%. So b03, k1 and e20 are a tie whose order depends on the reader's assumption (differences under about 2-3% decide nothing), j06 is worst under all three. The tie-breakers (looks, ancestry) choose k1.
- **y**: `SCAN_LETTER=y` with EVAL_FROM lists every codeword for one letter, the others fixed. Set **y1** = k1 with y [af][de][di][ef]~ (awkwardness .5 instead of 3.3; descent .78 instead of .24). 9 px vs k1: y1 +1.5% (.3..2.6), y2 +2.5, y3 +1.3 (.1..2.5), y4 +2.1.
- **SLOT_GAP** .2 letter widths between onset and medial column: +.1% (-1.0..+1.0); default in runs/sac2.sh.
- Weight .6 and 11 px results for y1: out/saccade_info_q0.6_y1.json, _q0.6_y3, _r11_y1gap vs _r11_k1.

### Confirmation of y1 (2026-12-28; 6 seeds, current signs, SLOT_GAP .2)
Saccades vs b03: 9 px y1 +.7% (-.3..+1.7), e20 -1.3% (-2.1..-.5); 11 px y1 +.9% (+.1..+1.7), e20 -1.3% (-2.2..-.5). So y1 is about 2% behind e20, inside the 2-3% that the corner assumption alone moves; y1 stays the base on looks and ancestry (user's choice). Saccades per 100 words, y1: 64.5 / 72.4 (9 px), 59.0 / 65.4 (11 px) at .95 / .99.
Open: b + h nearly doubles a stem (rubahe); punctuation unscored; tier 2 (half strokes).

### Facing stems and punctuation (2026-12-28)
- **STEM_KERN** .12 letter heights wherever two upright strokes face each other inside a word (saccade_info.facing; the -n bar counts as a stem): rubahe, jandan, denpul. y1, 2 seeds: 9 px +.9% (-.1..+1.8), .06: +.6%; 11 px -.4% (-1.5..+.7). Default in runs/sac2.sh.
- **Punctuation** (runs/punct_check.py: reader misreads of the marks against every block type with >= 5 occurrences, the codas and each other, 9 and 11 px): against letters the worst is ) / ( with the -n bar, .026 / .024 at 9 px (90% of blocks have a worst rival of .049 or less). Among the marks only ( with ) .30 (each other's half turn) and , with ' .12. No change needed. Still not in the saccade score. The marks were checked at their place on the line, not next to every neighbour.

### Half strokes (tier 2) and syllable seams (2026-12-28)
Pool _t12p = tier 1 + 1,105 half-stroke letters filtered by looks / ancestry (quad_tier_pretty.py). quad_codas.py takes the pool from FEATURE_CODE / MIS_LK. Saccades vs y1, 2 seeds, 9 + 11 px, .95 / .99:
- **Whole sets**: t20 (AES .03, ANC .2) +.9% (0..+1.9); t10 (.06, .1) -.2% (-1.2..+.7). Mean ancestral distance y1 .192, t20 .136, t10 .219.
- **Single letters in y1** (SCAN_LETTER, 15 letters, whole pool): half strokes lower the objective clearly only for g (-.00104 of .2897), slightly for x and f. Scored: g1 (g = half-barred diagonal) +.5% (-.3..+1.4), g2 (g = [cd][de][di][ef]~, full strokes) +.3% (-.6..+1.1), xs (x = Sigma [ab][ae][bc][eg][gh][hi]~) +.9% (+.1..+1.7), ws (w = [be][eg][eh][ei]) +.6% (-.2..+1.4), **y1g2x** (g2 + Sigma) -.1% (-1.0..+.8).
- **Syllable seams**: blockgram.split_unlisted splits 443 unlisted derivatives (667 tokens of 30,743 in Doxo). y1 rescored: +.2% (-.7..+1.0) vs the old split; y1g2x vs y1 with the new split 0.0% (-.9..+.9). Scores before this change used the old split; rescore the base when comparing with them.
- **Rejected: xs, y1g2x, ws.** They break the hard rule that only s/z and v/w may be one stroke apart: s/x with Sigma is 1 coarse stroke, .94 reader bits; c/w with the tree-shaped w is 1 stroke, 1.14 bits. Hand-made swaps bypass the search, so check them with EVAL_FROM before scoring. s/x with Sigma: likeness .40 instead of .15 (2nd most alike of 210 pairs, was 29th), pair cost .00223 instead of .00081 (+.0014 = +.5% of the objective); 14 minimal pairs (sa/xa, sama/xama, safe/xafe, mas/max, sen/xen ...). The saccade score shows no loss, within its noise of about 1%.
- **y1g2** (only g changed, no rule broken, objective .28931 vs .28971) is the new base set (user, 2026-12-28).

### Confirmation of y1g2 (2026-12-28; 6 seeds, new syllable seams)
Saccades vs y1: 9 px -1.0% (-1.6..-.4), 11 px -1.0% (-1.8..-.3). Per 100 words at .95 / .99, y1g2: 64.2 / 71.6 (9 px), 58.0 / 64.9 (11 px); y1: 64.4 / 73.0, 58.8 / 65.3. Not worse at either size; the gain is under the 2-3% that the reader's corner assumption alone moves. Baseline for later comparisons: out/saccade_info_seam9_y1g2.json, _seam11_y1g2.json.

### Dense blocks (2026-12-28)
Blocks with a medial and a coda are 1.1% of all blocks (syon, swal, nyan, nyor ...), so the saccade score cannot see them; measured with runs/dense_blocks.py (white space between the parts, reader confusions, picture). The column now moves by the white between the ink, not by a fixed gap: **SLOT_CLEAR** .14 letter heights (never closer than SLOT_GAP), **STACK_MED_H** .32 (medial above a coda, .36 without one), **SLOT_SEP** .24 (medial over coda; was .2). Defaults in runs/sac2.sh; SLOT_CLEAR=0 STACK_MED_H=.36 SLOT_SEP=.2 = the old drawing.
- Least white (letter heights): letter to coda .035 -> .140, letter to medial .080 -> .140, medial to coda .085 -> .125, vowel sign to medial .138 -> .148. Mean width of a dense block 1.07 -> 1.11.
- Confusions were never the problem (worst 9 px pair tran / tral .008) and do not change. SLOT_CLEAR .18 with STACK_MED_H .30: airier, 1.16 wide, tran / tyan .010.
- Saccades, 6 seeds, vs the old drawing: 9 px 0.0% (-.7..+.6), 11 px -.1% (-.9..+.6). Baseline: out/saccade_info_seam9_y1g2n.json, _seam11_y1g2n.json.
- Slots, order and stacking are unchanged.

### Vowel signs and medials by the pipeline (2026-12-28)
`sign_search.py`: 71 vowel signs and 32 medials drawn inside the real blocks -> likeness under hard viewing (mean of the reader at corner weight 1.2, the reader at .01, and blurred pixels) -> weights (half the word list's minimal pairs, half co-plausibility) -> small prices for strokes, uneven ink, unlikeness to the onset -> exact search. Sets: out/sign_set_*.json, drawn with SIGN_SET=file HS_SIGNS names "set:i" ... Estimated confusion: vowels now .070, V3 .060; medials now .160, only r changed (M3) .117, all changed (M2) .099.
- **Finding**: the r medial and the no-vowel sign were the same horizontal bar (against the one-pool rule), r is easily missed, w / y are alike.
- **V3** = same kinds, new sizes: i dot radius .16 (.14), e cup .47 x .29 (.62 wide), u tick .28 high on a .30 line (.22 on .47), no-vowel bar .36 (.47), o unchanged. Wider-set o dots (V1, .20 from the centre) merge with the neighbour's into a row of four: rejected; the likeness tables do not see neighbours.
- **M3** = r a small T, l a wider rising stroke, y and w unchanged. **M2** = r T, l falling stroke, y two bars, w hook (like its onset). **V4** = V3 with i two dots, o one.
- Saccades, 6 seeds, vs the current signs, 9 / 11 px: V3 -5.5% / -4.0%; V3+M3 -5.4 / -4.1; V3+M2 -5.8 / -4.6; V4 -7.0 / -5.4 (V4 vs V3 -1.7 / -1.5). Corner weight .6 and .01 (9 px, 2 seeds): V3 -5.7 / -5.3, V3+M3 -5.9 / -6.4, V3+M2 -6.0 / -6.1: the gain does not hang on the corner assumption.
- Block confusions at 9 px, blocks with a medial only: kla / kra .064 -> worst pair .012 (M3), .011 (M2).
- **Adopted: v7m3** (user: "Favor reading efficiency here over resemblance for vowels"): o one dot, i two dots, u two bars, e cup, no vowel bar, + M3; default in runs/sac2.sh (SIGN_SET=none = the signs before). 6 seeds, all + M3, vs V3+M3, 9 / 11 px: v4m3 (i dots, u tick) -1.3 / -1.1; v5m3 (i tick, u dots) -.4 / +.9; v6m3 (i bars, u dots) +.4 / +.6; **v7m3 -2.7 / -1.9**. v7m3 vs v4m3: -1.4 (-2.0..-.7) / -.7 (-1.5..0); corner weight .6 -.4, .01 -.7 (9 px): never slower, the lead over v4m3 is within the margin of doubt. Per 100 words at .95 / .99: 59.2 / 65.9 (9 px), 55.0 / 60.4 (11 px). Baseline: out/saccade_info_sg9_v7m3.json, _sg11_v7m3.json.
- **Onsets rechecked with the new signs** (same 2 seeds, vs y1g2, 9 / 11 px): e20 +.5 (-1.0..+2.2) / -.9 (-2.4..+.6); k1 +1.1 / -.9; y1 +1.7 / +.4; t10 +2.5 / +.9. No set beats y1g2 at both sizes: it stays. Only finished sets were compared; the onsets were not searched anew.

### Wider medial search (2026-12-28)
`sign_search.py` with MED_POOL=wide: 121 shapes (every clean one- or two-stroke shape of the letter frame, very clean three-stroke ones, curves, each sound's own letter in small), judged with the new vowel signs; other sounds' letters, the u bars and the present vowel shapes excluded. MED_ONLY=names limits a run to finalists. Assignment exact (only r/l, r/w, y/w and none/x compete).
- Estimated confusion (reader part, corner weights 1.2 and .01): current M3 .104; A (r own letter, l tee-up, y [ae][de][ef][ei], w hook) .048; B (r T, l rising stroke, y as A, w hook) .083; C (r own, l double slash, y arrow, w hook) .045; D (all four own letters in small) .107. Single strokes only: about .18 on the three-measure scale (current .126).
- **Saccades, 6 seeds, vs M3, 9 / 11 px: A -.4 / -.4, B +.2 / -.9, C +.1 / -.6, D -.1 / -.8**: all within the margin of doubt. Medials stand in 3.9% of the blocks; no further speed to gain there.
- Whole blocks at 9 px, worst mix-up among medial-only blocks: M3 .012, A .031, B .030, C .126 (pra / pya), D .081 (bla / bwa). kra / kar with the same small r: .0001. y, l and the double slash clot at 9 px as small copies.
- M3 stays the default unless the user chooses otherwise; B and A free the ring (the vowel carrier's shape). Picture: out/interim/medials_2026-12-28.png; sets out/sign_set_v7a8.json (A), _v7c1.json (B).

### Flash test with real readers (2026-12-28)
`flash_test.py [out.html] [set tag]` (12 s) + `flash_test_template.html` -> `out/flash_test.html`, one self-contained page; geometry from saccade_info.py (new env SHEET_EXTRA = blocks to draw even if unattested, with stem spacing to 40 common neighbours).
- Trial: marks, block between two common full blocks, mask 200 ms, then 5-6 shapes to pick from. 122 flashes a run (61 per size: 21 onsets, 12 vowels, 10 medials, 12 codas, 6 stacks); 6 practice flashes. Flash time per size: 3 right = shorter, 1 wrong = longer (about 79% right).
- Neighbours are never loose codas: ka + r looks like kar.
- Results: localStorage, JSON download, several files can be added together; time needed per size, share right per kind, most mixed-up pairs with the simulated reader's rank, rank correlation from 300 flashes. Onset and stack alternatives are partly CHOSEN by the simulated reader (3 of 5), so compare within the offered pairs only.
- Rank correlation is weak evidence with little data: a simulated person who errs as the reader predicts scored only .26 after 976 flashes. Pool readers before concluding.
- Not covered: turned lines, words, saccades. Checked with a stand-in browser in Node (run, stop, save, merge, refusal of other sets); not yet run in a real browser (Chromium cannot start in the sandbox).
- **Changed the same day (user: selective attention; flashes too fast):** default mode `still`: untimed, three blocks stay on screen, asked place marked, size ladder 16..3 px (start 11, 3 right = smaller, 1 wrong = larger); result = smallest readable size and share right per size and kind. It measures legibility, not reading speed. Timed modes: `any` (which of three is asked after the flash), `middle`, `alone`. Modes are never pooled. The reader's likeness is taken at 9 px below 10 px, else at 11 px.
- **Default since the user's "how long it takes to answer": mode `speed`.** Large sample (64 px), .8-1.3 s later the small row; same / different by arrow key, time from the first frame shown. 138 questions (61 at 9 px, 61 at 11 px, 16 at 22 px), 2 in 5 the same, two breaks. Result: usual (median) time of right answers per size, extra time against 22 px, pairs by slowdown against the reader's own usual time (a wrong answer counts as twice the usual time: our choice). It times matching a shape, not reading words.
- After a first try: on a screen with 2 device pixels per CSS pixel, 9 px is still easy (almost no errors), so the answer-time test must start from the reader's own limit size (not built).

### Typography, round 1 (2026-12-28, uncommitted)
`typography.py dump.json out.json` (1 s) refines a SHEET_DUMP; `script_sheet.py` draws pen widths per point (old dumps draw pixel-identically); `runs/typo_compare.py before after picture.png` = close-up and likeness of the drawn pixels.
- weight: horizontals .90, diagonals .96 of the upright pen; strokes narrow to .74 in corners under 50 degrees, .88 where a slanted stroke arrives or crosses (the stem or bar it meets keeps its width). shoot: round and pointed parts .028 letter heights past the line. marks: vowel sign half way to the middle of the letter's top, at most .07 (d -.062, r / c +.07). space: gaps evened by white area (SPACE=.75,.3,.1,.15); stem pairs keep STEM_KERN as their least gap.
- Same text length (mean gap .218); spread of white area .102 -> .074; least white between letters .091 -> .100, between vowel signs .099 -> .151 (188 neighbours of the preview text).
- Pixel likeness 9 / 11 px: letters mean .362 -> .356 / .336 -> .331 (before the last fix of the T joints); most alike p/j .81 -> .82, n/h .81. NOT in the saccade score: that model has one pen width and one gap.
- Gotcha: a clearance near the mean gap blocks all evening-out (first try made the spread worse, .124).
- Not done: terminals (round / flat), weights for headings and small sizes, line spacing, punctuation, word space.

### Typography, round 2: stroke ends (2026-12-28, uncommitted)
`ENDS=round|flat|soft typography.py ...`; `runs/ends_compare.py picture.png "Label=dump.json" ...`. flat: free ends cut level (steep) or upright (shallow, bars), corners mitred and cut at the line; soft: flat, blurred by .022 letter heights and cut at half grey. Dots and curves stay round; punctuation follows. Sheets out/interim/script_ends_{round,flat,soft}_2026-12-28.png, close-up ends_compare_2026-12-28.png.
- Pixel likeness of the letters is the same in all three (9 px mean .355 / .356 / .352; p/j .82, n/h .81): the choice is one of looks. Undecided (user).
- Joints changed since round 1: uprights keep their width, only the slanted stroke narrows, less in small signs; bent lines (medial y) are split into strokes first, else their corner gets no mitre.
- **Serif styles (user: "What about analogs of serifs like in Latin script or the style of Hanzi"):** `ENDS=serif` (upright 1.12, bars .62, / .70, \ 1.06; feet on free stems and slants, beaks on bars) and `ENDS=song` (upright 1.15, bars .55 with a triangle at the right end and at a turning bar, slanted stem starts, / 1.05 -> .45, \ .55 -> 1.2). Vowel signs and punctuation plain; medials keep the contrast but get no feet (l with feet = z). Sheets script_ends_{serif,song}, close-up styles_compare_2026-12-28.png; `runs/style_likeness.py dump.json ...`.
  Pixel likeness 9 px, closest pairs: flat j/p .84 h/n .83; serif j/p .88 h/n .85 s/t .83; song j/p .87 h/n .86 z/k .80. Ink in dark pixels at 9 px: flat 77%, serif 78%, song 70%. Serif text is longer (mean gap .218 -> .234; feet need room). Jags where Song slants meet a stem: fixed (each stroke is cut at the outer edge of the one it meets). Flat = standard, song = book style (user).

### Typography, round 3: page (2026-12-28)
`typography.py` now typesets the dump: headings and emphasised words in the other style (flat <-> song; HEAD=, EMPH=word,word for a sample), weights title / heading / emphasis .96 / 1.06 / 1.3 (Song on a flat page), .88 / .95 / 1.1 (flat on a Song page), small copy 1.1 (`small_blocks`, SMALL_W). `script_sheet.py`: word space x 1.6 after . ! ? (SENTENCE; no capitals mark the start); justified lines may also close their spaces by up to 22% to take one more word (SQUEEZE), stretched in proportion; room for vowel signs .73 letter heights (MARK_ROOM), so sign-to-sign and foot-to-foot lines stand about .4 apart. Pages out/interim/script_{flat,song}_page_2026-12-28.png.
- Not scored by the reader; weights set by eye. Emphasis is not yet read from the text (the Markdown marks are dropped in saccade_info).

### Corpus viewer (2026-12-28, uncommitted)
`corpus_viewer.py` (50 s) + `corpus_viewer_template.html` -> `out/corpus_viewer.html`: all 35 texts of Doxo_passages_extended.tmx, set y1g2 + v7m3, flat and Song. The page breaks lines itself with the rules of script_sheet.py (constants copied: change both). Glyphs, weights and spacing come from typography.py, spaced over the whole corpus. Git-ignored: holds copyrighted texts.
- Brand names and names not adapted to Globasa phonology stay in Latin (user; BRANDS, NAMES, FULL = whole names). Digits and letters with diacritics have no sign: Latin type.
- typography.refine drops the signs of blocks missing from the dump's glyph table without a word: corpus_viewer.py adds them first.
- Checked under node 24 + jsdom (sense_vetter_web/node_modules): every text, 2 styles, 2 sizes, search and buttons. Not yet run in a real browser.

### Compactness against Latin (2026-12-28, uncommitted)
`compactness.py` (50 s, after corpus_viewer.py) -> `out/compactness.json`, read by the next corpus_viewer.py run ("Compare with", "Smallest readable size"). Observer of script_sizes.py, errors per word, glyphs weighted by corpus frequency, 25 letters against 257 blocks; target .073 misreads per word = DejaVu Sans 16 px/em. 3,421 sentences, 28,715 words.
- **y1g2: 11.2 px letter height.** Space against Latin at its own smallest size, usual pitch / equal white between lines: DejaVu Sans 16.0 px 71 / 70%, Noto Sans 16.2 75 / 72, Arial 16.9 73 / 75, Carlito 17.5 75 / 81, Georgia 17.2 70 / 70, Noto Serif 15.6 79 / 75, Times 18.7 65 / 69. Line length 62-71%.
- Real pages save less: short paragraphs end in part-filled lines and keep their gaps (title, heading and first 7 paragraphs of Vanege, 495 px columns: 82% of DejaVu, 88% of Noto Serif).
- Saccades per 100 words (2 seeds): y1g2 59.6 / 55.1 at 10 / 12 px; Latin 89.5 / 86.9 at 15.4 / 16.7 px/em.
- The saccade reader cannot set the size: y1g2 at 7 px still reads .82 of fixated words right, Latin at 16 px/em .74. runs/sac2.sh now takes SECTIONS and SAC_LATIN.
- Model only: no human has read y1g2 at these sizes; the observer knows all shapes perfectly. Turned lines not tested apart. Latin sizes inside the script text (names) are 1.25 letter heights, below Latin's own smallest size.

### All caps (2026-12-28, user: "What about a comparison with all caps?")
compactness.py measures capitals too (viewer: "Compare with", "..., capitals"). Capitals stay comfortable at 12.2-14.2 px/em (cap height about 9 px), without descenders.
- **y1g2 takes MORE space than capitals**: 108-128% (equal white between lines, caps pitch .92-1.06 em); 84-108% if capitals keep 1.2 em lines; 99-116% with equal white and 5% letterspacing. Line length still 64-75% of capitals; the lines are 22 px against 12.6-13.5 px.
- Not measured: reading speed of capitals (the saccade reader has lowercase only); crowding is not in the pixel observer, which judges single glyphs.
- **What sets y1g2's size: i (two dots) against no vowel (short bar), about two thirds of all misreads at 11.2 px.** Were that pair perfectly distinct, the limit would be about 10.0 px, area x .80 = about 87-103% of capitals, 52-63% of lowercase (upper bound; next pairs: e against u / no vowel / i). Not changed: the signs are a user decision.

### Shavian principles, estimated (2026-12-28; a proposal, nothing decided or built)
Geometry and pixel observer of compactness.py (equal white between lines); saccades NOT scored.
- The letters without their signs stay comfortable down to about 7.7 px; the vowel signs need 11.2 px. The sign zone is .54 of the 1.62 letter heights of ink per line; 140 of 231 blocks per 100 words carry a sign.
- Vowels as short letters in the line (a stays unwritten): at 11.2 px 87-99% of today's area (sign .25-.55 H wide), at 10 px 72-82%, at 9 px 60-68%. The line gets longer (about +34% at .35 H), so saccades probably rise: must be scored. The small sizes assume inline signs that legible.
- Tall / deep letters: line height +15% (.3 H each way) or +26% (.5 H) with the signs kept; .99 / 1.19 of today's even with inline vowels.
- Voicing pairs by rotation: clash with the turned lines (a turned letter would be its partner).
- One-block signs for the 20 commonest longer words: line -4.6% (50 words -8.4%); against the decision "no arbitrary word signs" (2026-12-08).

### Lowercase Latin principles, estimated (2026-12-28; a proposal, nothing decided)
- Zone above: 61% of the blocks carry a sign there; Latin lowercase letters with an ascender or descender: 29%.
- Word outline (corpus words, 8.91 bits): Latin ascender / x / descender pattern tells 6.06 bits, y1g2 signs + codas 6.97.
- Widths: mean onset ink width .684 H; the same widths with the commonest letters narrowest .625 (line about -4.8%). Wide although common: null onset ring .81, m .83, l .81, n .81; narrow although rare: j, p, z .51. Ring alone at .55: line about -1.9%. All onsets 10% narrower: -5.6%. Not checked: legibility and crowding of narrower forms.

### Narrower common letters and refined vowel signs (2026-12-28; candidates, the user has not chosen)
- **Vowel signs**: `sign_search_px.py` (1 min; tables cached) puts every candidate sign in every real block and counts misread blocks per word with the pixel observer of compactness.py; `FINE=1` = the present kinds in finer steps -> out/sign_px_fine.json; `runs/px_sets.py` writes the finalists as out/sign_set_{p0..p5,f1..f4}.json. Two dots count as one kind however they stand. (sign_search.py gave "no vowel" next to no weight and so missed i against no vowel.)
- **f1** = the kinds of v7m3, new sizes and heights: i dots r .11 / .155 raised .20; e cup .47 x .24; o dot r .20; u bars .47 wide, .26 apart; no vowel bar .47 (was .36) raised .08.
- Saccades at 9 px, 2 seeds, vs v7m3: p0 (present heights) -.3%, f4 (same, finer) +1.2, p1 -3.5, p2 -2.6, p3 -.1, f1 -5.0, f2 -2.8, f3 -2.5; other kinds p4 (i tick, zero slanted dots) +6.2, p5 +13.2. The heights, not the sizes, bring the gain; other kinds look good to the pixel observer and are slower.
- **Letters**: `runs/search_width.sh WIDTH_W TAG` = the search behind y1g2 (AES_W .03, ANC_W .2, SEED 37, 6.5 min, 1 thread) from y1g2; y1g2 had WIDTH_W .01. Narrow null ring: NULL_W=.6 in quad_to_qap.py (likeness to the nearest letter .04, as the wide one). 9 px, 2 seeds, vs y1g2, signs v7m3: narrow ring alone -.1, w04 -.4, w04 + ring -1.6, **w10 + ring -4.0**, w25 + ring -2.1. No hard rule broken (EVAL_FROM).
- w10 has y = [ab][bc][bg][cd]~, the awkward y replaced by the user's choice of y1. w10y = w10 with y1g2's y; **w10b** = w10y with j = [ab][bc][ce][de][ef][eg][gh][hi]~ (awkwardness 1.35, was 2.65). Changed against y1g2: h, j, x, c, w, z and the ring.
- **6 seeds, vs y1g2 + v7m3** (59.2 / 65.9 at 9 px, 55.0 / 60.4 at 11 px), 9 / 11 px: f1 alone -5.2 / -4.0; w10 + ring alone -3.7 / -4.0; w10 + f1 **-9.5 / -8.5**; w10y + f1 -7.9 / -5.9; **w10b + f1 -8.8 (-9.6..-7.9) / -6.2 (-7.1..-5.2)**. Files out/saccade_info_cf{9,11}_{set}_{signs}.json.
- **Smallest comfortable size**: 8.7 px with f1 (11.2 before); the letters change it by nothing, they shorten the line by 4%. w10b + f1: area -42% (usual pitch) / -37% (equal white) against y1g2 + v7m3; 37-46% / 41-51% of Latin lowercase, 62-74% / 67-79% of capitals. The observer knows every shape perfectly; no human has read this.
- Pages: out/corpus_viewer_w10b.html (git-ignored), out/interim/compare_width_signs_2026-12-28.png, script_w10b_f1_2026-12-28.png. To measure another set: SIGN_SET=... ONLY=flat_small corpus_viewer.py page.html TAG, then SCRIPT_ONLY=1 compactness.py page.html out.json.
- Open: f1 and w10b were found and scored on the same corpus; the final choice among w10 / w10b; the signs were searched with y1g2's letters.
- **Adopted (user, 2026-12-28 evening): w10b + f1 is the base**, default in runs/sac2.sh and corpus_viewer.py; out/compactness.json is now its own (y1g2: out/compactness_y1g2.json). SIGN_SET=$PWD/out/sign_set_v7m3.json + tag _y1g2_c = the base before.
- **Next**: thin letters (see DECISIONS.md): thin forms for the pool of code_assign.py need widths and a likeness table (quad_hard_likeness.py) first; k's cross with shorter arms is the easiest, t gains most.
- **Next (replaces the thin-letter step above; user's width goal, 2026-12-28)**: (1) measure Latin letter ink widths at each typeface's smallest comfortable size (the average weighted by corpus frequency = the yardstick, user 2026-12-28) against every w10b onset at 8.7 px; (2) search onsets from w10b with a MINIMUM drawn width, narrow width as a ladder (now .6 of the wide one, e.g. .7, .8) and the null ring likewise; (3) score saccades at 9 / 11 px and line length against w10b.

### Width against saccades (2026-12-29)
- **Yardstick** (runs/width_yardstick.py): the average Latin letter = 7.0 px of ink (6.3-7.8 by typeface) = .81 letter heights at 8.67 px. w10b: wide onsets 7.5 px, the 11 narrow ones 4.9.
- **Price**: all onsets at 7.0 px (runs/width_ladder.py, set _wl92a_c), 9 px, 2 seeds: 61.1 / 68.9 against 53.8 / 60.4 (6 seeds). The user: "Minimizing saccades is most important": the width goal is dropped wherever it costs saccades; w10b + f1 stays. The full-width search (code_assign WIDE_ONLY=1) was stopped unfinished.
- **Narrower** (same strokes and codas; narrow / wide share of .75 H), 9 px, .95, 2 seeds vs w10b (.60 / 1): .60/.92 -.1% (-1.9..+1.8), .60/.80 +1.9 (-.1..+3.9), .53/.80 -2.2 (-4.0..-.3), .53/1 -3.6, .50/1 -4.6. Only the narrow letters gain from narrowing.
- **6 seeds, vs w10b + f1**, mean of .95 / .99, 9 / 11 px: .53 -3.0% (-3.8..-2.3) / -3.9 (-4.6..-3.1); **.50 -5.6% (-6.3..-4.9) / -6.1 (-6.8..-5.3)** = 50.7 / 57.1 at 9 px, 47.8 / 53.9 at 11 px; .50 vs .53 -2.6 / -2.3. Files out/saccade_info_cf{9,11}_{wn53w100,wn50w100}_f1.json.
- **Compactness** (smallest comfortable size, area usual / equal white): w10b 8.67 px; .53 8.70 px, -2% / -2%; .50 8.72 px, -3% / -3%.
- **Limit**: at .467 y breaks the gap rule (.287 < .3); m, l, n break the 30 degree rule at .6, so they need other strokes to be narrow.
- Picture: out/interim/compare_narrow_2026-12-29.png. Vowel signs keep their size and stand closer together over the narrower letters.
- **Proposed as the new base, waiting for the user**: set _wn50w100_c with signs f1 (to adopt: defaults in corpus_viewer.py, baselines cf*_wn50w100_f1). No human has read it.
- **Next**: search the onsets at that width: NARROW_W=.375 needs the reader data (quad_reader_build.py, its own READER_DIR), feature code and hard likeness built anew; the present tables are for .45. Then recheck the vowel signs at the closer spacing.

### Letter search at the .50 width (2026-12-29; candidates, nothing adopted)
- **Tables**: NARROW_W=.375 EXACT_W=1 (new switch in quad_reader_build.py: whole pixels make .45 and .375 equal at 7 x 9 and 5 x 7 px), READER_DIR .../quad_reader_n375, out/feature_code_quad_t1n375.json, quad_hard_t1n375.npy; 40 s in all. The same 1,046 of 3,739 letters fit narrow at both widths. naturalness_codes.json is keyed by code only, so another NARROW_W now gets its own file (_n0.375).
- **The present letters at .50 break a hard rule by a little**: t / g 1.45 bits apart (minimum 1.5). n50h = g [ad][ce][dg][eg] (wide) repairs it at no cost (6 seeds: +.1% / .0%).
- **Search** (runs/search_width.sh .1, START_FROM w10b, 4 runs, ~6 min side by side): n50a = n50b (seeds 37, 41; AES_W .03, ANC_W .2); n50c AES_W .06; n50d AES_W .06, ANC_W .4. c and d tie with the present letters (-.2 / +.2%). n50a has the awkward y ([ab][bc][bg][cd]~, 3.4) and v ([af][ah][ch], 2.1). **n50f** = n50a with y [ab][bc][ce][de][ef][eg]~ and v [ab][ah][bc][ch][gh][hi] (SCAN_LETTER).
- **6 seeds vs the present letters at .50** (signs f1), 9 / 11 px: n50a -2.3% (-3.3..-1.2) / -3.3 (-4.4..-2.3); n50f -.7 (-1.8..+.4) / -1.9 (-3.0..-.9). Against w10b + f1 (the base): n50a -7.8 / -9.2, n50f -6.3 / -7.9.
- **Tie-breakers** (runs/tiebreak.py BASE.json SET.json ...), awkwardness / ancestral distance: w10b .72 / .17, n50a .85 / .10, n50f .73 / .11.
- **Compactness**: n50a, n50f 8.80 px, area -2% against w10b, +1% against the present letters at .50.
- **One-pool rule**: r = [ce][eg] (onset and coda) is the same bare rising stroke as the medial l; the search does not see the medials. Repairs on n50f, 9 px, 2 seeds: r with its crossbar (n50i) +.1%; medial l as a falling stroke (out/sign_set_f1l.json) -1.8%. TODO: give code_assign the medial shapes as forbidden codewords.
- **Key** (user: "I would like to see a key"): runs/key_sheet.py -> out/interim/key_n50_2026-12-29.png; comparison out/interim/compare_n50_2026-12-29.png.
- **Ancestry key** (user: "Have key of the related Phonecian descended letters"): runs/ancestry_key.py -> out/interim/key_ancestry_2026-12-29.png. phoenician.py scores only the likeness to the sound's own ancestors, not to other sounds' letters: x = I is the old zayin, c = H is het / eta.
- **6 seeds with the medial l falling** (out/sign_set_f1l.json), vs the present letters at .50 + f1, 9 / 11 px: n50f -1.5% (-2.5..-.5) / -2.3 (-3.4..-1.2); n50a -2.3 / -3.1; the present letters with f1l +.4 / -.4. Against w10b + f1: n50f -7.0 / -8.3.
- **Look-alike penalty** (ANC_WRONG=.3, phoenician.wrong) and **FORBID** (medial / -n / bar shapes, one-pool rule): n50q -3.1% (2 seeds), no wrong look-alike, awkward y and v; **n50w** = n50q with y [cd][de][ef][fg]~ and v [ab][ah][bc][ch][gh][hi] -1.1% (-3.3..+1.3); n50u -.9; n50o, n50p +.6. Open: j = E is excused by Brahmi ja; x = Z with a bar looks like the real Phoenician yod (our straightened yod does not).
- **Free vowel carrier** (FREE_NULL=1 NULL_RING=0; user): three searches (n50r, n50s, n50t) all chose the narrow ring; n50s = n50q, n50r = n50t = n50p with another w and v. So the ring stays by the search's own choice. Its likeness still comes from the box, not the circle. Not scored in a comparison here: out/saccade_info_wl9_n50{r,s,t}.json exist.
- **u marker** (user: "The u letter gives too much crowding", clarified "u marker"), n50w, 9 px, 2 seeds, vs two bars now; smallest comfortable size now 8.80 px: wave +17.6%, arch +12.8, u / no vowel swapped +10.3, caret +9.3; **two upright ticks (sign_set_uf) -1.6 (-3.6..+.2), 9.19 px, area +9%**; ticks further apart ug / uh / ui -1.1 / 0 / -.8, 9.3-9.5 px; bars .30 wide, raised (ua) -.7, 8.96 px; **bars .38 wide, .04 higher (sign_set_uj) -1.7 (-3.7..+.4), 8.89 px, area +2%**. Picture out/interim/compare_u_2026-12-29.png. Waiting for the user's choice.
- Keys: out/interim/key_n50q_2026-12-29.png, key_ancestry_n50w_2026-12-29.png.
- **More u shapes** (user: "explore other shapes"; out/sign_set_x{a..p}.json, n50w, 9 px, 2 seeds, vs two bars): two strokes tie: // -.8%, \\ -.5, + -.5, x -.8, H 0, square arch +1.0 (all intervals include 0); joined or single strokes lose: Z +1.7 (-.4..+3.7), N +2.2, upside-down T +2.2, bar + dot +5.7, < and > +6.5, corners +7 / +8, one tick +10.4, one long slant +15.1. Smallest comfortable size (two bars 8.80): square arch 8.97, H 8.99, // x 9.10, \\ + 9.11, two ticks 9.19; bars .38 (uj) 8.89 stays the most compact alternative. Picture out/interim/u_shapes_2026-12-29.png (runs/marker_sheet.py).
- **u = square arch** (user: "I prefer G"): sizes on n50w, vs two bars: .34 wide (as chosen) 8.97 px, area +4.0%; .40 8.93, +3.1; **.46 (out/sign_set_g2.json) 8.82, +.6**; lower .40 9.15, +8.1; raised .40 9.04, +5.7. Saccades +1.0..+1.5%, all intervals include 0. g2 is used from here on (six-seed files out/saccade_info_cf{9,11}_n50{f,q,w}_g2.json).
- **Costliest vowel mix-ups** (user: "which vowels are costliest to confuse"; runs/vowel_cost.py -> out/vowel_cost.json, out/interim/vowel_cost_2026-12-29.png). Words per 1,000 read as another word if the two markers looked the same (word list, freq_blend, no sentence context): a/o 26.2 (na/no, kam/kom), e/o 21.0 (te/to), a/e 13.1 (da/de), i/u 6.7 (in/un, ki/ku), e/i 3.9, e/u 3.8, a/i 3.6, a/u 1.7, i/o 1.3, o/u .04; no vowel ~0. Times the likeness at 8 px (n50w): square arch g2 1.45 mix-ups per 1,000 words, 62% of it i/u (two dots against the arch 13%, against two bars 4%); two bars .95; rising slants 1.16.
- The same markers dealt out anew (g2, a none, e cup): **i one dot, o two dots, u arch .59**; i one dot, o arch, u two dots .41 (now 1.45). To be scored by saccades (sign sets still to be written); the saccade score decides.
- **Six seeds with the new markers** (h1 = i one dot, o two dots, u arch .46; out/saccade_info_cf{9,11}_{set}_h1.json). h1 vs g2 (old assignment) on n50w: 9 px -.9% (-1.6..-.2), 11 px +.3 (-.6..+1.2): kept, as the user asked. Against w10b + f1, 9 / 11 px: n50q -8.1 / -8.5; **n50x** (n50q with the clean v [ab][ah][bc][ch][gh][hi]) **-8.1 (-9.1..-7.2) / -8.3 (-9.3..-7.4)**; n50f -7.0 / -7.4; n50w -5.7 / -6.0; n50z (clean v, y [ab][ah][bc][bi][gh][hi]) -5.6 / -6.0. Every clean y tried costs 2.7-2.8% against n50q.
- n50x: no hard rule broken, no look-alike from another sound, awkwardness .85 (y 3.42 is what is left), ancestral distance .08, 8.78 px, area -2% against w10b. Absolute .95 / .99: 49.4 / 55.6 (9 px), 47.1 / 52.2 (11 px).
- **ADOPTED 2026-12-29 as the default base: n50x + h1** (user: "make n50x the new defaults"; not committed). Defaults changed in runs/sac2.sh, corpus_viewer.py, flash_test.py, sign_search.py, runs/width_yardstick.py; sign_search_px.py still lists the old signs f1 as NOW (note in its header). To adopt: default tag _n50x_c and out/sign_set_h1.json in runs/sac2.sh and corpus_viewer.py, baselines cf*_n50x_h1, out/compactness.json, DECISIONS.md. Key: out/interim/key_finalists_2026-12-29.png.

### Tweaks of the letter y (2026-12-29; user: "Could the y letter get microtweaks to be better looking?", then "I favor C")
- runs/letter_tweaks.py draws one letter off the grid (free lines), measures closeness to the other letters and writes sets out/tejameskri_v3_qap_n50xy{NAME}_c.json. Pictures: out/interim/y_tweaks_2026-12-29.png, y_tweaks2_2026-12-29.png.
- Saccades against n50x + h1, mean of 9 / 11 px and both criteria, six seeds (out/saccade_infon50xy{NAME}_h1.json): control "now" (same y as free lines) +.3% (-.2..+.8); C2 -.0 (-.5..+.5); C1 +.8 (+.3..+1.3); C3 +1.1 (+.5..+1.6); B +1.3 (+.7..+1.8); **C +2.1 (+1.5..+2.7)**; E +2.8; G +4.3.
- What the scores say: the stub left of the stem helps the model reader, extra width costs. The pixel closeness measure did not predict the order.
- **ADOPTED: C1** (user: "C1 also look good"), default tag _n50xyC1_c with signs h1; baseline out/saccade_infon50xyC1_h1.json. The y before: _n50x_c. After a change of set: viewer -> compactness.py -> viewer.
