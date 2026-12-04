"""Scalar diffraction simulation of a DMD pattern projected onto resist.

Model
-----
* The DMD frame (values 0..1; gray = time-averaged PWM duty) is upsampled onto a
  fine simulation grid at the *wafer* scale (pixel pitch / reduction).
* Imaging is through a circular pupil of radius NA/lambda with optional defocus.
* Illumination: a projector engine overfills the objective pupil by ~8x
  (sigma >> 1), so the default is fully incoherent imaging (I = m * |PSF|^2).
  Partially coherent (Abbe, source-point sum) is available for sigma <= ~1.5,
  e.g. if you stop down the illuminator or use a laser.
* Resist: a dose threshold (positive resist clears where dose >= dose-to-clear).
  This ignores resist contrast/bleaching but is the standard first-order model.

Units: micrometres everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ImagingSetup:
    wavelength_um: float = 0.405
    na: float = 0.25
    wafer_pixel_um: float = 0.54
    fill_factor: float = 0.92  # mirror area fraction; the gap is far below resolution
    sigma: float | None = None  # None -> incoherent (sigma -> infinity)
    grid_um: float | None = None  # simulation sampling; default ~pixel/8

    @property
    def dx(self) -> float:
        if self.grid_um is not None:
            return self.grid_um
        # Integer number of samples per DMD pixel, fine enough to resolve the pupil.
        target = min(self.wafer_pixel_um / 6, self.wavelength_um / (4 * self.na))
        n = max(4, int(np.ceil(self.wafer_pixel_um / target)))
        return self.wafer_pixel_um / n

    @property
    def samples_per_pixel(self) -> int:
        return int(round(self.wafer_pixel_um / self.dx))


def upsample_frame(frame: np.ndarray, setup: ImagingSetup) -> np.ndarray:
    """DMD frame (H x W, 0..1) -> transmission on the simulation grid.

    Each mirror is a square of side pitch*sqrt(fill) centred in its cell.
    """
    s = setup.samples_per_pixel
    cell = np.zeros((s, s))
    side = max(1, int(round(s * np.sqrt(setup.fill_factor))))
    o = (s - side) // 2
    cell[o : o + side, o : o + side] = 1.0
    return np.kron(np.asarray(frame, dtype=float), cell)


def _freq_grid(shape: tuple[int, int], dx: float) -> tuple[np.ndarray, np.ndarray]:
    fy = np.fft.fftfreq(shape[0], d=dx)
    fx = np.fft.fftfreq(shape[1], d=dx)
    return np.meshgrid(fx, fy)


def pupil(shape: tuple[int, int], setup: ImagingSetup, defocus_um: float = 0.0) -> np.ndarray:
    fx, fy = _freq_grid(shape, setup.dx)
    f2 = fx**2 + fy**2
    fc = setup.na / setup.wavelength_um
    p = (f2 <= fc**2).astype(complex)
    if defocus_um:
        k = 1.0 / setup.wavelength_um
        kz = np.sqrt(np.maximum(k**2 - f2, 0.0))
        p *= np.exp(2j * np.pi * defocus_um * (kz - k))
    return p


def aerial_image(
    transmission: np.ndarray, setup: ImagingSetup, defocus_um: float = 0.0
) -> np.ndarray:
    """Intensity at the wafer, normalised so a fully-on, gap-free field gives 1."""
    shape = transmission.shape
    p = pupil(shape, setup, defocus_um)

    if setup.sigma is None:
        # Incoherent: OTF = FT(|PSF|^2). Normalise OTF(0) = 1.
        psf = np.abs(np.fft.ifft2(p)) ** 2
        otf = np.fft.fft2(psf)
        otf /= otf[0, 0]
        img = np.real(np.fft.ifft2(np.fft.fft2(transmission) * otf))
        return np.clip(img, 0.0, None)

    # Partially coherent (Abbe): sum coherent images over on-grid source points.
    # Gray levels are time-multiplexed binary frames, so decompose into bit planes.
    fx, fy = _freq_grid(shape, setup.dx)
    df_x = 1.0 / (shape[1] * setup.dx)
    df_y = 1.0 / (shape[0] * setup.dx)
    rs = setup.sigma * setup.na / setup.wavelength_um
    nx, ny = int(np.ceil(rs / df_x)), int(np.ceil(rs / df_y))
    points = [
        (i, j)
        for j in range(-ny, ny + 1)
        for i in range(-nx, nx + 1)
        if (i * df_x) ** 2 + (j * df_y) ** 2 <= rs**2
    ]
    planes = _bit_planes(transmission)
    img = np.zeros(shape)
    for weight, plane in planes:
        spec = np.fft.fft2(plane)
        for i, j in points:
            ps = np.roll(p, shift=(-j, -i), axis=(0, 1))
            img += weight * np.abs(np.fft.ifft2(spec * ps)) ** 2
    return img / len(points)


def _bit_planes(t: np.ndarray, bits: int = 6) -> list[tuple[float, np.ndarray]]:
    t = np.clip(t, 0, 1)
    if np.all((t == 0) | (t == 1)):
        return [(1.0, t)]
    q = np.round(t * (2**bits - 1)).astype(int)
    return [(2**b / (2**bits - 1), ((q >> b) & 1).astype(float)) for b in range(bits)]


def simulate(
    frame: np.ndarray, setup: ImagingSetup, defocus_um: float = 0.0, pad_px: int = 8
) -> np.ndarray:
    """Frame (DMD pixels) -> aerial image on the fine grid (padded to avoid wraparound)."""
    f = np.pad(np.asarray(frame, float), pad_px)
    img = aerial_image(upsample_frame(f, setup), setup, defocus_um)
    c = pad_px * setup.samples_per_pixel
    return img[c:-c, c:-c] if c else img


def develop(image: np.ndarray, dose: float, dose_to_clear: float) -> np.ndarray:
    """Positive resist: True where resist is removed."""
    return image * dose >= dose_to_clear


# ---------------------------------------------------------------------------
# Metrology on 1-D cuts
# ---------------------------------------------------------------------------


def edges_1d(profile: np.ndarray, threshold: float, dx: float) -> np.ndarray:
    """Sub-sample threshold crossings of a 1-D intensity profile (positions in um)."""
    above = profile >= threshold
    idx = np.nonzero(above[1:] != above[:-1])[0]
    out = []
    for i in idx:
        a, b = profile[i], profile[i + 1]
        t = (threshold - a) / (b - a) if b != a else 0.5
        out.append((i + t) * dx)
    return np.asarray(out)


def line_widths(profile: np.ndarray, threshold: float, dx: float) -> np.ndarray:
    """Widths of the regions at/above threshold (i.e. cleared lines in positive resist)."""
    e = edges_1d(profile, threshold, dx)
    if profile[0] >= threshold:
        e = e[1:]
    n = len(e) // 2 * 2
    return e[1:n:2] - e[0:n:2]


def modulation(profile: np.ndarray) -> float:
    hi, lo = float(profile.max()), float(profile.min())
    return (hi - lo) / (hi + lo) if hi + lo > 0 else 0.0


def nils(profile: np.ndarray, threshold: float, dx: float, width_um: float) -> float:
    """Normalised image log slope at the first threshold crossing (higher = sharper)."""
    e = edges_1d(profile, threshold, dx)
    if not len(e):
        return 0.0
    i = int(e[0] / dx)
    i = min(max(i, 1), len(profile) - 2)
    slope = (profile[i + 1] - profile[i - 1]) / (2 * dx)
    return float(abs(slope) / max(profile[i], 1e-12) * width_um)


# ---------------------------------------------------------------------------
# Canonical experiments (used by `stepper sim` and the doc figures)
# ---------------------------------------------------------------------------


def line_space_frame(width_px: int, n_lines: int = 7, length_px: int = 40) -> np.ndarray:
    """Vertical bright lines (cleared in positive resist) of equal line/space."""
    period = 2 * width_px
    w = period * n_lines + width_px
    f = np.zeros((length_px, w))
    for k in range(n_lines):
        x0 = width_px + k * period
        f[:, x0 : x0 + width_px] = 1.0
    return f


def central_cut(img: np.ndarray) -> np.ndarray:
    return img[img.shape[0] // 2]


def contrast_vs_pitch(setup: ImagingSetup, widths_px: list[int]) -> list[tuple[float, float]]:
    out = []
    for w in widths_px:
        img = simulate(line_space_frame(w), setup)
        cut = central_cut(img)
        mid = len(cut) // 2
        span = 2 * w * setup.samples_per_pixel
        out.append((w * setup.wafer_pixel_um, modulation(cut[mid - span : mid + span])))
    return out


def edge_shift_vs_gray(setup: ImagingSetup, levels: list[float]) -> list[tuple[float, float]]:
    """Sub-pixel edge placement: a large bright area whose boundary column is set to
    a gray level. Returns (gray, edge displacement in um) at the 50% threshold."""
    base = None
    out = []
    for g in levels:
        f = np.zeros((24, 40))
        f[:, :20] = 1.0
        f[:, 20] = g
        cut = central_cut(simulate(f, setup))
        e = edges_1d(cut, 0.5 * cut.max(), setup.dx)
        pos = float(e[-1]) if len(e) else float("nan")
        if base is None:
            base = pos
        out.append((g, pos - base))
    return out


def process_window(
    setup: ImagingSetup,
    width_px: int,
    doses: list[float],
    defocus_um: list[float],
) -> np.ndarray:
    """CD (um) of the central line for each (dose, defocus). Dose is relative to the
    dose-to-clear, i.e. resist clears where I * dose >= 1. NaN = line not printed."""
    frame = line_space_frame(width_px, n_lines=5)
    out = np.full((len(doses), len(defocus_um)), np.nan)
    for j, z in enumerate(defocus_um):
        cut = central_cut(simulate(frame, setup, defocus_um=z))
        mid = len(cut) // 2
        half = width_px * setup.samples_per_pixel
        seg = cut[mid - 2 * half : mid + 2 * half]
        for i, d in enumerate(doses):
            widths = line_widths(seg, 1.0 / d, setup.dx)
            if len(widths) >= 1:
                out[i, j] = widths[np.argmin(np.abs(widths - width_px * setup.wafer_pixel_um))]
    return out
