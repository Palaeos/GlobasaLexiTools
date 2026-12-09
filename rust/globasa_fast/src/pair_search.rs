//! Letter -> sign assignment search with letter-pair-specific cost tables (the Globasa shorthand alphabet,
//! shorthand_it_search.py is the reference and the fallback). No annealing.
//!
//!   J(s) = sum_l U[l][s_l] + sum_{x<y} PT[x][y][s_x][s_y] + H(s)
//!
//! U and PT already carry every first- and second-order term (time, ergonomics, channel equivocation / rho, the
//! priced contact penalty) and BIG per forbidden unary / pair sign: hard rules are ranked lexicographically before
//! cost by the big-M BIG = 1e9 per violation, exactly as the Python search does. H(s) is the exact higher-order
//! part, evaluated here (not tabulated): soft runs over observed letter triples, hard triple contacts, the
//! advance rule, the word-level vertical-range (pitch) rule, and an optional drift^2 term. It is only evaluated
//! exactly on the best candidate moves, as in Python.
//!
//! Search = robust tabu (single-letter moves + swaps, incremental delta tables A[l][k] = sum_m PT[l][m][k][s_m],
//! exact H on the `top` best candidate moves, random kick from the best after `kick_after` non-improving steps)
//! followed by the exact 2-letter large-neighbourhood repair (every letter pair re-assigned over all K x K sign
//! pairs, pairs tried in order of their current cost contribution, largest first).
//! Starts run in parallel on a rayon pool of `threads` workers.
use numpy::{PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3, PyReadonlyArray4, PyUntypedArrayMethods};
use pyo3::prelude::*;
use rayon::prelude::*;

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E3779B97F4A7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
        z ^ (z >> 31)
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
}

#[pyclass]
pub struct PairProblem {
    l: usize,
    k: usize,
    u: Vec<f64>,
    pt: Vec<f64>,
    allowed: Vec<bool>,
    tri: Vec<[usize; 3]>,
    tri_w: Vec<f64>,
    tri_touch: Vec<u8>,
    n_signs: usize,
    soft_join: Vec<f64>,
    soft_ms: f64,
    words: Vec<i64>,
    word_len: usize,
    word_w: Vec<f64>,
    ymin: Vec<f64>,
    ymax: Vec<f64>,
    dy: Vec<f64>,
    pitch: f64,
    pitch_tol: f64,
    use_pitch: bool,
    uni: Vec<f64>,
    dx: Vec<f64>,
    adv_min: f64,
    drift_w: f64,
    big: f64,
}

impl PairProblem {
    #[inline]
    fn pt(&self, x: usize, y: usize, a: usize, b: usize) -> f64 {
        self.pt[((x * self.l + y) * self.k + a) * self.k + b]
    }

    fn higher(&self, s: &[usize]) -> f64 {
        let ns = self.n_signs;
        let mut soft = 0.;
        let mut tri = 0usize;
        for (t, w) in self.tri.iter().zip(self.tri_w.iter()) {
            let (a, b, c) = (s[t[0]], s[t[1]], s[t[2]]);
            soft += w * self.soft_join[a * ns + b] * self.soft_join[b * ns + c];
            tri += self.tri_touch[(a * ns + b) * ns + c] as usize;
        }
        let mut v = self.soft_ms * soft;
        let mut adv = 0.;
        let mut dr = 0.;
        for l in 0..self.l {
            adv += self.uni[l] * self.dx[s[l]];
            dr += self.uni[l] * self.dy[s[l]];
        }
        v += self.drift_w * dr * dr;
        let mut viol = tri as f64 + if adv < self.adv_min { 1. } else { 0. };
        if self.use_pitch {
            let mut over = 0.;
            for (wi, ww) in self.word_w.iter().enumerate() {
                let row = &self.words[wi * self.word_len..(wi + 1) * self.word_len];
                let (mut y0, mut lo, mut hi) = (0.0f64, f64::INFINITY, f64::NEG_INFINITY);
                for &c in row {
                    if c < 0 {
                        break;
                    }
                    let sg = s[c as usize];
                    lo = lo.min(y0 + self.ymin[sg]);
                    hi = hi.max(y0 + self.ymax[sg]);
                    y0 += self.dy[sg];
                }
                if hi - lo > self.pitch {
                    over += ww;
                }
            }
            if over > self.pitch_tol {
                viol += 1.;
            }
        }
        v + self.big * viol
    }

