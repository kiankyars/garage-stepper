"""Command line entry point: `stepper <command>`."""

from __future__ import annotations

import argparse
import sys


def cmd_calc(a: argparse.Namespace) -> None:
    from . import optics as o

    if a.list:
        print("DMDs:")
        for d in o.DMDS.values():
            print(f"  {d.name:9s} {d.cols}x{d.rows} @ {d.pitch_um} um  {d.notes}")
        print("Objectives:")
        for ob in o.OBJECTIVES.values():
            print(f"  {ob.name}")
        return
    if a.dmd or a.objective:
        cfg = o.custom(
            a.dmd or "DLP2010", a.objective or "10x/0.25 plan (inf)", a.tube, a.wavelength
        )
        rows = [cfg.summary()]
    else:
        rows = [p.optics.summary() | {"preset": p.key} for p in o.PRESETS.values()]
        rows = [{"preset": r.pop("preset"), **r} for r in rows]
        for r in rows:
            r.pop("focus_leverage")
            r.pop("field_clipped_by_objective")
    print(o.format_table(rows))
    if a.dose and a.irradiance:
        cfgs = [cfg] if (a.dmd or a.objective) else [p.optics for p in o.PRESETS.values()]
        print()
        for c in cfgs:
            t = c.exposure_time_s(a.dose, a.irradiance, a.duty)
            print(
                f"{c.dmd.name} + {c.objective.name}: "
                f"wafer {c.wafer_irradiance_mw_cm2(a.irradiance):.0f}"
                f" mW/cm2 -> {t:.2f} s for {a.dose} mJ/cm2 (duty {a.duty})"
            )


def cmd_sim(a: argparse.Namespace) -> None:
    from .imaging import ImagingSetup, contrast_vs_pitch, edge_shift_vs_gray

    s = ImagingSetup(a.wavelength / 1000, a.na, a.pixel, sigma=a.sigma)
    print(f"setup: lambda={a.wavelength} nm NA={a.na} pixel={a.pixel} um dx={s.dx:.3f} um")
    print("line/space contrast (modulation) vs line width:")
    for w, m in contrast_vs_pitch(s, [1, 2, 3, 4, 6, 8]):
        bar = "#" * int(m * 40)
        print(f"  {w:5.2f} um  {m:5.2f}  {bar}")
    print("edge displacement vs gray level of the boundary mirror:")
    for g, d in edge_shift_vs_gray(s, [0, 0.25, 0.5, 0.75, 1.0]):
        print(f"  gray {g:4.2f} -> {d * 1000:+6.0f} nm")


def cmd_pattern(a: argparse.Namespace) -> None:
    from .geometry import Affine
    from .patterns import rasterize, reticle_layer1, reticle_layer2, save_frame

    lay = {"layer1": reticle_layer1, "layer2": reticle_layer2}[a.name]()
    rows, cols = a.rows, a.cols
    # die centred on DMD, y up
    t = Affine.from_params(scale=1 / a.pixel, flip_y=True, translation=(cols / 2, rows / 2))
    frame = rasterize(lay, t, (rows, cols), binary=a.binary)
    save_frame(frame, a.out)
    print(f"wrote {a.out} ({cols}x{rows}, {a.pixel} um/px at wafer)")


def cmd_demo(a: argparse.Namespace) -> None:
    from .demo import run

    run(out_dir=a.out, seed=a.seed)


def cmd_figures(a: argparse.Namespace) -> None:
    from .figures import make_all

    make_all(a.out)


