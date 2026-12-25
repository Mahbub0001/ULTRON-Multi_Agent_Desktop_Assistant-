use pyo3::prelude::*;

pub mod avatar;
pub mod echo;

#[pymodule]
fn ultron_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(echo::band_energies, m)?)?;
    m.add_function(wrap_pyfunction!(echo::best_echo_residual, m)?)?;
    m.add_function(wrap_pyfunction!(echo::percentile, m)?)?;
    m.add_function(wrap_pyfunction!(avatar::pose_and_project, m)?)?;
    m.add_function(wrap_pyfunction!(avatar::surface_triangles, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
