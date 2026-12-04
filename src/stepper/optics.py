"""First-order optical design of a DMD-based reduction stepper.

Everything here is paraxial / first-order: good for choosing parts, not for
tolerancing a lens. The imaging simulator (``stepper.imaging``) handles the
diffraction-limited image of actual pixel patterns.

Geometry assumed (infinity-corrected objective):

    LED -> illumination -> DMD --(f_tube)--> tube lens ==(infinity space)==> objective -> wafer
                                                      ^ beam splitter to camera lives here

The DMD sits in the front focal plane of the tube lens, so the reduction is
R = f_tube / f_objective and the wafer pixel is pitch / R.

For a 160 mm finite-conjugate objective the DMD simply sits at the objective's
image plane and R equals the objective's nominal magnification.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class DMD:
    """A spatial light modulator (DMD, LCoS, or LCD)."""

    name: str
    cols: int
    rows: int
    pitch_um: float
    # Diamond (DLP4500) arrays have a column pitch of pitch*sqrt(2) and a row pitch of
    # pitch/sqrt(2); "pixel" below means the addressable grid step in each axis.
    diamond: bool = False
    fill_factor: float = 0.92
    notes: str = ""

    @property
    def col_step_um(self) -> float:
        return self.pitch_um * math.sqrt(2) if self.diamond else self.pitch_um

    @property
    def row_step_um(self) -> float:
        return self.pitch_um / math.sqrt(2) if self.diamond else self.pitch_um

    @property
    def width_mm(self) -> float:
        return self.cols * self.col_step_um / 1000

    @property
    def height_mm(self) -> float:
        return self.rows * self.row_step_um / 1000

    @property
    def diagonal_in(self) -> float:
        return math.hypot(self.width_mm, self.height_mm) / 25.4


@dataclass(frozen=True)
class Objective:
    """A microscope objective used backwards, as a reduction projection lens."""

    name: str
    magnification: float  # nominal, with its design tube lens
    na: float
    field_number_mm: float  # usable intermediate-image field diameter
    working_distance_mm: float
    infinity: bool = True
    design_tube_mm: float = 200.0  # Nikon/Mitutoyo 200, Olympus 180, Zeiss 165, DIN-finite: 160
    notes: str = ""

    @property
    def focal_mm(self) -> float:
        return self.design_tube_mm / self.magnification

    @property
    def wafer_field_diameter_mm(self) -> float:
        """Object-side field of view: independent of which tube lens is used."""
        return self.field_number_mm / self.magnification


@dataclass(frozen=True)
class StepperOptics:
    dmd: DMD
    objective: Objective
    tube_lens_mm: float | None = None  # None -> use objective's design tube length
    wavelength_nm: float = 405.0
    # Illumination cone at the DMD (projector engines are ~f/2.4 -> NA ~0.2).
    illumination_na: float = 0.2
    # Throughput of tube lens + splitter + objective at the exposure wavelength.
    transmission: float = 0.5

    # --- geometry -------------------------------------------------------------
    @property
    def reduction(self) -> float:
        f_tube = self.tube_lens_mm or self.objective.design_tube_mm
        if not self.objective.infinity:
            return self.objective.magnification * f_tube / self.objective.design_tube_mm
        return f_tube / self.objective.focal_mm

    @property
    def wafer_pixel_um(self) -> tuple[float, float]:
        return (self.dmd.col_step_um / self.reduction, self.dmd.row_step_um / self.reduction)

    @property
    def dmd_field_mm(self) -> tuple[float, float]:
        return (self.dmd.width_mm / self.reduction, self.dmd.height_mm / self.reduction)

    @property
    def field_clipped(self) -> bool:
        """True if the DMD image overfills the objective's corrected field."""
        w, h = self.dmd_field_mm
        return math.hypot(w, h) > self.objective.wafer_field_diameter_mm

    @property
    def usable_field_mm(self) -> tuple[float, float]:
        """Largest rectangle with the DMD aspect that fits the objective field."""
        w, h = self.dmd_field_mm
        d = self.objective.wafer_field_diameter_mm
        if math.hypot(w, h) <= d:
            return (w, h)
        s = d / math.hypot(w, h)
        return (w * s, h * s)

    # --- diffraction ----------------------------------------------------------
    @property
    def wavelength_um(self) -> float:
        return self.wavelength_nm / 1000

    @property
    def rayleigh_um(self) -> float:
        return 0.61 * self.wavelength_um / self.objective.na

    @property
    def incoherent_cutoff_halfpitch_um(self) -> float:
        """Absolute limit: no modulation at all below this half-pitch."""
        return self.wavelength_um / (2 * self.objective.na)

    def practical_halfpitch_um(self, k1: float = 0.6) -> float:
        """Optics-limited printable half-pitch for a binary, no-OPC process."""
        return k1 * self.wavelength_um / self.objective.na

    @property
    def min_feature_um(self) -> float:
        """What you can expect to print: whichever of optics or pixels is worse."""
        return max(self.practical_halfpitch_um(), max(self.wafer_pixel_um))

    @property
    def limited_by(self) -> str:
        return "pixels" if max(self.wafer_pixel_um) > self.practical_halfpitch_um() else "optics"

    @property
    def dof_um(self) -> float:
        """Total depth of focus, +/- lambda/(2 NA^2) (quarter-wave Rayleigh criterion)."""
        return self.wavelength_um / self.objective.na**2

    # --- the low-NA (DMD) side -------------------------------------------------
    @property
    def dmd_side_na(self) -> float:
        return self.objective.na / self.reduction

    @property
    def sigma(self) -> float:
        """Partial coherence factor. >1 means the pupil is overfilled (incoherent imaging)."""
        return self.illumination_na / self.dmd_side_na

    @property
    def focus_leverage(self) -> float:
        """Longitudinal reduction: moving the DMD by d moves best focus at the wafer by d/R^2."""
        return self.reduction**2

    # --- radiometry ------------------------------------------------------------
    def wafer_irradiance_mw_cm2(self, dmd_irradiance_mw_cm2: float) -> float:
        """Conservation of radiance: E_wafer = E_dmd * T * min(1, NA_dmd/NA_ill)^2 * R^2."""
        collected = min(1.0, (self.dmd_side_na / self.illumination_na) ** 2)
        return dmd_irradiance_mw_cm2 * self.transmission * collected * self.reduction**2

    def exposure_time_s(
        self, dose_mj_cm2: float, dmd_irradiance_mw_cm2: float, duty_cycle: float = 1.0
    ) -> float:
        """Exposure time per field. duty_cycle: fraction of each video frame the exposing
        LED is on (an RGB field-sequential projector showing pure blue is ~0.3)."""
        e = self.wafer_irradiance_mw_cm2(dmd_irradiance_mw_cm2) * duty_cycle
        return dose_mj_cm2 / e

    # --- reporting -------------------------------------------------------------
    def summary(self) -> dict[str, float | str | bool]:
        px, py = self.wafer_pixel_um
        fw, fh = self.usable_field_mm
        return {
            "dmd": self.dmd.name,
            "objective": self.objective.name,
            "wavelength_nm": self.wavelength_nm,
            "reduction": round(self.reduction, 3),
            "wafer_pixel_um": round(max(px, py), 3),
            "field_mm": f"{fw:.2f} x {fh:.2f}",
            "field_clipped_by_objective": self.field_clipped,
            "rayleigh_um": round(self.rayleigh_um, 3),
            "practical_halfpitch_um": round(self.practical_halfpitch_um(), 3),
            "min_feature_um": round(self.min_feature_um, 3),
            "limited_by": self.limited_by,
            "dof_total_um": round(self.dof_um, 2),
            "sigma": round(self.sigma, 1),
            "focus_leverage": round(self.focus_leverage, 1),
            "working_distance_mm": self.objective.working_distance_mm,
        }


