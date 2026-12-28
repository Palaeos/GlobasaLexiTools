"""Rational ideal-observer reader: saccades needed to read a body of text (user, 2026-12-09: "minimise the number of
saccades needed to read a body of text"; this replaces bits per fixation as the deciding measure, which stays a
pruning proxy and supplies the visual likelihoods).

Literature: Legge, Klitz & Tjan 1997 (Mr. Chips, Psychol Rev 104:524) and Legge et al. 2002 (Vision Res 42:2219):
an ideal observer that reads without error in the fewest saccades, from a visual span, word-length information and
a lexicon; Bicknell & Levy 2010 (ACL) / 2012: a rational reader that infers words the Bayesian way from noisy letter
samples plus a language model and moves on once a word is identified with confidence.

Model (one line of running text, no return sweeps):
- Visual likelihood: at every fixation each glyph within EXT_DEG of the landing point yields ONE noisy read y drawn
  from the fixed reader's confusion P(y | glyph) (saccade_info: human_reader + Rust distances, confusion_to_p) at the
  glyph's effective size (acuity falls with eccentricity) and noise multiplier sqrt(1 + KAPPA x crowding load) (own-line
  Bouma flankers by glyph type + neighbouring lines). The (size, noise) table cell is a bilinear mixture of the four
  grid cells around it: the read is sampled from that mixture and the likelihood is the mixture's, so it is exact for
  the mixture. Reads at different fixations are independent.
- Word lengths (glyph counts) are seen (word spaces; Mr. Chips assumes the same), so candidates are the lexicon
  words with as many glyphs.
- Prior: Witten-Bell bigram over words, counts from the TRAINING chunks only, backing off to a unigram that mixes
  the training counts with freq_blend (Doxo + Esperanto + Tatoeba, so lexicon words absent from Doxo keep mass).
  The previous word is taken as the true one (the reader identified it).
- Posterior over each word's candidates is updated with every read of its glyphs, across fixations.
- A word is identified once its posterior maximum reaches CRIT; it is then misidentified if that word is wrong.
  A word that stays the leftmost unidentified one for MAX_FIX fixations is forced to its MAP word (counted).
- Policy (follows Mr. Chips 1997, eq. 3-5 and its tie rule): the target among glyph centres from just left of the
  current (leftmost unidentified) word to the end of the AHEAD-th next word that minimises the expected remaining
  uncertainty about the current word, averaged over the landing distribution (5-point Gauss-Hermite); ties (TIE
  bits) go to the furthest right. Own approximation: the remaining uncertainty U = max(entropy, log-odds deficit of
  the MAP word below CRIT) shrinks by the mean reader information Ibar of the word's glyphs at the landing point
  (Mr. Chips enumerates exact lexicon outcomes because its letters are noise-free; ours are noisy reads).
  Regressions are emergent (the current word was passed while still unidentified), as in Mr. Chips; like Bicknell
  & Levy every word in view accumulates evidence, not only the current one.
- Landing noise (follows Bicknell & Levy 2010 eq. 1, the SWIFT values of Engbert et al. 2005): landing ~ N(target,
  (0.87 + 0.084 |amplitude|)^2) in character spaces; a character space = the mean Latin advance at the same px/em
  (oculomotor error is in visual angle, so the derivative uses the same degrees). No saccade programming lag.
- Departures from both papers (own choices): per-glyph confusion matrices of the fixed reader with crowding instead
  of exact letters (Mr. Chips) or equally confusable Gaussian letter samples (Bicknell & Levy; both name confusion
  matrices as future work); a word-level posterior criterion CRIT (Mr. Chips: zero entropy or a tolerance;
  Bicknell & Levy: alpha on character marginals, about .88-.90 at their fitted optima); the bigram is smoothed
  (Witten-Bell + freq_blend) where Bicknell & Levy use an unsmoothed bigram; held-out chunks.
Score: saccades per 100 words (every fixation after the first, regressions included), over held-out chunks of the
text; mean and bootstrap 95% CI over chunks; also regressions, forced and misidentified words.
"""
import math

import numpy as np

import crowd_fast as CF

# landing noise quadrature (Gauss-Hermite, 5 points, probabilists' weights) and the tie tolerance of the policy
_z, _w = np.polynomial.hermite_e.hermegauss(5)
GH = list(zip(_z, _w / _w.sum()))
GHZ, GHW = _z, _w / _w.sum()
TIE = .02
CHUNK = 100                       # words per passage chunk; even chunks train the bigram, odd chunks are read


