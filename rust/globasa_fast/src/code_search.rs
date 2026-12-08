//! Letter -> codeword assignment for the print-script bitstream (print_script/code_assign.py, the reference and
//! fallback) and its sequence-crowding table.
//!
//! cost(a) = sum_t sum_{i,j} W[t][i][j] * Tab[t][a_i][a_j]  +  sum_i U[i][a_i]
//! Pair terms are given as (W: L x L, ordered pairs incl. the diagonal; Tab: K x K). Symmetric terms are passed
//! with W upper-triangular. code_assign builds: misreads (W x likeness), rule hinges (50 x minimal pairs x
//! max(0, MIN - bits) ...), the all-pairs floor and the frequent-sequence crowding (SEQ_W x bigram x crowding);
//! U holds the Huffman excess and reserved-bit costs. No annealing (user, 2026-12-08: "use smarter methods than
//! annealing"): starts come from the FAQ relaxation in Python (Frank-Wolfe + exact linear assignments); here a
//! deterministic steepest descent over three neighbourhoods to a local optimum: one letter to any free allowed
//! codeword, two letters swapped, and two letters moved jointly (each over its `pair_top` best single moves, the
//! pair's interaction computed exactly). Starts run in parallel (rayon).
use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;
use rayon::prelude::*;

struct Prob<'a> {
    l: usize,
    k: usize,
    w: Vec<&'a [f64]>,
    tab: Vec<&'a [f64]>,
    u: &'a [f64],
    allowed: &'a [bool],
}

impl<'a> Prob<'a> {
    fn cost(&self, a: &[usize]) -> f64 {
        let (l, k) = (self.l, self.k);
        let mut s = 0.;
        for t in 0..self.w.len() {
            let (w, tab) = (self.w[t], self.tab[t]);
            for i in 0..l {
                for j in 0..l {
                    let wij = w[i * l + j];
                    if wij != 0. {
                        s += wij * tab[a[i] * k + a[j]];
                    }
                }
            }
        }
        for i in 0..l {
            s += self.u[i * k + a[i]];
        }
        s
    }

    /// cost(a with a[i] = c) - cost(a)
    fn delta_move(&self, a: &[usize], i: usize, c: usize) -> f64 {
        let (l, k) = (self.l, self.k);
        let o = a[i];
        let mut d = self.u[i * k + c] - self.u[i * k + o];
        for t in 0..self.w.len() {
            let (w, tab) = (self.w[t], self.tab[t]);
            for j in 0..l {
                if j == i {
                    continue;
                }
                let (wij, wji) = (w[i * l + j], w[j * l + i]);
                let aj = a[j];
                if wij != 0. {
                    d += wij * (tab[c * k + aj] - tab[o * k + aj]);
                }
                if wji != 0. {
                    d += wji * (tab[aj * k + c] - tab[aj * k + o]);
                }
            }
            let wii = w[i * l + i];
            if wii != 0. {
                d += wii * (tab[c * k + c] - tab[o * k + o]);
            }
        }
        d
    }

    fn delta_swap(&self, a: &mut Vec<usize>, i: usize, j: usize) -> f64 {
        // small L: recompute the rows / columns of i and j
        let before = self.part(a, i, j);
        a.swap(i, j);
        let after = self.part(a, i, j);
        a.swap(i, j);
        after - before
    }

    fn part(&self, a: &[usize], i: usize, j: usize) -> f64 {
        let (l, k) = (self.l, self.k);
        let mut s = self.u[i * k + a[i]] + self.u[j * k + a[j]];
        for t in 0..self.w.len() {
            let (w, tab) = (self.w[t], self.tab[t]);
            for x in 0..l {
                for &y in &[i, j] {
                    // pairs touching i or j, each counted once
                    let wxy = w[x * l + y];
                    if wxy != 0. {
                        s += wxy * tab[a[x] * k + a[y]];
                    }
                    if x != i && x != j {
                        let wyx = w[y * l + x];
                        if wyx != 0. {
                            s += wyx * tab[a[y] * k + a[x]];
                        }
                    }
                }
            }
        }
        s
    }

    fn ok(&self, i: usize, c: usize) -> bool {
        self.allowed[i * self.k + c]
    }

    /// Full table of single-move deltas D[i * k + c] = cost(a with a_i = c) - cost(a) (distinctness ignored).
    fn delta_table(&self, a: &[usize]) -> Vec<f64> {
        let (l, k) = (self.l, self.k);
        let mut d = vec![0.; l * k];
        for i in 0..l {
            for c in 0..k {
                d[i * k + c] = self.delta_move(a, i, c);
            }
        }
        d
    }