# ---------------------------------------------------------------------------
# Catalogs. Geometry from TI datasheets / objective catalogs. Prices live in
# bom/ because they change; these numbers do not.
# ---------------------------------------------------------------------------

DMDS: dict[str, DMD] = {
    d.name: d
    for d in [
        DMD("DLP2000", 640, 360, 7.6, notes="0.2in nHD; DLPDLCR2000EVM, RPi DPI interface"),
        DMD("DLP2010", 854, 480, 5.4, notes="0.2in WVGA; many pico projectors"),
        DMD("DLP230NP", 960, 540, 5.4, notes="0.23in; 1080p via XPR pixel shift (disable it)"),
        DMD("DLP3010", 1280, 720, 5.4, notes="0.3in 720p; DLPDLCR3010EVM, 'pattern mode'"),
        DMD("DLP4500", 912, 1140, 7.637, diamond=True, notes="0.45in diamond; LightCrafter 4500"),
        DMD("DLP4710", 1920, 1080, 5.4, notes="0.47in 1080p; consumer 1080p projectors"),
        DMD("DLP471TP", 1920, 1080, 5.4, notes="0.47in, 4K via XPR; Hacker Fab's DLPDLCR471TPEVM"),
        DMD("DLP300S", 1280, 720, 5.4, notes="0.3in; rated 400-550 nm; resin-printer engines"),
        DMD("DLP6500", 1920, 1080, 7.56, notes="0.65in 1080p; LightCrafter 6500, UV engines"),
        DMD("DLP9000", 2560, 1600, 7.56, notes="0.9in WQXGA; high-end UV engines"),
    ]
}

