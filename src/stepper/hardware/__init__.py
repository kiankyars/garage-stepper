"""Hardware backends. `build_rig` turns a TOML [hardware] table into a Rig."""

from __future__ import annotations

from typing import Any

from .base import Camera, Projector, Rig, Stage

__all__ = ["Camera", "Projector", "Rig", "Stage", "build_rig"]


def build_rig(cfg: dict[str, Any]) -> Rig:
    """Example config (see examples/rig.toml):

    [stage]      port = "/dev/ttyUSB0"
    [projector]  shape = [480, 854]  screen_x = 1920  expose_channel = "blue"
    [camera]     kind = "picamera2"  exposure_us = 20000    (or kind = "opencv", index = 0)
    """
    if cfg.get("sim"):
        from .sim import SimConfig, sim_rig

        _, rig = sim_rig(SimConfig(**cfg.get("sim_config", {})))
        return rig
    from .display import HdmiProjector
    from .grbl import GrblStage

    p = dict(cfg.get("projector", {}))
    if "shape" in p:
        p["shape"] = tuple(p["shape"])
    c = dict(cfg.get("camera", {}))
    kind = c.pop("kind", "opencv")
    if kind == "picamera2":
        from .picamera import PiCamera

        camera: Camera = PiCamera(**c)
    elif kind == "opencv":
        from .camera import OpenCVCamera

        camera = OpenCVCamera(**c)
    else:
        raise ValueError(f"unknown camera kind {kind!r} (picamera2 | opencv)")
    return Rig(stage=GrblStage(**cfg["stage"]), projector=HdmiProjector(**p), camera=camera)
