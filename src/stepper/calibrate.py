"""One-time optical calibration: camera scale/rotation and the DMD -> camera map.

Neither needs a reference artifact. Camera scale comes from stage moves (averaged so
open-loop stage error mostly cancels; a $15 stage micrometer slide is a good
cross-check). DMD -> camera comes from projecting red spots onto a bare wafer.

Note what does *not* matter: if the camera scale is off by 1%, dmd_to_optic is off by
the same 1% because it is built from the camera map. Mark (seen by camera) -> DMD
pixel is therefore exact, and overlay does not depend on absolute scale.
"""

from __future__ import annotations

import numpy as np

from .alignment import phase_correlate
from .autofocus import FocusResult, autofocus
from .geometry import Affine, Calibration, fit_affine, fit_similarity
from .hardware.base import Rig


def grid_frame(shape: tuple[int, int], period: int = 8, width: int = 2) -> np.ndarray:
    """Red focus target: a grid of lines (gives contrast even on a bare wafer)."""
    f = np.zeros(shape)
    for k in range(0, shape[0], period):
        f[k : k + width, :] = 1
    for k in range(0, shape[1], period):
        f[:, k : k + width] = 1
    return f


def run_autofocus(rig: Rig, span_um: float = 40.0, center_z: float | None = None) -> FocusResult:
    x, y, z = rig.stage.position()
    rig.projector.show(grid_frame(rig.projector.shape), "align")
    res = autofocus(
        move_z=lambda zz: rig.stage.move_to(z=zz),
        grab=rig.camera.grab,
        center_z=z if center_z is None else center_z,
        span_um=span_um,
    )
    rig.projector.blank()
    return res


def _track(rig: Rig, roi, x0: float, y0: float, dx: float, dy: float, n: int) -> np.ndarray:
    """Move (dx, dy) in n steps, chaining image correlations. Returns the total image
    displacement (dcol, drow). Each link is measured to ~0.05 px, and the stage's
    random error does not accumulate in its *endpoint*, so the long-baseline ratio
    is accurate to ~ (stage error / distance)."""
    rig.stage.move_to(x0, y0)
    prev = rig.camera.grab()[roi]
    total = np.zeros(2)
    for k in range(1, n + 1):
        rig.stage.move_to(x0 + dx * k / n, y0 + dy * k / n)
        cur = rig.camera.grab()[roi]
        dr, dc = phase_correlate(prev, cur)
        total += (dc, dr)
        prev = cur
    return total


def calibrate_camera(rig: Rig, roi: tuple[slice, slice], baseline_um: float = 500.0) -> np.ndarray:
    """2x2 linear map camera px -> optic um, from stage moves + image correlation.

    roi: camera region inside the projector's illuminated footprint (the red field is
    the brightfield illuminator; its edges do not move with the stage and must be
    excluded or the correlation locks onto them).

    A rough pass with short moves sizes the steps; then long chained moves along x
    and y (out and back) give the final map. A stage-micrometer slide is the better
    absolute reference if you have one; overlay does not depend on it.
    """
    x0, y0, _ = rig.stage.position()
    rig.projector.show(np.ones(rig.projector.shape), "align")
    cam, opt = [], []
    for dx, dy in ((40, 0), (0, 40), (-40, 0), (0, -40)):
        cam.append(_track(rig, roi, x0, y0, dx, dy, 1))
        opt.append((-dx, -dy))
    rough, *_ = np.linalg.lstsq(np.asarray(cam), np.asarray(opt), rcond=None)
    rough = rough.T
    h = roi[0].stop - roi[0].start
    w = roi[1].stop - roi[1].start
    # a step of at most ~30% of the ROI in either image axis
    max_step = 0.3 * min(h, w) * float(np.sqrt(abs(np.linalg.det(rough))))
    n = max(1, int(np.ceil(baseline_um / max_step)))
    cam, opt = [], []
    for dx, dy in ((baseline_um, 0), (0, baseline_um)):
        sx, sy = x0 - dx / 2, y0 - dy / 2
        cam.append(_track(rig, roi, sx, sy, dx, dy, n))
        opt.append((-dx, -dy))
        cam.append(_track(rig, roi, sx + dx, sy + dy, -dx, -dy, n))
        opt.append((dx, dy))
    rig.stage.move_to(x0, y0)
    rig.projector.blank()
    sol, *_ = np.linalg.lstsq(np.asarray(cam), np.asarray(opt), rcond=None)
    return sol.T


