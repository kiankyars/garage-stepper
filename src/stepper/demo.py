"""End-to-end simulated two-layer run: calibrate -> layer 1 -> develop -> reload
wafer (random offset/rotation) -> align -> layer 2 -> develop -> measure overlay.

    uv run stepper demo --out docs/figures
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .calibrate import calibrate
from .hardware.sim import SimConfig, SimWorld, sim_rig
from .job import LayerJob, die_grid, expose_layer
from .patterns import die_marks, reticle_layer1, reticle_layer2

DIE_W, DIE_H = 400.0, 220.0
BOX = (-60.0, DIE_H / 2 - 40)  # box-in-box location in die coords
DOSE_TO_CLEAR = 100.0


@dataclass
class OverlayStats:
    vectors_nm: np.ndarray  # (N, 2)

    @property
    def mean_nm(self) -> np.ndarray:
        return self.vectors_nm.mean(0)

    @property
    def three_sigma_nm(self) -> np.ndarray:
        return 3 * self.vectors_nm.std(0)

    @property
    def max_nm(self) -> float:
        return float(np.max(np.hypot(*self.vectors_nm.T)))

    def __str__(self) -> str:
        m, s = self.mean_nm, self.three_sigma_nm
        return (
            f"overlay over {len(self.vectors_nm)} dies: mean ({m[0]:+.0f}, {m[1]:+.0f}) nm, "
            f"3-sigma ({s[0]:.0f}, {s[1]:.0f}) nm, worst |e| {self.max_nm:.0f} nm"
        )


def _centroid(mask: np.ndarray) -> np.ndarray:
    rr, cc = np.nonzero(mask)
    return np.array([cc.mean() + 0.5, rr.mean() + 0.5])


def measure_overlay(world: SimWorld, centers: list[tuple[float, float]]) -> OverlayStats:
    """Box-in-box: centroid of layer-2 inner box minus centroid of layer-1 frame."""
    l1, l2 = world.layers[0], world.layers[1]
    g = world.cfg.grid_um
    vecs = []
    for c in centers:
        p = np.asarray(c) + np.asarray(BOX)  # layer-1 wafer frame == raster frame here
        col, row = world.wafer_to_raster.apply(p)
        r = int(30 / g)
        sl = (slice(int(row) - r, int(row) + r), slice(int(col) - r, int(col) + r))
        a, b = l1[sl], l2[sl]
        if a.sum() == 0 or b.sum() == 0:
            vecs.append((np.nan, np.nan))
            continue
        d = (_centroid(b) - _centroid(a)) * g * 1000
        vecs.append((d[0], -d[1]))  # raster rows run down; wafer y runs up
    return OverlayStats(np.asarray(vecs))


def run(out_dir: str | None = None, seed: int = 1, verbose: bool = True) -> dict[str, object]:
    t0 = time.time()
    cfg = SimConfig(seed=seed)
    world, rig = sim_rig(cfg)
    say = print if verbose else (lambda *a, **k: None)

    say("== calibrate (bare wafer, red light only)")
    calib = calibrate(rig, focus_offset_um=cfg.chromatic_offset_um)
    px = calib.dmd_pixel_um
    true_px = cfg.dmd_pixel_um
    say(f"   DMD pixel at wafer: {px[0]:.4f} x {px[1]:.4f} um (truth {true_px})")
    say(f"   DMD rotation: {np.degrees(calib.dmd_to_optic.rotation_rad):+.3f} deg")

    centers = die_grid(3, 3, 520.0, 300.0)
    marks = die_marks(DIE_W, DIE_H)
    dose = 1.4 * DOSE_TO_CLEAR
    seconds = dose / cfg.irradiance_mw_cm2

    say(f"== layer 1: {len(centers)} dies, {seconds:.2f} s each, no alignment")
    r1 = expose_layer(rig, calib, LayerJob(reticle_layer1(DIE_W, DIE_H), centers, seconds))
    say("   " + r1.summary().replace("\n", "\n   "))
    world.develop(DOSE_TO_CLEAR)

    world.reload()
    t = world.wafer_to_stage
    say(
        f"== wafer reloaded: offset ({t.offset[0]:+.1f}, {t.offset[1]:+.1f}) um, "
        f"rotation {np.degrees(t.rotation_rad) * 60:+.1f} arcmin (unknown to controller)"
    )

    say("== layer 2: global + per-die alignment")
    r2 = expose_layer(
        rig, calib, LayerJob(reticle_layer2(DIE_W, DIE_H), centers, seconds, marks=marks)
    )
    say("   " + r2.summary().replace("\n", "\n   "))
    world.develop(DOSE_TO_CLEAR)

    ov = measure_overlay(world, centers)
    say(f"== {ov}")
    naive = np.hypot(*t.offset) * 1000
    say(f"   (without alignment the error would be ~{naive / 1000:.0f} um)")
    say(f"   simulated in {time.time() - t0:.1f} s")

    if out_dir:
        _save_figure(world, centers, out_dir)
    return {"calibration": calib, "layer1": r1, "layer2": r2, "overlay": ov, "world": world}


def _save_figure(world: SimWorld, centers: list[tuple[float, float]], out_dir: str) -> None:
    import os

    from PIL import Image

    os.makedirs(out_dir, exist_ok=True)
    l1, l2 = world.layers
    rgb = np.zeros((*l1.shape, 3), np.uint8)
    rgb[..., 0] = l1 * 230
    rgb[..., 1] = l2 * 200
    rgb[..., 2] = l2 * 255
    Image.fromarray(rgb).save(os.path.join(out_dir, "demo_wafer.png"))
    # zoom on one die
    c = np.asarray(centers[4])
    col, row = world.wafer_to_raster.apply(c)
    g = world.cfg.grid_um
    hw, hh = int((DIE_W / 2 + 20) / g), int((DIE_H / 2 + 20) / g)
    crop = rgb[int(row) - hh : int(row) + hh, int(col) - hw : int(col) + hw]
    Image.fromarray(crop).resize((crop.shape[1] * 2, crop.shape[0] * 2), Image.NEAREST).save(
        os.path.join(out_dir, "demo_die.png")
    )
