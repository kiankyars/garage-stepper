"""Parametric printed parts for the garage-stepper.

    uv run --python 3.12 --no-project --with build123d --with matplotlib python cad/parts.py

writes cad/stl/*.stl and cad/renders/*.png.

Every dimension that depends on *your* microscope stand or light engine is a named
parameter at the top. Measure, edit, re-run. Print in PETG or ABS (PLA creeps under
the warm light engine), 4 perimeters, 40% gyroid.

Optical layout of the head (side view, light goes down):

            [ light engine, projection lens removed ]
                         | DMD plane  (conjugate, ~157 mm optical path from shoulder)
                    +---------+
                    |  tube   |
                 +--+---------+--+
                 |   [ cube ]----|------> camera board (same optical path length)
                 +--+---------+--+
                    | spigot  |  <- drops into the stand's head dovetail
                         |
                   objective (160 mm DIN, in the stand's nosepiece)
                         |
                       wafer
"""

from __future__ import annotations

import math
import os

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Circle,
    Cylinder,
    Locations,
    Mode,
    Plane,
    PolarLocations,
    Polygon,
    Pos,
    Rot,
    SlotOverall,
    export_stl,
    extrude,
)

# ----------------------------------------------------------------------------
# Optics (first order). The primary image of a 160 mm DIN objective lies 150 mm
# above the objective's shoulder. A glass block of thickness t and index n in a
# converging beam pushes the image back by t*(1 - 1/n).
# ----------------------------------------------------------------------------
IMAGE_ABOVE_SHOULDER = 150.0
CUBE = 20.0  # beamsplitter cube edge, mm (20 mm non-polarizing 50:50 or 10:90)
CUBE_N = 1.52  # N-BK7 at ~405-630 nm (approx.)
GLASS_SHIFT = CUBE * (1 - 1 / CUBE_N)

# ----------------------------------------------------------------------------
# Measure these on YOUR stand / engine / camera
# ----------------------------------------------------------------------------
SHOULDER_BELOW_SEAT = 62.0  # objective shoulder to the head-dovetail seat, mm
DOVETAIL_OD = 39.6  # round head dovetail; Chinese/AmScope stands are ~38-40 mm
SPIGOT_H = 10.0
ENGINE_HOLE_SPACING = (40.0, 30.0)  # engine adapter bolt pattern (slotted +-3 mm)
DMD_ABOVE_ENGINE_FACE = 3.0  # DMD active surface above the engine's mounting face
CAMERA_HOLE_SQUARE = 30.0  # RPi HQ camera: M2.5 on a 30 mm square (verify)
SENSOR_ABOVE_BOARD = 1.5  # sensor surface above the board's front face
FOCUS_RANGE = 6.0  # slot travel for setting DMD / camera parfocality, mm

WALL = 4.0
BODY = CUBE + 2 * WALL + 4  # block edge
BORE = 16.0  # clear aperture of the light path


def optical_path_to_cube_center() -> float:
    """Objective shoulder -> cube centre, along the axis."""
    return SHOULDER_BELOW_SEAT + SPIGOT_H + BODY / 2


def conjugate_distance_from_cube_center() -> float:
    """Distance from cube centre to the DMD (and, by symmetry, to the camera sensor)."""
    return IMAGE_ABOVE_SHOULDER + GLASS_SHIFT - optical_path_to_cube_center()