def project_spots(
    rig: Rig, dmd_pts: list[tuple[int, int]], spot_px: int = 9, normalize: bool = False
) -> np.ndarray:
    """Project a red square at each DMD mirror (col, row) and return the camera
    (col, row) of its centroid. The spot's own centre is (col + 0.5, row + 0.5).

    normalize=True divides by a full-field image first, so a spot landing on a
    patterned (non-uniform) wafer is not pulled toward the brighter features.
    """
    rows, cols = rig.projector.shape
    rig.projector.show(np.zeros((rows, cols)), "align")
    bg = rig.camera.grab()
    norm = None
    if normalize:
        rig.projector.show(np.ones((rows, cols)), "align")
        full = rig.camera.grab() - bg
        norm = np.maximum(full, 0.2 * np.percentile(full, 99))
    h = spot_px // 2
    out = []
    for u, v in dmd_pts:
        f = np.zeros((rows, cols))
        f[v - h : v + h + 1, u - h : u + h + 1] = 1
        rig.projector.show(f, "align")
        d = rig.camera.grab() - bg
        if norm is not None:
            d = d / norm
        r, c = np.unravel_index(np.argmax(d), d.shape)
        w = 3 * spot_px
        r0, c0 = max(r - w, 0), max(c - w, 0)
        win = d[r0 : r + w + 1, c0 : c + w + 1]
        win = np.clip(win - 0.5 * win.max(), 0, None)
        rr, cc = np.mgrid[: win.shape[0], : win.shape[1]]
        out.append(
            ((cc * win).sum() / win.sum() + c0 + 0.5, (rr * win).sum() / win.sum() + r0 + 0.5)
        )
    rig.projector.blank()
    return np.asarray(out)


def calibrate_dmd_to_camera(rig: Rig, spot_px: int = 9, inset: float = 0.12) -> Affine:
    """Project spots at known mirrors, find them in the camera, fit an affine."""
    rows, cols = rig.projector.shape
    pts = [
        (int(u), int(v))
        for v in (inset * rows, rows / 2, (1 - inset) * rows)
        for u in (inset * cols, cols / 2, (1 - inset) * cols)
    ]
    cam = project_spots(rig, pts, spot_px)
    src = np.asarray(pts, float) + 0.5
    return fit_affine(src, cam).transform


def fiducial_points(shape: tuple[int, int], inset: float = 0.06) -> list[tuple[int, int]]:
    rows, cols = shape
    return [
        (int(inset * cols), int(inset * rows)),
        (int((1 - inset) * cols), int(inset * rows)),
        (int(cols / 2), int((1 - inset) * rows)),
    ]


def track_dmd_drift(rig: Rig, calib: Calibration) -> tuple[Calibration, float]:
    """Re-measure where the DMD lands in the camera (red fiducials, no exposure) and
    fold any drift (thermal, projector creeping on its mount) into the calibration.
    Returns (updated calibration, drift magnitude in um at the wafer)."""
    pts = fiducial_points(rig.projector.shape)
    cam = project_spots(rig, pts, normalize=True)
    d2c = calib.camera_to_optic.inverse() @ calib.dmd_to_optic
    predicted = d2c.apply(np.asarray(pts, float) + 0.5)
    corr = fit_similarity(predicted, cam, allow_scale=False).transform
    new_d2o = calib.camera_to_optic @ corr @ d2c
    centre = np.array(rig.projector.shape[::-1], float) / 2
    drift = float(np.hypot(*(new_d2o.apply(centre) - calib.dmd_to_optic.apply(centre))))
    return Calibration(new_d2o, calib.camera_to_optic, calib.focus_offset_um), drift


def measure_gray_response(
    rig: Rig, channel: str = "expose", levels: int = 17
) -> tuple[np.ndarray, np.ndarray]:
    """Mean camera signal vs frame value for one channel (do this on a BARE wafer,
    with no resist: on the expose channel the camera sees the exposure light).

    Engines apply gamma, and dither low levels, so "gray 0.5" is rarely half the
    dose. Pass the result to `gray_lut` and the projector backend linearises frames.
    """
    vals = np.linspace(0, 1, levels)
    out = []
    for v in vals:
        rig.projector.show(np.full(rig.projector.shape, v), channel)
        out.append(float(np.mean(rig.camera.grab())))
    rig.projector.blank()
    out = np.asarray(out)
    return vals, (out - out[0]) / max(out[-1] - out[0], 1e-12)


def gray_lut(values: np.ndarray, response: np.ndarray, size: int = 256) -> np.ndarray:
    """Inverse of a measured (monotonised) response: desired linear dose -> frame value."""
    r = np.maximum.accumulate(np.clip(response, 0, 1))
    want = np.linspace(0, 1, size)
    return np.interp(want, r, values)


def calibrate(rig: Rig, focus_offset_um: float = 0.0) -> Calibration:
    """Full calibration on a bare (resist-free or red-safe) wafer.

    focus_offset_um (exposure focus minus red autofocus) cannot be measured with the
    camera: get it from a focus-exposure matrix (docs/05-process.md) and pass it in.
    """
    run_autofocus(rig)
    d2c = calibrate_dmd_to_camera(rig)
    rows, cols = rig.projector.shape
    c0 = d2c.apply((cols / 2, rows / 2))
    # central 60% of the DMD footprint, in camera pixels
    fp = d2c.apply(np.array([[0.2 * cols, 0.2 * rows], [0.8 * cols, 0.8 * rows]]))
    (ca, ra), (cb, rb) = fp.min(0).astype(int), fp.max(0).astype(int)
    lin = calibrate_camera(rig, (slice(ra, rb), slice(ca, cb)))
    m = np.eye(3)
    m[:2, :2] = lin
    m[:2, 2] = -lin @ c0
    cam_to_optic = Affine(m)
    return Calibration(cam_to_optic @ d2c, cam_to_optic, focus_offset_um)