    fn j(&self, s: &[usize]) -> f64 {
        let mut c = 0.;
        for x in 0..self.l {
            c += self.u[x * self.k + s[x]];
            for y in x + 1..self.l {
                c += self.pt(x, y, s[x], s[y]);
            }
        }
        c + self.higher(s)
    }

    fn a_table(&self, s: &[usize]) -> Vec<f64> {
        let (l, k) = (self.l, self.k);
        let mut a = vec![0.; l * k];
        for x in 0..l {
            for m in 0..l {
                let base = ((x * l + m) * k) * k;
                for kk in 0..k {
                    a[x * k + kk] += self.pt[base + kk * k + s[m]];
                }
            }
        }
        a
    }

    fn a_move(&self, a: &mut [f64], l0: usize, from: usize, to: usize) {
        let (l, k) = (self.l, self.k);
        for x in 0..l {
            let base = (x * l + l0) * k * k;
            for kk in 0..k {
                a[x * k + kk] += self.pt[base + kk * k + to] - self.pt[base + kk * k + from];
            }
        }
    }

    fn tabu(&self, start: &[usize], iters: usize, rng: &mut Rng, tenure: usize, top: usize, kick_after: usize,
            kick: usize) -> (f64, Vec<usize>) {
        let (l, k) = (self.l, self.k);
        let mut s = start.to_vec();
        let mut a = self.a_table(&s);
        let mut cur = self.j(&s);
        let (mut best, mut best_c) = (s.clone(), cur);
        let mut tabu_until = vec![0usize; l * k];
        let mut since = 0usize;
        let nmoves = l * k;
        let mut flat: Vec<(f64, usize)> = Vec::with_capacity(nmoves + l * l);
        let mut dm = vec![0.; l * k];
        for it in 0..iters {
            for x in 0..l {
                let base = self.u[x * k + s[x]] + a[x * k + s[x]];
                for kk in 0..k {
                    dm[x * k + kk] = if kk == s[x] { f64::INFINITY } else { self.u[x * k + kk] + a[x * k + kk] - base };
                }
            }
            flat.clear();
            for (o, &d) in dm.iter().enumerate() {
                flat.push((d, o));
            }
            for i in 0..l {
                for j in i + 1..l {
                    let (si, sj) = (s[i], s[j]);
                    let ds = dm[i * k + sj] + dm[j * k + si] + self.pt(i, j, sj, si) - self.pt(i, j, sj, sj)
                        - self.pt(i, j, si, si) + self.pt(i, j, si, sj);
                    flat.push((ds, nmoves + i * l + j));
                }
            }
            let tp = top.min(flat.len() - 1);
            flat.select_nth_unstable_by(tp, |p, q| p.0.partial_cmp(&q.0).unwrap_or(std::cmp::Ordering::Equal));
            let mut cand: Vec<(f64, usize)> = flat[..tp].to_vec();
            cand.sort_by(|p, q| p.0.partial_cmp(&q.0).unwrap_or(std::cmp::Ordering::Equal));
            let h_s = self.higher(&s);
            let mut chosen: Option<(f64, Vec<usize>, Vec<(usize, usize)>)> = None;
            for &(d, o) in &cand {
                let mut t = s.clone();
                let moved: Vec<(usize, usize)>;
                if o < nmoves {
                    let (x, kk) = (o / k, o % k);
                    t[x] = kk;
                    moved = vec![(x, kk)];
                } else {
                    let r = o - nmoves;
                    let (x, y) = (r / l, r % l);
                    t[x] = s[y];
                    t[y] = s[x];
                    moved = vec![(x, s[y]), (y, s[x])];
                }
                let c = cur + d - h_s + self.higher(&t);
                let is_tabu = moved.iter().any(|&(x, kk)| tabu_until[x * k + kk] > it);
                if is_tabu && c >= best_c - 1e-9 {
                    continue;
                }
                if chosen.as_ref().map_or(true, |ch| c < ch.0) {
                    chosen = Some((c, t, moved));
                }
            }
            let Some((c, t, moved)) = chosen else { continue };
            for &(x, _) in &moved {
                tabu_until[x * k + s[x]] = it + tenure + rng.below(tenure.max(1));
            }
            for &(x, kk) in &moved {
                self.a_move(&mut a, x, s[x], kk);
                // s changes after both moves are applied (A updates are additive per letter)
            }
            s = t;
            cur = c;
            if cur < best_c - 1e-9 {
                best = s.clone();
                best_c = cur;
                since = 0;
            } else {
                since += 1;
            }
            if since >= kick_after {
                s = best.clone();
                for _ in 0..kick {
                    let x = rng.below(l);
                    let ok: Vec<usize> = (0..k).filter(|&kk| self.allowed[x * k + kk] && !s.contains(&kk)).collect();
                    if !ok.is_empty() {
                        s[x] = ok[rng.below(ok.len())];
                    }
                }
                a = self.a_table(&s);
                cur = self.j(&s);
                since = 0;
            }
        }
        (best_c, best)
    }