    /// Update D after letter m changed from codeword o to n (a already holds n).
    fn delta_update(&self, d: &mut [f64], a: &[usize], m: usize, o: usize, n: usize) {
        let (l, k) = (self.l, self.k);
        for i in 0..l {
            if i == m {
                for c in 0..k {
                    d[i * k + c] = self.delta_move(a, i, c);
                }
                continue;
            }
            let ai = a[i];
            for t in 0..self.w.len() {
                let (w, tab) = (self.w[t], self.tab[t]);
                let (wim, wmi) = (w[i * l + m], w[m * l + i]);
                if wim == 0. && wmi == 0. {
                    continue;
                }
                let base = wim * (tab[ai * k + n] - tab[ai * k + o]) + wmi * (tab[n * k + ai] - tab[o * k + ai]);
                let row = &mut d[i * k..(i + 1) * k];
                for c in 0..k {
                    row[c] += wim * (tab[c * k + n] - tab[c * k + o]) + wmi * (tab[n * k + c] - tab[o * k + c]) - base;
                }
            }
        }
    }

    /// Robust tabu search (Taillard 1991, adapted to letters -> codewords): every step takes the best move that is
    /// not tabu (one letter to a free allowed codeword, or a swap), even when it worsens the cost; a letter may not
    /// return to a codeword it left for `tenure` steps (varied deterministically in [tenure/2, 3 tenure/2]), unless
    /// the move gives a new best (aspiration). Single-move deltas are kept in a table updated after each move.
    /// Returns the best assignment seen, descended with the joint moves.
    fn tabu(&self, a: &mut Vec<usize>, iters: usize, tenure: usize, pair_top: usize) -> f64 {
        let (l, k) = (self.l, self.k);
        self.descend(a, 0);
        let mut cur = self.cost(a);
        let (mut best, mut bcost) = (a.clone(), cur);
        let mut until = vec![0usize; l * k];
        let mut used = vec![false; k];
        for &x in a.iter() {
            used[x] = true;
        }
        let mut dt = self.delta_table(a);
        let mut stall = 0usize;
        for it in 1..=iters {
            let (mut md, mut mv) = (f64::INFINITY, None);
            for i in 0..l {
                for c in 0..k {
                    if used[c] || !self.ok(i, c) {
                        continue;
                    }
                    let d = dt[i * k + c];
                    if d < md && (until[i * k + c] <= it || cur + d < bcost - 1e-12) {
                        md = d;
                        mv = Some((0usize, i, c));
                    }
                }
            }
            for i in 0..l {
                for j in i + 1..l {
                    if !(self.ok(i, a[j]) && self.ok(j, a[i])) {
                        continue;
                    }
                    let d = self.delta_swap(a, i, j);
                    let tabu = until[i * k + a[j]] > it && until[j * k + a[i]] > it;
                    if d < md && (!tabu || cur + d < bcost - 1e-12) {
                        md = d;
                        mv = Some((1usize, i, j));
                    }
                }
            }
            let t_len = tenure / 2 + (it * 7919) % (tenure + 1);
            match mv {
                None => break,
                Some((0, i, c)) => {
                    let o = a[i];
                    until[i * k + o] = it + t_len;
                    used[o] = false;
                    used[c] = true;
                    a[i] = c;
                    self.delta_update(&mut dt, a, i, o, c);
                }
                Some((_, i, j)) => {
                    let (oi, oj) = (a[i], a[j]);
                    until[i * k + oi] = it + t_len;
                    until[j * k + oj] = it + t_len;
                    a[i] = oj;
                    self.delta_update(&mut dt, a, i, oi, oj);
                    a[j] = oi;
                    self.delta_update(&mut dt, a, j, oj, oi);
                }
            }
            cur += md;
            if cur < bcost - 1e-12 {
                bcost = cur;
                best.clone_from(a);
                stall = 0;
            } else {
                stall += 1;
                if stall > iters / 4 {
                    a.clone_from(&best);
                    cur = bcost;
                    used.iter_mut().for_each(|x| *x = false);
                    for &x in a.iter() {
                        used[x] = true;
                    }
                    dt = self.delta_table(a);
                    stall = 0;
                }
            }
        }
        a.clone_from(&best);
        self.descend(a, pair_top)
    }

