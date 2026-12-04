"""Layouts (polygons in wafer micrometres) and rasterisation into DMD frames.

Rasterisation is supersampled, so a polygon edge that falls between mirrors becomes
a gray mirror. With incoherent projection that gray level moves the printed edge
continuously (see `stepper.imaging.edge_shift_vs_gray`): placement resolution is
much finer than the mirror pitch, and digital alignment can correct sub-pixel
errors without any precision mechanics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .geometry import Affine


@dataclass
class Layout:
    polygons: list[np.ndarray] = field(default_factory=list)  # each (N, 2), um

    def add(self, *polys: np.ndarray) -> Layout:
        self.polygons.extend(np.asarray(p, float) for p in polys)
        return self

    def extend(self, other: Layout) -> Layout:
        self.polygons.extend(other.polygons)
        return self

    def transformed(self, t: Affine) -> Layout:
        return Layout([t.apply(p) for p in self.polygons])

    def translated(self, dx: float, dy: float) -> Layout:
        return self.transformed(Affine.translation(dx, dy))

    def bounds(self) -> tuple[float, float, float, float]:
        if not self.polygons:
            return (0.0, 0.0, 0.0, 0.0)
        pts = np.vstack(self.polygons)
        return (*pts.min(0), *pts.max(0))

    def __len__(self) -> int:
        return len(self.polygons)


# ---------------------------------------------------------------------------
# Primitives
# ---------------------------------------------------------------------------


def rect(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)


def centered_rect(cx: float, cy: float, w: float, h: float) -> np.ndarray:
    return rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def cross_mark(cx: float, cy: float, arm: float = 40.0, width: float = 6.0) -> Layout:
    """Plus-shaped alignment mark. Arms extend `arm` um from the centre."""
    return Layout([centered_rect(cx, cy, 2 * arm, width), centered_rect(cx, cy, width, 2 * arm)])


def frame_mark(cx: float, cy: float, size: float, width: float) -> Layout:
    """Hollow square (box-in-box overlay: outer on layer N, inner on layer N+1)."""
    h = size / 2
    return Layout(
        [
            rect(cx - h, cy + h - width, cx + h, cy + h),
            rect(cx - h, cy - h, cx + h, cy - h + width),
            rect(cx - h, cy - h + width, cx - h + width, cy + h - width),
            rect(cx + h - width, cy - h + width, cx + h, cy + h - width),
        ]
    )


def line_space(
    x0: float, y0: float, width: float, n: int = 5, length: float = 20.0, vertical: bool = True
) -> Layout:
    lay = Layout()
    for k in range(n):
        o = k * 2 * width
        if vertical:
            lay.add(rect(x0 + o, y0, x0 + o + width, y0 + length))
        else:
            lay.add(rect(x0, y0 + o, x0 + length, y0 + o + width))
    return lay


def siemens_star(cx: float, cy: float, radius: float, spokes: int = 24) -> Layout:
    lay = Layout()
    for k in range(spokes):
        a0 = 2 * math.pi * k / spokes
        a1 = a0 + math.pi / spokes
        lay.add(
            np.array(
                [
                    [cx, cy],
                    [cx + radius * math.cos(a0), cy + radius * math.sin(a0)],
                    [cx + radius * math.cos(a1), cy + radius * math.sin(a1)],
                ]
            )
        )
    return lay


def vernier(
    cx: float, cy: float, pitch: float, width: float, n: int = 11, length: float = 15.0
) -> Layout:
    """Vertical bars centred on cx with the given pitch (pair with pitch+delta on the
    next layer: the bar pair that lines up reads off the overlay error)."""
    lay = Layout()
    for k in range(-(n // 2), n // 2 + 1):
        x = cx + k * pitch
        lay.add(rect(x - width / 2, cy, x + width / 2, cy + length))
    return lay


# ---------------------------------------------------------------------------
# Test dies
# ---------------------------------------------------------------------------

MARK_INSET = 45.0


def die_marks(w: float, h: float, inset: float = MARK_INSET) -> list[tuple[float, float]]:
    """Nominal alignment-mark centres for a w x h die with origin at the die centre."""
    return [
        (-w / 2 + inset, -h / 2 + inset),
        (w / 2 - inset, -h / 2 + inset),
        (w / 2 - inset, h / 2 - inset),
        (-w / 2 + inset, h / 2 - inset),
    ]


def reticle_layer1(w: float = 400.0, h: float = 220.0) -> Layout:
    """First layer of the characterisation die: marks, ladders, star, outer boxes."""
    lay = Layout()
    for cx, cy in die_marks(w, h):
        lay.extend(cross_mark(cx, cy, arm=30, width=5))
    # resolution ladder: vertical and horizontal L/S groups, widths in um
    widths = [0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 3.0, 5.0]
    x = -w / 2 + 90
    for wd in widths:
        lay.extend(line_space(x, -30, wd, n=5, length=20))
        lay.extend(line_space(x, 0, wd, n=5, length=20, vertical=False))
        x += max(10 * wd, 8) + 6
    lay.extend(siemens_star(w / 2 - 110, 30, 30))
    lay.extend(frame_mark(-60, h / 2 - 40, 24, 3))
    lay.extend(vernier(30, h / 2 - 50, pitch=4.0, width=2.0))
    return lay


def reticle_layer2(w: float = 400.0, h: float = 220.0) -> Layout:
    """Second layer: inner box and the matching vernier for overlay readout."""
    lay = Layout()
    lay.add(centered_rect(-60, h / 2 - 40, 10, 10))
    lay.extend(vernier(30, h / 2 - 50 + 16, pitch=4.2, width=2.0))
    return lay


# ---------------------------------------------------------------------------
# Rasterisation
# ---------------------------------------------------------------------------


def fill_polygon(canvas: np.ndarray, pts: np.ndarray) -> None:
    """Set canvas pixels whose *centres* lie inside polygon `pts` (continuous pixel
    coordinates, pixel k spans [k, k+1)). Even-odd rule, exact centre sampling."""
    h, w = canvas.shape
    p = np.asarray(pts, float)
    q = np.roll(p, -1, axis=0)
    r0 = max(int(np.floor(p[:, 1].min() - 0.5)), 0)
    r1 = min(int(np.ceil(p[:, 1].max() - 0.5)) + 1, h)
    if r1 <= r0:
        return
    yc = np.arange(r0, r1) + 0.5
    y0, y1 = p[:, 1][None, :], q[:, 1][None, :]
    x0, x1 = p[:, 0][None, :], q[:, 0][None, :]
    yy = yc[:, None]
    crosses = (y0 <= yy) != (y1 <= yy)  # half-open: no double counting at vertices
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = x0 + (yy - y0) * (x1 - x0) / (y1 - y0)
    # first pixel whose centre is right of each crossing
    k = np.clip(np.ceil(xi - 0.5), 0, w).astype(int)
    diff = np.zeros((r1 - r0, w + 1), np.int32)
    rows_idx = np.broadcast_to(np.arange(r1 - r0)[:, None], k.shape)
    np.add.at(diff, (rows_idx[crosses], k[crosses]), 1)
    inside = (np.cumsum(diff[:, :w], axis=1) & 1).astype(bool)
    canvas[r0:r1] |= inside


def rasterize(
    layout: Layout,
    wafer_to_dmd: Affine,
    shape: tuple[int, int],
    supersample: int = 8,
    binary: bool = False,
) -> np.ndarray:
    """Render polygons (wafer um) into a DMD frame of `shape` (rows, cols), values 0..1.

    Mirror (row, col) covers the continuous square [col, col+1) x [row, row+1); its
    value is the fraction of its area covered (supersample^2 centre samples).
    Overlapping polygons are unioned.
    """
    rows, cols = shape
    s = supersample
    canvas = np.zeros((rows * s, cols * s), bool)
    for poly in layout.polygons:
        fill_polygon(canvas, wafer_to_dmd.apply(poly) * s)
    a = canvas.reshape(rows, s, cols, s).mean(axis=(1, 3))
    return (a >= 0.5).astype(float) if binary else a


def rasterize_window(
    layout: Layout,
    x0: float,
    y0: float,
    width: float,
    height: float,
    pixel_um: float,
    supersample: int = 4,
) -> np.ndarray:
    """Render a wafer-frame window to an image (row 0 = top = y0+height)."""
    cols = int(round(width / pixel_um))
    rows = int(round(height / pixel_um))
    t = Affine(
        np.array(
            [
                [1 / pixel_um, 0, -x0 / pixel_um],
                [0, -1 / pixel_um, (y0 + height) / pixel_um],
                [0, 0, 1],
            ]
        )
    )
    return rasterize(layout, t, (rows, cols), supersample=supersample)


def load_gds(path: str, cell: str | None = None, layer: int | None = None) -> Layout:
    """Import polygons from a GDSII file (requires `pip install gdstk`). Units -> um."""
    import gdstk  # optional dependency

    lib = gdstk.read_gds(path)
    top = lib[cell] if cell else lib.top_level()[0]
    scale = lib.unit / 1e-6
    lay = Layout()
    for poly in top.get_polygons():
        if layer is None or poly.layer == layer:
            lay.add(np.asarray(poly.points) * scale)
    return lay


def save_frame(frame: np.ndarray, path: str) -> None:
    Image.fromarray(np.clip(frame * 255, 0, 255).astype(np.uint8)).save(path)
