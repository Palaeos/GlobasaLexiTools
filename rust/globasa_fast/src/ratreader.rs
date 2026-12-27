//! Rust port of print_script/rational_reader.py Reader.passage (cells, ibar, read, posterior update, policy), for the saccade
//! score of the print script. Python stays the reference and the labelled fallback. Random numbers come from per-passage
//! tapes drawn in Python (uniforms and standard normals), consumed in the same order by both versions, so counts must agree.
use numpy::ndarray::{ArrayView2, ArrayView4};
use numpy::{PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray4};
use pyo3::prelude::*;
use rayon::prelude::*;

struct C<'a> {
    x: &'a [f64],
    types: &'a [usize],
    ends: &'a [usize],
    starts: Vec<usize>,
    amp: ArrayView2<'a, f64>,
    mean_amp: &'a [f64],
    phis: &'a [f64],
    wl: &'a [f64],
    inner_v: &'a [Vec<(f64, f64)>],
    inner_np: &'a [f64],
    use_inner: bool,
    ge: &'a [f64],
    gm: &'a [f64],
    ibar: ArrayView2<'a, f64>,
    cp: ArrayView4<'a, f32>,
    cum: ArrayView4<'a, f32>,
    gidx: Vec<Option<usize>>, // length -> group
    lens: &'a [usize],
    gseq: &'a [&'a [i64]],
    true_idx: &'a [i64],
    prior_off: &'a [i64],
    priors: &'a [f64],
    ghz: &'a [f64],
    ghw: &'a [f64],
    k: &'a [f64],
}

const DPP: usize = 0;
const B_RAD: usize = 1;
const B_TAN: usize = 2;
const S_FOV: usize = 3;
const EDGE_P: usize = 4;
const KAPPA: usize = 5;
const EXT: usize = 6;
const FLANK: usize = 7;
const SIZE: usize = 8;
const E2: usize = 9;
const UNIT: usize = 10;
const CHAR_DEG: usize = 11;
const CRIT_P: usize = 12;
const TIE: usize = 13;
const MAX_FIX: usize = 14;
const AHEAD: usize = 15;
const SD0: usize = 16;
const SD1: usize = 17;

fn searchsorted_left(a: &[f64], v: f64) -> usize {
    a.partition_point(|&e| e < v)
}
fn searchsorted_right_u(a: &[usize], v: usize) -> usize {
    a.partition_point(|&e| e <= v)
}
fn interp(x: f64, xp: &[f64], fp: &[f64]) -> f64 {
    if x <= xp[0] {
        return fp[0];
    }
    let n = xp.len();
    if x >= xp[n - 1] {
        return fp[n - 1];
    }
    let i = xp.partition_point(|&e| e <= x) - 1;
    fp[i] + (fp[i + 1] - fp[i]) * (x - xp[i]) / (xp[i + 1] - xp[i])
}

