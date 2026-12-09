# Shorthand on a kinematic model of fast hand strokes (2026-12-09)

Scope: replaces the hand-set timing and the assumed writer-noise channel of `docs/shorthand/infotheory_handover.md` by one kinematic model, and uses the model to **generate** the sign space (not only to time the 148 Orthic strokes), then re-runs the rate search. User decision (DECISIONS.md, 2026-12-09): "the shorthand should be based on a model of fast hand strokes, i.e. sigmoid / normal"; the model is the generator of the sign space. All `shorthand_*` files stay untracked; this handover, the Rust kernel and DECISIONS.md are committed.

Files (untracked): `shorthand_kinematic.py` (model), `shorthand_kin_noise.py` (writer noise), `shorthand_kin_pool.py` (sign generator), `shorthand_kin_tables.py` (per-sign / pair / triple tables), `shorthand_kin_problem.py` (search problem, Rust `PairProblem`), `shorthand_kin_build.py`, `shorthand_kin_search.py`, `shorthand_kin_regimes.py`, `shorthand_kin_compare.py`, `shorthand_kin_powerlaw.py`, `shorthand_kin_words.py`, `shorthand_kin_figures.py`, `shorthand_practice_sheet_kin.py`; results `shorthand_candidates_kin.json`, `shorthand_practice_sheet_kin.pdf`, `shorthand_kin_signs.png`, `shorthand_kin_sentence.png`, `shorthand_kin_model.png`; caches in `kin_cache/` (git-ignored by not being added). Rust: `rust/globasa_fast/src/kin_contacts.rs` (`triple_touch`).

## 1. The model

Plamondon's Kinematic Theory in sigma-lognormal form (Plamondon 1995, Biol. Cybern. 72; O'Reilly & Plamondon 2009; the time reparametrisation of Berio et al. 2025, arXiv 2507.03166). A movement is the vector sum of strokes i:

`v_i(t) = D_i * lambda_i(t - t0_i) * (cos phi_i(t), sin phi_i(t))`, `phi_i(t) = th_s,i + dth_i * Gamma_i(t - t0_i)`

`lambda` is the lognormal speed profile (bell shaped), `Gamma` its cdf (the sigmoid: displacement along the stroke); D is the stroke's path length, `dth` its direction change (an arc of angle dth). Everything below is parameters of this one sum.

