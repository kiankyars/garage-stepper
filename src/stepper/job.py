"""Exposing a layer: global alignment, focus plane, then step-and-expose per die.

Layer 1 (nothing on the wafer yet): the wafer frame is defined as the stage frame.
Dies land wherever the stage puts them (+/- a few um). That is fine: they only need
to not overlap.

Layer N > 1: every die carries alignment marks from layer 1. The wafer is reloaded
(arbitrary offset/rotation), so we first find a few dies (global alignment), then at
each die re-measure its marks *at the exposure position* and render the pattern
through that local fit. Stage error between "where we asked to go" and "where we
are" cancels because measurement and exposure share the same stage position.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from .alignment import (
    MarkHit,
    camera_hit_to_stage,
    find_mark,
    mark_template,
    refine_cross,
    solve_alignment,
)
from .autofocus import FocusPlane
from .calibrate import run_autofocus, track_dmd_drift
from .flatfield import apply_gain
from .geometry import Affine, Calibration, wafer_to_dmd
from .hardware.base import Rig
from .patterns import Layout, cross_mark, rasterize

log = logging.getLogger("stepper")


@dataclass
class LayerJob:
    layout: Layout  # die-local um, origin at die centre
    die_centers: list[tuple[float, float]]  # wafer um
    exposure_s: float
    marks: list[tuple[float, float]] | None = None  # die-local; None = first layer
    mark_arm_um: float = 30.0
    mark_width_um: float = 5.0
    global_dies: list[int] | None = None
    search_um: float = 120.0
    focus_each_die: bool = False
    gain: np.ndarray | None = None
    track_dmd_drift: bool = True
    initial_wafer_to_stage: Affine = field(default_factory=Affine.identity)


@dataclass
class DieRecord:
    index: int
    center: tuple[float, float]
    stage_xy: tuple[float, float]
    z_um: float
    residual_rms_nm: float | None = None
    wafer_to_stage: Affine | None = None
    dmd_drift_um: float | None = None


@dataclass
class LayerResult:
    wafer_to_stage: Affine
    focus_plane: FocusPlane
    dies: list[DieRecord]
    global_report: str = ""

    def summary(self) -> str:
        lines = [f"global: {self.global_report or 'first layer (wafer frame = stage frame)'}"]
        lines.append(
            f"focus plane tilt {self.focus_plane.tilt_urad:.0f} urad, "
            f"z0 {self.focus_plane.c:.2f} um"
        )
        res = [d.residual_rms_nm for d in self.dies if d.residual_rms_nm is not None]
        drift = [d.dmd_drift_um for d in self.dies if d.dmd_drift_um is not None]
        if drift:
            lines.append(f"DMD drift tracked: up to {max(drift) * 1000:.0f} nm per die")
        if res:
            lines.append(
                f"per-die mark fit rms: mean {np.mean(res):.0f} nm, worst {np.max(res):.0f} nm"
            )
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Mark measurement
# ---------------------------------------------------------------------------


def _render_expected(
    calib: Calibration, stage_xy: np.ndarray, pts_stage: np.ndarray, shape, arm, width
) -> np.ndarray:
    lay = Layout()
    for p in pts_stage - stage_xy:  # optic frame
        lay.extend(cross_mark(p[0], p[1], arm, width))
    return rasterize(lay, calib.camera_to_optic.inverse(), shape, supersample=2)


def _xcorr_shift(expected: np.ndarray, image: np.ndarray, max_shift_px: float) -> np.ndarray:
    """(dcol, drow) maximising correlation of `image` with shifted `expected`."""
    a = expected - expected.mean()
    b = image - image.mean()
    c = np.real(np.fft.ifft2(np.fft.fft2(b) * np.conj(np.fft.fft2(a))))
    c = np.fft.fftshift(np.abs(c))  # polarity-agnostic
    h, w = c.shape
    rr, cc = np.mgrid[:h, :w]
    c[np.hypot(rr - h // 2, cc - w // 2) > max_shift_px] = 0
    r, col = np.unravel_index(np.argmax(c), c.shape)
    return np.array([col - w // 2, r - h // 2], float)


def measure_marks(
    rig: Rig,
    calib: Calibration,
    expected_stage: np.ndarray,
    arm: float,
    width: float,
    search_um: float,
) -> np.ndarray:
    """Find marks expected near `expected_stage` (N x 2, stage um). Returns measured
    stage-frame positions (N x 2) for the *reported* current stage position."""
    sx, sy, _ = rig.stage.position()
    s = np.array([sx, sy])
    rig.projector.show(np.ones(rig.projector.shape), "align")  # brightfield
    img = rig.camera.grab()
    rig.projector.blank()

    px_um = float(np.mean(calib.camera_pixel_um))
    expected_img = _render_expected(calib, s, expected_stage, img.shape, arm, width)
    shift = _xcorr_shift(expected_img, img, search_um / px_um)

    tmpl = mark_template(px_um, arm, width)
    cam_to_optic = calib.camera_to_optic
    out = []
    for p in expected_stage:
        c = cam_to_optic.inverse().apply(p - s) + shift
        r = int(tmpl.shape[0] / 2 + 8 / px_um)
        c0, r0 = int(round(c[0])) - r, int(round(c[1])) - r
        c0c, r0c = max(c0, 0), max(r0, 0)
        crop = img[r0c : r0 + 2 * r + 1, c0c : c0 + 2 * r + 1]
        if min(crop.shape) <= max(tmpl.shape):
            raise RuntimeError(f"mark near camera px {c} is out of view")
        hit = find_mark(crop, tmpl)
        hit = MarkHit(hit.col + c0c, hit.row + r0c, hit.score)
        hit = refine_cross(img, hit, arm / px_um, width / px_um)
        out.append(camera_hit_to_stage(hit, cam_to_optic, (sx, sy)))
    return np.asarray(out)


# ---------------------------------------------------------------------------
# The layer
# ---------------------------------------------------------------------------


def _default_global(centers: list[tuple[float, float]]) -> list[int]:
    c = np.asarray(centers)
    idx = {int(np.argmin(c[:, 0] + c[:, 1])), int(np.argmax(c[:, 0] + c[:, 1]))}
    idx.add(int(np.argmin(c[:, 0] - c[:, 1])))
    return sorted(idx)


def expose_layer(rig: Rig, calib: Calibration, job: LayerJob) -> LayerResult:
    centers = [tuple(map(float, c)) for c in job.die_centers]
    gl = job.global_dies or _default_global(centers)
    t_ws = job.initial_wafer_to_stage
    focus_pts: list[tuple[float, float, float]] = []
    report = ""

    # 1. global alignment + focus sampling ------------------------------------
    marks = None if job.marks is None else np.asarray(job.marks, float)
    nominal, measured = [], []
    for i in gl:
        s = t_ws.apply(centers[i])
        rig.stage.move_to(s[0], s[1])
        af = run_autofocus(rig)
        focus_pts.append((s[0], s[1], af.best_z))
        if marks is not None:
            exp_stage = t_ws.apply(np.asarray(centers[i]) + marks)
            m = measure_marks(
                rig, calib, exp_stage, job.mark_arm_um, job.mark_width_um, job.search_um
            )
            nominal.extend(np.asarray(centers[i]) + marks)
            measured.extend(m)
            # refine as we go so later dies are found with a tighter guess
            t_ws = solve_alignment(
                np.asarray(nominal), np.asarray(measured), "similarity"
            ).wafer_to_stage
    if marks is not None:
        ga = solve_alignment(np.asarray(nominal), np.asarray(measured), "auto")
        t_ws = ga.wafer_to_stage
        report = ga.report()
        log.info("global alignment: %s", report)

    plane = (
        FocusPlane.fit(np.asarray(focus_pts))
        if len(focus_pts) >= 3
        else FocusPlane(0.0, 0.0, focus_pts[0][2])
    )

    # 2. step and expose --------------------------------------------------------
    records: list[DieRecord] = []
    for i, c in enumerate(centers):
        s = t_ws.apply(c)
        z_red = plane.z(s[0], s[1])
        rig.stage.move_to(s[0], s[1], z_red)
        if job.focus_each_die:
            z_red = run_autofocus(rig, span_um=8.0, center_z=z_red).best_z
        local = t_ws
        rms = None
        sx, sy, _ = rig.stage.position()
        if marks is not None:
            exp_stage = t_ws.apply(np.asarray(c) + marks)
            m = measure_marks(rig, calib, exp_stage, job.mark_arm_um, job.mark_width_um, 15.0)
            fit = solve_alignment(np.asarray(c) + marks, m, "auto")
            local = fit.wafer_to_stage
            rms = fit.fit.rms * 1000
        drift = None
        if job.track_dmd_drift:
            calib, drift = track_dmd_drift(rig, calib)
        a = wafer_to_dmd(calib, local, (sx, sy))
        frame = rasterize(job.layout.translated(*c), a, rig.projector.shape)
        if job.gain is not None:
            frame = apply_gain(frame, job.gain)
        rig.stage.move_to(z=z_red + calib.focus_offset_um)
        rig.expose(frame, job.exposure_s)
        records.append(DieRecord(i, c, (sx, sy), z_red, rms, local, drift))
        log.info("die %d at stage (%.1f, %.1f) z=%.2f rms=%s nm", i, sx, sy, z_red, rms)
    return LayerResult(t_ws, plane, records, report)


def die_grid(nx: int, ny: int, pitch_x: float, pitch_y: float) -> list[tuple[float, float]]:
    """Die centres, row-major, serpentine order (minimises stage travel)."""
    out = []
    for j in range(ny):
        xs = range(nx) if j % 2 == 0 else range(nx - 1, -1, -1)
        for i in xs:
            out.append(((i - (nx - 1) / 2) * pitch_x, (j - (ny - 1) / 2) * pitch_y))
    return out