impl<'a> C<'a> {
    fn crit(&self, phi: f64) -> (f64, f64) {
        let s = self.k[S_FOV];
        (((self.k[B_RAD] * phi).powi(2) + s * s).sqrt(), ((self.k[B_TAN] * phi).powi(2) + s * s).sqrt())
    }
    fn edge(&self, d: f64, s: f64) -> f64 {
        let r = d / s;
        if self.k[EDGE_P] == 4.0 {
            let r2 = r * r;
            return 1.0 / (1.0 + r2 * r2);
        }
        1.0 / (1.0 + r.powf(self.k[EDGE_P]))
    }
    /// fe, fm for every (fixation point, glyph): same semantics as Reader.cells (break rule over the whole set)
    fn cells(&self, g: &[usize], xfs: &[f64]) -> (Vec<f64>, Vec<f64>) {
        let (nx, ng) = (xfs.len(), g.len());
        let dpp = self.k[DPP];
        let nt = self.x.len();
        let mut phi = vec![0.0; nx * ng];
        let mut s_r = vec![0.0; nx * ng];
        for i in 0..nx {
            for (q, &gg) in g.iter().enumerate() {
                let p = (self.x[gg] - xfs[i]).abs() * dpp;
                phi[i * ng + q] = p;
                s_r[i * ng + q] = self.crit(p).0;
            }
        }
        let mut l = vec![0.0; nx * ng];
        let amp = &self.amp;
        for o in 1..=(self.k[FLANK] as usize) {
            let mut hit = false;
            for sgn in [-1i64, 1] {
                for (q, &gg) in g.iter().enumerate() {
                    let j = gg as i64 + sgn * o as i64;
                    let ok = j >= 0 && (j as usize) < nt;
                    let jj = j.clamp(0, nt as i64 - 1) as usize;
                    let d = (self.x[jj] - self.x[gg]).abs() * dpp;
                    let a = amp[[self.types[gg], self.types[jj]]];
                    for i in 0..nx {
                        let w = if ok { self.edge(d, s_r[i * ng + q]) } else { 0.0 };
                        if w > 1e-4 {
                            hit = true;
                        }
                        l[i * ng + q] += w * a;
                    }
                }
            }
            if !hit {
                break;
            }
        }
        let mut fe = vec![0.0; nx * ng];
        let mut fm = vec![0.0; nx * ng];
        let ne = self.ge.len();
        let nm = self.gm.len();
        let ie: Vec<f64> = (0..ne).map(|v| v as f64).collect();
        let im: Vec<f64> = (0..nm).map(|v| v as f64).collect();
        for i in 0..nx {
            for (q, &gg) in g.iter().enumerate() {
                let p = phi[i * ng + q];
                let t = self.types[gg];
                let mut lv = l[i * ng + q] + interp(p, self.phis, self.wl) * self.mean_amp[t];
                if self.use_inner {
                    let v = &self.inner_v[t];
                    if !v.is_empty() {
                        let (sr, st) = self.crit(p);
                        let mut acc = 0.0;
                        for &(vx, vy) in v {
                            let h = vx.hypot(vy);
                            let d = h * self.k[SIZE] * dpp;
                            let c = vx.abs() / h.max(1e-12);
                            let sn = vy.abs() / h.max(1e-12);
                            let sdir = 1.0 / ((c / sr).powi(2) + (sn / st).powi(2)).sqrt();
                            acc += self.edge(d, sdir);
                        }
                        lv += 2.0 * acc / self.inner_np[t];
                    }
                }
                let m = (1.0 + self.k[KAPPA] * lv).sqrt();
                let eff = self.k[SIZE] / (1.0 + p / self.k[E2]) / self.k[UNIT];
                fe[i * ng + q] = interp(eff.max(1e-6).ln(), self.ge, &ie).clamp(0.0, ne as f64 - 1.001);
                fm[i * ng + q] = interp(m.ln(), self.gm, &im).clamp(0.0, nm as f64 - 1.001);
            }
        }
        (fe, fm)
    }
    fn ibar(&self, fe: f64, fm: f64) -> f64 {
        let (i0, j0) = (fe as usize, fm as usize);
        let (u, v) = (fe - i0 as f64, fm - j0 as f64);
        let t = &self.ibar;
        (1.0 - u) * (1.0 - v) * t[[i0, j0]] + u * (1.0 - v) * t[[i0 + 1, j0]] + (1.0 - u) * v * t[[i0, j0 + 1]] + u * v * t[[i0 + 1, j0 + 1]]
    }
    fn word_of(&self, g: usize) -> usize {
        searchsorted_right_u(self.ends, g)
    }
}

struct Tape<'a> {
    u: &'a [f64],
    n: &'a [f64],
    pu: usize,
    pn: usize,
    exhausted: bool,
}

impl<'a> Tape<'a> {
    fn take_u(&mut self, k: usize) -> Option<&'a [f64]> {
        if self.pu + k > self.u.len() {
            self.exhausted = true;
            return None;
        }
        let r = &self.u[self.pu..self.pu + k];
        self.pu += k;
        Some(r)
    }
    fn take_n(&mut self) -> Option<f64> {
        if self.pn >= self.n.len() {
            self.exhausted = true;
            return None;
        }
        self.pn += 1;
        Some(self.n[self.pn - 1])
    }
}

