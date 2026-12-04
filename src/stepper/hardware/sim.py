"""A simulated stepper: imperfect stage, tilted wafer, rotated DMD and camera,
chromatic focus offset, a resist that accumulates dose, and a develop step.

It exists so the full control stack (calibration -> alignment -> autofocus ->
exposure -> overlay) can be developed and tested before any hardware exists, and so
regressions show up in CI. It is deliberately *not* an optical-accuracy model; use
`stepper.imaging` for that.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..geometry import Affine


@dataclass
class SimConfig:
    dmd_shape: tuple[int, int] = (480, 854)  # DLP2010
    dmd_pixel_um: float = 0.54
    dmd_rotation_deg: float = 0.35  # DMD not square to the stage axes
    camera_shape: tuple[int, int] = (480, 640)
    camera_pixel_um: float = 1.0
    camera_rotation_deg: float = -0.8
    camera_flip_y: bool = True  # image rows run downward
    camera_center_offset_px: tuple[float, float] = (14.0, -9.0)
    wafer_extent_um: tuple[float, float] = (1800.0, 1200.0)
    grid_um: float = 0.5
    stage_error_um: float = 3.0  # 1-sigma random positioning error per move
    backlash_um: float = 4.0
    z_error_um: float = 0.05
    wafer_tilt: tuple[float, float] = (1.5e-3, -0.8e-3)  # dz/dx, dz/dy
    wafer_z0_um: float = 3.0
    chromatic_offset_um: float = 1.2  # exposure focus - red focus
    psf_sigma_um: float = 0.3
    blur_per_um_defocus: float = 0.25  # ~NA
    irradiance_mw_cm2: float = 80.0
    reload_rotation_deg: float = 0.6
    reload_offset_um: float = 60.0
    noise: float = 0.01
    dmd_drift_um_per_exposure: tuple[float, float] = (0.0, 0.0)  # thermal creep
    seed: int = 1


def gaussian_blur(a: np.ndarray, sigma_px: float) -> np.ndarray:
    if sigma_px < 0.3:
        return a
    pad = int(math.ceil(3 * sigma_px))
    p = np.pad(a, pad, mode="edge")
    fy = np.fft.fftfreq(p.shape[0])[:, None]
    fx = np.fft.rfftfreq(p.shape[1])[None, :]
    g = np.exp(-2 * (math.pi * sigma_px) ** 2 * (fx**2 + fy**2))
    out = np.fft.irfft2(np.fft.rfft2(p) * g, s=p.shape)
    return out[pad:-pad, pad:-pad]


def _sample(img: np.ndarray, cols: np.ndarray, rows: np.ndarray, bilinear: bool) -> np.ndarray:
    """Sample img at continuous (col,row) where pixel k spans [k, k+1). Outside -> 0."""
    h, w = img.shape
    x = cols - 0.5
    y = rows - 0.5
    if not bilinear:
        xi = np.floor(cols).astype(int)
        yi = np.floor(rows).astype(int)
        ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        out = np.zeros(cols.shape)
        out[ok] = img[yi[ok], xi[ok]]
        return out
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    out = np.zeros(cols.shape)
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            xi, yi = x0 + dx, y0 + dy
            ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
            out[ok] += (wx * wy)[ok] * img[yi[ok], xi[ok]]
    return out


@dataclass
class SimWorld:
    cfg: SimConfig = field(default_factory=SimConfig)

    def __post_init__(self) -> None:
        c = self.cfg
        self.rng = np.random.default_rng(c.seed)
        w, h = c.wafer_extent_um
        self.cols = int(round(w / c.grid_um))
        self.rows = int(round(h / c.grid_um))
        # wafer um -> raster (col,row); wafer origin at raster centre, y up
        self.wafer_to_raster = Affine(
            np.array(
                [[1 / c.grid_um, 0, self.cols / 2], [0, -1 / c.grid_um, self.rows / 2], [0, 0, 1]]
            )
        )
        # Bare resist-coated wafer plus sparse ~1 um particles/defects, so image
        # correlation has something to lock onto (as on a real wafer).
        dust = np.zeros((self.rows, self.cols), np.float32)
        n = int(w * h / 150)
        rr = self.rng.integers(0, self.rows, n)
        cc = self.rng.integers(0, self.cols, n)
        dust[rr, cc] = self.rng.uniform(1.0, 3.0, n)
        self.reflect = (0.35 + gaussian_blur(dust, 1.0 / c.grid_um)).astype(np.float32)
        self.dose = np.zeros((self.rows, self.cols), np.float32)
        self.layers: list[np.ndarray] = []
        self.wafer_to_stage = Affine.identity()  # true; unknown to the controller

        # True optics (the controller has to *measure* these)
        self.dmd_to_optic = Affine.from_params(
            scale=c.dmd_pixel_um,
            rotation_rad=math.radians(c.dmd_rotation_deg),
            flip_y=True,
        ) @ Affine.translation(-c.dmd_shape[1] / 2, -c.dmd_shape[0] / 2)
        ch, cw = c.camera_shape
        self.camera_to_optic = Affine.from_params(
            scale=c.camera_pixel_um,
            rotation_rad=math.radians(c.camera_rotation_deg),
            flip_y=c.camera_flip_y,
        ) @ Affine.translation(
            -cw / 2 - c.camera_center_offset_px[0], -ch / 2 - c.camera_center_offset_px[1]
        )

        self.stage_actual = np.zeros(3)
        self.stage_reported = np.zeros(3)
        self._last_dir = np.zeros(2)
        self.shown: tuple[np.ndarray, str] | None = None

    # ------------------------------------------------------------------ wafer
    def surface_z(self, q: np.ndarray) -> float:
        """Height of the wafer surface under stage-frame point q."""
        a, b = self.cfg.wafer_tilt
        return a * q[0] + b * q[1] + self.cfg.wafer_z0_um

    def red_defocus(self) -> float:
        q = self.stage_actual[:2]
        return float(self.stage_actual[2] + self.surface_z(q))

    def reload(self) -> None:
        """Take the wafer out (develop/etch) and put it back: new unknown placement."""
        c = self.cfg
        rot = math.radians(self.rng.uniform(-1, 1) * c.reload_rotation_deg)
        off = self.rng.uniform(-1, 1, 2) * c.reload_offset_um
        self.wafer_to_stage = Affine.from_params(rotation_rad=rot, translation=tuple(off))

    def develop(self, dose_to_clear: float) -> np.ndarray:
        """Positive resist: cleared where dose >= dose_to_clear. The pattern is then
        'transferred' (becomes a reflective feature) and the wafer is re-coated."""
        printed = self.dose >= dose_to_clear
        self.layers.append(printed)
        self.reflect = np.where(printed, np.float32(0.8), self.reflect)
        self.dose[:] = 0
        return printed

    # ------------------------------------------------------------------ geometry
    def _optic_to_raster(self) -> Affine:
        """optic um -> raster px for the *actual* current stage position."""
        s = self.stage_actual[:2]
        return self.wafer_to_raster @ self.wafer_to_stage.inverse() @ Affine.translation(*s)

    # ------------------------------------------------------------------ devices
    def camera_image(self) -> np.ndarray:
        c = self.cfg
        h, w = c.camera_shape
        cc, rr = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
        pts = np.column_stack([cc.ravel(), rr.ravel()])
        optic = self.camera_to_optic.apply(pts)
        rp = self._optic_to_raster().apply(optic)
        refl = _sample(self.reflect, rp[:, 0], rp[:, 1], bilinear=True).reshape(h, w)

        light = np.full((h, w), 0.05)
        if self.shown is not None and self.shown[1] == "align":
            frame = self.shown[0]
            d = self.dmd_to_optic.inverse().apply(optic)
            proj = _sample(frame, d[:, 0], d[:, 1], bilinear=False).reshape(h, w)
            light = light + proj

        dz = abs(self.red_defocus())
        sigma_px = (0.6 + c.blur_per_um_defocus * dz) / c.camera_pixel_um
        light = gaussian_blur(light, sigma_px)
        img = gaussian_blur(refl * light, sigma_px)
        img = img + self.rng.normal(0, c.noise, img.shape)
        return img.astype(np.float32)

    def expose(self, frame: np.ndarray, seconds: float) -> None:
        c = self.cfg
        rows, cols = frame.shape
        corners = np.array([[0, 0], [cols, 0], [cols, rows], [0, rows]], float)
        o2r = self._optic_to_raster()
        rc = o2r.apply(self.dmd_to_optic.apply(corners))
        c0, r0 = np.floor(rc.min(0)).astype(int) - 4
        c1, r1 = np.ceil(rc.max(0)).astype(int) + 4
        c0, r0 = max(c0, 0), max(r0, 0)
        c1, r1 = min(c1, self.cols), min(r1, self.rows)
        if c1 <= c0 or r1 <= r0:
            return
        cc, rr = np.meshgrid(np.arange(c0, c1) + 0.5, np.arange(r0, r1) + 0.5)
        pts = np.column_stack([cc.ravel(), rr.ravel()])
        d = (self.dmd_to_optic.inverse() @ o2r.inverse()).apply(pts)
        inten = _sample(frame, d[:, 0], d[:, 1], bilinear=True).reshape(cc.shape)
        dz = abs(self.red_defocus() - c.chromatic_offset_um)
        sigma = math.hypot(c.psf_sigma_um, c.blur_per_um_defocus * dz) / c.grid_um
        inten = gaussian_blur(inten, sigma)
        self.dose[r0:r1, c0:c1] += (c.irradiance_mw_cm2 * seconds * inten).astype(np.float32)
        if any(c.dmd_drift_um_per_exposure):
            self.dmd_to_optic = Affine.translation(*c.dmd_drift_um_per_exposure) @ self.dmd_to_optic

    # ------------------------------------------------------------------ stage
    def move(self, x: float | None, y: float | None, z: float | None) -> None:
        c = self.cfg
        tgt = self.stage_reported.copy()
        for i, v in enumerate((x, y, z)):
            if v is not None:
                tgt[i] = v
        delta = tgt[:2] - self.stage_reported[:2]
        actual = tgt.copy()
        for i in range(2):
            if abs(delta[i]) > 1e-9:
                self._last_dir[i] = np.sign(delta[i])
                actual[i] += self.rng.normal(0, c.stage_error_um)
                actual[i] -= self._last_dir[i] * c.backlash_um / 2  # lags behind
            else:
                actual[i] = self.stage_actual[i]
        if z is not None:
            actual[2] = tgt[2] + self.rng.normal(0, c.z_error_um)
        else:
            actual[2] = self.stage_actual[2]
        self.stage_reported = tgt
        self.stage_actual = actual


class SimStage:
    """Same anti-backlash strategy as GrblStage: always approach from the - side."""

    def __init__(self, world: SimWorld, approach_um: float = 30.0):
        self.w = world
        self.approach = approach_um

    def move_to(self, x: float | None = None, y: float | None = None, z: float | None = None):
        if x is not None or y is not None:
            self.w.move(
                None if x is None else x - self.approach,
                None if y is None else y - self.approach,
                None,
            )
        self.w.move(x, y, z)

    def position(self) -> tuple[float, float, float]:
        return tuple(float(v) for v in self.w.stage_reported)  # type: ignore[return-value]

    def home(self) -> None:
        self.w.move(0.0, 0.0, 0.0)


class SimProjector:
    def __init__(self, world: SimWorld):
        self.w = world
        self.shape = world.cfg.dmd_shape

    def show(self, frame: np.ndarray, channel: str = "align") -> None:
        self.w.shown = (np.asarray(frame, float), channel)

    def blank(self) -> None:
        self.w.shown = None

    def expose(self, frame: np.ndarray, seconds: float) -> None:
        self.w.expose(np.asarray(frame, float), seconds)


class SimCamera:
    def __init__(self, world: SimWorld):
        self.w = world
        self.shape = world.cfg.camera_shape

    def grab(self) -> np.ndarray:
        return self.w.camera_image()


def sim_rig(cfg: SimConfig | None = None):
    from .base import Rig

    world = SimWorld(cfg or SimConfig())
    return world, Rig(SimStage(world), SimProjector(world), SimCamera(world))
