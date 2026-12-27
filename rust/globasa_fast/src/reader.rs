//! The human letter-identification reader of print_script/human_reader.py (the reference and the
//! fallback): located features (lines by orientation, curves by opening side, terminations,
//! intersections) splatted on a pixel grid, and the confusion of every glyph pair over the reader's
//! transforms with complexity-scaled noise. Mirrors struct_desc / conf_canvas step by step
//! (resampling, smoothing, end and crossing tests, banker's rounding of the orientation bins, merge
//! order); results agree with Python to float rounding (checked by human_reader.check_fast()).
use numpy::PyArray1;
use pyo3::prelude::*;
use rayon::prelude::*;
use std::f64::consts::PI;

type Pt = (f64, f64);
type Glyph = Vec<Vec<Pt>>;

/// Reader parameters, in this order from Python: feature weights (lines, curves, terminations,
/// intersections), CURVE_TURN, GRID_SIGMA, GRID_PITCH, GRID_PX.
struct Params {
    fw: [f64; 4],
    curve_turn: f64,
    sigma: f64,
    pitch: f64,
    grid_px: f64,
    y_frac: f64,
}

impl Params {
    fn from(v: &[f64]) -> PyResult<Self> {
        if v.len() != 8 && v.len() != 9 {
            return Err(pyo3::exceptions::PyValueError::new_err("reader params: 8 or 9 values expected"));
        }
        // 9th (optional): letter height / glyph box height; the box's y is rescaled to letter heights first, so the
        // reader's thresholds (ends .08, crossings .04, merge .12, resampling .05) do not shrink with blank zones
        Ok(Params { fw: [v[0], v[1], v[2], v[3]], curve_turn: v[4], sigma: v[5], pitch: v[6], grid_px: v[7],
                    y_frac: if v.len() == 9 { v[8] } else { 1.0 } })
    }
}

fn pymod(a: f64, m: f64) -> f64 {
    // Python / numpy floor modulo (result has the sign of m)
    let r = a % m;
    if r != 0.0 && (r < 0.0) != (m < 0.0) { r + m } else { r }
}

fn interp(x: f64, xp: &[f64], fp: &[f64]) -> f64 {
    // numpy.interp for increasing xp (ties: the last xp[j] <= x)
    let n = xp.len();
    if x <= xp[0] {
        return fp[0];
    }
    if x >= xp[n - 1] {
        return fp[n - 1];
    }
    let mut j = match xp.partition_point(|&v| v <= x) { 0 => 0, k => k - 1 };
    if j >= n - 1 {
        j = n - 2;
    }
    let dx = xp[j + 1] - xp[j];
    if dx == 0.0 {
        return fp[j];
    }
    fp[j] + (x - xp[j]) * (fp[j + 1] - fp[j]) / dx
}

fn resample(l: &[Pt], step: f64) -> Vec<Pt> {
    if l.len() == 1 {
        return l.to_vec();
    }
    let mut sc = vec![0.0];
    for w in l.windows(2) {
        let d = ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt();
        sc.push(sc.last().unwrap() + d);
    }
    let tot = *sc.last().unwrap();
    if tot < 1e-9 {
        return vec![l[0]];
    }
    let n = 2usize.max((tot / step) as usize + 1);
    let xs: Vec<f64> = l.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = l.iter().map(|p| p.1).collect();
    let mut p: Vec<Pt> = (0..n)
        .map(|i| {
            let u = if n == 1 { 0.0 } else { tot * i as f64 / (n - 1) as f64 };
            (interp(u, &sc, &xs), interp(u, &sc, &ys))
        })
        .collect();
    if p.len() > 4 {
        let q = p.clone();
        for i in 1..q.len() - 1 {
            p[i] = ((q[i - 1].0 + 2.0 * q[i].0 + q[i + 1].0) / 4.0, (q[i - 1].1 + 2.0 * q[i].1 + q[i + 1].1) / 4.0);
        }
    }
    p
}

