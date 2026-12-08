//! Hot loops of print_script/saccade_info.py and crowd_fast.py (the Python versions stay the reference
//! and the fallback).
//!
//! info_tables: per noise level, the reader's confusion from precomputed descriptor distances
//! (saccade_info.reader_conf), the misread conversion (confusion_to_p: chance at saturation) and the
//! mutual information per glyph under the text prior (reader_tables) in one pass, rows in parallel;
//! never holds more than one n x n matrix.
//!
//! crowd_context: the sparse flanker table of crowd_fast.context (own-line Bouma pairs per fixation,
//! neighbouring-line weight). The neighbouring-line phase is a golden-ratio sequence per target row
//! instead of numpy random draws (deterministic; same distribution).
use numpy::{PyArray1, PyReadonlyArray3, PyUntypedArrayMethods};
use pyo3::prelude::*;
use rayon::prelude::*;

fn erfc(x: f64) -> f64 {
    // same Cody approximation as reader.rs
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

fn ndtr(x: f64) -> f64 {
    0.5 * erfc(-x / std::f64::consts::SQRT_2)
}

/// d: (6, n, n) float32 distances (C order); returns (info, pc), each len(noises) x n, row-major f32.
#[pyfunction]
#[pyo3(signature = (d, cx, tw, noises, prior))]
pub fn info_tables<'py>(py: Python<'py>, d: PyReadonlyArray3<'py, f32>, cx: Vec<f64>, tw: Vec<f64>,
                        noises: Vec<f64>, prior: Vec<f64>)
    -> PyResult<(Bound<'py, PyArray1<f32>>, Bound<'py, PyArray1<f32>>)> {
    let sh = d.shape().to_vec();
    let n = cx.len();
    if sh.len() != 3 || sh[0] != 6 || sh[1] != n || sh[2] != n || tw.len() != 6 || prior.len() != n {
        return Err(pyo3::exceptions::PyValueError::new_err("info_tables: d (6, n, n), cx/prior n, tw 6"));
    }
    let dv = d.as_slice()?.to_vec();
    let psum: f64 = prior.iter().sum();
    let q0: Vec<f64> = prior.iter().map(|p| p / psum).collect();
    let c = 0.5 * tw.iter().sum::<f64>();
    let (info, pc) = py.allow_threads(|| {
        let mut info = vec![0f32; noises.len() * n];
        let mut pc = vec![0f32; noises.len() * n];
        for (b, &noise) in noises.iter().enumerate() {
            // rows of P(j | i)
            let rows: Vec<Vec<f32>> = (0..n)
                .into_par_iter()
                .map(|i| {
                    let mut m = vec![0f64; n];
                    for (t, &w) in tw.iter().enumerate() {
                        if w == 0.0 {
                            continue;
                        }
                        let base = t * n * n + i * n;
                        for j in 0..n {
                            let nz = (2.0 * noise * ((cx[i] + cx[j]) / 2.0).sqrt()) as f32;
                            m[j] += w * ndtr(-(dv[base + j] / nz) as f64);
                        }
                    }
                    m[i] = 0.0;
                    let s: f64 = m.iter().sum();
                    let sat = (s / (c * ((n.max(2) - 1) as f64))).clamp(0.0, 1.0);
                    let self_w = 1.0 + (c - 1.0) * sat;
                    let den = self_w + s;
                    let mut p: Vec<f32> = m.iter().map(|v| (v / den) as f32).collect();
                    p[i] = (self_w / den) as f32;
                    p
                })
                .collect();
            let q: Vec<f64> = (0..n)
                .into_par_iter()
                .map(|j| (0..n).map(|i| q0[i] * rows[i][j] as f64).sum())
                .collect();
            let inf: Vec<f64> = rows
                .par_iter()
                .map(|r| r.iter().zip(q.iter()).filter(|(p, _)| **p > 0.0)
                    .map(|(p, qq)| *p as f64 * (*p as f64 / qq).log2()).sum())
                .collect();
            for i in 0..n {
                info[b * n + i] = inf[i] as f32;
                pc[b * n + i] = rows[i][i];
            }
        }
        (info, pc)
    });
    Ok((PyArray1::from_vec(py, info), PyArray1::from_vec(py, pc)))
}

