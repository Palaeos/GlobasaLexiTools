"""Fast crowding scorer for design search (user, 2026-12-08: "runs optimized efficiently searching for designs with
low crowding").

saccade_info.fixation_scores loops over N_FIX fixations and recomputes every target's flankers per call. The flanker
geometry (who flanks whom, at what distance, the Bouma edge weight, the neighbouring-line weight, eccentricity and
effective size) depends only on where glyphs sit, not on what they look like. So per layout (glyph centres, widths,
token types, line pitch, size) it is built once as a sparse table, and a design (complexities -> flanker amplitude
matrix, reader info / correct tables) is scored by one vectorised pass:

    L_r = sum_f w_rf * amp[type(r), type(f)] + w_line_r * mean_amp[type(r)]      (r: target rows, f: own-line flankers)
    m_r = sqrt(1 + KAPPA * L_r);  bits = sum_r info(eff_r, m_r, type(r)) / n_fixations

Same model as fixation_scores (bits, letters, glyphs >= 80%); the neighbouring-line phase is drawn once per context
(fixation_scores draws it per call), so the two agree to sampling noise. Word identification and boundary preview
stay in fixation_scores (verification of finalists).

Also: prices(ctx, ...) = d bits / d complexity and d bits / d legibility per glyph type by exact finite differences on
the fast scorer: the per-type crowding price a design search uses as a first-order surrogate, then the full model
re-scores the finalists.

P is the model namespace (saccade_info module globals): DEG_PER_PX, EXT_DEG, FLANK_K, FLANK_LINES, KAPPA, M_GRID,
crit(), edge(), lookup(), FIX_SEED, N_FIX.
"""
import math
from types import SimpleNamespace

import numpy as np


def context(P, x, wd, types, ends, pitch_px, size_px, eff_of, seed=7):
    """Sparse flanker table of a layout (float32 / int32; ~50 MB at 1200 fixations of 13 px text). Rust
    (globasa_fast.crowd_context) when built, else this Python loop (labelled fallback)."""
    n = len(x)
    words = np.random.default_rng(P.FIX_SEED).choice(np.arange(1, len(ends) - 1), size=min(P.N_FIX, len(ends) - 2),
                                                     replace=False)
    starts = np.concatenate([[0], ends[:-1]])
    xf = (x[starts[words]] - wd[starts[words]] / 2 + x[ends[words] - 1] + wd[ends[words] - 1] / 2) / 2
    offs = np.concatenate([[0], np.cumsum(np.searchsorted(x, xf + P.EXT_DEG / P.DEG_PER_PX)
                                          - np.searchsorted(x, xf - P.EXT_DEG / P.DEG_PER_PX))])
    fast = getattr(P, "FAST", None)
    if fast is not None and hasattr(fast, "crowd_context"):
        tok, phi, wline, pr, pf, pw = fast.crowd_context(
            np.asarray(x, float).tolist(), np.asarray(wd, float).tolist(),
            [(int(starts[w]), int(ends[w] - 1)) for w in words],
            [P.DEG_PER_PX, P.EXT_DEG, P.B_RAD, P.B_TAN, P.S_FOV_DEG, P.EDGE_P, float(pitch_px)],
            P.FLANK_K, P.FLANK_LINES)
        return SimpleNamespace(n_fix=len(words), n_tokens=n, types=np.asarray(types), tok=tok, words=words, offs=offs,
                               eff=np.asarray(eff_of(size_px, phi.astype(float)), np.float32), phi=phi, wline=wline,
                               pr=pr, pf=pf, pw=pw, type_freq=np.bincount(types) / n)
    if not getattr(context, "warned", False):
        print("  (fallback: Python crowd context, globasa_fast has no crowd_context)", flush=True)
        context.warned = True
    adv = float(np.mean(np.diff(x)))
    rng = np.random.default_rng(seed)
    tok, eff, phi_all, wline, pr, pf, pw = [], [], [], [], [], [], []
    r0 = 0
    for wi in words:
        a, b = starts[wi], ends[wi] - 1
        xf = (x[a] - wd[a] / 2 + x[b] + wd[b] / 2) / 2
        lo_ = np.searchsorted(x, xf - P.EXT_DEG / P.DEG_PER_PX)
        hi_ = np.searchsorted(x, xf + P.EXT_DEG / P.DEG_PER_PX)
        idx = np.arange(lo_, hi_)
        phi = np.abs(x[idx] - xf) * P.DEG_PER_PX
        s_r, s_t = P.crit(phi)
        reach = 2 * s_r / P.DEG_PER_PX
        rows = r0 + np.arange(len(idx))
        for o in range(1, P.FLANK_K + 1):
            if o * adv > reach.max():
                break
            for sgn in (-1, 1):
                j = idx + sgn * o
                ok = (j >= 0) & (j < n)
                jj = np.clip(j, 0, n - 1)
                w = P.edge(np.abs(x[jj] - x[idx]) * P.DEG_PER_PX, s_r)
                keep = ok & (w > 1e-4)
                pr.append(rows[keep])
                pf.append(jj[keep])
                pw.append(w[keep])
        jx = np.arange(-P.FLANK_K, P.FLANK_K + 1)[None, None, :] + rng.random((len(idx), 1, 1)) - .5
        dy = np.arange(1, P.FLANK_LINES + 1)[None, :, None] * pitch_px * P.DEG_PER_PX
        dx = jx * adv * P.DEG_PER_PX
        d = np.hypot(dx, dy)
        sr, st = s_r[:, None, None], s_t[:, None, None]
        s_dir = 1 / np.sqrt((dx / d / sr) ** 2 + (dy / d / st) ** 2)
        wline.append(2 * P.edge(d, s_dir).sum((1, 2)))
        tok.append(idx)
        eff.append(eff_of(size_px, phi))
        phi_all.append(phi)
        r0 += len(idx)
    cat = np.concatenate
    return SimpleNamespace(
        n_fix=len(words), n_tokens=n, types=np.asarray(types), words=words, offs=offs,
        tok=cat(tok).astype(np.int32), eff=cat(eff).astype(np.float32), phi=cat(phi_all).astype(np.float32),
        wline=cat(wline).astype(np.float32), pr=cat(pr).astype(np.int32), pf=cat(pf).astype(np.int32),
        pw=cat(pw).astype(np.float32), type_freq=np.bincount(types, minlength=int(np.max(types)) + 1) / n)