class LM:
    """Witten-Bell bigram over words (training units), unigram = (counts + n p0) / 2n, p0 = freq_blend."""

    def __init__(self, train_words, base, floor):
        from collections import Counter
        self.uni = Counter(train_words)
        self.n = max(len(train_words), 1)
        self.big = Counter(zip(train_words, train_words[1:]))
        self.prev_n = Counter(train_words[:-1])
        self.n_follow = Counter(p for p, _ in self.big)
        self.base, self.floor = base, floor

    def log_prior(self, prev, words):
        p0 = np.array([self.base.get(w, 0.) + self.floor for w in words])
        p0 /= p0.sum()
        cnt = np.array([self.uni.get(w, 0) for w in words], float)
        p = (cnt + self.n * p0) / (cnt.sum() + self.n)
        c_prev = self.prev_n.get(prev, 0)
        if c_prev:
            lam = c_prev / (c_prev + self.n_follow[prev])
            cb = np.array([self.big.get((prev, w), 0) for w in words], float)
            p = (1 - lam) * p + lam * cb / c_prev
        return np.log(np.maximum(p, 1e-300))


def wline_table(P, adv_px, pitch_px, phis):
    """Neighbouring-line crowding weight as a function of eccentricity (crowd_fast's line term, phase-averaged)."""
    out = []
    for phi in phis:
        s_r, s_t = P.crit(np.array([phi]))
        acc = 0.
        for ph in (-.375, -.125, .125, .375):
            jx = np.arange(-P.FLANK_K, P.FLANK_K + 1)[None, :] + ph
            dy = np.arange(1, P.FLANK_LINES + 1)[:, None] * pitch_px * P.DEG_PER_PX
            dx = jx * adv_px * P.DEG_PER_PX
            d = np.hypot(dx, dy)
            s_dir = 1 / np.sqrt((dx / d / s_r[0]) ** 2 + (dy / d / s_t[0]) ** 2)
            acc += 2 * P.edge(d, s_dir).sum()
        out.append(acc / 4)
    return np.array(out)