    /// Exact repair of the letters in `sub` (the others fixed): branch and bound over their codewords. Every term is
    /// >= 0 (likeness, hinges, crowding, unary), so the sum of the remaining letters' smallest costs against the
    /// fixed letters is a valid lower bound. Returns true (and updates a) when a strictly cheaper repair exists.
    fn repair(&self, a: &mut Vec<usize>, sub: &[usize]) -> bool {
        let (l, k) = (self.l, self.k);
        let m = sub.len();
        let mut fixed_used = vec![false; k];
        for (x, &c) in a.iter().enumerate() {
            if !sub.contains(&x) {
                fixed_used[c] = true;
            }
        }
        // per free letter: (cost against the fixed letters + unary, codeword), sorted
        let mut cand: Vec<Vec<(f64, usize)>> = Vec::with_capacity(m);
        for &i in sub {
            let mut v = Vec::new();
            for c in 0..k {
                if fixed_used[c] || !self.ok(i, c) {
                    continue;
                }
                let mut s = self.u[i * k + c];
                for t in 0..self.w.len() {
                    let (w, tab) = (self.w[t], self.tab[t]);
                    s += w[i * l + i] * tab[c * k + c];
                    for j in 0..l {
                        if sub.contains(&j) {
                            continue;
                        }
                        s += w[i * l + j] * tab[c * k + a[j]] + w[j * l + i] * tab[a[j] * k + c];
                    }
                }
                v.push((s, c));
            }
            v.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap());
            cand.push(v);
        }
        let pair = |x: usize, c: usize, y: usize, d: usize| -> f64 {
            let (i, j) = (sub[x], sub[y]);
            let mut s = 0.;
            for t in 0..self.w.len() {
                let (w, tab) = (self.w[t], self.tab[t]);
                s += w[i * l + j] * tab[c * k + d] + w[j * l + i] * tab[d * k + c];
            }
            s
        };
        // current cost of the free part
        let cur_c: Vec<usize> = sub.iter().map(|&i| a[i]).collect();
        let mut cur = 0.;
        for x in 0..m {
            let c = cur_c[x];
            cur += cand[x].iter().find(|e| e.1 == c).map(|e| e.0).unwrap_or(f64::INFINITY);
            for y in x + 1..m {
                cur += pair(x, c, y, cur_c[y]);
            }
        }
        let mins: Vec<f64> = cand.iter().map(|v| v.first().map_or(f64::INFINITY, |e| e.0)).collect();
        let mut best = cur - 1e-12;
        let mut best_sel: Option<Vec<usize>> = None;
        let mut sel = vec![0usize; m];
        fn dfs(x: usize, part: f64, sel: &mut Vec<usize>, m: usize, cand: &[Vec<(f64, usize)>], mins: &[f64],
               pair: &dyn Fn(usize, usize, usize, usize) -> f64, best: &mut f64, best_sel: &mut Option<Vec<usize>>) {
            if x == m {
                if part < *best {
                    *best = part;
                    *best_sel = Some(sel.clone());
                }
                return;
            }
            let rest: f64 = mins[x + 1..].iter().sum();
            for &(u, c) in &cand[x] {
                if part + u + rest >= *best {
                    break;                                       // sorted: nothing later is cheaper
                }
                if sel[..x].contains(&c) {
                    continue;
                }
                let mut p = part + u;
                for y in 0..x {
                    p += pair(y, sel[y], x, c);
                }
                if p + rest >= *best {
                    continue;
                }
                sel[x] = c;
                dfs(x + 1, p, sel, m, cand, mins, pair, best, best_sel);
            }
        }
        dfs(0, 0., &mut sel, m, &cand, &mins, &pair, &mut best, &mut best_sel);
        match best_sel {
            Some(s) => {
                for (x, &i) in sub.iter().enumerate() {
                    a[i] = s[x];
                }
                true
            }
            None => false,
        }
    }

    /// Sweeps over every subset of `ks` letters, repairing each exactly, until a sweep improves nothing.
    fn lns(&self, a: &mut Vec<usize>, ks: usize, max_sweeps: usize) {
        let l = self.l;
        for _ in 0..max_sweeps {
            let mut improved = false;
            let mut idx: Vec<usize> = (0..ks).collect();
            loop {
                if self.repair(a, &idx) {
                    improved = true;
                }
                // next combination
                let mut p = ks;
                while p > 0 && idx[p - 1] == l - ks + p - 1 {
                    p -= 1;
                }
                if p == 0 {
                    break;
                }
                idx[p - 1] += 1;
                for q in p..ks {
                    idx[q] = idx[q - 1] + 1;
                }
            }
            if !improved {
                break;
            }
        }
    }

    /// interaction correction of moving i -> c and j -> d together (beyond the two single deltas)
    fn corr(&self, a: &[usize], i: usize, c: usize, j: usize, d: usize) -> f64 {
        let (l, k) = (self.l, self.k);
        let (oi, oj) = (a[i], a[j]);
        let mut s = 0.;
        for t in 0..self.w.len() {
            let (w, tab) = (self.w[t], self.tab[t]);
            let (wij, wji) = (w[i * l + j], w[j * l + i]);
            if wij != 0. {
                s += wij * (tab[c * k + d] - tab[oi * k + d] - tab[c * k + oj] + tab[oi * k + oj]);
            }
            if wji != 0. {
                s += wji * (tab[d * k + c] - tab[d * k + oi] - tab[oj * k + c] + tab[oj * k + oi]);
            }
        }
        s
    }

    fn descend(&self, a: &mut Vec<usize>, pair_top: usize) -> f64 {
        let (l, k) = (self.l, self.k);
        loop {
            let mut used = vec![false; k];
            for &x in a.iter() {
                used[x] = true;
            }
            // single-move deltas for every letter and free allowed codeword
            let mut single: Vec<Vec<(f64, usize)>> = Vec::with_capacity(l);
            let (mut best_d, mut best) = (-1e-12, None);
            for i in 0..l {
                let mut v: Vec<(f64, usize)> = (0..k).filter(|&c| !used[c] && self.ok(i, c))
                    .map(|c| (self.delta_move(a, i, c), c)).collect();
                v.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap());
                if let Some(&(d, c)) = v.first() {
                    if d < best_d {
                        best_d = d;
                        best = Some((0usize, i, c, 0usize, 0usize));
                    }
                }
                v.truncate(pair_top);
                single.push(v);
            }
            for i in 0..l {
                for j in i + 1..l {
                    if self.ok(i, a[j]) && self.ok(j, a[i]) {
                        let d = self.delta_swap(a, i, j);
                        if d < best_d {
                            best_d = d;
                            best = Some((1usize, i, j, 0, 0));
                        }
                    }
                }
            }
            if pair_top > 0 {
                for i in 0..l {
                    for j in i + 1..l {
                        for &(di, c) in &single[i] {
                            for &(dj, d) in &single[j] {
                                if c == d {
                                    continue;
                                }
                                let tot = di + dj + self.corr(a, i, c, j, d);
                                if tot < best_d {
                                    best_d = tot;
                                    best = Some((2usize, i, c, j, d));
                                }
                            }
                        }
                    }
                }
            }
            match best {
                None => return self.cost(a),
                Some((0, i, c, _, _)) => a[i] = c,
                Some((1, i, j, _, _)) => a.swap(i, j),
                Some((_, i, c, j, d)) => {
                    a[i] = c;
                    a[j] = d;
                }
            }
        }
    }
}

