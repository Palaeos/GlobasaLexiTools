//! Ink contacts between letters two apart for the kinematic sign pool (shorthand_kin_tables.py is the reference,
//! numpy, and the fallback). Each sign is a polyline of n points drawn from the origin; in a word the next sign
//! starts where the last ended, so for letters a, b, c the third sign is translated by end(a) + end(b). The first
//! and third sign are in contact when any two sample points are closer than `eps`. Output tri[a][b][c] = 1 if so.
//! A pair of points does not count when both lie within `junction` of the same joint (a|b or b|c): that is how
//! letters connect (a closed sign such as a hairpin or circle brings the joints together). Samples are spaced well
//! below eps, so point distances stand in for segment distances. Bounding boxes cull most triples; a hit stops the
//! pair test early.
use numpy::{PyArray3, PyReadonlyArray3, PyUntypedArrayMethods};
use pyo3::prelude::*;
use rayon::prelude::*;

#[pyfunction]
#[pyo3(signature = (paths, eps, junction, threads=2))]
pub fn triple_touch<'py>(py: Python<'py>, paths: PyReadonlyArray3<'py, f64>, eps: f64, junction: f64, threads: usize)
    -> PyResult<Bound<'py, PyArray3<u8>>> {
    let sh = paths.shape();
    let (n, m) = (sh[0], sh[1]);
    if sh[2] != 2 {
        return Err(pyo3::exceptions::PyValueError::new_err("paths must be N x n x 2"));
    }
    let p: Vec<f64> = paths.as_array().iter().cloned().collect();
    let pt = |s: usize, i: usize| (p[(s * m + i) * 2], p[(s * m + i) * 2 + 1]);
    let end: Vec<(f64, f64)> = (0..n).map(|s| pt(s, m - 1)).collect();
    let mut bb = vec![[f64::MAX, f64::MAX, f64::MIN, f64::MIN]; n];
    for s in 0..n {
        for i in 0..m {
            let (x, y) = pt(s, i);
            bb[s] = [bb[s][0].min(x), bb[s][1].min(y), bb[s][2].max(x), bb[s][3].max(y)];
        }
    }
    let e2 = eps * eps;
    let r2 = junction * junction;
    let pool = rayon::ThreadPoolBuilder::new().num_threads(threads.max(1)).build()
        .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))?;
    let rows: Vec<Vec<u8>> = py.allow_threads(|| {
        pool.install(|| {
            (0..n).into_par_iter().map(|a| {
                let mut out = vec![0u8; n * n];
                for b in 0..n {
                    let ox = end[a].0 + end[b].0;
                    let oy = end[a].1 + end[b].1;
                    for c in 0..n {
                        let (ox, oy) = (ox, oy);
                        if bb[c][0] + ox > bb[a][2] + eps || bb[c][2] + ox < bb[a][0] - eps
                            || bb[c][1] + oy > bb[a][3] + eps || bb[c][3] + oy < bb[a][1] - eps {
                            continue;
                        }
                        'pairs: for i in 0..m {
                            let (ax, ay) = pt(a, i);
                            let a1 = (ax - end[a].0).powi(2) + (ay - end[a].1).powi(2) < r2;
                            let a2 = (ax - ox).powi(2) + (ay - oy).powi(2) < r2;
                            for j in 0..m {
                                let (cx, cy) = pt(c, j);
                                let (qx, qy) = (cx + ox, cy + oy);
                                let (dx, dy) = (ax - qx, ay - qy);
                                if dx * dx + dy * dy < e2 {
                                    let c1 = (qx - end[a].0).powi(2) + (qy - end[a].1).powi(2) < r2;
                                    let c2 = (cx).powi(2) + (cy).powi(2) < r2;
                                    if (a1 && c1) || (a2 && c2) {
                                        continue;
                                    }
                                    out[b * n + c] = 1;
                                    break 'pairs;
                                }
                            }
                        }
                    }
                }
                out
            }).collect()
        })
    });
    let mut flat = Vec::with_capacity(n * n * n);
    for r in rows {
        flat.extend(r);
    }
    let arr = numpy::ndarray::Array3::from_shape_vec((n, n, n), flat)
        .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?;
    Ok(PyArray3::from_owned_array(py, arr))
}
