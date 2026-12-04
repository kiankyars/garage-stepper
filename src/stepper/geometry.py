"""2-D affine transforms and least-squares fitting.

Coordinate frames used throughout the code base:

* wafer   (um)  - fixed to the wafer, defined by its alignment marks; x right, y up.
* stage   (um)  - stage readout. The stage position is "which stage-frame point is
                  currently under the optical axis".
* optic   (um)  - wafer plane relative to the optical axis, axes parallel to stage.
                  A stage-frame point q is seen at  optic = q - stage_position.
* dmd     (px)  - (col, row) of DMD mirrors.
* camera  (px)  - (col, row) of camera pixels.

The whole trick of a maskless stepper is that dmd -> wafer is just a composition of
these transforms, so alignment errors are corrected by re-rendering the pattern
instead of by moving precision mechanics.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Affine:
    m: np.ndarray  # 3x3 homogeneous

    @staticmethod
    def identity() -> Affine:
        return Affine(np.eye(3))

    @staticmethod
    def from_params(
        scale: float | tuple[float, float] = 1.0,
        rotation_rad: float = 0.0,
        translation: tuple[float, float] = (0.0, 0.0),
        flip_y: bool = False,
    ) -> Affine:
        sx, sy = (scale, scale) if np.isscalar(scale) else scale
        if flip_y:
            sy = -sy
        c, s = math.cos(rotation_rad), math.sin(rotation_rad)
        m = np.array(
            [[c * sx, -s * sy, translation[0]], [s * sx, c * sy, translation[1]], [0, 0, 1.0]]
        )
        return Affine(m)

    @staticmethod
    def translation(dx: float, dy: float) -> Affine:
        return Affine.from_params(translation=(dx, dy))

    def __matmul__(self, other: Affine) -> Affine:
        """(a @ b)(p) == a(b(p))"""
        return Affine(self.m @ other.m)

    def inverse(self) -> Affine:
        return Affine(np.linalg.inv(self.m))

    def apply(self, pts: np.ndarray | tuple[float, float]) -> np.ndarray:
        p = np.atleast_2d(np.asarray(pts, dtype=float))
        out = p @ self.m[:2, :2].T + self.m[:2, 2]
        return out[0] if np.ndim(pts) == 1 else out

    def apply_vector(self, v: np.ndarray | tuple[float, float]) -> np.ndarray:
        return np.asarray(v, float) @ self.m[:2, :2].T

    @property
    def rotation_rad(self) -> float:
        return math.atan2(self.m[1, 0], self.m[0, 0])

    @property
    def scale(self) -> tuple[float, float]:
        a = self.m[:2, :2]
        return (float(np.hypot(a[0, 0], a[1, 0])), float(np.hypot(a[0, 1], a[1, 1])))

    @property
    def offset(self) -> np.ndarray:
        return self.m[:2, 2].copy()

    def to_list(self) -> list[list[float]]:
        return self.m[:2].tolist()

    @staticmethod
    def from_list(rows: list[list[float]]) -> Affine:
        return Affine(np.vstack([np.asarray(rows, float), [0, 0, 1]]))

    def __repr__(self) -> str:
        sx, sy = self.scale
        return (
            f"Affine(scale=({sx:.6g}, {sy:.6g}), rot={math.degrees(self.rotation_rad):.4f} deg, "
            f"offset=({self.m[0, 2]:.4g}, {self.m[1, 2]:.4g}))"
        )


@dataclass(frozen=True)
class Fit:
    transform: Affine
    residuals: np.ndarray  # per-point (dx, dy) in destination units

    @property
    def rms(self) -> float:
        return float(np.sqrt(np.mean(np.sum(self.residuals**2, axis=1))))

    @property
    def max(self) -> float:
        return float(np.max(np.hypot(self.residuals[:, 0], self.residuals[:, 1])))


def fit_affine(src: np.ndarray, dst: np.ndarray) -> Fit:
    """Full 6-parameter affine, least squares. Needs >= 3 non-collinear points."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    if len(src) < 3:
        return fit_similarity(src, dst)
    a = np.hstack([src, np.ones((len(src), 1))])
    sol, *_ = np.linalg.lstsq(a, dst, rcond=None)
    m = np.vstack([sol.T, [0, 0, 1]])
    t = Affine(m)
    return Fit(t, dst - t.apply(src))


def fit_similarity(src: np.ndarray, dst: np.ndarray, allow_scale: bool = True) -> Fit:
    """Rotation + translation (+ uniform scale), Umeyama. Works with 2 points."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    if len(src) == 1:
        t = Affine.translation(*(dst[0] - src[0]))
        return Fit(t, dst - t.apply(src))
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s0, d0 = src - mu_s, dst - mu_d
    cov = d0.T @ s0 / len(src)
    u, d, vt = np.linalg.svd(cov)
    sign = np.eye(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        sign[1, 1] = -1
    r = u @ sign @ vt
    var_s = (s0**2).sum() / len(src)
    c = float(np.trace(np.diag(d) @ sign) / var_s) if allow_scale else 1.0
    m = np.eye(3)
    m[:2, :2] = c * r
    m[:2, 2] = mu_d - c * r @ mu_s
    t = Affine(m)
    return Fit(t, dst - t.apply(src))


@dataclass
class Calibration:
    """Everything measured once per build (and re-checked occasionally)."""

    dmd_to_optic: Affine  # DMD px -> um at wafer, relative to optical axis
    camera_to_optic: Affine  # camera px -> um at wafer, relative to optical axis
    focus_offset_um: float = 0.0  # best exposure focus minus best red-autofocus z

    def save(self, path: str) -> None:
        with open(path, "w") as f:
            json.dump(
                {
                    "dmd_to_optic": self.dmd_to_optic.to_list(),
                    "camera_to_optic": self.camera_to_optic.to_list(),
                    "focus_offset_um": self.focus_offset_um,
                },
                f,
                indent=2,
            )

    @staticmethod
    def load(path: str) -> Calibration:
        with open(path) as f:
            d = json.load(f)
        return Calibration(
            Affine.from_list(d["dmd_to_optic"]),
            Affine.from_list(d["camera_to_optic"]),
            float(d.get("focus_offset_um", 0.0)),
        )

    @property
    def dmd_pixel_um(self) -> tuple[float, float]:
        return self.dmd_to_optic.scale

    @property
    def camera_pixel_um(self) -> tuple[float, float]:
        return self.camera_to_optic.scale


def wafer_to_dmd(
    calib: Calibration, wafer_to_stage: Affine, stage_xy: tuple[float, float]
) -> Affine:
    """The transform used to render a layout (wafer um) into a DMD frame (px)."""
    optic_from_stage = Affine.translation(-stage_xy[0], -stage_xy[1])
    return calib.dmd_to_optic.inverse() @ optic_from_stage @ wafer_to_stage
