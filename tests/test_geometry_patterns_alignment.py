import math

import numpy as np
import pytest

from stepper import alignment, autofocus, flatfield
from stepper.geometry import Affine, Calibration, fit_affine, fit_similarity, wafer_to_dmd
from stepper.hardware.sim import gaussian_blur
from stepper.patterns import Layout, cross_mark, rasterize, rect


def test_affine_roundtrip_and_fit():
    t = Affine.from_params(scale=(1.01, 0.99), rotation_rad=0.02, translation=(5, -3))
    pts = np.random.default_rng(0).uniform(-100, 100, (6, 2))
    q = t.apply(pts)
    assert np.allclose(t.inverse().apply(q), pts)
    fit = fit_affine(pts, q)
    assert fit.rms < 1e-9
    assert np.allclose(fit.transform.m, t.m)


def test_similarity_two_points():
    t = Affine.from_params(rotation_rad=math.radians(0.5), translation=(12, 7))
    src = np.array([[-300.0, 0.0], [300.0, 50.0]])
    fit = fit_similarity(src, t.apply(src), allow_scale=False)
    assert np.allclose(fit.transform.m, t.m, atol=1e-9)


def test_wafer_to_dmd_hits_the_axis():
    d2o = Affine.from_params(scale=0.54, flip_y=True) @ Affine.translation(-427, -240)
    cal = Calibration(d2o, Affine.identity())
    t_ws = Affine.from_params(rotation_rad=0.01, translation=(100, 50))
    stage = tuple(t_ws.apply((10.0, 20.0)))
    # the wafer point we parked under the axis maps to the DMD centre
    assert np.allclose(wafer_to_dmd(cal, t_ws, stage).apply((10.0, 20.0)), (427, 240))


def test_rasterize_area_and_gray_edges():
    t = Affine.identity()  # 1 um == 1 px
    f = rasterize(Layout([rect(2, 2, 12, 7)]), t, (10, 16))
    assert f.sum() == pytest.approx(50, abs=0.5)
    g = rasterize(Layout([rect(2, 2, 7.5, 7)]), t, (10, 16))
    assert g[4, 7] == pytest.approx(0.5, abs=0.07)  # half-covered mirror is half gray


def _cross_image(cx, cy, px=0.7, shape=(160, 200), blur=1.2, noise=0.01, seed=0):
    t = Affine(np.array([[1 / px, 0, 0], [0, -1 / px, shape[0]], [0, 0, 1]]))
    img = rasterize(cross_mark(cx, cy, 30, 5), t, shape, supersample=4)
    img = 0.3 + 0.5 * gaussian_blur(img, blur)
    img += np.random.default_rng(seed).normal(0, noise, img.shape)
    true_col = cx / px
    true_row = shape[0] - cy / px
    return img, true_col, true_row


def test_find_mark_subpixel():
    errs = []
    for k, (cx, cy) in enumerate([(70.13, 55.71), (66.5, 60.25), (72.9, 50.05)]):
        img, tc, tr = _cross_image(cx, cy, seed=k)
        tmpl = alignment.mark_template(0.7, 30, 5)
        hit = alignment.find_mark(img, tmpl)
        hit = alignment.refine_cross(img, hit, 30 / 0.7, 5 / 0.7)
        errs.append(math.hypot(hit.col - tc, hit.row - tr))
    assert max(errs) < 0.1  # px


def test_phase_correlate_shift():
    rng = np.random.default_rng(3)
    a = gaussian_blur(rng.random((128, 128)), 2.0)
    b = np.roll(a, (7, -4), axis=(0, 1))
    dr, dc = alignment.phase_correlate(a, b, window=False)
    assert dr == pytest.approx(7, abs=0.1) and dc == pytest.approx(-4, abs=0.1)


def test_solve_alignment_recovers_reload():
    t = Affine.from_params(rotation_rad=math.radians(0.4), translation=(-35, 22))
    nominal = np.array([[-500, -300], [500, -300], [500, 300], [-500, 300.0]])
    res = alignment.solve_alignment(nominal, t.apply(nominal))
    assert res.fit.rms < 1e-6
    assert res.wafer_to_stage.rotation_rad == pytest.approx(math.radians(0.4))


def test_autofocus_finds_peak():
    z_true = 3.3
    state = {"z": 0.0}
    yy, xx = np.mgrid[:64, :64]
    target = ((xx // 4 + yy // 4) % 2).astype(float)

    def grab():
        return gaussian_blur(target, 0.5 + 0.4 * abs(state["z"] - z_true))

    res = autofocus.autofocus(lambda z: state.update(z=z), grab, center_z=0.0, span_um=30)
    assert res.best_z == pytest.approx(z_true, abs=0.3)


def test_focus_plane_fit():
    pts = np.array([[0, 0, 1.0], [1000, 0, 2.5], [0, 1000, 0.0], [1000, 1000, 1.5]])
    p = autofocus.FocusPlane.fit(pts)
    assert p.z(500, 500) == pytest.approx(1.25)
    assert p.tilt_urad == pytest.approx(math.hypot(1.5e-3, 1e-3) * 1e6)


def test_flatfield_subexposures_sum_to_target():
    rng = np.random.default_rng(1)
    meas = 1 + 0.2 * gaussian_blur(rng.random((40, 60)), 8)
    g = flatfield.gain_map(meas, smooth_px=1)
    assert g.max() <= 1.0 + 1e-12
    assert np.allclose((meas * g), (meas * g).min(), rtol=1e-6)
    frame = (rng.random((40, 60)) > 0.5).astype(float)
    subs = flatfield.binary_subexposures(frame, g, n=16)
    total = sum(f * d for f, d in subs)
    assert np.allclose(total, np.round(frame * g * 16) / 16)


def test_gray_lut_linearises_gamma():
    from stepper.calibrate import gray_lut

    vals = np.linspace(0, 1, 17)
    response = vals**2.2  # a typical engine gamma
    lut = gray_lut(vals, response)
    want = np.linspace(0, 1, len(lut))
    delivered = np.interp(lut, vals, response)
    assert np.max(np.abs(delivered - want)) < 0.02