def head():
    d_conj = conjugate_distance_from_cube_center()
    tube_len = d_conj - BODY / 2 - DMD_ABOVE_ENGINE_FACE  # to the engine mounting face
    cam_len = d_conj - BODY / 2 - SENSOR_ABOVE_BOARD
    if tube_len < 10 or cam_len < 10:
        raise ValueError("stand too tall for this layout: shorten SPIGOT_H or use a riser")
    with BuildPart() as p:
        # spigot (bottom), z from 0
        Cylinder(DOVETAIL_OD / 2, SPIGOT_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # main block
        with Locations((0, 0, SPIGOT_H)):
            Box(BODY, BODY, BODY, align=(Align.CENTER, Align.CENTER, Align.MIN))
        zc = SPIGOT_H + BODY / 2  # cube centre
        # vertical tube to the engine
        with Locations((0, 0, SPIGOT_H + BODY)):
            Cylinder(BORE / 2 + WALL, tube_len, align=(Align.CENTER, Align.CENTER, Align.MIN))
        top = SPIGOT_H + BODY + tube_len
        with Locations((0, 0, top - 5)):
            Box(
                ENGINE_HOLE_SPACING[0] + 14,
                ENGINE_HOLE_SPACING[1] + 14,
                5,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
        # horizontal tube to the camera (+x)
        with Locations(Pos(BODY / 2, 0, zc) * Rot(0, 90, 0)):
            Cylinder(BORE / 2 + WALL, cam_len, align=(Align.CENTER, Align.CENTER, Align.MIN))
        xcam = BODY / 2 + cam_len
        with Locations((xcam - 5, 0, zc)):
            Box(
                5,
                CAMERA_HOLE_SQUARE + 10,
                CAMERA_HOLE_SQUARE + 10,
                align=(Align.MIN, Align.CENTER, Align.CENTER),
            )

        # --- subtractions --------------------------------------------------------
        # light path, vertical (through everything)
        Cylinder(
            BORE / 2, top + 1, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT
        )
        # camera path
        with Locations(Pos(0, 0, zc) * Rot(0, 90, 0)):
            Cylinder(
                BORE / 2,
                xcam + 1,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )
        # cube pocket + loading slot from -y
        with Locations((0, 0, zc)):
            Box(CUBE + 0.4, CUBE + 0.4, CUBE + 0.4, mode=Mode.SUBTRACT)
        with Locations((0, -BODY / 2, zc)):
            Box(
                CUBE + 0.4,
                BODY,
                CUBE + 0.4,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )
        # set-screw hole into the dovetail groove (M4)
        with Locations(Pos(0, -DOVETAIL_OD / 2, SPIGOT_H / 2) * Rot(90, 0, 0)):
            Cylinder(1.7, 12, mode=Mode.SUBTRACT)
        # engine slots (top) for parfocal adjustment
        sx, sy = ENGINE_HOLE_SPACING
        with BuildSketch(Plane.XY.offset(top)):
            with Locations(
                (sx / 2, sy / 2), (-sx / 2, sy / 2), (sx / 2, -sy / 2), (-sx / 2, -sy / 2)
            ):
                SlotOverall(3.4 + 2 * 3, 3.4)
        extrude(amount=-6, mode=Mode.SUBTRACT)
        # camera board holes (M2.5 clearance, slotted along the axis for focus)
        h = CAMERA_HOLE_SQUARE / 2
        for yy in (-h, h):
            for zz in (zc - h, zc + h):
                with Locations(Pos(xcam + 1, yy, zz) * Rot(0, -90, 0)):
                    Cylinder(
                        1.4, 8, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT
                    )
    return p.part


def engine_spacer(thickness: float = FOCUS_RANGE / 2):
    """Shim stack between engine and head: set DMD parfocality in 0.5 mm steps
    (print several). Fine focus at the wafer is the stand's focus knob."""
    sx, sy = ENGINE_HOLE_SPACING
    with BuildPart() as p:
        Box(sx + 14, sy + 14, thickness, align=(Align.CENTER, Align.CENTER, Align.MIN))
        Cylinder(
            BORE / 2 + 2,
            thickness,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
            mode=Mode.SUBTRACT,
        )
        with Locations((sx / 2, sy / 2), (-sx / 2, sy / 2), (sx / 2, -sy / 2), (-sx / 2, -sy / 2)):
            Cylinder(
                1.7, thickness, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT
            )
    return p.part


# ----------------------------------------------------------------------------
# Motion: belt-drive the stand's own knobs. Precision is not needed in XY (the
# camera closes the loop), so a 20T:60T GT2 belt on the coaxial stage knobs is
# plenty. Z uses the fine-focus knob (typ. 0.1-0.2 mm/rev): with 3:1 and 1/16
# microstepping that's ~0.02-0.04 um per microstep.
# ----------------------------------------------------------------------------
KNOB_D = 22.0  # measure each knob
KNOB_GRIP_H = 10.0
GT2_TEETH = 60


def knob_pulley(knob_d: float = KNOB_D, teeth: int = GT2_TEETH):
    """A GT2 pulley that slips over a knob (glue or 2x M3 grub screws)."""
    pitch_r = teeth * 2.0 / (2 * math.pi)
    outer_r = pitch_r - 0.254
    h = 8.0
    with BuildPart() as p:
        with BuildSketch():
            Circle(outer_r)
            with PolarLocations(outer_r, teeth):
                Circle(0.555, mode=Mode.SUBTRACT)  # approximate GT2 tooth gap
        extrude(amount=h)
        # flanges
        Cylinder(outer_r + 1.2, 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0, 0, h - 1)):
            Cylinder(outer_r + 1.2, 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # grip sleeve
        with Locations((0, 0, h)):
            Cylinder(knob_d / 2 + 3, KNOB_GRIP_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
        Cylinder(
            knob_d / 2 + 0.2,
            h + KNOB_GRIP_H,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
            mode=Mode.SUBTRACT,
        )
        for a in (0, 120):
            r = math.radians(a)
            with Locations(
                Pos(
                    math.cos(r) * (knob_d / 2 + 3),
                    math.sin(r) * (knob_d / 2 + 3),
                    h + KNOB_GRIP_H / 2,
                )
                * Rot(0, 90, a)
            ):
                Cylinder(1.4, 8, mode=Mode.SUBTRACT)
    return p.part


def nema17_bracket(standoff: float = 30.0):
    """L-bracket: NEMA 17 face with slotted holes (belt tension), base with two M5
    slots to clamp to the stand's base or a 2020 extrusion."""
    t = 5.0
    w = 46.0
    with BuildPart() as p:
        Box(w, t, w, align=(Align.CENTER, Align.MIN, Align.MIN))  # motor face (XZ plane)
        Box(w, standoff + t, t, align=(Align.CENTER, Align.MIN, Align.MIN))  # base
        # gusset
        with BuildSketch(Plane.YZ):
            Polygon((t, t), (standoff, t), (t, w - 6), align=None)
        extrude(amount=3, both=True)
        # motor boss + slotted holes (31 mm square), slot along z for belt tension
        with Locations(Pos(0, 0, w / 2) * Rot(-90, 0, 0)):
            Cylinder(11.5, t, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
        with BuildSketch(Plane.XZ):
            with Locations(*[(x, w / 2 + z) for x in (-15.5, 15.5) for z in (-15.5, 15.5)]):
                SlotOverall(3.4 + 4, 3.4, rotation=90)
        extrude(amount=-t, mode=Mode.SUBTRACT)
        with BuildSketch(Plane.XY):
            with Locations((-12, t + standoff / 2 + 2), (12, t + standoff / 2 + 2)):
                SlotOverall(5.4 + 8, 5.4, rotation=90)
        extrude(amount=t, mode=Mode.SUBTRACT)
    return p.part


PARTS = {
    "head": head,
    "engine_spacer": engine_spacer,
    "knob_pulley_60T": knob_pulley,
    "nema17_bracket": nema17_bracket,
}


def render(part, path: str, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    verts, tris = part.tessellate(0.2, 0.3)
    pts = [(v.X, v.Y, v.Z) for v in verts]
    faces = [[pts[i] for i in t] for t in tris]
    fig = plt.figure(figsize=(5, 5), dpi=130)
    ax = fig.add_subplot(projection="3d")
    coll = Poly3DCollection(faces, facecolor="#9fc2ea", edgecolor="#2f5f96", linewidths=0.05)
    ax.add_collection3d(coll)
    xs, ys, zs = zip(*pts, strict=True)
    span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) / 2
    cx, cy, cz = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2
    ax.set_xlim(cx - span, cx + span)
    ax.set_ylim(cy - span, cy + span)
    ax.set_zlim(cz - span, cz + span)
    ax.view_init(elev=22, azim=-55)
    ax.set_axis_off()
    ax.set_title(title, fontsize=10)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(here, "stl"), exist_ok=True)
    os.makedirs(os.path.join(here, "renders"), exist_ok=True)
    print(f"cube glass shift: {GLASS_SHIFT:.2f} mm")
    print(f"cube centre -> DMD / camera sensor: {conjugate_distance_from_cube_center():.1f} mm")
    for name, fn in PARTS.items():
        part = fn()
        bb = part.bounding_box()
        export_stl(part, os.path.join(here, "stl", f"{name}.stl"))
        render(part, os.path.join(here, "renders", f"{name}.png"), name)
        size = f"{bb.size.X:6.1f} x {bb.size.Y:6.1f} x {bb.size.Z:6.1f} mm"
        print(f"{name:18s} {size}  vol {part.volume / 1000:.1f} cm3")


if __name__ == "__main__":
    main()
