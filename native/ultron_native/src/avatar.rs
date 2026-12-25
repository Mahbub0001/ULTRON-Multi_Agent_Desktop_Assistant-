use pyo3::prelude::*;

/// Fused head pose (brow lift, lip spread/round, jaw drop, yaw/pitch rotation)
/// and perspective projection. Input arrays are flattened row-major `[x, y, z, ...]`.
/// Returns `(verts_flat, norms_flat, xs, ys)`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn pose_and_project(
    v0: Vec<f32>,
    n0: Vec<f32>,
    jaw_w: Vec<f32>,
    brow_w: Vec<f32>,
    lips_w: Vec<f32>,
    lip_c: (f32, f32),
    jaw_pivot: (f32, f32, f32),
    jaw_max: f32,
    brow_lift: f32,
    brow: f32,
    wide: f32,
    mouth: f32,
    yaw: f32,
    pitch: f32,
    cam_d: f32,
    cx: f32,
    cy: f32,
    r: f32,
) -> (Vec<f32>, Vec<f32>, Vec<f32>, Vec<f32>) {
    let n = v0.len() / 3;
    let mut verts = Vec::with_capacity(n * 3);
    let mut norms = Vec::with_capacity(n * 3);
    let mut xs = Vec::with_capacity(n);
    let mut ys = Vec::with_capacity(n);

    let do_brow = brow > 0.004 || brow < -0.004;
    let do_lips = wide.abs() > 0.01 && mouth > 0.0;
    let do_jaw = mouth > 0.004;

    let (cy_a, sy_a) = (yaw.cos(), yaw.sin());
    let (cp_a, sp_a) = (pitch.cos(), pitch.sin());

    // Rows of rotation matrix M (applied as v @ M.T)
    let m00 = cy_a;
    let m02 = sy_a;
    let m10 = sp_a * sy_a;
    let m11 = cp_a;
    let m12 = -sp_a * cy_a;
    let m20 = -cp_a * sy_a;
    let m21 = sp_a;
    let m22 = cp_a * cy_a;

    let brow_scale = brow * brow_lift;
    let lip_scale = wide * mouth;
    let jaw_scale = mouth * jaw_max;

    for i in 0..n {
        let base = i * 3;
        let mut x = v0[base];
        let mut y = v0[base + 1];
        let mut z = v0[base + 2];

        if do_brow {
            y += brow_w[i] * brow_scale;
        }
        if do_lips {
            let k = lips_w[i] * lip_scale;
            x += k * (x - lip_c.0) * 0.55;
            y += k * (y - lip_c.1) * 0.30;
            z -= k * 0.055;
        }
        if do_jaw {
            let ang = jaw_w[i] * jaw_scale;
            let (sa, ca) = ang.sin_cos();
            let dy = y - jaw_pivot.1;
            let dz = z - jaw_pivot.2;
            y = jaw_pivot.1 + dy * ca - dz * sa;
            z = jaw_pivot.2 + dy * sa + dz * ca;
        }

        let rx = m00 * x + m02 * z;
        let ry = m10 * x + m11 * y + m12 * z;
        let rz = m20 * x + m21 * y + m22 * z;
        verts.push(rx);
        verts.push(ry);
        verts.push(rz);

        let nx = n0[base];
        let ny = n0[base + 1];
        let nz = n0[base + 2];
        norms.push(m00 * nx + m02 * nz);
        norms.push(m10 * nx + m11 * ny + m12 * nz);
        norms.push(m20 * nx + m21 * ny + m22 * nz);

        let w = (cam_d - rz).max(0.35);
        let k_proj = (cam_d / w) * r;
        xs.push(cx + rx * k_proj);
        ys.push(cy - ry * k_proj);
    }

    (verts, norms, xs, ys)
}