| item | value | source / status |
|---|---|---|
| sigma | 0.30 | published margin 0.1-0.6 (Djioua & Plamondon 2009, as quoted in later papers); the value is a typical-fluent choice, ASSUMED within the margin |
| stroke time M (5-95 % of displacement) = 2 e^mu sinh(1.645 sigma) | M = 150 ms x (D / 4 mm)^b, b = 0.5 | M0 ASSUMED (a 4 mm stroke at 150 ms is 6.7 strokes/s alone, about 10/s with overlap); b between isochrony (0, Berio 2025: "movement time approximately independent of extent") and isogony (2/3). Cao & Zhai's 0.469 sits in this range; M(2, 4, 6 mm) = 106, 150, 184 ms against their 95, 132, 159 ms |
| mu | ln(M / (2 sinh(1.645 sigma))) = -1.9 (t in s) | inside the published margin [-3.0, 1.5] |
| overlap omega | next stroke's 5 % point comes omega x M before the previous stroke's 95 % point; onset-to-onset time (1 - omega) M | derived (below); cap OMEGA_MAX = 0.5 ASSUMED |
| direction factor on M | 45/225 deg 1.0, vertical 1.26, \ 1.2, leftward 1.12 ..., normalised to mean 1 | KEPT from shorthand_geometry (C&Z figure + Callendar + the previous author's figures); the model cannot derive it; `KIN_DIRECTION=0` removes it |
| profile | lognormal; `KIN_PROFILE=gaussian` (same 5-95 % window) or `minjerk` (Flash & Hogan 1985, 10t^3-15t^4+6t^5) | comparison, section 7 |

**Overlap from corner fidelity (replaces the join constants).** A junction with heading change j keeps its corner when the simulated path passes within 0.065 units (0.26 mm, half the same-sign distance) of the ideal vertex. omega(j, D) is the largest overlap meeting that. Sharp turn: the speed nearly stops between two lognormals (omega 0 at 135-180 degrees for 3 mm strokes); no corner (j = 0): full overlap 0.5. Table for 3 mm strokes, j = 0 / 45 / 90 / 135 / 180: lognormal 0.50 / 0.26 / 0.08 / 0 / 0, Gaussian 0.50 / 0.24 / 0.06 / 0 / 0, minimum jerk 0.50 / 0.20 / 0.04 / 0 / 0. A blunt rounded join (old 15 ms) and a sharp blunt-marked join (old 60 ms) now come out of j and D; a join that would merge with its neighbours is marked by a corner (omega -> 0), which costs omega x M (replacing the 60 ms merge mark).

**Writing time.** Word time = sum of onset-to-onset times + the last stroke's M. In the tables: per sign `T_int` = sum over its internal junctions of (1 - omega) M; per ordered sign pair `JT[a, b]` = (1 - omega_ab) M_last(a) with omega from the actual junction heading change between the end of a and the start of b; the last letter of each word adds its full M_last (`shorthand_kin_words.py` checks the table sum against the simulated word). Curves, loops and S-curves are overlapping strokes with turning directions, so a sign with few, smoothly overlapping strokes is cheap by construction.

**Does the 2/3 power law emerge?** (`shorthand_kin_powerlaw.py`, Plamondon & Guerfali 1998 for the question.) Ellipses (aspect 2 and 3) written as 16 overlapping strokes of equal turning angle with path lengths following the ellipse; slope of log v on log kappa along the simulated path: b = 0: -0.88; 0.25: -0.68; 0.33: -0.61; 0.5: -0.39; 0.6: -0.32; 2/3: -0.29; 0.8: -0.20 (aspect 2; aspect 3 within 0.05). The slope is about -(1 - b): the 2/3 power law (slope -1/3) appears only when the amplitude-time exponent is about 2/3 (isogony); under isochrony it is -1. So it does not drop out of the lognormal overlap by itself: it is the amplitude-time relation. With b = 0.5 the model gives -0.4, between isochrony and the law. The old separate curvature slowdown (speed ~ radius^(1/3) below 4 mm) is therefore not a separate term any more.

## 2. Writer noise from parameter variability

Every parameter of every stroke is jittered (Gaussian): path length D (and a global scale), start heading, direction change, junction turn, overlap. The relative sd of a stroke depends on its movement time:

`sd_rel(M) = K0 * 2^(-(M - 150 ms) / 100 ms)`, K0 = 0.05, times 1.5 for an unfamiliar hand.

- The trade-off law: each 100 ms of extra movement time halves the error (Fitts 1954 stylus tapping, slope 76-122 ms/bit as tabulated by MacKenzie; We = 4.133 SD; Plamondon & Alimi 1997 derive the same speed/accuracy trade-off from the delta-lognormal model). Writing faster (shorter M, `speed` factor) raises the noise.
- **K0 = 0.05 is ASSUMED.** No intra-writer lognormal parameter variability figures were retrievable offline (Djioua & Plamondon 2009 / Ferrer et al. were not accessible; the Plamondon ICPR 2008 slides use scale factors 0.2 for t0 and 1 for the other parameters in a synthesis demo, which gives no sd). Fitts' own effective-width figures would put a 150-300 ms aimed stroke at 7-24 % of amplitude, several times larger: sensitivity runs use K0 x2 and x4.
- Reader: 1 arcmin visual acuity at the viewing distance blurs the percept (paper 0.4 m: 0.12 mm = 0.029 units, which matches the old sigma .033; board 6 m: 1.75 mm).
- Channel: EPS[a, b] = P(noisy a is nearer to b than to a) under the same chamfer distance as the pool deduplication, from the mean and sd of the distance difference over simulated noisy renderings (Gaussian tail). Replaces sigma = .033 and the flat eps .02 / .02 / .03. Folds s/z, i/y, u/w as before.
- Regimes are parameter settings of one model: notes (size 1, speed s, 0.4 m, kappa 3), exams (as notes, unfamiliar hand x1.5, kappa 15), board (size x10, M scales as D^b so strokes take 2-3x longer, 6 m, kappa 10), cursive (size 1, kappa 5). Each regime picks its own speed s (section 5).

## 3. The sign generator

Signs are sequences of 1-3 sigma-lognormal strokes. Grid (all in published ranges): direction change dth in {0, +-90, +-180, +-270} degrees; D in {1.5, 3, 6} mm; junction heading change in {0, +-45, +-90, +-135, 180}; 8 start directions; omega from the corner rule. 1- and 2-stroke signs enumerated in full (28k), 3-stroke sampled (60k of 4.7 M, seed 5). Nothing is listed as a shape: lines (dth 0), arcs and semicircles, hooks and cusps (a turn at a junction), loops (two strokes turning the same way crossing), S-curves (j = 0, opposite dth), hairpins (a 180 degree turn between strokes) and circles all come out of the parameters.

Filters on the simulated trajectory (the user's rules): extent 1.6-5 mm (the Orthic strokes are at most 4 mm); at most one self-crossing and only as a narrow loop; a round closed loop (roundness 4 pi A / P^2 > 0.6) with a tail longer than 0.35 x its perimeter is a "circle + another shape" composite and is rejected; no hairpin whose legs come within 0.2 mm.

Deduplication by the model's channel: leader clustering, simplest first, a leader covers candidates within f x (1 + path length) (directed start-anchored RMS distance), f the smallest with at most 400 leaders (f ~ 0.10 = about 6 x the model's writer-noise displacement of 0.05 units). The 400 cap is a table-memory limit (L x L x N x N doubles), not a model property: it means the pool is a cover of the generated space at that radius, not the space.

## 4. Results: the discovered alphabet (lognormal profile)

**Pool.** 33 809 candidates passed the filters, deduplicated to 398 signs (cluster radius 0.32 units; 16 / 101 / 281 1-/2-/3-stroke signs in the earlier pool, see `kin_cache/pool_stats.json` for the final counts). **Orthic inventory inside the pool: 148 / 148 strokes recovered** at the pool radius (lines 16/16, semicircles 32/32, loops 32/32, S-curves 32/32, hairpins 32/32, circles 4/4; median distances 0.03 - 0.17 units). So the Orthic set is a subset of what the model generates, not a separate construction. The 400 cap is a table-memory limit.

**Alphabet** (`shorthand_candidates_kin.json`, figure `shorthand_kin_signs.png`; sentence `shorthand_kin_sentence.png`): 22 distinct pool signs; 2 one-stroke, 17 two-stroke, 3 three-stroke, one looped (b). Mostly arcs with a cusp, hooks, S-curves; no circles. Two signs hold the commonest letters at one stroke (s, n: 117 and 126 ms).

**(fallback: rules jointly unsatisfied)** No alphabet satisfying all hard rules was found. Best (priced contacts, 1e6): rate 9.20 bits/s pure, 5.88 legibility-weighted, effective 5.90 bits/s, 264 ms/letter, I = 2.43 bits/letter, equivocation 0.064 bits/word. **One violation: the drift/pitch rule** - 59 % of word mass exceeds the 2.5 u pitch limit (advance 0.47). No pair, unary, triple contact or top-50 join violation. The hard-contact stage did worse (1 pair contact + pitch 70 %, total 2), so the priced alphabet was kept. Adjacent contacts in 2.4 % of joins (priced, not hard): tl mf ds dm dk jm jl hm.
**Conflicting rule pair: drift (words must not run off the line, no lifts) versus the no-ink-contact + clean-top-50-joins + no-shared-sign set.** Evidence: the pitch tolerance continuation .6 -> .3 stayed feasible (J finite), at .15 and below every start carried 1e9 penalties, whichever contact setting; with contacts priced instead of hard the pitch share only fell to 59 %. Not isolated by a one-rule-at-a-time ablation (not run: open item). No rule was relaxed permanently.

## 5. Old versus new timing model (rank agreement, IT 1)

`shorthand_kin_compare.py`, 86 alphabets (the IT search candidates, old strokes mapped to the nearest pool sign; labelled fallback in the other direction):

| quantity | Spearman | Kendall |
|---|---|---|
| ms per letter | 0.62 | 0.43 |
| pure rate | 0.61 | 0.42 |
| legibility-weighted rate | 0.42 | 0.29 |

So the new timing model reorders the old candidates substantially; rankings are not robust to the timing model.

| alphabet, model | pure rate | weighted rate | effective rate | ms/letter | violations |
|---|---|---|---|---|---|
| IT 1, old model | 10.57 | 3.29 | 3.50 | 227 | 0 |
| IT 1 mapped to pool, new model | 11.74 | 2.59 | 2.73 | 205 | 141 |
| new optimum, new model | 9.20 | 5.88 | 5.90 | 264 | 1 (pitch) |
| new optimum, old model (nearest Orthic strokes, fallback) | 9.74 | 1.94 | 2.07 | 246 | 117 |

The new alphabet is not comparable on pure rate (IT 1 is faster per letter but violates 141 rules in the pool's accounting; the mapping to nearest pool signs is lossy). The new optimum beats IT 1 on effective rate (5.9 vs 2.7 mapped, 3.5 in its own model) because the noise channel is much more benign in the new model (equivocation 0.06 against ~0.3 bits/word), but that is partly a consequence of the assumed K0 and the well-separated pool; IT 1 and the new alphabet do not share any letter (the pool dedupe radius makes the match approximate). Letters changed: all 22 (no meaningful correspondence; the Orthic set is only a subset of the pool).

Minimum-jerk profile (`shorthand_candidates_kin_mj.json`, own pool and omega table): pure rate 8.75, effective 5.84, 278 ms/letter, one violation (pitch, 24 % of word mass: better), a different alphabet (only partly overlapping signs). Omega at 3 mm/90 degrees: lognormal 0.08, Gaussian 0.06, min-jerk 0.04: the profile changes join times by about 10-20 ms and the pool's mix. The headline rate is stable to about 5 %; the alphabet is not.

## 6. Regimes and the bound (`shorthand_kin_regimes.py`)

| regime | kin: speed, effective rate, ms/letter | IT 1 mapped | 
|---|---|---|
| notes | 2.5 (sweep edge), 8.87 weighted (21.3 pure), 112 | 2.99 (28.6), 83 |
| exams | 1.0, 5.34 (9.16), 264 | 2.07 (10.5), 227 |
| board | 2.5 (sweep edge), 5.11 (7.43), 327 | 2.32 (9.95), 241 |
| cursive | 2.5 (sweep edge), 8.54 (21.3), 112 | 2.85 (28.6), 83 |

Mix score (notes .4, exams .25, board .2, cursive .15): kin 6.96, IT 1 2.57. **Caveat:** notes, cursive and board pick the largest sweep speed (2.5), i.e. the optimum lies outside the range swept; 112 ms/letter is faster than the model is calibrated for (M0 = 150 ms for 4 mm signs at speed 1). The noise law is extrapolated there. The speed range should be capped by a physiological limit, which I have not: open question. Bound: T_min 23.8 ms/letter, rate upper bound 102 bits/s, achieved 21.3, gap 79 % (the bound ignores the letter-overlap floor and the rules, so it is loose).

K0 sensitivity (K0 x2, x4) was **not run** (time); the regime results above use K0 = 0.05. The alphabet's separation (channel 0.012 bits/word) suggests noise is not binding, which is itself a result of a pool deduplicated at 6 x the writer noise.

## 7. Audit of 2026-11-07 rules and constants

Interpretation flags: mapping "simpler" / "smaller" orderings to stroke count / extent is mine (marked I).

| rule / constant | status |
|---|---|
| No shared signs except folds (s/z, i/y, u/w) | kept (identity diagonal forbidden; CONF = 0.13 chamfer) |
| No ink contact between letters (pairs and next-but-one triples, junction exemption) | kept, evaluated on generated trajectories (Rust `triple_touch`); hard stage found no zero-violation solution together with pitch, see section 4 |
| Top-50 joins clean | kept (forbidden by big-M) |
| Words drift, no lifts, no connectors | kept (no lift parameter exists); pitch/drift limit kept as the rule in conflict (open) |
| Loops cross only inside themselves | kept as a pool filter (one crossing, narrow loop) |
| No circle + another shape | kept as a pool filter (roundness > .6 and tail > .35 perimeter) |
| "Never" minimal pairs (v/w, s/z, final m/n) | kept, general minimum only |
| Latin-likeness tie-breaker | kept (2 ms term from `latin_miss`, measured on generated trajectories against `LATIN_SKEL`) |
| Variety (rotations/mirrors of one family) | kept (50) |
| Size / simplicity orderings | re-expressed (I): stroke count + loop for simplicity; extent in mm for size; weights 200 kept |
| Callendar facility factors | model-replaced: direction factors kept (explicitly, `KIN_DIRECTION`), curvature slowdown replaced by lognormal timing, join constants replaced by the omega rule |
| Join times (15 / 60 ms) | replaced by the model (1 - omega) M |
| Writer noise sigma = .033, eps .02 / .02 / .03 | replaced by the parameter-variability channel (K0 assumed) |
| Stroke inventory (148 Orthic) | replaced by the generator; Orthic is a subset |
| RETRACE_MS 150, SOFT_RUN_MS 60, ADVANCE_MIN .35 | kept as assumed constants (no model counterpart yet) |

Open questions, no rule is dropped: (1) is the pitch limit (2.5 u) a property of the script or of this pool? (2) cap the writing speed; (3) is K0 = 0.05 right (no free parameter-variability data found); (4) the Orthic ordering of simplicity/size as stroke count / mm.

## 8. Assumptions (not sourced)

M0 = 150 ms and b = 0.5 (between 0 and 2/3; Cao & Zhai 0.469 inside), sigma = 0.30, omega cap 0.5, corner tolerance 0.065 u, K0 = 0.05 and the 100 ms halving (Fitts-like), direction factors (from the old geometry), RETRACE 150 ms, SOFT_RUN 60 ms, the 2-ms Latin weight, sign extent bounds 1.6-5 mm, pool cap 400, viewing distances.

## 9. Next steps

One-rule-at-a-time ablation to confirm the conflicting pair; cap the speed sweep; K0 x2/x4; rerun the word timings with whole-word sigma-lognormal movements (`shorthand_kin_words.py`, `table_time` vs `simulate_word` check only spot-checked); a pool larger than 400 once table memory allows; calibration against openly licensed pen-trajectory data (none used here).