def cmd_run(a: argparse.Namespace) -> None:
    import logging
    import tomllib

    from .geometry import Affine, Calibration
    from .hardware import build_rig
    from .job import LayerJob, die_grid, expose_layer
    from .patterns import die_marks, load_gds, reticle_layer1, reticle_layer2

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with open(a.job, "rb") as f:
        job = tomllib.load(f)
    with open(a.rig, "rb") as f:
        rig = build_rig(tomllib.load(f))
    calib = Calibration.load(a.calibration)
    j = job["layer"]
    if "gds" in j:
        layout = load_gds(j["gds"], j.get("cell"), j.get("gds_layer"))
    else:
        layout = {"layer1": reticle_layer1, "layer2": reticle_layer2}[j["builtin"]]()
    g = job["grid"]
    centers = die_grid(g["nx"], g["ny"], g["pitch_x_um"], g["pitch_y_um"])
    seconds = j["dose_mj_cm2"] / j["irradiance_mw_cm2"]
    marks = None
    if j.get("align"):
        marks = j.get("marks_um") or die_marks(g["die_w_um"], g["die_h_um"])
    # The wafer frame's origin is wherever the stage is parked when the job starts
    # (park it on the wafer centre; for later layers, within ~100 um of the same spot).
    x0, y0, _ = rig.stage.position()
    job_ = LayerJob(
        layout, centers, seconds, marks=marks, initial_wafer_to_stage=Affine.translation(x0, y0)
    )
    res = expose_layer(rig, calib, job_)
    print(res.summary())


def cmd_calibrate(a: argparse.Namespace) -> None:
    import tomllib

    from .calibrate import calibrate
    from .hardware import build_rig

    with open(a.rig, "rb") as f:
        rig = build_rig(tomllib.load(f))
    calib = calibrate(rig, focus_offset_um=a.focus_offset)
    calib.save(a.out)
    print(calib.dmd_to_optic, calib.camera_to_optic, sep="\n")
    print(f"saved {a.out}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="stepper", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("calc", help="first-order optics: pixel, field, resolution, DOF, exposure")
    c.add_argument("--list", action="store_true", help="list known DMDs and objectives")
    c.add_argument("--dmd")
    c.add_argument("--objective")
    c.add_argument("--tube", type=float, default=None, help="tube lens focal length, mm")
    c.add_argument("--wavelength", type=float, default=405.0)
    c.add_argument("--dose", type=float, help="mJ/cm^2")
    c.add_argument("--irradiance", type=float, help="irradiance at the DMD, mW/cm^2")
    c.add_argument("--duty", type=float, default=1.0)
    c.set_defaults(fn=cmd_calc)

    s = sub.add_parser("sim", help="diffraction sim: contrast vs pitch, sub-pixel edge control")
    s.add_argument("--na", type=float, default=0.25)
    s.add_argument("--pixel", type=float, default=0.54, help="mirror pitch at wafer, um")
    s.add_argument("--wavelength", type=float, default=405.0)
    s.add_argument(
        "--sigma", type=float, default=None, help="partial coherence (default: incoherent)"
    )
    s.set_defaults(fn=cmd_sim)

    t = sub.add_parser("pattern", help="render a built-in test die to a PNG frame")
    t.add_argument("name", choices=["layer1", "layer2"])
    t.add_argument("--out", default="frame.png")
    t.add_argument("--pixel", type=float, default=0.54)
    t.add_argument("--rows", type=int, default=480)
    t.add_argument("--cols", type=int, default=854)
    t.add_argument("--binary", action="store_true")
    t.set_defaults(fn=cmd_pattern)

    d = sub.add_parser("demo", help="simulated two-layer exposure with alignment + overlay")
    d.add_argument("--out", default=None)
    d.add_argument("--seed", type=int, default=1)
    d.set_defaults(fn=cmd_demo)

    f = sub.add_parser("figures", help="regenerate the doc figures (needs matplotlib)")
    f.add_argument("--out", default="docs/figures")
    f.set_defaults(fn=cmd_figures)

    r = sub.add_parser("run", help="expose a layer on real hardware")
    r.add_argument("job", help="job TOML")
    r.add_argument("--rig", default="rig.toml")
    r.add_argument("--calibration", default="calibration.json")
    r.set_defaults(fn=cmd_run)

    k = sub.add_parser("calibrate", help="calibrate camera + DMD on real hardware")
    k.add_argument("--rig", default="rig.toml")
    k.add_argument("--out", default="calibration.json")
    k.add_argument("--focus-offset", type=float, default=0.0, help="from a FEM, um")
    k.set_defaults(fn=cmd_calibrate)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main(sys.argv[1:])
