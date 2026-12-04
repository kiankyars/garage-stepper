import math

import numpy as np
import pytest

from stepper import imaging, optics


def test_baseline_geometry():
    o = optics.PRESETS["baseline"].optics
    assert o.reduction == pytest.approx(10.0)
    assert max(o.wafer_pixel_um) == pytest.approx(0.54)
    w, h = o.dmd_field_mm
    assert w == pytest.approx(854 * 5.4 / 10 / 1000)
    assert h == pytest.approx(480 * 5.4 / 10 / 1000)
    assert o.dof_um == pytest.approx(0.405 / 0.25**2)
    assert o.limited_by == "optics"


def test_hacker_fab_equivalent_field():
    # Hacker Fab V2: DLP471TP (1920x1080 @ 5.4 um) through a 10x -> 1.04 x 0.58 mm
    o = optics.StepperOptics(optics.DMDS["DLP4710"], optics.OBJECTIVES["10x/0.25 achromat (160)"])
    w, h = o.dmd_field_mm
    assert w == pytest.approx(1.037, abs=0.002)
    assert h == pytest.approx(0.583, abs=0.002)


def test_diamond_dmd_dimensions():
    d = optics.DMDS["DLP4500"]
    # datasheet: 10.8 um column pitch, 5.4 um row pitch
    assert d.width_mm == pytest.approx(912 * 10.8 / 1000, abs=0.01)
    assert d.height_mm == pytest.approx(1140 * 5.4 / 1000, abs=0.01)


def test_radiance_conservation():
    o = optics.PRESETS["baseline"].optics
    # underfilled pupil: E_wafer = E_dmd * T * (NA_obj / NA_ill)^2, independent of R
    e = o.wafer_irradiance_mw_cm2(100.0)
    assert e == pytest.approx(100 * o.transmission * (0.25 / 0.2) ** 2)
    o2 = optics.with_tube(o, 150)
    assert o2.wafer_irradiance_mw_cm2(100.0) == pytest.approx(e)


def test_focus_leverage():
    o = optics.PRESETS["baseline"].optics
    assert o.focus_leverage == pytest.approx(100.0)


SETUP = imaging.ImagingSetup(0.405, 0.25, 0.54)


def test_open_field_intensity_is_fill_factor():
    img = imaging.simulate(np.ones((40, 40)), SETUP)
    c = img[img.shape[0] // 2, img.shape[1] // 2]
    # fill factor is quantised to the sim grid; ~1.5% of the energy is in PSF tails
    s = SETUP.samples_per_pixel
    side = round(s * math.sqrt(SETUP.fill_factor))
    assert c == pytest.approx((side / s) ** 2, rel=0.03)


def test_contrast_rises_with_pitch_and_vanishes_below_cutoff():
    res = imaging.contrast_vs_pitch(SETUP, [1, 2, 4])
    m = [r[1] for r in res]
    assert m[0] < m[1] < m[2]
    # 0.54 um lines = 1.08 um period: above the 0.81 um incoherent cutoff, weak
    assert 0.05 < m[0] < 0.35
    # finer than cutoff: nothing gets through (0.3 um pixel, 0.6 um period)
    fine = imaging.ImagingSetup(0.405, 0.25, 0.3)
    assert imaging.contrast_vs_pitch(fine, [1])[0][1] < 0.02


def test_gray_edge_moves_edge_monotonically():
    res = imaging.edge_shift_vs_gray(SETUP, [0, 0.25, 0.5, 0.75, 1.0])
    d = [r[1] for r in res]
    assert all(b > a for a, b in zip(d, d[1:], strict=False))
    assert d[-1] == pytest.approx(0.54, abs=0.06)  # a full mirror moves the edge one pitch


def test_abbe_large_sigma_close_to_incoherent():
    f = imaging.line_space_frame(3, n_lines=3, length_px=12)
    inc = imaging.simulate(f, SETUP)
    abbe = imaging.simulate(f, imaging.ImagingSetup(0.405, 0.25, 0.54, sigma=1.0))
    # not identical (sigma=1 is not infinity) but the same picture
    assert np.corrcoef(inc.ravel(), abbe.ravel())[0, 1] > 0.97


def test_defocus_degrades_contrast():
    f = imaging.line_space_frame(2)

    def m(z):
        cut = imaging.central_cut(imaging.simulate(f, SETUP, defocus_um=z))
        mid, span = len(cut) // 2, 4 * SETUP.samples_per_pixel
        return imaging.modulation(cut[mid - span : mid + span])

    assert m(0) > 0.6
    assert m(5.0) < 0.7 * m(0)


def test_line_widths():
    prof = np.zeros(100)
    prof[20:30] = 1
    prof[50:65] = 1
    w = imaging.line_widths(prof, 0.5, 0.1)
    assert np.allclose(w, [1.0, 1.5])