fn entropy(lp: &[f64]) -> (f64, f64, usize) {
    let mx = lp.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
    let mut p: Vec<f64> = lp.iter().map(|v| (v - mx).exp()).collect();
    let s: f64 = p.iter().sum();
    for v in p.iter_mut() {
        *v /= s;
    }
    let mut h = 0.0;
    let (mut pm, mut am) = (f64::NEG_INFINITY, 0usize);
    for (i, &v) in p.iter().enumerate() {
        if v > 0.0 {
            h -= v * v.log2();
        }
        if v > pm {
            pm = v;
            am = i;
        }
    }
    (h, pm, am)
}

fn passage(c: &C, w0: usize, w1: usize, crit: f64, tape: &mut Tape) -> [f64; 10] {
    let k = c.k;
    let dpp = k[DPP];
    let words_n = c.ends.len();
    let mut post: Vec<Option<Vec<f64>>> = vec![None; words_n + 1];
    let mut done = vec![false; words_n + 1];
    let (mut wrong, mut forced) = (0i64, 0i64);
    let lof = |wi: usize| c.ends[wi] - c.starts[wi];
    let init = |post: &mut Vec<Option<Vec<f64>>>, wi: usize| {
        if post[wi].is_none() {
            let gi = c.gidx[lof(wi)].expect("word length without lexicon group");
            let off = c.prior_off[wi];
            assert!(off >= 0, "prior missing for word");
            let n = c.gseq[gi].len() / c.lens[gi];
            post[wi] = Some(c.priors[off as usize..off as usize + n].to_vec());
        }
    };
    let mut xf = c.x[c.starts[w0]];
    let (mut n_fix, mut regress, mut since, mut inter, mut amp_sum) = (0i64, 0i64, 0usize, 0i64, 0.0f64);
    let mut lead = w0;
    let cum = &c.cum;
    let cp = &c.cp;
    loop {
        n_fix += 1;
        let lo = searchsorted_left(c.x, xf - k[EXT] / dpp);
        let hi = searchsorted_left(c.x, xf + k[EXT] / dpp);
        let a = lo.max(c.starts[w0]);
        let b = hi.min(c.ends[w1 - 1]);
        let mut g: Vec<usize> = (a..b.max(a)).collect();
        g.retain(|&gg| !done[c.word_of(gg)]);
        if !g.is_empty() {
            let wg: Vec<usize> = g.iter().map(|&gg| c.word_of(gg)).collect();
            let (fe, fm) = c.cells(&g, &[xf]);
            // read
            let ng = g.len();
            let mut ci = vec![[(0usize, 0usize); 4]; ng];
            let mut wt = vec![[0.0f64; 4]; ng];
            for q in 0..ng {
                let (i0, j0) = (fe[q] as usize, fm[q] as usize);
                let (u, v) = (fe[q] - i0 as f64, fm[q] - j0 as f64);
                wt[q] = [(1.0 - u) * (1.0 - v), u * (1.0 - v), (1.0 - u) * v, u * v];
                ci[q] = [(i0, j0), (i0 + 1, j0), (i0, j0 + 1), (i0 + 1, j0 + 1)];
            }
            let (r1, r2) = match (tape.take_u(ng), tape.take_u(ng)) {
                (Some(a), Some(b)) => (a, b),
                _ => break,
            };
            let mut y = vec![0usize; ng];
            let mut kc = vec![0usize; ng];
            for q in 0..ng {
                let mut acc = 0.0;
                let mut cnt = 0usize;
                for cc in 0..4 {
                    acc += wt[q][cc];
                    if r1[q] > acc {
                        cnt += 1;
                    }
                }
                kc[q] = cnt.min(3);
                let (i, j) = ci[q][kc[q]];
                let n = cum.shape()[3];
                let ty = c.types[g[q]];
                let mut cnt2 = 0usize;
                for z in 0..n {
                    if (cum[[i, j, ty, z]] as f64) < r2[q] {
                        cnt2 += 1;
                    }
                }
                y[q] = cnt2.min(n - 1);
            }
            let mut uw: Vec<usize> = wg.clone();
            uw.dedup(); // g ascending, so wg is sorted: unique = dedup
            for &wi in &uw {
                init(&mut post, wi);
                let gi = c.gidx[lof(wi)].unwrap();
                let l = c.lens[gi];
                let nl = c.gseq[gi].len() / l;
                let wm = &c.gseq[gi];
                let lp = post[wi].as_mut().unwrap();
                for q in 0..ng {
                    if wg[q] != wi {
                        continue;
                    }
                    let kk = g[q] - c.starts[wi];
                    // the likelihood depends on the candidate glyph only through its type: one log per type, then a gather
                    let nty = cp.shape()[2];
                    let lt: Vec<f64> = (0..nty)
                        .map(|cand| {
                            let mut lik = 0.0f64;
                            for cc in 0..4 {
                                lik += wt[q][cc] * cp[[ci[q][cc].0, ci[q][cc].1, cand, y[q]]] as f64;
                            }
                            lik.max(1e-300).ln()
                        })
                        .collect();
                    for r in 0..nl {
                        lp[r] += lt[wm[r * l + kk] as usize];
                    }
                }
                let (_h, pm, am) = entropy(post[wi].as_ref().unwrap());
                if pm >= crit {
                    done[wi] = true;
                    wrong += (am as i64 != c.true_idx[wi]) as i64;
                }
            }
        }
        let nl_ = (lead..w1).find(|&wi| !done[wi]);
        let new_lead = match nl_ {
            None => break,
            Some(v) => v,
        };
        since = if new_lead == lead { since + 1 } else { 0 };
        lead = new_lead;
        if since >= k[MAX_FIX] as usize {
            init(&mut post, lead);
            let (_, _, am) = entropy(post[lead].as_ref().unwrap());
            wrong += (am as i64 != c.true_idx[lead]) as i64;
            done[lead] = true;
            forced += 1;
            since = 0;
            match (lead..w1).find(|&wi| !done[wi]) {
                None => break,
                Some(v) => lead = v,
            }
        }
        init(&mut post, lead);
        let (h, pm0, _) = entropy(post[lead].as_ref().unwrap());
        let pm = pm0.min(1.0 - 1e-12);
        let cr = crit;
        let u_ = h.max((cr / (1.0 - cr)).log2() - (pm / (1.0 - pm)).log2());
        let gl: Vec<usize> = (c.starts[lead]..c.ends[lead]).collect();
        let cs = c.starts[lead].saturating_sub(2);
        let ce = c.ends[w1.min(lead + 1 + k[AHEAD] as usize) - 1].min(c.x.len());
        let cand: Vec<usize> = (cs..ce).collect();
        let nc = cand.len();
        let cd = k[CHAR_DEG];
        let mut xl = vec![0.0; 5 * nc];
        for z in 0..5 {
            for (ii, &cc) in cand.iter().enumerate() {
                let amp = (c.x[cc] - xf).abs() * dpp;
                let sd = (k[SD0] + k[SD1] * amp / cd) * cd / dpp;
                xl[z * nc + ii] = c.x[cc] + c.ghz[z] * sd;
            }
        }
        let (fe_, fm_) = c.cells(&gl, &xl);
        let ngl = gl.len();
        let mut eu = vec![0.0; nc];
        for z in 0..5 {
            for ii in 0..nc {
                let row = z * nc + ii;
                let mut s = 0.0;
                for q in 0..ngl {
                    s += c.ibar(fe_[row * ngl + q], fm_[row * ngl + q]);
                }
                eu[ii] += c.ghw[z] * (u_ - s).max(0.0);
            }
        }
        let mn = eu.iter().cloned().fold(f64::INFINITY, f64::min);
        let mut tgt = f64::NEG_INFINITY;
        for ii in 0..nc {
            if eu[ii] <= mn + k[TIE] {
                tgt = tgt.max(c.x[cand[ii]]);
            }
        }
        let sd_t = (k[SD0] + k[SD1] * (tgt - xf).abs() * dpp / cd) * cd;
        let nz = match tape.take_n() {
            Some(v) => v,
            None => break,
        };
        let land = tgt + nz * sd_t / dpp;
        amp_sum += (land - xf).abs() * dpp / cd;
        regress += (land < xf) as i64;
        let wl_ = c.word_of(searchsorted_left(c.x, land));
        let wx_ = c.word_of(searchsorted_left(c.x, xf));
        inter += (wl_ < wx_) as i64;
        xf = land;
    }
    [(n_fix - 1) as f64, (w1 - w0) as f64, regress as f64, inter as f64, forced as f64, wrong as f64, amp_sum, n_fix as f64,
     tape.pu as f64, if tape.exhausted { -1.0 } else { 0.0 }]
}