/// Nodes every `pitch` px, anchored on the canvas centre and reaching 3 sigma past every edge: ink near the box edge
/// keeps its full weight and a blank zone changes nothing (human_reader._grid).
fn grid(gw: f64, gh: f64, pitch: f64, sigma: f64) -> Vec<Pt> {
    let kx = ((gw / 2.0 + 3.0 * sigma) / pitch).floor() as i64;
    let ky = ((gh / 2.0 + 3.0 * sigma) / pitch).floor() as i64;
    let mut g = Vec::with_capacity(((2 * kx + 1) * (2 * ky + 1)) as usize);
    for iy in -ky..=ky {
        for ix in -kx..=kx {
            g.push((gw / 2.0 + ix as f64 * pitch, gh / 2.0 + iy as f64 * pitch));
        }
    }
    g
}

fn dist(a: Pt, b: Pt) -> f64 {
    ((a.0 - b.0).powi(2) + (a.1 - b.1).powi(2)).sqrt()
}

fn merge(pts: &[Pt]) -> Vec<Pt> {
    let mut out: Vec<Pt> = Vec::new();
    for &q in pts {
        if out.iter().all(|&r| (q.0 - r.0).hypot(q.1 - r.1) > 0.12) {
            out.push(q);
        }
    }
    out
}

fn splat(out: &mut [f32], pts: &[Pt], wts: Option<&[f64]>, g: &[Pt], sigma: f64, mult: f64, w: f64, h: f64) {
    if pts.is_empty() {
        return;
    }
    // the Gaussian is separable and the grid is a row-major lattice: nx + ny exps per point instead of nx * ny
    let s2 = 2.0 * sigma * sigma;
    let nx = g.iter().take_while(|p| p.1 == g[0].1).count();
    let ny = g.len() / nx;
    let mut acc = vec![0.0f64; g.len()];
    let mut ex = vec![0.0f64; nx];
    for (i, &p) in pts.iter().enumerate() {
        let (x, y) = (p.0 * w, p.1 * h);
        let wt = wts.map_or(1.0, |v| v[i]);
        for (e, n) in ex.iter_mut().zip(&g[..nx]) {
            *e = (-(x - n.0).powi(2) / s2).exp();
        }
        for iy in 0..ny {
            let ey = wt * (-(y - g[iy * nx].1).powi(2) / s2).exp();
            for (a, e) in acc[iy * nx..(iy + 1) * nx].iter_mut().zip(&ex) {
                *a += ey * e;
            }
        }
    }
    for (o, a) in out.iter_mut().zip(&acc) {
        *o = (mult * a) as f32;
    }
}