class Reader:
    def __init__(self, P, s, lm, crit_p=.99, seed=0, max_fix=8, ahead=6, sd=(.87, .084), span_f=.75):
        """P: saccade_info namespace. s: dict with x, wd (px), types, ends, words (text words), cellP (na, nb, n, n),
        grid, eff_of, size_px, amp, pitch_px, ibar (na, nb), lex {word: glyph seq}."""
        self.P, self.s, self.lm = P, s, lm
        self.crit_p, self.max_fix, self.ahead, self.sd, self.span_f = crit_p, max_fix, ahead, sd, span_f
        self.char_deg = s["char_deg"]           # one character space (Latin, same px/em), degrees
        self.rng = np.random.default_rng(seed)
        self.log = None                         # doubt_log: called with (reader, word, log posterior) at every further look
        self.x = np.asarray(s["x"], float)
        self.types = np.asarray(s["types"])
        self.ends = np.asarray(s["ends"])
        self.starts = np.r_[0, self.ends[:-1]]
        self.cum = np.cumsum(s["cellP"], -1)
        self.cum[..., -1] = 1.
        self.ge, self.gm = np.log(s["grid"]), np.log(P.M_GRID)
        n = self.types.max() + 1
        freq = np.bincount(self.types, minlength=s["amp"].shape[1]) / len(self.types)
        self.mean_amp = (s["amp"] * freq[None, :]).sum(1)
        adv = float(np.median(np.diff(self.x)))
        self.phis = np.linspace(0, P.EXT_DEG + 1, 60)
        self.wl = wline_table(P, adv, s["pitch_px"], self.phis)
        groups = {}
        for w, t in s["lex"].items():
            groups.setdefault(len(t), []).append((w, t))
        self.groups = {L: ([w for w, _ in it], np.array([t for _, t in it], np.int64).reshape(len(it), L))
                       for L, it in groups.items()}
        self.gidx = {L: {w: k for k, w in enumerate(ws)} for L, (ws, _) in self.groups.items()}
        del n

    # ---- perception at a fixation
    def cells(self, g, xf):
        """Eccentricity and fractional (size, noise) cell coordinates of glyph indices g seen from xf (px); xf a
        scalar (arrays of len(g)) or an array of fixation points (arrays (len(xf), len(g)))."""
        P, s = self.P, self.s
        x, t = self.x, self.types
        xf_ = np.asarray(xf, float)
        phi = np.abs(x[g][None, :] - xf_.reshape(-1, 1)) * P.DEG_PER_PX
        s_r, _ = P.crit(phi)
        L = np.zeros(phi.shape)
        nt = len(x)
        for o in range(1, P.FLANK_K + 1):
            hit = False
            for sgn in (-1, 1):
                j = g + sgn * o
                ok = (j >= 0) & (j < nt)
                jj = np.clip(j, 0, nt - 1)
                w = P.edge((np.abs(x[jj] - x[g]) * P.DEG_PER_PX)[None, :], s_r) * ok[None, :]
                if (w > 1e-4).any():
                    hit = True
                L += w * s["amp"][t[g], t[jj]][None, :]
            if not hit:
                break
        L += np.interp(phi, self.phis, self.wl) * self.mean_amp[t[g]][None, :]
        if s.get("inner") is not None:            # within-glyph crowding (saccade_info INNER_CROWD=1)
            L += CF.inner_load(P, t[g][None, :], phi, s["size_px"], s["inner"])
        m = np.sqrt(1 + P.KAPPA * L)
        eff = s["eff_of"](s["size_px"], phi)
        fe = np.clip(np.interp(np.log(np.maximum(eff, 1e-6)), self.ge, np.arange(len(self.ge))), 0,
                     len(self.ge) - 1.001)
        fm = np.clip(np.interp(np.log(m), self.gm, np.arange(len(self.gm))), 0, len(self.gm) - 1.001)
        if xf_.ndim == 0:
            return phi[0], fe[0], fm[0]
        return phi, fe, fm

    def ibar(self, fe, fm):
        i0, j0 = fe.astype(int), fm.astype(int)
        u, v = fe - i0, fm - j0
        T = self.s["ibar"]
        return ((1 - u) * (1 - v) * T[i0, j0] + u * (1 - v) * T[i0 + 1, j0] + (1 - u) * v * T[i0, j0 + 1]
                + u * v * T[i0 + 1, j0 + 1])

    def read(self, g, fe, fm):
        """One noisy read per glyph: (cell corners (4, k, 2), weights (4, k), reads (k,))."""
        i0, j0 = fe.astype(int), fm.astype(int)
        u, v = fe - i0, fm - j0
        W = np.stack([(1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v])
        CI = np.stack([np.stack([i0, j0], 1), np.stack([i0 + 1, j0], 1), np.stack([i0, j0 + 1], 1),
                       np.stack([i0 + 1, j0 + 1], 1)])
        k = (self.rng.random(len(g))[None, :] > np.cumsum(W, 0)).sum(0).clip(0, 3)
        c = CI[k, np.arange(len(g))]
        r = self.rng.random(len(g))
        rows = self.cum[c[:, 0], c[:, 1], self.types[g]]
        y = np.minimum((rows < r[:, None]).sum(1), rows.shape[1] - 1)
        return CI, W, y

    # ---- one passage
    def passage(self, w0, w1):
        """Read words w0..w1-1 (indices into the text); returns counts."""
        P, s = self.P, self.s
        words = s["words"]
        post, H, done, wrong, forced = {}, {}, set(), 0, 0
        L_of = lambda wi: self.ends[wi] - self.starts[wi]

        def init(wi):
            if wi not in post:
                L = L_of(wi)
                ws, Wm = self.groups[L]
                post[wi] = self.lm.log_prior(words[wi - 1] if wi > 0 else None, ws).copy()
                H[wi] = None
            return post[wi]

        def entropy(lp):
            p = np.exp(lp - lp.max())
            p /= p.sum()
            return float(-(p[p > 0] * np.log2(p[p > 0])).sum()), float(p.max()), int(p.argmax())

        def word_of(g):
            return np.searchsorted(self.ends, g, side="right")

        xf = self.x[self.starts[w0]]
        n_fix, regress, since, inter, amp_sum = 0, 0, 0, 0, 0.
        lead = w0
        while True:
            n_fix += 1
            # perceive
            lo_ = np.searchsorted(self.x, xf - P.EXT_DEG / P.DEG_PER_PX)
            hi_ = np.searchsorted(self.x, xf + P.EXT_DEG / P.DEG_PER_PX)
            g = np.arange(max(lo_, self.starts[w0]), min(hi_, self.ends[w1 - 1]))
            wg = word_of(g)
            g = g[[w not in done for w in wg]]
            if len(g):
                wg = word_of(g)
                _, fe, fm = self.cells(g, xf)
                CI, Wt, y = self.read(g, fe, fm)
                cp = s["cellP"]
                for wi in np.unique(wg):
                    sel = np.flatnonzero(wg == wi)
                    lp = init(wi)
                    Wm = self.groups[L_of(wi)][1]
                    for q in sel:
                        k = g[q] - self.starts[wi]
                        lik = sum(Wt[c, q] * cp[CI[c, q, 0], CI[c, q, 1], Wm[:, k], y[q]] for c in range(4))
                        lp += np.log(np.maximum(lik, 1e-300))
                    h, pm, am = entropy(lp)
                    H[wi] = h
                    if pm >= self.crit_p:
                        done.add(wi)
                        wrong += self.groups[L_of(wi)][0][am] != words[wi]
            # leftmost unidentified word
            new_lead = next((wi for wi in range(lead, w1) if wi not in done), None)
            if new_lead is None:
                break
            since = since + 1 if new_lead == lead else 0
            lead = new_lead
            if since >= self.max_fix:            # force the MAP word
                lp = init(lead)
                _, _, am = entropy(lp)
                wrong += self.groups[L_of(lead)][0][am] != words[lead]
                done.add(lead)
                forced += 1
                since = 0
                lead = next((wi for wi in range(lead, w1) if wi not in done), None)
                if lead is None:
                    break
            # choose the next target (Mr. Chips 1997, eq. 3-5): the saccade that minimises the expected remaining
            # uncertainty about the current (leftmost unidentified) word, averaged over the landing distribution;
            # ties (within TIE bits) go to the saccade that moves furthest right. Own approximation of the entropy
            # forecast (Mr. Chips enumerates lexicon outcomes exactly; our reads are noisy): remaining uncertainty
            # U = max(H(word), log-odds deficit of the MAP word below CRIT), expected U after a fixation at x =
            # max(0, U - sum of the mean reader information Ibar the word's glyphs get from x)
            lp = init(lead)
            if self.log is not None:
                self.log(self, lead, lp)
            h, pm, _ = entropy(lp)
            pm = min(pm, 1 - 1e-12)
            U = max(h, math.log2(self.crit_p / (1 - self.crit_p)) - math.log2(pm / (1 - pm)))
            gl = np.arange(self.starts[lead], self.ends[lead])
            cand = np.arange(max(0, self.starts[lead] - 2),
                             min(self.ends[min(w1, lead + 1 + self.ahead) - 1], len(self.x)))
            amp = np.abs(self.x[cand] - xf) * P.DEG_PER_PX
            sd = (self.sd[0] + self.sd[1] * amp / self.char_deg) * self.char_deg / P.DEG_PER_PX   # px
            XL = self.x[cand][None, :] + GHZ[:, None] * sd[None, :]           # (5, cand) landing points
            _, fe_, fm_ = self.cells(gl, XL.ravel())
            I_ = self.ibar(fe_, fm_).sum(1).reshape(XL.shape)
            EU = (GHW[:, None] * np.maximum(0., U - I_)).sum(0)
            ok = EU <= EU.min() + TIE
            tgt = self.x[cand][ok].max()
            sd_t = (self.sd[0] + self.sd[1] * abs(tgt - xf) * P.DEG_PER_PX / self.char_deg) * self.char_deg
            land = tgt + self.rng.normal(0, sd_t) / P.DEG_PER_PX
            amp_sum += abs(land - xf) * P.DEG_PER_PX / self.char_deg
            regress += land < xf
            inter += word_of(np.array([np.searchsorted(self.x, land)]))[0] < word_of(np.array([np.searchsorted(self.x, xf)]))[0]
            xf = land
        n_w = w1 - w0
        return {"saccades": n_fix - 1, "words": n_w, "regressions": int(regress), "interword_regressions": int(inter), "forced": forced,
                "wrong": int(wrong), "amp_chars": amp_sum}


class TapeRNG:
    """Random numbers from pre-drawn per-passage tapes (uniforms, standard normals), consumed in the order the Rust port uses
    (globasa_fast.rr_passages): so both engines see the same numbers and must give the same counts."""

    def __init__(self, u, n):
        self.u, self.n, self.pu, self.pn = u, n, 0, 0

    def random(self, k):
        out = self.u[self.pu:self.pu + k]
        assert len(out) == k, "uniform tape exhausted"
        self.pu += k
        return out

    def normal(self, mu, sd):
        v = self.n[self.pn]
        self.pn += 1
        return mu + sd * v


TAPE_U, TAPE_N = 600000, 6000          # tape lengths per passage (fixations x 2 x glyphs in view; one normal per fixation)


def tapes_for(seed, chunk):
    rng = np.random.default_rng([seed, chunk])
    return rng.random(TAPE_U), rng.standard_normal(TAPE_N)


def rust_passages(R, passages, tapes):
    """All passages through globasa_fast.rr_passages (parallel); same counts as Reader.passage with the same tapes."""
    import fast_ext
    fast = fast_ext.fast
    P, s = R.P, R.s
    words = s["words"]
    lens = sorted(R.groups)
    gseq = [np.ascontiguousarray(R.groups[L][1], np.int64).ravel().tolist() for L in lens]
    lofw = lambda wi: int(R.ends[wi] - R.starts[wi])
    nw = len(words)
    true_idx, prior_off, chunks_, off = [-1] * nw, [-1] * nw, [], 0
    for (w0, w1) in passages:
        for wi in range(w0, w1):
            L = lofw(wi)
            ws = R.groups[L][0]
            true_idx[wi] = R.gidx[L].get(words[wi], -1)
            lp = R.lm.log_prior(words[wi - 1] if wi > 0 else None, ws)
            prior_off[wi] = off
            off += len(lp)
            chunks_.append(lp)
    priors = np.concatenate(chunks_)
    inner = s.get("inner")
    use_inner = inner is not None and getattr(P, "INNER_CROWD", False)
    nt = s["amp"].shape[0]
    inner_v = [[(float(a), float(b)) for a, b in np.asarray(inner[t][0]).reshape(-1, 2)] if use_inner else [] for t in range(nt)]
    inner_np = [float(inner[t][1]) if use_inner else 1. for t in range(nt)]
    size_px = float(s["size_px"])
    e0 = float(s["eff_of"](size_px, 0.))
    unit = size_px / e0
    assert abs(float(s["eff_of"](size_px, P.E2_DEG)) - e0 / 2) < 1e-9 * e0, "eff_of is not s / (1 + phi / E2) / unit"
    consts = [P.DEG_PER_PX, P.B_RAD, P.B_TAN, P.S_FOV_DEG, P.EDGE_P, P.KAPPA, P.EXT_DEG, float(P.FLANK_K), size_px, P.E2_DEG, unit,
              R.char_deg, R.crit_p, TIE, float(R.max_fix), float(R.ahead), R.sd[0], R.sd[1]]
    out = fast.rr_passages(R.x, [int(t) for t in R.types], [int(e) for e in R.ends], np.ascontiguousarray(s["amp"], np.float64),
                           [float(v) for v in R.mean_amp], [float(v) for v in R.phis], [float(v) for v in R.wl], inner_v, inner_np,
                           bool(use_inner), [float(v) for v in R.ge], [float(v) for v in R.gm], np.ascontiguousarray(s["ibar"], np.float64),
                           np.ascontiguousarray(s["cellP"], np.float32), np.ascontiguousarray(R.cum, np.float32), lens, gseq,
                           true_idx, prior_off, priors, list(passages), [t[0] for t in tapes], [t[1] for t in tapes],
                           [float(v) for v in GHZ], [float(v) for v in GHW], [float(v) for v in consts])
    keys = ["saccades", "words", "regressions", "interword_regressions", "forced", "wrong", "amp_chars", "fixations"]
    return [dict(zip(keys, map(float, r))) for r in out]


def doubt_log(P, s, crits=(.95, .99), seed=0, max_chunks=None):
    """What the reader is still torn between each time it needs another look (user, 2026-12-28: running text sets the misread
    cost). Only the TRAINING chunks are read (even ones; evaluate() scores the odd ones), cross-fitted: chunks 0, 4, 8, ... are
    read with a bigram from 2, 6, 10, ... and the other way round.
    look[a, b]: per further look one unit, shared over the wrong candidates of the word by posterior mass and, within a
    candidate, over the glyphs that differ (a = true glyph type, b = the candidate's). ctx[a, b]: no shapes: per read glyph the
    prior mass of the words that differ from the true one in this glyph only, x that of the true word, over their sum squared.
    Returns look, ctx (glyph types x glyph types), looks, words."""
    words = s["words"]
    n_ch = len(words) // CHUNK
    n = int(s["amp"].shape[0])
    look, ctx, looks, n_words = np.zeros((n, n)), np.zeros((n, n)), 0, 0
    piece = lambda cs: [w for c in cs for w in words[c * CHUNK:(c + 1) * CHUNK]]

    def on_look(R, wi, lp):
        nonlocal looks
        L = int(R.ends[wi] - R.starts[wi])
        ws, Wm = R.groups[L]
        true = R.types[R.starts[wi]:R.ends[wi]]
        p_ = np.exp(lp - lp.max())
        p_[R.gidx[L].get(words[wi], 0)] = 0.
        p_ /= max(p_.sum(), 1e-300)
        k = np.flatnonzero(p_ > 1e-4)
        diff = Wm[k] != true[None, :]
        nd = diff.sum(1)
        looks += 1
        r, c = np.nonzero(diff)
        np.add.at(look, (true[c], Wm[k][r, c]), p_[k][r] / nd[r])

    for part in (0, 2):
        read = [c for c in range(part, n_ch, 4)][:max_chunks]
        lm = LM(piece(range(2 - part, n_ch, 4)), s["base"], s["floor"])
        for ci, cp in enumerate(crits):
            R = Reader(P, s, lm, cp, seed)
            R.log = on_look
            for c in read:
                R.rng = np.random.default_rng([seed, c, ci])
                R.passage(c * CHUNK, (c + 1) * CHUNK)
        for wi in (w for c in read for w in range(c * CHUNK, (c + 1) * CHUNK)):
            n_words += 1
            L = int(R.ends[wi] - R.starts[wi])
            ws, Wm = R.groups[L]
            true = R.types[R.starts[wi]:R.ends[wi]]
            eq = Wm == true[None, :]
            one = np.flatnonzero(eq.sum(1) == L - 1)
            if not len(one):
                continue
            lp = lm.log_prior(words[wi - 1] if wi > 0 else None, ws)
            pr = np.exp(lp)
            pt = pr[R.gidx[L][words[wi]]]
            pos_ = np.argmin(eq[one], 1)
            for k in np.unique(pos_):
                o = one[pos_ == k]
                np.add.at(ctx, (np.full(len(o), true[k]), Wm[o, k]), pr[o] * pt / (pt + pr[o].sum()) ** 2)
    return look, ctx, looks, n_words


def evaluate(P, s, crit_p=.99, seed=0, chunks=None, engine=None, **kw):
    """Held-out score: saccades per 100 words over the odd chunks (bigram from the even chunks). engine=None: the original
    Python loop with its own random stream. engine "python" / "rust": per-passage random tapes (tapes_for(seed, chunk)), so
    the two engines agree passage by passage and sets can be compared by paired differences per passage."""
    words = s["words"]
    n_ch = len(words) // CHUNK
    train = [w for c in range(0, n_ch, 2) for w in words[c * CHUNK:(c + 1) * CHUNK]]
    lm = LM(train, s["base"], s["floor"])
    test = list(range(1, n_ch, 2))
    if chunks:
        test = test[:chunks]
    R = Reader(P, s, lm, crit_p, seed, **kw)
    if engine is None:
        rows = [R.passage(c * CHUNK, (c + 1) * CHUNK) for c in test]
    else:
        tapes = [tapes_for(seed, c) for c in test]
        if engine == "rust":
            rows = rust_passages(R, [(c * CHUNK, (c + 1) * CHUNK) for c in test], tapes)
        else:
            rows = []
            for c, (u, n) in zip(test, tapes):
                R.rng = TapeRNG(u, n)
                rows.append(R.passage(c * CHUNK, (c + 1) * CHUNK))
    per = np.array([100 * r["saccades"] / r["words"] for r in rows])
    bs = np.random.default_rng(1).choice(per, (2000, len(per)))
    tot = {k: sum(r[k] for r in rows) for k in rows[0]}
    return {"saccades_per_100_words": float(per.mean()),
            "ci95": [float(np.percentile(bs.mean(1), 2.5)), float(np.percentile(bs.mean(1), 97.5))],
            "regression_share": tot["regressions"] / max(tot["saccades"], 1),
            "mean_saccade_chars": tot["amp_chars"] / max(tot["saccades"], 1),
            "text_chars_per_saccade": (sum(len(w) + 1 for c in test for w in words[c * CHUNK:(c + 1) * CHUNK])
                                       / max(tot["saccades"], 1)),
            "interword_regression_share": tot["interword_regressions"] / max(tot["saccades"], 1),
            "forced_per_100_words": 100 * tot["forced"] / tot["words"],
            "misidentified_per_100_words": 100 * tot["wrong"] / tot["words"],
            "chunks": len(rows), "words": tot["words"], "crit": crit_p, "seed": seed, "per_passage": per.tolist(), "rows": rows}