OBJECTIVES: dict[str, Objective] = {
    o.name: o
    for o in [
        Objective("4x/0.10 achromat (160)", 4, 0.10, 18, 17.0, infinity=False, design_tube_mm=160),
        Objective("10x/0.25 achromat (160)", 10, 0.25, 18, 7.0, infinity=False, design_tube_mm=160),
        Objective("10x/0.25 plan (160)", 10, 0.25, 18, 7.0, infinity=False, design_tube_mm=160),
        Objective("20x/0.40 achromat (160)", 20, 0.40, 18, 1.2, infinity=False, design_tube_mm=160),
        Objective("4x/0.10 plan (inf)", 4, 0.10, 22, 17.0, design_tube_mm=200),
        Objective("10x/0.25 plan (inf)", 10, 0.25, 22, 7.0, design_tube_mm=200),
        Objective("Mitutoyo 5x/0.14", 5, 0.14, 24, 34.0, design_tube_mm=200),
        Objective("Mitutoyo 10x/0.28", 10, 0.28, 24, 33.5, design_tube_mm=200),
        Objective("Mitutoyo 20x/0.42", 20, 0.42, 24, 20.0, design_tube_mm=200),
        Objective("20x/0.40 plan (inf)", 20, 0.40, 22, 3.0, design_tube_mm=200),
    ]
}


@dataclass(frozen=True)
class Preset:
    key: str
    optics: StepperOptics
    blurb: str = field(default="", compare=False)


PRESETS: dict[str, Preset] = {
    p.key: p
    for p in [
        Preset(
            "gs1",
            StepperOptics(DMDS["DLP230NP"], OBJECTIVES["10x/0.25 plan (160)"], None, 405),
            "GS-1 reference: TI DLP230NP EVM at the image plane of a 160 mm 10x plan.",
        ),
        Preset(
            "gs1-7.5x",
            StepperOptics(DMDS["DLP230NP"], OBJECTIVES["10x/0.25 plan (inf)"], 150, 405),
            "GS-1 + infinity 10x and a 150 mm achromat: 1.8x the field, same resolution.",
        ),
        Preset(
            "gs1-5x",
            StepperOptics(DMDS["DLP230NP"], OBJECTIVES["10x/0.25 plan (inf)"], 100, 405),
            "GS-1 + 100 mm achromat: Hacker Fab's field, pixel-limited ~1.1 um.",
        ),
        Preset(
            "budget",
            StepperOptics(DMDS["DLP2000"], OBJECTIVES["10x/0.25 plan (160)"], None, 405),
            "$99 DLPDLCR2000EVM at 10x: same field as GS-1, 0.76 um pixels.",
        ),
        Preset(
            "hackerfab",
            StepperOptics(DMDS["DLP471TP"], OBJECTIVES["10x/0.25 plan (160)"], None, 410),
            "Hacker Fab V2 for comparison: DLP471TP EVM, 160 mm 10x plan.",
        ),
        Preset(
            "baseline",
            StepperOptics(DMDS["DLP2010"], OBJECTIVES["10x/0.25 plan (inf)"], 200, 405),
            "DLP2010 pico engine at 10x (the simulator's default geometry).",
        ),
        Preset(
            "coarse",
            StepperOptics(DMDS["DLP2010"], OBJECTIVES["4x/0.10 plan (inf)"], 200, 405),
            "Big field, ~1.4 um pixels, 40 um DOF: first light, MEMS, PCB-ish work.",
        ),
        Preset(
            "big-dmd",
            StepperOptics(DMDS["DLP4710"], OBJECTIVES["10x/0.25 plan (inf)"], 200, 405),
            "1080p engine: 4x the pixels, field ~1.0 x 0.6 mm.",
        ),
        Preset(
            "mitutoyo",
            StepperOptics(DMDS["DLP4710"], OBJECTIVES["Mitutoyo 10x/0.28"], 200, 405),
            "Long working distance (33 mm) makes the stage and camera easy.",
        ),
        Preset(
            "fine",
            StepperOptics(DMDS["DLP4710"], OBJECTIVES["20x/0.40 plan (inf)"], 200, 405),
            "Sub-micron: 0.27 um pixels, ~0.5 x 0.3 mm field, 2.5 um DOF.",
        ),
        Preset(
            "blue-only",
            StepperOptics(DMDS["DLP230NP"], OBJECTIVES["10x/0.25 plan (160)"], None, 455),
            "Unmodified engine exposing with its ~455 nm blue LED.",
        ),
    ]
}


def custom(
    dmd: str,
    objective: str,
    tube_lens_mm: float | None = None,
    wavelength_nm: float = 405.0,
    **kw: float,
) -> StepperOptics:
    return StepperOptics(DMDS[dmd], OBJECTIVES[objective], tube_lens_mm, wavelength_nm, **kw)


def with_tube(optics: StepperOptics, tube_lens_mm: float) -> StepperOptics:
    return replace(optics, tube_lens_mm=tube_lens_mm)


def format_table(rows: list[dict[str, object]]) -> str:
    """Plain-text table (no dependencies)."""
    if not rows:
        return ""
    keys = list(rows[0].keys())
    cols = [[str(k)] + [str(r[k]) for r in rows] for k in keys]
    widths = [max(len(c) for c in col) for col in cols]
    lines = []
    for i in range(len(rows) + 1):
        lines.append("  ".join(col[i].ljust(w) for col, w in zip(cols, widths, strict=True)))
        if i == 0:
            lines.append("  ".join("-" * w for w in widths))
    return "\n".join(lines)
