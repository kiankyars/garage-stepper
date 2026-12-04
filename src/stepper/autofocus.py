"""Through-the-lens autofocus.

Project a red (non-exposing) pattern through the same optics and look at it with
the camera. The camera is parfocal with the DMD, so the reflected pattern is sharpest
exactly when the wafer is at best *projection* focus - the metric measures the thing
we care about directly. A fixed calibration offset handles the objective's
longitudinal chromatic shift between red and the exposure wavelength.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


def laplacian_variance(img: np.ndarray) -> float:
    a = np.asarray(img, float)
    lap = -4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]
    return float(lap.var() / max(a.mean() ** 2, 1e-12))


def brenner(img: np.ndarray) -> float:
    a = np.asarray(img, float)
    return float(((a[:, 2:] - a[:, :-2]) ** 2).mean() / max(a.mean() ** 2, 1e-12))


def normalized_variance(img: np.ndarray) -> float:
    a = np.asarray(img, float)
    return float(a.var() / max(a.mean(), 1e-12))


METRICS: dict[str, Callable[[np.ndarray], float]] = {
    "laplacian": laplacian_variance,
    "brenner": brenner,
    "nvar": normalized_variance,
}


@dataclass
class FocusResult:
    best_z: float
    zs: np.ndarray
    scores: np.ndarray


def _refine_peak(zs: np.ndarray, scores: np.ndarray) -> float:
    """Fit a parabola to the top of the curve (log-scores ~ Gaussian peak)."""
    i = int(np.argmax(scores))
    lo, hi = max(0, i - 2), min(len(zs), i + 3)
    if hi - lo < 3:
        return float(zs[i])
    y = np.log(np.maximum(scores[lo:hi], 1e-12))
    a, b, _ = np.polyfit(zs[lo:hi], y, 2)
    if a >= 0:
        return float(zs[i])
    z = -b / (2 * a)
    return float(np.clip(z, zs[lo], zs[hi - 1]))


def autofocus(
    move_z: Callable[[float], None],
    grab: Callable[[], np.ndarray],
    center_z: float,
    span_um: float = 40.0,
    coarse_step_um: float = 4.0,
    fine_step_um: float = 0.5,
    metric: str = "brenner",
) -> FocusResult:
    """Coarse scan, then fine scan around the coarse peak, then sub-step refinement.

    Scans always run in +z so a backlash-prone axis approaches from one side.
    """
    f = METRICS[metric]

    def scan(zs: np.ndarray) -> np.ndarray:
        out = []
        for z in zs:
            move_z(float(z))
            out.append(f(grab()))
        return np.asarray(out)

    zc = np.arange(center_z - span_um / 2, center_z + span_um / 2 + 1e-9, coarse_step_um)
    sc = scan(zc)
    z0 = float(zc[int(np.argmax(sc))])
    zf = np.arange(z0 - 2 * coarse_step_um, z0 + 2 * coarse_step_um + 1e-9, fine_step_um)
    sf = scan(zf)
    best = _refine_peak(zf, sf)
    move_z(best)
    return FocusResult(best, np.concatenate([zc, zf]), np.concatenate([sc, sf]))


@dataclass(frozen=True)
class FocusPlane:
    """z = a*x + b*y + c over the stage frame (the wafer is never perfectly level)."""

    a: float
    b: float
    c: float

    def z(self, x: float, y: float) -> float:
        return self.a * x + self.b * y + self.c

    @property
    def tilt_urad(self) -> float:
        return float(np.hypot(self.a, self.b) * 1e6)

    @staticmethod
    def fit(points: np.ndarray) -> FocusPlane:
        p = np.asarray(points, float)
        a = np.column_stack([p[:, 0], p[:, 1], np.ones(len(p))])
        sol, *_ = np.linalg.lstsq(a, p[:, 2], rcond=None)
        return FocusPlane(*map(float, sol))
