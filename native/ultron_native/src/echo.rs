use pyo3::prelude::*;
use std::f64::consts::PI;

const BAND_EDGES: [f64; 9] = [
    200.0, 400.0, 700.0, 1100.0, 1700.0, 2600.0, 3800.0, 5200.0, 7000.0,
];
const NUM_BANDS: usize = 8;

/// Iterative in-place radix-2 Cooley-Tukey FFT.
/// `re` and `im` must have the same power-of-two length.
fn fft_in_place(re: &mut [f64], im: &mut [f64]) {
    let n = re.len();
    debug_assert!(n.is_power_of_two() && im.len() == n);

    // Bit-reversal permutation
    let mut j = 0usize;
    for i in 1..n {
        let mut bit = n >> 1;
        while j & bit != 0 {
            j ^= bit;
            bit >>= 1;
        }
        j ^= bit;
        if i < j {
            re.swap(i, j);
            im.swap(i, j);
        }
    }

    // Butterfly stages
    let mut len = 2usize;
    while len <= n {
        let half = len >> 1;
        let angle = -2.0 * PI / (len as f64);
        let wlen_re = angle.cos();
        let wlen_im = angle.sin();
        let mut start = 0usize;
        while start < n {
            let mut w_re = 1.0_f64;
            let mut w_im = 0.0_f64;
            for k in 0..half {
                let u_idx = start + k;
                let v_idx = u_idx + half;
                let vr = re[v_idx] * w_re - im[v_idx] * w_im;
                let vi = re[v_idx] * w_im + im[v_idx] * w_re;
                re[v_idx] = re[u_idx] - vr;
                im[v_idx] = im[u_idx] - vi;
                re[u_idx] += vr;
                im[u_idx] += vi;
                let next_wr = w_re * wlen_re - w_im * wlen_im;
                w_im = w_re * wlen_im + w_im * wlen_re;
                w_re = next_wr;
            }
            start += len;
        }
        len <<= 1;
    }
}

pub fn band_energies_impl(pcm: &[f32], sr: u32) -> [f32; NUM_BANDS] {
    let m = pcm.len();
    if m < 64 || sr == 0 {
        return [0.0; NUM_BANDS];
    }

    let mean = pcm.iter().map(|&v| v as f64).sum::<f64>() / (m as f64);
    let n = m.next_power_of_two();
    let mut re = vec![0.0_f64; n];
    let mut im = vec![0.0_f64; n];

    // Match np.hanning(m): 0.5 - 0.5 * cos(2*pi*i/(m-1))
    let denom = (m - 1) as f64;
    let two_pi_over_denom = 2.0 * PI / denom;
    for i in 0..m {
        let w = 0.5 - 0.5 * (two_pi_over_denom * (i as f64)).cos();
        re[i] = (pcm[i] as f64 - mean) * w;
    }

    fft_in_place(&mut re, &mut im);

    let rfft_len = n / 2 + 1;
    let bin_hz = (sr as f64) / (n as f64);
    let mut out = [0.0_f64; NUM_BANDS];

    for k in 0..rfft_len {
        let freq = (k as f64) * bin_hz;
        if freq < BAND_EDGES[0] || freq >= BAND_EDGES[NUM_BANDS] {
            continue;
        }
        let mag = (re[k] * re[k] + im[k] * im[k]).sqrt();
        for b in 0..NUM_BANDS {
            if freq >= BAND_EDGES[b] && freq < BAND_EDGES[b + 1] {
                out[b] += mag;
                break;
            }
        }
    }

    let mut res = [0.0_f32; NUM_BANDS];
    for b in 0..NUM_BANDS {
        res[b] = out[b] as f32;
    }
    res
}

/// Computes raw energy across the 8 log-spaced speech bands.
#[pyfunction]
pub fn band_energies(pcm: Vec<f32>, sr: u32) -> Vec<f32> {
    band_energies_impl(&pcm, sr).to_vec()
}