/// struct_desc(lines, w, h, gw, gh) of human_reader.py
fn desc(lines: &Glyph, w: f64, h: f64, gw: f64, gh: f64, pr: &Params) -> Vec<f32> {
    let g = grid(gw, gh, pr.pitch, pr.sigma);
    let yf = pr.y_frac;
    let h = h * yf;                                    // letter height px; y in letter heights below
    let scaled: Glyph = if yf != 1.0 {
        lines.iter().map(|l| l.iter().map(|&(x, y)| (x, y / yf)).collect()).collect()
    } else {
        lines.clone()
    };
    let ls: Vec<Vec<Pt>> = scaled.iter().filter(|l| !l.is_empty()).map(|l| resample(l, 0.05)).collect();
    let mut ends: Vec<Pt> = Vec::new();
    let mut inter: Vec<Pt> = Vec::new();
    let mut line_pts: [Vec<Pt>; 4] = Default::default();
    let mut line_w: [Vec<f64>; 4] = Default::default();
    let mut curve_pts: [Vec<Pt>; 4] = Default::default();
    let mut curve_w: [Vec<f64>; 4] = Default::default();
    let many = ls.len() > 1;
    for (i, p) in ls.iter().enumerate() {
        let others: Vec<Pt> = ls.iter().enumerate().filter(|(j, _)| *j != i).flat_map(|(_, q)| q.iter().copied()).collect();
        if p.len() == 1 {
            ends.push(p[0]);
            continue;
        }
        for k_end in 0..2 {
            let e = if k_end == 0 { p[0] } else { p[p.len() - 1] };
            let mut dmin = f64::INFINITY;
            for &q in &others {
                dmin = dmin.min(dist(q, e));
            }
            if p.len() > 8 {
                let own: &[Pt] = if k_end == 0 { &p[4..] } else { &p[..p.len() - 4] };
                for &q in own {
                    dmin = dmin.min(dist(q, e));
                }
            }
            if !dmin.is_finite() {
                dmin = 9.0;
            }
            if dmin > 0.08 { ends.push(e) } else { inter.push(e) }
        }
        if many {
            for &pa in p.iter() {
                for &q in &others {
                    if dist(pa, q) < 0.04 {
                        inter.push(pa);
                    }
                }
            }
        }
        let nseg = p.len() - 1;
        let mut th = Vec::with_capacity(nseg);
        let mut ln = Vec::with_capacity(nseg);
        for k in 0..nseg {
            let (vx, vy) = (p[k + 1].0 - p[k].0, p[k + 1].1 - p[k].1);
            ln.push(((vx * w).powi(2) + (vy * h).powi(2)).sqrt());
            th.push(vy.atan2(vx));
        }
        let mut turn = vec![0.0f64; nseg];
        if nseg > 1 {
            for k in 0..nseg - 1 {
                let t = pymod(th[k + 1] - th[k] + PI, 2.0 * PI) - PI;
                turn[k + 1] += t / 2.0;
                turn[k] += t / 2.0;
            }
        }
        if nseg >= 3 {
            for k in 1..nseg - 2 {
                let t2 = (pymod(th[k + 1] - th[k - 1] + PI, 2.0 * PI) - PI).abs();
                if t2 > 50f64.to_radians() {
                    inter.push(p[k + 1]);
                }
            }
        }
        for k in 0..nseg {
            let mid = ((p[k + 1].0 + p[k].0) / 2.0, (p[k + 1].1 + p[k].1) / 2.0);
            if turn[k].abs() < pr.curve_turn {
                let b = (pymod(th[k], PI) / (PI / 4.0)).round_ties_even() as i64;
                let b = b.rem_euclid(4) as usize;
                line_pts[b].push(mid);
                line_w[b].push(ln[k] / 4.0);
            } else {
                let sgn = if turn[k] > 0.0 { 1.0 } else if turn[k] < 0.0 { -1.0 } else { 0.0 };
                let n = th[k] + sgn * PI / 2.0;
                let b = (pymod(n, 2.0 * PI) / (PI / 2.0)).round_ties_even() as i64;
                let b = b.rem_euclid(4) as usize;
                curve_pts[b].push(mid);
                curve_w[b].push(ln[k] / 4.0);
            }
        }
    }
    let ng = g.len();
    let mut out = vec![0f32; ng * 10];
    let scale = pr.pitch / pr.grid_px;
    for b in 0..4 {
        splat(&mut out[b * ng..(b + 1) * ng], &line_pts[b], Some(&line_w[b]), &g, pr.sigma, pr.fw[0] * scale, w, h);
        splat(&mut out[(4 + b) * ng..(5 + b) * ng], &curve_pts[b], Some(&curve_w[b]), &g, pr.sigma, pr.fw[1] * scale, w, h);
    }
    splat(&mut out[8 * ng..9 * ng], &merge(&ends), None, &g, pr.sigma, pr.fw[2] * scale, w, h);
    splat(&mut out[9 * ng..10 * ng], &merge(&inter), None, &g, pr.sigma, pr.fw[3] * scale, w, h);
    // Python multiplies by GRID_PITCH / GRID_PX after summing in float64, then casts to float32
    out
}