/// Flanker table of crowd_fast.context. consts = [deg_per_px, ext_deg, b_rad, b_tan, s_fov, edge_p,
/// pitch_px]; words = (first glyph, last glyph) of each fixated word. Returns tok, phi, wline, pr, pf, pw.
#[pyfunction]
#[pyo3(signature = (x, wd, words, consts, flank_k, flank_lines))]
pub fn crowd_context<'py>(py: Python<'py>, x: Vec<f64>, wd: Vec<f64>, words: Vec<(usize, usize)>, consts: Vec<f64>,
                          flank_k: usize, flank_lines: usize)
    -> PyResult<(Bound<'py, PyArray1<i32>>, Bound<'py, PyArray1<f32>>, Bound<'py, PyArray1<f32>>,
                 Bound<'py, PyArray1<i32>>, Bound<'py, PyArray1<i32>>, Bound<'py, PyArray1<f32>>)> {
    if consts.len() != 7 {
        return Err(pyo3::exceptions::PyValueError::new_err("crowd_context: 7 constants"));
    }
    let (dpp, ext, b_rad, b_tan, s_fov, ep, pitch) =
        (consts[0], consts[1], consts[2], consts[3], consts[4], consts[5], consts[6]);
    let n = x.len();
    let adv = if n > 1 { (x[n - 1] - x[0]) / (n - 1) as f64 } else { 1.0 };
    let edge = |d: f64, s: f64| 1.0 / (1.0 + (d / s).powf(ep));
    let crit = |phi: f64| (((b_rad * phi).powi(2) + s_fov * s_fov).sqrt(), ((b_tan * phi).powi(2) + s_fov * s_fov).sqrt());
    let lower = |v: f64| x.partition_point(|&a| a < v);
    // per word: its target range (rows are laid out word after word)
    let ranges: Vec<(usize, usize, f64)> = words.iter().map(|&(a, b)| {
        let xf = (x[a] - wd[a] / 2.0 + x[b] + wd[b] / 2.0) / 2.0;
        (lower(xf - ext / dpp), lower(xf + ext / dpp), xf)
    }).collect();
    let mut offs = vec![0usize; ranges.len() + 1];
    for (k, r) in ranges.iter().enumerate() {
        offs[k + 1] = offs[k] + (r.1 - r.0);
    }
    type Out = (Vec<i32>, Vec<f32>, Vec<f32>, Vec<i32>, Vec<i32>, Vec<f32>);
    let parts: Vec<Out> = py.allow_threads(|| ranges.par_iter().enumerate().map(|(k, &(lo, hi, xf))| {
        let (mut tok, mut phis, mut wl, mut pr, mut pf, mut pw) = (vec![], vec![], vec![], vec![], vec![], vec![]);
        let reach_max = (lo..hi).map(|i| 2.0 * crit((x[i] - xf).abs() * dpp).0 / dpp).fold(0.0, f64::max);
        let o_max = (1..=flank_k).take_while(|&o| !(o as f64 * adv > reach_max)).last().unwrap_or(0);
        for (r, i) in (lo..hi).enumerate() {
            let row = (offs[k] + r) as i32;
            let phi = (x[i] - xf).abs() * dpp;
            let (sr, st) = crit(phi);
            for o in 1..=o_max {
                for sgn in [-1i64, 1] {
                    let j = i as i64 + sgn * o as i64;
                    if j < 0 || j >= n as i64 {
                        continue;
                    }
                    let w = edge((x[j as usize] - x[i]).abs() * dpp, sr);
                    if w > 1e-4 {
                        pr.push(row);
                        pf.push(j as i32);
                        pw.push(w as f32);
                    }
                }
            }
            let phase = ((offs[k] + r) as f64 * 0.6180339887498949).fract() - 0.5;
            let mut s = 0.0;
            for l in 1..=flank_lines {
                let dy = l as f64 * pitch * dpp;
                for jx in -(flank_k as i64)..=(flank_k as i64) {
                    let dx = (jx as f64 + phase) * adv * dpp;
                    let d = dx.hypot(dy);
                    let s_dir = 1.0 / ((dx / d / sr).powi(2) + (dy / d / st).powi(2)).sqrt();
                    s += edge(d, s_dir);
                }
            }
            tok.push(i as i32);
            phis.push(phi as f32);
            wl.push((2.0 * s) as f32);
        }
        (tok, phis, wl, pr, pf, pw)
    }).collect());
    let mut o: Out = (vec![], vec![], vec![], vec![], vec![], vec![]);
    for p in parts {
        o.0.extend(p.0); o.1.extend(p.1); o.2.extend(p.2); o.3.extend(p.3); o.4.extend(p.4); o.5.extend(p.5);
    }
    Ok((PyArray1::from_vec(py, o.0), PyArray1::from_vec(py, o.1), PyArray1::from_vec(py, o.2),
        PyArray1::from_vec(py, o.3), PyArray1::from_vec(py, o.4), PyArray1::from_vec(py, o.5)))
}
