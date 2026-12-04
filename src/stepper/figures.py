"""Regenerate the figures used in docs/ (needs matplotlib): `stepper figures`."""

from __future__ import annotations

import os

import numpy as np

from . import imaging
from .geometry import Affine
from .patterns import Layout, line_space, rasterize, siemens_star

TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # validated categorical order
SEQ_BLUE = ["#a9cdf5", "#6aa8ec", "#257de0", "#174f8f"]  # one hue, light -> dark


def _style(plt) -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "font.size": 10,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT2,
            "axes.titlecolor": TEXT,
            "axes.titleweight": "bold",
            "axes.titlesize": 11,
            "axes.titlelocation": "left",
            "xtick.color": TEXT2,
            "ytick.color": TEXT2,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "legend.frameon": False,
            "lines.linewidth": 2,
            "savefig.bbox": "tight",
        }
    )


def contrast_figure(plt, out: str) -> None:
    configs = [
        ("4x / NA 0.10, 1.35 um px", 0.10, 1.35),
        ("10x / NA 0.25, 0.54 um px (baseline)", 0.25, 0.54),
        ("10x / NA 0.25, 0.72 um px (150 mm tube)", 0.25, 0.72),
        ("20x / NA 0.40, 0.27 um px", 0.40, 0.27),
    ]
    fig, ax = plt.subplots(figsize=(7, 4))
    for (label, na, px), color in zip(configs, SERIES, strict=True):
        setup = imaging.ImagingSetup(0.405, na, px)
        widths = sorted({max(1, int(round(w / px))) for w in np.geomspace(0.4, 8, 18)})
        res = imaging.contrast_vs_pitch(setup, widths)
        x = [r[0] for r in res]
        y = [r[1] for r in res]
        ax.plot(x, y, color=color, label=label, marker="o", markersize=4)
    ax.axhline(0.5, color=TEXT2, lw=1, ls="--")
    ax.text(
        7.9, 0.52, "~printable with a high-contrast resist", color=TEXT2, ha="right", fontsize=8
    )
    ax.set_xscale("log")
    ax.set_xticks([0.5, 1, 2, 4, 8], ["0.5", "1", "2", "4", "8"])
    ax.set_xticks([], minor=True)
    ax.set_xlabel("line width = space width at the wafer (um)")
    ax.set_ylabel("aerial-image modulation")
    ax.set_ylim(0, 1.02)
    ax.set_title("What each optical configuration can resolve (405 nm, incoherent)")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.18), fontsize=8, ncol=2)
    fig.savefig(os.path.join(out, "contrast_vs_linewidth.png"))
    plt.close(fig)


def edge_figure(plt, out: str) -> None:
    setup = imaging.ImagingSetup(0.405, 0.25, 0.54)
    levels = list(np.linspace(0, 1, 11))
    res = imaging.edge_shift_vs_gray(setup, levels)
    fig, ax = plt.subplots(figsize=(5.5, 3.6))
    ax.plot([0, 1], [0, 540], color=TEXT2, lw=1, ls="--")
    ax.plot([r[0] for r in res], [r[1] * 1000 for r in res], color=SERIES[0], marker="o", ms=4)
    ax.set_xlabel("gray level of the boundary mirror (PWM duty)")
    ax.set_ylabel("printed edge shift (nm)")
    ax.set_title("Sub-pixel edge placement with gray mirrors")
    ax.text(0.98, 60, "one mirror = 540 nm\n(10x, DLP2010)", ha="right", color=TEXT2, fontsize=8)
    fig.savefig(os.path.join(out, "edge_shift_vs_gray.png"))
    plt.close(fig)


def bossung_figure(plt, out: str) -> None:
    setup = imaging.ImagingSetup(0.405, 0.25, 0.54)
    doses = [1.2, 1.5, 2.0, 2.6]
    z = list(np.linspace(-6, 6, 25))
    cd = imaging.process_window(setup, 4, doses, z)
    fig, ax = plt.subplots(figsize=(6, 3.8))
    for i, (d, color) in enumerate(zip(doses, SEQ_BLUE, strict=True)):
        ax.plot(z, cd[i], color=color, label=f"{d:.1f}x dose-to-clear")
    ax.axhline(4 * 0.54, color=TEXT2, lw=1, ls="--")
    ax.axhspan(4 * 0.54 * 0.9, 4 * 0.54 * 1.1, color=GRID, zorder=0)
    ax.set_xlabel("defocus (um)")
    ax.set_ylabel("printed line width (um)")
    ax.set_title("Bossung plot: 2.16 um lines, 10x / NA 0.25")
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.savefig(os.path.join(out, "bossung_2um.png"))
    plt.close(fig)


def aerial_figure(plt, out: str) -> None:
    setup = imaging.ImagingSetup(0.405, 0.25, 0.54)
    lay = Layout()
    x = 2.0
    for w in (0.8, 1.0, 1.5, 2.0):
        lay.extend(line_space(x, 2, w, n=4, length=12))
        x += 8 * w + 3
    lay.extend(siemens_star(x + 9, 8, 7, spokes=16))
    px = 0.54
    rows, cols = 30, int((x + 18) / px)
    t = Affine.from_params(scale=1 / px, flip_y=True, translation=(0, rows))
    frame = rasterize(lay, t, (rows, cols))
    img = imaging.simulate(frame, setup, pad_px=4)
    printed = imaging.develop(img, 1.6, 1.0)
    fig, axs = plt.subplots(3, 1, figsize=(8, 4.6))
    titles = [
        "DMD frame (mirrors, gray = partial coverage)",
        "aerial image at the wafer",
        "printed (dose 1.6x clear)",
    ]
    for ax, data, title in zip(axs, [frame, img, printed], titles, strict=True):
        ax.imshow(data, cmap="gray", interpolation="nearest", aspect="equal")
        ax.set_title(title, fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
    fig.suptitle(
        "0.8 / 1.0 / 1.5 / 2.0 um lines and a Siemens star, 10x / NA 0.25 / 405 nm",
        color=TEXT,
        fontsize=10,
    )
    fig.savefig(os.path.join(out, "aerial_and_print.png"))
    plt.close(fig)


def make_all(out: str = "docs/figures") -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _style(plt)
    os.makedirs(out, exist_ok=True)
    for f in (contrast_figure, edge_figure, bossung_figure, aerial_figure):
        f(plt, out)
        print(f"  {f.__name__}")
    from .demo import run

    run(out_dir=out, verbose=False)
    print("  demo wafer")