/// Computes outward-oriented flat-shaded, back-face-culled, group+depth-sorted
/// visible triangles for `HoloAvatar._paint_surface`.
/// Returns `(tris_flat_6, shade_indices)`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn surface_triangles(
    verts: Vec<f32>,
    norms: Vec<f32>,
    xs: Vec<f32>,
    ys: Vec<f32>,
    fa: Vec<usize>,
    fb: Vec<usize>,
    fc: Vec<usize>,
    fgroup: Vec<f32>,
    fade: Vec<f32>,
    amp: f32,
    lut_n: usize,
) -> (Vec<[f32; 6]>, Vec<usize>) {
    let fcount = fa.len();
    let mut items: Vec<(f32, [f32; 6], usize)> = Vec::with_capacity(fcount);
    let amp_mul = 0.88 + 0.24 * amp;
    let lut_f = lut_n as f32;
    let max_idx = lut_n.saturating_sub(1);

    for i in 0..fcount {
        let a = fa[i];
        let b = fb[i];
        let c = fc[i];

        let ax = xs[a];
        let ay = ys[a];
        let bx = xs[b];
        let by = ys[b];
        let cx = xs[c];
        let cy = ys[c];

        let area = ((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)).abs();
        if area <= 3.0 {
            continue;
        }

        let a3 = a * 3;
        let b3 = b * 3;
        let c3 = c * 3;

        let e1x = verts[b3] - verts[a3];
        let e1y = verts[b3 + 1] - verts[a3 + 1];
        let e1z = verts[b3 + 2] - verts[a3 + 2];
        let e2x = verts[c3] - verts[a3];
        let e2y = verts[c3 + 1] - verts[a3 + 1];
        let e2z = verts[c3 + 2] - verts[a3 + 2];

        let mut fx = e1y * e2z - e1z * e2y;
        let mut fy = e1z * e2x - e1x * e2z;
        let mut fz = e1x * e2y - e1y * e2x;
        let norm_len = (fx * fx + fy * fy + fz * fz).sqrt().max(1e-9);
        fx /= norm_len;
        fy /= norm_len;
        fz /= norm_len;

        let rx = norms[a3] + norms[b3] + norms[c3];
        let ry = norms[a3 + 1] + norms[b3 + 1] + norms[c3 + 1];
        let rz = norms[a3 + 2] + norms[b3 + 2] + norms[c3 + 2];
        let dot = fx * rx + fy * ry + fz * rz;
        if dot < 0.0 {
            fx = -fx;
            fy = -fy;
            fz = -fz;
        } else if dot == 0.0 {
            continue;
        }

        if fz <= 0.015 {
            continue;
        }

        let fres = (1.0 - fz).clamp(0.0, 2.0).powf(1.7);
        let lam = (fx * -0.55 + fy * 0.50 + fz * 0.52).clamp(0.0, 1.0);
        let mut bright = 0.26 + 0.20 * fres + 0.66 * lam.powf(1.05);
        bright *= (fade[a] + fade[b] + fade[c]) * (1.0 / 3.0);
        bright *= amp_mul;

        let idx = ((bright * lut_f) as isize).clamp(0, max_idx as isize) as usize;
        let depth = (verts[a3 + 2] + verts[b3 + 2] + verts[c3 + 2]) * (1.0 / 3.0);
        let key = fgroup[i] * 1000.0 + depth;
        items.push((key, [ax, ay, bx, by, cx, cy], idx));
    }

    items.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap_or(std::cmp::Ordering::Equal));

    let mut tris = Vec::with_capacity(items.len());
    let mut shades = Vec::with_capacity(items.len());
    for (_, tri, sh) in items {
        tris.push(tri);
        shades.push(sh);
    }
    (tris, shades)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn identity_pose_projects_origin_to_center() {
        let (v, n, xs, ys) = pose_and_project(
            vec![0.0, 0.0, 0.0],
            vec![0.0, 0.0, 1.0],
            vec![0.0],
            vec![0.0],
            vec![0.0],
            (0.0, 0.0),
            (0.0, 0.0, 0.0),
            0.115,
            0.14,
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            4.6,
            200.0,
            150.0,
            100.0,
        );
        assert_eq!(v, vec![0.0, 0.0, 0.0]);
        assert_eq!(n, vec![0.0, 0.0, 1.0]);
        assert!((xs[0] - 200.0).abs() < 1e-5);
        assert!((ys[0] - 150.0).abs() < 1e-5);
    }

    #[test]
    fn front_facing_triangle_is_kept_and_shaded() {
        let verts = vec![0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0];
        let norms = vec![0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0];
        let xs = vec![0.0, 100.0, 0.0];
        let ys = vec![0.0, 0.0, 100.0];
        let (tris, shades) = surface_triangles(
            verts,
            norms,
            xs,
            ys,
            vec![0],
            vec![1],
            vec![2],
            vec![1.0],
            vec![1.0, 1.0, 1.0],
            0.5,
            192,
        );
        assert_eq!(tris.len(), 1);
        assert_eq!(shades.len(), 1);
        assert!(shades[0] > 0 && shades[0] < 192);
    }
}
