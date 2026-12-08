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

Nothing is committed. All results below are model results, not adopted.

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
