"""The whole control stack against the simulator: calibrate, expose, reload, align,
expose, measure overlay. This is the regression test for "the stage can be dumb"."""

import numpy as np

from stepper.calibrate import calibrate
from stepper.demo import DIE_H, DIE_W, DOSE_TO_CLEAR, measure_overlay
from stepper.hardware.sim import SimConfig, sim_rig
from stepper.job import LayerJob, die_grid, expose_layer
from stepper.patterns import die_marks, reticle_layer1, reticle_layer2


def test_two_layer_overlay_submicron():
    cfg = SimConfig(seed=11, wafer_extent_um=(1400.0, 900.0))
    world, rig = sim_rig(cfg)
    cal = calibrate(rig, focus_offset_um=cfg.chromatic_offset_um)
    # calibration recovered the DMD scale to ~1-2% with no reference artifact
    assert abs(np.mean(cal.dmd_pixel_um) / cfg.dmd_pixel_um - 1) < 0.03

    centers = die_grid(2, 2, 520.0, 300.0)
    t = 1.4 * DOSE_TO_CLEAR / cfg.irradiance_mw_cm2
    expose_layer(rig, cal, LayerJob(reticle_layer1(DIE_W, DIE_H), centers, t))
    world.develop(DOSE_TO_CLEAR)
    world.reload()
    marks = die_marks(DIE_W, DIE_H)
    r2 = expose_layer(rig, cal, LayerJob(reticle_layer2(DIE_W, DIE_H), centers, t, marks=marks))
    world.develop(DOSE_TO_CLEAR)

    ov = measure_overlay(world, centers)
    assert not np.isnan(ov.vectors_nm).any()
    # reload displaced the wafer by tens of um; alignment must bring it under 1 um
    assert np.hypot(*world.wafer_to_stage.offset) > 5
    assert ov.max_nm < 1000, str(ov)
    assert all(d.residual_rms_nm < 300 for d in r2.dies)


def _two_layer(cfg, track):
    world, rig = sim_rig(cfg)
    cal = calibrate(rig, focus_offset_um=cfg.chromatic_offset_um)
    centers = die_grid(2, 2, 520.0, 300.0)
    t = 1.4 * DOSE_TO_CLEAR / cfg.irradiance_mw_cm2
    l1 = LayerJob(reticle_layer1(DIE_W, DIE_H), centers, t, track_dmd_drift=track)
    expose_layer(rig, cal, l1)
    world.develop(DOSE_TO_CLEAR)
    world.reload()
    marks = die_marks(DIE_W, DIE_H)
    l2 = LayerJob(reticle_layer2(DIE_W, DIE_H), centers, t, marks=marks, track_dmd_drift=track)
    expose_layer(rig, cal, l2)
    world.develop(DOSE_TO_CLEAR)
    return measure_overlay(world, centers)


def test_projector_drift_is_tracked():
    # the light engine creeps 0.5 um (at the wafer) per exposure: 4 um by the end
    cfg = SimConfig(seed=5, wafer_extent_um=(1400.0, 900.0), dmd_drift_um_per_exposure=(0.4, -0.3))
    untracked = _two_layer(cfg, track=False)
    tracked = _two_layer(cfg, track=True)
    assert untracked.max_nm > 1500, str(untracked)
    assert tracked.max_nm < 1000, str(tracked)