/// Steepest descent from each start (an assignment: codeword per letter); returns [(assignment, cost)] in start
/// order. w: list of L x L f64 arrays, tab: list of K x K f64 arrays (same length), u: L x K f64, allowed: L x K
/// bool. pair_top: candidates per letter in the joint two-letter moves (0 = singles and swaps only).
#[pyfunction]
/// tabu_iters > 0: robust tabu search from each start first (tenure = tabu tenure in steps).
/// lns_k > 0: then exact repairs of every lns_k-letter subset, swept until nothing improves (<= lns_sweeps).
#[pyo3(signature = (w, tab, u, allowed, starts, pair_top=150, tabu_iters=0, tenure=40, lns_k=0, lns_sweeps=20))]
#[allow(clippy::too_many_arguments)]
pub fn code_local_search(py: Python<'_>, w: Vec<PyReadonlyArray2<'_, f64>>, tab: Vec<PyReadonlyArray2<'_, f64>>,
                         u: PyReadonlyArray2<'_, f64>, allowed: PyReadonlyArray2<'_, bool>,
                         starts: Vec<Vec<usize>>, pair_top: usize, tabu_iters: usize, tenure: usize,
                         lns_k: usize, lns_sweeps: usize) -> PyResult<Vec<(Vec<usize>, f64)>> {
    if w.len() != tab.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("w and tab differ in length"));
    }
    let (l, k) = (u.shape()[0], u.shape()[1]);
    for (x, y) in w.iter().zip(tab.iter()) {
        if x.shape() != [l, l] || y.shape() != [k, k] {
            return Err(pyo3::exceptions::PyValueError::new_err("w must be L x L and tab K x K"));
        }
    }
    if allowed.shape() != [l, k] || starts.iter().any(|s| s.len() != l || s.iter().any(|&c| c >= k)) {
        return Err(pyo3::exceptions::PyValueError::new_err("allowed must be L x K and starts L codewords < K"));
    }
    let ws: Vec<&[f64]> = w.iter().map(|x| x.as_slice()).collect::<Result<_, _>>()?;
    let ts: Vec<&[f64]> = tab.iter().map(|x| x.as_slice()).collect::<Result<_, _>>()?;
    let p = Prob { l, k, w: ws, tab: ts, u: u.as_slice()?, allowed: allowed.as_slice()? };
    let out = py.allow_threads(|| {
        starts.into_par_iter().map(|s| {
            let mut a = s.clone();
            let mut c = if tabu_iters > 0 { p.tabu(&mut a, tabu_iters, tenure, pair_top) } else { p.descend(&mut a, pair_top) };
            if lns_k > 0 {
                p.lns(&mut a, lns_k.min(l), lns_sweeps);
                c = p.descend(&mut a, pair_top);
            }
            (a, c)
        }).collect::<Vec<_>>()
    });
    Ok(out)
}