    fn lns2(&self, s0: &[usize], top: usize, sweeps: usize) -> (f64, Vec<usize>) {
        let (l, k) = (self.l, self.k);
        let mut s = s0.to_vec();
        let mut a = self.a_table(&s);
        let mut cur = self.j(&s);
        let mut m = vec![0.; k * k];
        for _ in 0..sweeps {
            let mut improved = false;
            // BSA-style order: letter pairs with the largest current cost contribution first
            let contrib: Vec<f64> = (0..l).map(|x| self.u[x * k + s[x]] + a[x * k + s[x]]).collect();
            let mut pairs: Vec<(f64, usize, usize)> = Vec::with_capacity(l * l / 2);
            for x in 0..l {
                for y in x + 1..l {
                    pairs.push((contrib[x] + contrib[y], x, y));
                }
            }
            pairs.sort_by(|p, q| q.0.partial_cmp(&p.0).unwrap_or(std::cmp::Ordering::Equal));
            for &(_, x, y) in &pairs {
                // ax[kx] = U[x][kx] + sum_{m != x,y} PT[x][m][kx][s_m]
                for kx in 0..k {
                    let ax = self.u[x * k + kx] + a[x * k + kx] - self.pt(x, y, kx, s[y]);
                    for ky in 0..k {
                        let ay = self.u[y * k + ky] + a[y * k + ky] - self.pt(y, x, ky, s[x]);
                        m[kx * k + ky] = ax + ay + self.pt(x, y, kx, ky);
                    }
                }
                let h_cur = self.higher(&s);
                let rest = cur - m[s[x] * k + s[y]] - h_cur;
                let mut idx: Vec<usize> = (0..k * k).collect();
                let tp = top.min(idx.len() - 1);
                idx.select_nth_unstable_by(tp, |&p, &q| m[p].partial_cmp(&m[q]).unwrap_or(std::cmp::Ordering::Equal));
                let mut cand: Vec<usize> = idx[..tp].to_vec();
                cand.sort_by(|&p, &q| m[p].partial_cmp(&m[q]).unwrap_or(std::cmp::Ordering::Equal));
                for o in cand {
                    let (kx, ky) = (o / k, o % k);
                    if (kx, ky) == (s[x], s[y]) {
                        break;
                    }
                    let mut t = s.clone();
                    t[x] = kx;
                    t[y] = ky;
                    let c = rest + m[o] + self.higher(&t);
                    if c < cur - 1e-9 {
                        self.a_move(&mut a, x, s[x], kx);
                        self.a_move(&mut a, y, s[y], ky);
                        s = t;
                        cur = c;
                        improved = true;
                        break;
                    }
                }
            }
            if !improved {
                break;
            }
        }
        (cur, s)
    }
}