/// The reader's transforms (human_reader.line_transforms order): as is, turned 180, quarter turns,
/// mirrored left-right, mirrored top-bottom. Quarter turns act on the letter box (yf = letter height / box height,
/// centred), not on the canvas: a blank zone must not change how a turned letter looks (yf = 1: the unit box).
fn transform(g: &Glyph, t: usize, yf: f64) -> Glyph {
    g.iter()
        .map(|l| {
            l.iter()
                .map(|&(x, y)| match t {
                    0 => (x, y),
                    1 => (1.0 - x, 1.0 - y),
                    2 => (0.5 - (y - 0.5) / yf, 0.5 + (x - 0.5) * yf),
                    3 => (0.5 + (y - 0.5) / yf, 0.5 + (0.5 - x) * yf),
                    4 => (1.0 - x, y),
                    _ => (x, 1.0 - y),
                })
                .collect()
        })
        .collect()
}

fn erfc(x: f64) -> f64 {
    // W. J. Cody's rational approximations (as in many libm erfc), relative error < 1e-13 here
    // via the complementary series split at 0.5 / 4.0
    let ax = x.abs();
    let r = if ax < 0.5 {
        let t = x * x;
        let p = [3.209377589138469472562e3, 3.774852376853020208137e2, 1.138641541510501556495e2,
                 3.161123743870565596947e0, 1.857777061846031526730e-1];
        let q = [2.844236833439170622273e3, 1.282616526077372275645e3, 2.440246379344441733056e2,
                 2.360129095234412093499e1, 1.0];
        let num = (((p[4] * t + p[3]) * t + p[2]) * t + p[1]) * t + p[0];
        let den = (((q[4] * t + q[3]) * t + q[2]) * t + q[1]) * t + q[0];
        return 1.0 - x * num / den;
    } else if ax < 4.0 {
        let p = [1.23033935479799725272e3, 2.05107837782607146532e3, 1.71204761263407058314e3,
                 8.81952221241769090411e2, 2.98635138197400131132e2, 6.61191906371416294775e1,
                 8.88314979438837594118e0, 5.64188496988670089180e-1, 2.15311535474403846343e-8];
        let q = [1.23033935480374942043e3, 3.43936767414372163696e3, 4.36261909014324715820e3,
                 3.29079923573345962678e3, 1.62138957456669018874e3, 5.37181101862009857509e2,
                 1.17693950891312499305e2, 1.57449261107098347253e1, 1.0];
        let mut num = p[8];
        let mut den = q[8];
        for i in (0..8).rev() {
            num = num * ax + p[i];
            den = den * ax + q[i];
        }
        (-ax * ax).exp() * num / den
    } else {
        let p = [-6.58749161529837803157e-4, -1.60837851487422766278e-2, -1.25781726111229246204e-1,
                 -3.60344899949804439429e-1, -3.05326634961232344035e-1, -1.63153871373020978498e-2];
        let q = [2.33520497626869185443e-3, 6.05183413124413191178e-2, 5.27905102951428412248e-1,
                 1.87295284992346725209e0, 2.56852019228982242072e0, 1.0];
        let z = 1.0 / (ax * ax);
        let mut num = p[5];
        let mut den = q[5];
        for i in (0..5).rev() {
            num = num * z + p[i];
            den = den * z + q[i];
        }
        let rr = z * num / den;
        (-ax * ax).exp() / ax * (0.564189583547756286948 + rr)
    };
    if x < 0.0 { 2.0 - r } else { r }
}

fn norm_cdf(x: f64) -> f64 {
    0.5 * erfc(-x / std::f64::consts::SQRT_2)
}

#[pyfunction]
#[pyo3(signature = (lines, w, h, gw, gh, params))]
pub fn reader_desc<'py>(py: Python<'py>, lines: Glyph, w: f64, h: f64, gw: f64, gh: f64, params: Vec<f64>)
    -> PyResult<Bound<'py, PyArray1<f32>>> {
    let pr = Params::from(&params)?;
    Ok(PyArray1::from_vec(py, desc(&lines, w, h, gw, gh, &pr)))
}

