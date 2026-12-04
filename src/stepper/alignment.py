"""Finding alignment marks in camera images and turning them into transforms.

The stage is allowed to be dumb (tens of um of error). Precision comes from:
camera sees marks -> sub-pixel mark positions -> wafer->stage fit -> the DMD
pattern is re-rendered through that fit. No theta stage, no piezos.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Affine, Fit, fit_affine, fit_similarity
from .patterns import cross_mark, rasterize


def mark_template(camera_pixel_um: float, arm: float = 30.0, width: float = 5.0) -> np.ndarray:
    """A cross mark rendered at camera scale, for matching."""
    half = arm + 4 * width
    n = int(np.ceil(2 * half / camera_pixel_um)) | 1
    t = Affine(
        np.array(
            [
                [1 / camera_pixel_um, 0, n / 2],
                [0, -1 / camera_pixel_um, n / 2],
                [0, 0, 1],
            ]
        )
    )
    return rasterize(cross_mark(0, 0, arm, width), t, (n, n), supersample=4)


def _box_sum(a: np.ndarray, h: int, w: int) -> np.ndarray:
    """Sum over every h x w window (valid region), via an integral image."""
    c = np.pad(a, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return c[h:, w:] - c[:-h, w:] - c[h:, :-w] + c[:-h, :-w]


def ncc(image: np.ndarray, template: np.ndarray) -> np.ndarray:
    """Normalised cross-correlation (valid region). Output[r, c] scores the template
    placed with its top-left corner at (r, c)."""
    img = np.asarray(image, float)
    t = np.asarray(template, float)
    th, tw = t.shape
    t0 = t - t.mean()
    tn = np.sqrt((t0**2).sum())
    H, W = img.shape
    sh, sw = H + th - 1, W + tw - 1
    # convolution with the flipped template == correlation with the template
    corr = np.real(np.fft.ifft2(np.fft.fft2(img, (sh, sw)) * np.fft.fft2(t0[::-1, ::-1], (sh, sw))))
    corr = corr[th - 1 : H, tw - 1 : W]
    s1 = _box_sum(img, th, tw)
    s2 = _box_sum(img**2, th, tw)
    var = np.maximum(s2 - s1**2 / (th * tw), 1e-12)
    return corr / (np.sqrt(var) * tn + 1e-12)


def _subpixel_peak(score: np.ndarray, r: int, c: int) -> tuple[float, float]:
    def para(a: float, b: float, d: float) -> float:
        den = a - 2 * b + d
        return 0.0 if abs(den) < 1e-12 else 0.5 * (a - d) / den

    dr = para(score[r - 1, c], score[r, c], score[r + 1, c]) if 0 < r < score.shape[0] - 1 else 0
    dc = para(score[r, c - 1], score[r, c], score[r, c + 1]) if 0 < c < score.shape[1] - 1 else 0
    return r + dr, c + dc


@dataclass(frozen=True)
class MarkHit:
    col: float  # camera px, centre of mark
    row: float
    score: float


def find_mark(image: np.ndarray, template: np.ndarray, polarity: str = "either") -> MarkHit:
    """Locate the template centre in `image` to sub-pixel precision.

    polarity: "bright" (mark brighter than background), "dark", or "either".
    """
    s = ncc(image, template)
    if polarity == "dark":
        s = -s
    elif polarity == "either":
        s = np.abs(s)
    r, c = np.unravel_index(np.argmax(s), s.shape)
    rr, cc = _subpixel_peak(s, int(r), int(c))
    th, tw = template.shape
    # continuous pixel coordinates (pixel k spans [k, k+1)), matching mark_template,
    # whose centre is at (tw/2, th/2)
    return MarkHit(col=cc + tw / 2, row=rr + th / 2, score=float(s[r, c]))


def refine_cross(image: np.ndarray, hit: MarkHit, arm_px: float, width_px: float) -> MarkHit:
    """Sub-pixel centre of a cross mark from the centroids of its two bars.

    Correlation peaks interpolated with a parabola are biased toward whole pixels
    ("pixel locking") whenever the template does not exactly match the printed mark.
    Bar centroids are unbiased for any symmetric blur, scale error or polarity, and
    averaging the arms on both sides of the centre cancels small rotations.
    """
    img = np.asarray(image, float)
    h, w = img.shape
    c0, r0 = hit.col, hit.row
    near, far = 1.5 * width_px, 0.85 * arm_px
    half = 2.5 * width_px

    def centroid(profile: np.ndarray, start: int) -> float:
        base = np.median(np.concatenate([profile[:3], profile[-3:]]))
        p = profile - base
        if abs(p.min()) > abs(p.max()):  # dark mark on bright background
            p = -p
        p = np.clip(p - 0.2 * p.max(), 0, None)
        return start + float((p * (np.arange(len(p)) + 0.5)).sum() / max(p.sum(), 1e-12))

    def band(a: float, b: float) -> np.ndarray:
        idx = np.r_[int(a - far) : int(a - near), int(a + near) + 1 : int(a + far) + 1]
        return idx[(idx >= 0) & (idx < b)]

    rows = band(r0, h)
    x0, x1 = max(int(c0 - half), 0), min(int(c0 + half) + 1, w)
    cols = band(c0, w)
    y0, y1 = max(int(r0 - half), 0), min(int(r0 + half) + 1, h)
    if len(rows) < 3 or len(cols) < 3 or x1 - x0 < 7 or y1 - y0 < 7:
        return hit
    cx = centroid(img[rows, x0:x1].mean(0), x0)
    cy = centroid(img[y0:y1, cols].mean(1), y0)
    return MarkHit(col=cx, row=cy, score=hit.score)


def phase_correlate(a: np.ndarray, b: np.ndarray, window: bool = True) -> tuple[float, float]:
    """Shift (drow, dcol) such that b ~= a shifted by (drow, dcol). Sub-pixel.

    A Hann window suppresses the image borders so they do not lock the peak at zero.
    """
    a = np.asarray(a, float) - np.mean(a)
    b = np.asarray(b, float) - np.mean(b)
    if window:
        w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
        a, b = a * w, b * w
    fa, fb = np.fft.fft2(a), np.fft.fft2(b)
    r = fb * np.conj(fa)
    r /= np.abs(r) + 1e-12
    c = np.fft.fftshift(np.real(np.fft.ifft2(r)))
    i, j = np.unravel_index(np.argmax(c), c.shape)
    ii, jj = _subpixel_peak(c, int(i), int(j))
    return float(ii - c.shape[0] // 2), float(jj - c.shape[1] // 2)


@dataclass
class AlignmentResult:
    wafer_to_stage: Affine
    fit: Fit
    measured_stage_xy: np.ndarray
    nominal_wafer_xy: np.ndarray

    def report(self) -> str:
        t = self.wafer_to_stage
        sx, sy = t.scale
        return (
            f"marks={len(self.nominal_wafer_xy)} rot={np.degrees(t.rotation_rad) * 60:.2f} arcmin "
            f"scale=({(sx - 1) * 1e6:+.0f}, {(sy - 1) * 1e6:+.0f}) ppm "
            f"offset=({t.offset[0]:.2f}, {t.offset[1]:.2f}) um "
            f"residual rms={self.fit.rms * 1000:.0f} nm max={self.fit.max * 1000:.0f} nm"
        )


def solve_alignment(
    nominal_wafer_xy: np.ndarray, measured_stage_xy: np.ndarray, model: str = "auto"
) -> AlignmentResult:
    """Fit wafer->stage from mark positions. model: rigid, similarity, affine, auto."""
    src = np.asarray(nominal_wafer_xy, float)
    dst = np.asarray(measured_stage_xy, float)
    if model == "affine" or (model == "auto" and len(src) >= 4):
        fit = fit_affine(src, dst)
    elif model == "rigid":
        fit = fit_similarity(src, dst, allow_scale=False)
    else:
        fit = fit_similarity(src, dst)
    return AlignmentResult(fit.transform, fit, dst, src)


def camera_hit_to_stage(
    hit: MarkHit, camera_to_optic: Affine, stage_xy: tuple[float, float]
) -> np.ndarray:
    """A mark seen at camera (col,row) while the stage is at stage_xy -> stage-frame um."""
    o = camera_to_optic.apply((hit.col, hit.row))
    return o + np.asarray(stage_xy, float)


__all__ = [
    "AlignmentResult",
    "MarkHit",
    "camera_hit_to_stage",
    "find_mark",
    "mark_template",
    "ncc",
    "phase_correlate",
    "solve_alignment",
]