/// Finds the recent output band slice that best explains `bands` via
/// non-negative projection subtraction. Returns `(best_residual, best_level)`.
#[pyfunction]
pub fn best_echo_residual(
    bands: Vec<f32>,
    history_bands: Vec<Vec<f32>>,
    history_levels: Vec<f32>,
    history_ts: Vec<f64>,
    now: f64,
    history_s: f64,
) -> (f64, f64) {
    let total: f64 = bands.iter().map(|&v| v as f64).sum();
    if total <= 1e-9 {
        return (1.0, 0.0);
    }

    let mut best_res = 1.0_f64;
    let mut best_level = 0.0_f64;

    let count = history_bands
        .len()
        .min(history_levels.len())
        .min(history_ts.len());

    for idx in 0..count {
        let ts = history_ts[idx];
        if ts > now || now - ts > history_s {
            continue;
        }
        let r = &history_bands[idx];
        if r.len() != bands.len() {
            continue;
        }
        let mut denom = 0.0_f64;
        let mut dot = 0.0_f64;
        for (&bv, &rv) in bands.iter().zip(r.iter()) {
            let bf = bv as f64;
            let rf = rv as f64;
            denom += rf * rf;
            dot += bf * rf;
        }
        if denom < 1e-12 {
            continue;
        }
        let alpha = (dot / denom).max(0.0);
        let mut res_sum = 0.0_f64;
        for (&bv, &rv) in bands.iter().zip(r.iter()) {
            let d = (bv as f64) - alpha * (rv as f64);
            if d > 0.0 {
                res_sum += d;
            }
        }
        let ratio = res_sum / total;
        if ratio < best_res {
            best_res = ratio;
            best_level = history_levels[idx] as f64;
        }
    }

    (best_res, best_level)
}

/// Linear-interpolated percentile matching `numpy.percentile`.
#[pyfunction]
pub fn percentile(mut values: Vec<f64>, q: f64) -> f64 {
    if values.is_empty() {
        return 0.0;
    }
    values.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = values.len();
    if n == 1 {
        return values[0];
    }
    let q_clamped = q.clamp(0.0, 100.0) / 100.0;
    let pos = q_clamped * ((n - 1) as f64);
    let lo = pos.floor() as usize;
    let hi = (lo + 1).min(n - 1);
    let frac = pos - (lo as f64);
    values[lo] + (values[hi] - values[lo]) * frac
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_pcm_returns_zeros() {
        let out = band_energies_impl(&[0.1; 32], 16000);
        assert!(out.iter().all(|&v| v == 0.0));
    }

    #[test]
    fn sine_440hz_peaks_in_second_band() {
        let sr = 16000u32;
        let n = 1024usize;
        let pcm: Vec<f32> = (0..n)
            .map(|i| {
                let t = (i as f64) / (sr as f64);
                (2.0 * PI * 440.0 * t).sin() as f32
            })
            .collect();
        let out = band_energies_impl(&pcm, sr);
        let peak_idx = out
            .iter()
            .enumerate()
            .max_by(|a, b| a.1.partial_cmp(b.1).unwrap())
            .unwrap()
            .0;
        // 440 Hz lies in [400, 700) -> band index 1
        assert_eq!(peak_idx, 1);
        assert!(out[1] > 10.0);
    }

    #[test]
    fn identical_signal_has_near_zero_residual() {
        let b = vec![1.0_f32, 4.0, 8.0, 2.0, 1.0, 0.5, 0.2, 0.1];
        let (res, lvl) = best_echo_residual(
            b.clone(),
            vec![b],
            vec![0.5],
            vec![1.0],
            1.2,
            1.5,
        );
        assert!(res < 1e-6);
        assert!((lvl - 0.5).abs() < 1e-6);
    }

    #[test]
    fn percentile_matches_linear_interpolation() {
        let v = vec![10.0, 20.0, 30.0, 40.0];
        assert!((percentile(v.clone(), 0.0) - 10.0).abs() < 1e-9);
        assert!((percentile(v.clone(), 50.0) - 25.0).abs() < 1e-9);
        assert!((percentile(v, 100.0) - 40.0).abs() < 1e-9);
    }
}