#[pyfunction]
#[pyo3(signature = (x, types, ends, amp, mean_amp, phis, wl, inner_v, inner_np, use_inner, ge, gm, ibar, cellp, cum, lens, gseq,
                    true_idx, prior_off, priors, jobs, tapes_u, tapes_n, ghz, ghw, consts))]
#[allow(clippy::too_many_arguments)]
pub fn rr_passages<'py>(py: Python<'py>, x: PyReadonlyArray1<'py, f64>, types: PyReadonlyArray1<'py, i64>,
                        ends: PyReadonlyArray1<'py, i64>, amp: PyReadonlyArray2<'py, f64>, mean_amp: PyReadonlyArray1<'py, f64>,
                        phis: PyReadonlyArray1<'py, f64>, wl: PyReadonlyArray1<'py, f64>, inner_v: Vec<Vec<(f64, f64)>>,
                        inner_np: Vec<f64>, use_inner: bool, ge: PyReadonlyArray1<'py, f64>, gm: PyReadonlyArray1<'py, f64>,
                        ibar: PyReadonlyArray2<'py, f64>, cellp: PyReadonlyArray4<'py, f32>, cum: PyReadonlyArray4<'py, f32>,
                        lens: Vec<usize>, gseq: Vec<PyReadonlyArray1<'py, i64>>, true_idx: PyReadonlyArray1<'py, i64>,
                        prior_off: PyReadonlyArray1<'py, i64>, priors: PyReadonlyArray1<'py, f64>,
                        jobs: Vec<(usize, usize, usize, f64)>, tapes_u: PyReadonlyArray2<'py, f64>,
                        tapes_n: PyReadonlyArray2<'py, f64>, ghz: Vec<f64>, ghw: Vec<f64>, consts: Vec<f64>)
    -> PyResult<Vec<Vec<f64>>> {
    let maxl = lens.iter().cloned().max().unwrap_or(0);
    let mut gidx = vec![None; maxl + 1];
    for (i, &l) in lens.iter().enumerate() {
        gidx[l] = Some(i);
    }
    let types_u: Vec<usize> = types.as_slice()?.iter().map(|&v| v as usize).collect();
    let ends_u: Vec<usize> = ends.as_slice()?.iter().map(|&v| v as usize).collect();
    let mut starts = vec![0usize];
    starts.extend_from_slice(&ends_u[..ends_u.len() - 1]);
    let gs: Vec<&[i64]> = gseq.iter().map(|g| g.as_slice()).collect::<Result<_, _>>()?;
    let (tu, tn) = (tapes_u.as_array(), tapes_n.as_array());
    let c = C { x: x.as_slice()?, types: &types_u, ends: &ends_u, starts, amp: amp.as_array(), mean_amp: mean_amp.as_slice()?,
                phis: phis.as_slice()?, wl: wl.as_slice()?, inner_v: &inner_v, inner_np: &inner_np, use_inner, ge: ge.as_slice()?,
                gm: gm.as_slice()?, ibar: ibar.as_array(), cp: cellp.as_array(), cum: cum.as_array(), gidx, lens: &lens, gseq: &gs,
                true_idx: true_idx.as_slice()?, prior_off: prior_off.as_slice()?, priors: priors.as_slice()?, ghz: &ghz, ghw: &ghw,
                k: &consts };
    let out: Vec<Vec<f64>> = py.allow_threads(|| {
        jobs.par_iter()
            .map(|&(row, w0, w1, crit)| {
                let mut t = Tape { u: tu.row(row).to_slice().unwrap(), n: tn.row(row).to_slice().unwrap(), pu: 0, pn: 0, exhausted: false };
                passage(&c, w0, w1, crit, &mut t).to_vec()
            })
            .collect()
    });
    Ok(out)
}