#[pymethods]
impl PairProblem {
    #[new]
    #[pyo3(signature = (u, pt, allowed, tri, tri_w, tri_touch, soft_join, soft_ms, words, word_w, ymin, ymax, dy,
                        pitch, pitch_tol, use_pitch, uni, dx, adv_min, drift_w, big=1e9))]
    #[allow(clippy::too_many_arguments)]
    fn new(u: PyReadonlyArray2<'_, f64>, pt: PyReadonlyArray4<'_, f64>, allowed: PyReadonlyArray2<'_, bool>,
           tri: PyReadonlyArray2<'_, i64>, tri_w: PyReadonlyArray1<'_, f64>, tri_touch: PyReadonlyArray3<'_, u8>,
           soft_join: PyReadonlyArray2<'_, f64>, soft_ms: f64, words: PyReadonlyArray2<'_, i64>,
           word_w: PyReadonlyArray1<'_, f64>, ymin: PyReadonlyArray1<'_, f64>, ymax: PyReadonlyArray1<'_, f64>,
           dy: PyReadonlyArray1<'_, f64>, pitch: f64, pitch_tol: f64, use_pitch: bool,
           uni: PyReadonlyArray1<'_, f64>, dx: PyReadonlyArray1<'_, f64>, adv_min: f64, drift_w: f64, big: f64)
           -> PyResult<Self> {
        let (l, k) = (u.shape()[0], u.shape()[1]);
        if pt.shape() != [l, l, k, k] || allowed.shape() != [l, k] {
            return Err(pyo3::exceptions::PyValueError::new_err("pt must be L x L x K x K, allowed L x K"));
        }
        let ns = soft_join.shape()[0];
        let tri_rows: Vec<[usize; 3]> = tri
            .as_array()
            .rows()
            .into_iter()
            .map(|r| [r[0] as usize, r[1] as usize, r[2] as usize])
            .collect();
        Ok(PairProblem {
            l,
            k,
            u: u.as_array().iter().cloned().collect(),
            pt: pt.as_array().iter().cloned().collect(),
            allowed: allowed.as_array().iter().cloned().collect(),
            tri: tri_rows,
            tri_w: tri_w.as_array().to_vec(),
            tri_touch: tri_touch.as_array().iter().cloned().collect(),
            n_signs: ns,
            soft_join: soft_join.as_array().iter().cloned().collect(),
            soft_ms,
            word_len: words.shape()[1],
            words: words.as_array().iter().cloned().collect(),
            word_w: word_w.as_array().to_vec(),
            ymin: ymin.as_array().to_vec(),
            ymax: ymax.as_array().to_vec(),
            dy: dy.as_array().to_vec(),
            pitch,
            pitch_tol,
            use_pitch,
            uni: uni.as_array().to_vec(),
            dx: dx.as_array().to_vec(),
            adv_min,
            drift_w,
            big,
        })
    }

    /// Exact J(s).
    fn cost(&self, s: Vec<usize>) -> PyResult<f64> {
        if s.len() != self.l || s.iter().any(|&c| c >= self.k) {
            return Err(pyo3::exceptions::PyValueError::new_err("s must hold L signs < K"));
        }
        Ok(self.j(&s))
    }

    /// Tabu + exact 2-letter LNS from every start (parallel on `threads` workers); returns [(J, s)] in start order.
    #[pyo3(signature = (starts, seeds, iters=6000, tenure=12, top=20, kick_after=600, kick=4, lns_sweeps=10, threads=2))]
    #[allow(clippy::too_many_arguments)]
    fn search(&self, py: Python<'_>, starts: Vec<Vec<usize>>, seeds: Vec<u64>, iters: usize, tenure: usize,
              top: usize, kick_after: usize, kick: usize, lns_sweeps: usize, threads: usize)
              -> PyResult<Vec<(f64, Vec<usize>)>> {
        if starts.len() != seeds.len() || starts.iter().any(|s| s.len() != self.l || s.iter().any(|&c| c >= self.k)) {
            return Err(pyo3::exceptions::PyValueError::new_err("starts: L signs < K each, one seed per start"));
        }
        let pool = rayon::ThreadPoolBuilder::new()
            .num_threads(threads.clamp(1, 2))
            .build()
            .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
        let out = py.allow_threads(|| {
            pool.install(|| {
                starts
                    .into_par_iter()
                    .zip(seeds.into_par_iter())
                    .map(|(st, seed)| {
                        let mut rng = Rng(seed);
                        let (_, s) = self.tabu(&st, iters, &mut rng, tenure, top, kick_after, kick);
                        self.lns2(&s, top, lns_sweeps)
                    })
                    .collect::<Vec<_>>()
            })
        });
        Ok(out)
    }
}
