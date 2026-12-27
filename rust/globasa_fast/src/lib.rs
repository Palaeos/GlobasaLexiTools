//! globasa_fast: optional Rust versions of GlobasaLexiTools' hot loops.
//!
//! Each routine mirrors a Python original that stays in the repo as the reference and the
//! fallback (fast_ext.py prints "(fallback: ...)" when this extension is not built). The
//! linguistic tables are built in Python and handed over once, so no rule is duplicated here.
use pyo3::prelude::*;

mod align;
mod code_search;
mod crowd;
mod gestalt;
mod kin_contacts;
mod mst;
mod pair_search;
mod ratreader;
mod reader;
mod script_search;

#[pymodule]
fn globasa_fast(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<align::Aligner>()?;
    m.add_function(wrap_pyfunction!(gestalt::ratio, m)?)?;
    m.add_function(wrap_pyfunction!(gestalt::quick_ratio, m)?)?;
    m.add_function(wrap_pyfunction!(gestalt::real_quick_ratio, m)?)?;
    m.add_function(wrap_pyfunction!(gestalt::matching_blocks, m)?)?;
    m.add_function(wrap_pyfunction!(gestalt::best_matches, m)?)?;
    m.add_function(wrap_pyfunction!(mst::chuliu_edmonds_one_root, m)?)?;
    m.add_function(wrap_pyfunction!(script_search::anneal_slot, m)?)?;
    m.add_function(wrap_pyfunction!(script_search::slot_cost, m)?)?;
    m.add_function(wrap_pyfunction!(reader::reader_desc, m)?)?;
    m.add_function(wrap_pyfunction!(reader::reader_conf, m)?)?;
    m.add_function(wrap_pyfunction!(reader::reader_descs, m)?)?;
    m.add_function(wrap_pyfunction!(ratreader::rr_passages, m)?)?;
    m.add_function(wrap_pyfunction!(code_search::code_local_search, m)?)?;
    m.add_function(wrap_pyfunction!(code_search::crowd_matrix, m)?)?;
    m.add_function(wrap_pyfunction!(crowd::info_tables, m)?)?;
    m.add_function(wrap_pyfunction!(crowd::crowd_context, m)?)?;
    m.add_class::<pair_search::PairProblem>()?;
    m.add_function(wrap_pyfunction!(kin_contacts::triple_touch, m)?)?;
    Ok(())
}