fn seg_dist(a: (f64, f64), b: (f64, f64), c: (f64, f64), d: (f64, f64)) -> f64 {
    fn pt_seg(p: (f64, f64), q: (f64, f64), r: (f64, f64)) -> f64 {
        let (dx, dy) = (r.0 - q.0, r.1 - q.1);
        let l2 = dx * dx + dy * dy;
        let t = if l2 == 0. { 0. } else { (((p.0 - q.0) * dx + (p.1 - q.1) * dy) / l2).clamp(0., 1.) };
        ((p.0 - q.0 - t * dx).powi(2) + (p.1 - q.1 - t * dy).powi(2)).sqrt()
    }
    fn orient(p: (f64, f64), q: (f64, f64), r: (f64, f64)) -> i32 {
        let v = (q.0 - p.0) * (r.1 - p.1) - (q.1 - p.1) * (r.0 - p.0);
        if v.abs() < 1e-12 { 0 } else if v > 0. { 1 } else { -1 }
    }
    if orient(a, b, c) * orient(a, b, d) < 0 && orient(c, d, a) * orient(c, d, b) < 0 {
        return 0.;
    }
    pt_seg(a, c, d).min(pt_seg(b, c, d)).min(pt_seg(c, a, b)).min(pt_seg(d, a, b))
}

/// Crowding of glyph i followed by glyph j: glyph j shifted right by widths[i] + let_gap; per pair of polylines
/// (one from each, i's within `gap` of its right edge widths[i], j's within `gap` of its left edge)
/// max(0, gap - d) / gap. glyphs: per glyph a list of polylines [(x, y), ...] already scaled to letter heights
/// (each at its own width). Rows only for `rows` (others stay 0). Same as code_assign._crowd.
#[pyfunction]
pub fn crowd_matrix<'py>(py: Python<'py>, glyphs: Vec<Vec<Vec<(f64, f64)>>>, rows: Vec<usize>, widths: Vec<f64>,
                         let_gap: f64, gap: f64) -> Bound<'py, PyArray2<f64>> {
    let n = glyphs.len();
    let out: Vec<Vec<f64>> = py.allow_threads(|| {
        let use_set: Vec<bool> = { let mut v = vec![false; n]; for &r in &rows { v[r] = true; } v };
        (0..n).into_par_iter().map(|i| {
            let mut row = vec![0.; n];
            if !use_set[i] {
                return row;
            }
            let (right, dx) = (widths[i], widths[i] + let_gap);
            for j in 0..n {
                if !use_set[j] {
                    continue;
                }
                let mut s = 0.;
                for p in &glyphs[i] {
                    if p.iter().map(|q| q.0).fold(f64::MIN, f64::max) < right - gap {
                        continue;
                    }
                    for q in &glyphs[j] {
                        if q.iter().map(|r| r.0).fold(f64::MAX, f64::min) > gap {
                            continue;
                        }
                        let mut d = f64::MAX;
                        for a in p.windows(2) {
                            for b in q.windows(2) {
                                d = d.min(seg_dist(a[0], a[1], (b[0].0 + dx, b[0].1), (b[1].0 + dx, b[1].1)));
                            }
                        }
                        s += (gap - d).max(0.) / gap;
                    }
                }
                row[j] = s;
            }
            row
        }).collect()
    });
    PyArray2::from_vec2(py, &out).expect("rectangular")
}
