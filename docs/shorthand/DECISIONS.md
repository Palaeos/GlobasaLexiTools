# Shorthand: user decisions

This list is the source of truth for the user's decisions about the Globasa pen shorthand (shorthand_*.py in the repo root). Read it before any shorthand work. When the user decides something new, add it here immediately.

Each entry gives the date and the decision. A decision that has been replaced stays in the list, struck through, with a pointer to the decision that replaced it.

Sources: the comments marked (user, 2026-11-07) in shorthand_optimizer.py and shorthand_geometry.py, the session memories, and this session (2026-12-09).

## Purpose and use
- **2026-12-09.** The best shorthand is **an alphabet**: letters are necessarily written in sequence. No blocks or 2-D syllable layouts.
- **2026-12-09.** **Orthic shorthand** (Callendar): letters spelled out, vowels written in the stream.
- **2026-12-09.** It is used **like cursive**, for everyday writing that is read back later, possibly by others. It is **not** for transcribing speech in real time.
- **2026-12-09.** **Abbreviations must be possible**, so that it works as a real shorthand. There is a fully written style plus an optional abbreviated style (contractions, frequent words and affixes), as in Orthic. The alphabet must leave signs free for them.
- **2026-12-09.** Use case: **lectures**. Students take notes (small, fast, self-read, abbreviations), and the lecturer writes on the board (large, arm movement, read at a distance by many). One alphabet serves both; size and stroke style are render choices, not different letters.
- **2026-12-09.** Use case: **written exams**. Long writing under time pressure on ruled paper. The examiner **knows the shorthand and the standard abbreviations**, but not the student's personal ones. Reading someone else's handwriting cold calls for the strictest legibility. Personal abbreviations count as unreadable in exams.
- **2026-12-09.** **Scope of the current run: the alphabet only.** The abbreviation layer comes next.

## Objective
- **2026-12-09.** Apply information theory properly: audit first, then re-optimise. The objective is information rate (bits read back per ms of writing) under a writer-noise channel, with equivocation after context decoding. Legibility is weighted for cursive use, not for speech-reporting speed.
- **2026-11-07.** Weight minimal pairs by how much they impair legibility.

## Writing like a shorthand, not cursive
- **2026-12-09.** **Avoid cursive's inefficiencies where they don't pay off over print.** No connector hairlines, no loops added only for joining, and no delayed strokes (i-dots, t-crosses). Delayed strokes may only become abbreviation marks, if those pay off.
- **2026-12-09.** **No line adherence.** Letters don't hold a baseline or height band, so there are no per-letter drift or height costs.
- ~~2026-12-09: each letter pair is joined or lifted, whichever is cheaper~~. Replaced by the next entry.
- **2026-12-09.** **Words drift, so there are no pen lifts inside a word.** Each letter starts where the last one ended, and the pen lifts only between words. The only limits are per word: it starts on the line, moves right, and stays within the line pitch.

- **2026-12-09.** **The shorthand is based on a model of fast hand strokes**: bell-shaped speed profiles with sigmoid displacement. That is Plamondon's kinematic theory (sigma-lognormal), with a Gaussian/minimum-jerk profile as a comparison. Writing time, the cost of joins and corners, and the writer-noise channel come out of that one model instead of hand-set ms constants (Cao & Zhai power law, blunt 60 ms, merge 60 ms, ...). Signs that are cheap under the model are those made of few, smoothly overlapping lognormal strokes.
- **2026-12-09.** **The kinematic model generates the sign shapes**, so that shapes are discovered naturally. It is not just a timing model for the fixed Orthic stroke inventory (the 60 strokes of shorthand_geometry). Candidate signs are sequences of lognormal components with free parameters; lines, arcs, loops, hooks and S-curves emerge from them. The 2026-11-07 Orthic stroke rules are re-checked against the generated shapes.

- **2026-12-09.** **The kinematic model is the generator of the sign space, not only a new clock for the Orthic inventory.** Signs are sequences of 1-3 sigma-lognormal strokes (heading change, path length, onset overlap); lines, arcs, hooks, loops, cusps and S-curves emerge from the parameters. Joins between letters are lognormal overlaps too, so the pair tables come from simulating the joined trajectory. The rules below are enforced on the generated trajectories; where a 2026-11-07 Orthic rule does not map onto generated shapes it is listed in docs/shorthand/kinematic_handover.md as an open question, not dropped.

## Stroke inventory
- **2026-11-07.** No circle + other shape as one letter (Orthic's circle-ended strokes are rejected: a composite is a poor sign for one sound).
- **2026-11-07.** A loop is a narrow longhand-style loop whose tip points along the travel direction (Orthic/Callendar l, r, b).
- **2026-11-07.** A richer set: S-curves and Orthic's hairpin are allowed. Callendar's curled arcs (from his Cursive system) stay out.

## Assignment rules
- **2026-11-07.** No two letters share a sign, except s/z (and i/y, u/w), which fold to one sign.
- **2026-11-07.** The 50 commonest letter pairs may not merge or retrace (a flat cost per offending pair).
- **2026-11-07.** The alphabet should have variety: letters drawn as rotations or mirrors of the same curved shape are penalised.
- **2026-11-07.** Simpler shapes go to the commoner letters, before size. Among equally simple shapes, short strokes go to the commoner letters. Both orderings are soft: fast frequent joins take priority.
- **2026-11-07.** Resemblance to the Latin form is a tie-breaker only.
- **2026-11-07.** Ink may cross itself only inside a loop or circle, never between letters. There are no contacts between the ink of different letters apart from the joins. Messes and tangles are avoided even in rare words.
- **2026-12-09.** The "never" minimal pairs (v/w, s/z, word-final m/n) mean no word relies on the contrast, so they need only the general minimums.

## Repository
- The shorthand_* files are **untracked**. The user has not decided whether they go into git, so don't commit them without asking. (The anneal Rust module is pending for the same reason.)

## Open questions
- Whether the shorthand files go into git.
- The default mix of use cases (proposed: notes .4 / exams .25 / board .2 / everyday cursive .15), to be fixed after the sensitivity results.