/// Descriptors of all glyphs under the first n_t reader transforms, in parallel: flat (n_t, n, d) float32
/// (t-major), and d. Same values as reader_desc(transform_t(glyph)) one by one (saccade_info.reader_dists).
#[pyfunction]
#[pyo3(signature = (glyphs, sizes, gw, gh, params, n_t))]
pub fn reader_descs<'py>(py: Python<'py>, glyphs: Vec<Glyph>, sizes: Vec<(f64, f64)>, gw: f64, gh: f64,
                         params: Vec<f64>, n_t: usize) -> PyResult<(Bound<'py, PyArray1<f32>>, usize)> {
    let pr = Params::from(&params)?;
    let n = glyphs.len();
    if sizes.len() != n || n_t == 0 || n_t > 6 {
        return Err(pyo3::exceptions::PyValueError::new_err("reader_descs: one size per glyph, 1..6 transforms"));
    }
    let rows: Vec<Vec<f32>> = py.allow_threads(|| {
        (0..n_t * n)
            .into_par_iter()
            .map(|k| {
                let (t, i) = (k / n, k % n);
                let g = if t == 0 { glyphs[i].clone() } else { transform(&glyphs[i], t, pr.y_frac) };
                desc(&g, sizes[i].0, sizes[i].1, gw, gh, &pr)
            })
            .collect()
    });
    let d = rows.first().map_or(0, |r| r.len());
    let mut flat = Vec::with_capacity(n_t * n * d);
    for r in rows {
        flat.extend(r);
    }
    Ok((PyArray1::from_vec(py, flat), d))
}

/// M[i, j] = sum_t tw[t] Phi(-|S_i - D_t(j)| / (2 noise sqrt((cx_i + cx_j) / 2))), S_i = glyph i upright,
/// D_t(j) = glyph j under transform t, each glyph in its own w x h zone on a common gw x gh canvas.
/// Not symmetrised (as conf_canvas before its (M + M.T) / 2). Row-major n x n, float64.
#[pyfunction]
#[pyo3(signature = (glyphs, sizes, gw, gh, cx, tw, noise, params))]
pub fn reader_conf<'py>(py: Python<'py>, glyphs: Vec<Glyph>, sizes: Vec<(f64, f64)>, gw: f64, gh: f64,
                        cx: Vec<f64>, tw: Vec<f64>, noise: f64, params: Vec<f64>)
    -> PyResult<Bound<'py, PyArray1<f64>>> {
    let pr = Params::from(&params)?;
    let n = glyphs.len();
    if sizes.len() != n || cx.len() != n || tw.len() != 6 {
        return Err(pyo3::exceptions::PyValueError::new_err("reader_conf: sizes/cx per glyph, 6 transform weights"));
    }
    let m = py.allow_threads(|| {
        let s: Vec<Vec<f32>> = (0..n).into_par_iter().map(|i| desc(&glyphs[i], sizes[i].0, sizes[i].1, gw, gh, &pr)).collect();
        let cols: Vec<Vec<f64>> = (0..n)
            .into_par_iter()
            .map(|j| {
                let mut col = vec![0.0f64; n];
                for t in 0..6 {
                    if tw[t] == 0.0 {
                        continue;
                    }
                    let d = if t == 0 { s[j].clone() } else { desc(&transform(&glyphs[j], t, pr.y_frac), sizes[j].0, sizes[j].1, gw, gh, &pr) };
                    for i in 0..n {
                        let mut acc = 0.0f32;
                        for (a, b) in s[i].iter().zip(d.iter()) {
                            let e = a - b;
                            acc += e * e;
                        }
                        let nz = noise * ((cx[i] + cx[j]) / 2.0).sqrt();
                        col[i] += tw[t] * norm_cdf(-(acc.sqrt() as f64) / (2.0 * nz));
                    }
                }
                col
            })
            .collect();
        let mut m = vec![0.0f64; n * n];
        for j in 0..n {
            for i in 0..n {
                m[i * n + j] = cols[j][i];
            }
        }
        m
    });
    Ok(PyArray1::from_vec(py, m))
}