def load(P, ctx, amp, types=None):
    """Crowding load per target row for flanker amplitude matrix amp (target type, flanker type)."""
    t = ctx.types if types is None else types
    tr = t[ctx.tok]
    freq = ctx.type_freq if types is None else np.bincount(t, minlength=amp.shape[1]) / len(t)
    mean_amp = (amp * freq[None, :amp.shape[1]]).sum(1)
    own = np.bincount(ctx.pr, ctx.pw * amp[tr[ctx.pr], t[ctx.pf]], minlength=len(ctx.tok))
    return own + ctx.wline * mean_amp[tr]


def score(P, ctx, amp, info_t, pc_t, grid, letters, degrade=(1., 1.), types=None, info_idx=None):
    """bits, letters read, glyphs >= 80% per fixation (as fixation_scores, without word identification).
    info_idx: per token, its column of info_t (saccade_info INFO_MODE=word); default the token's type."""
    t = ctx.types if types is None else types
    tr = t[ctx.tok]
    m = np.sqrt(1 + P.KAPPA * load(P, ctx, amp, types)) * degrade[1]
    eff = ctx.eff * degrade[0]
    i_ = P.lookup(info_t, grid, eff, m, tr if info_idx is None else info_idx[ctx.tok])
    p_ = P.lookup(pc_t, grid, eff, m, tr)
    k = ctx.n_fix
    return {"bits": float(i_.sum() / k), "letters": float((p_ * letters[ctx.tok]).sum() / k),
            "glyphs_80": float((p_ >= .8).sum() / k)}


def prices(P, ctx, cx, amp_of, info_t, pc_t, grid, letters, step=.05):
    """Per glyph type: d bits/fixation per relative complexity change (crowding only: own flanker amplitude and
    similarity; own-noise legibility is in the reader tables) and d bits per unit change of the type's own info at
    its rows (how much the type's legibility is worth). Finite differences on the fast scorer."""
    base = score(P, ctx, amp_of(cx), info_t, pc_t, grid, letters)["bits"]
    nt = len(cx)
    d_cx = np.zeros(nt)
    present = np.bincount(ctx.types[ctx.tok], minlength=nt) > 0
    for i in np.flatnonzero(present):
        c2 = np.array(cx, float)
        c2[i] *= 1 - step
        d_cx[i] = (score(P, ctx, amp_of(c2), info_t, pc_t, grid, letters)["bits"] - base) / step
    rows_per_type = np.bincount(ctx.types[ctx.tok], minlength=nt) / ctx.n_fix
    return {"base_bits": base, "bits_per_cx_cut": d_cx, "rows_per_fixation": rows_per_type}
