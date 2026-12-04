"""Hardware interfaces. Everything above this layer is hardware-agnostic."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

import numpy as np


class Stage(Protocol):
    def move_to(
        self, x: float | None = None, y: float | None = None, z: float | None = None
    ) -> None:
        """Absolute move in um; blocks until settled."""

    def position(self) -> tuple[float, float, float]:
        """Reported (x, y, z) in um."""

    def home(self) -> None: ...


class Projector(Protocol):
    shape: tuple[int, int]  # (rows, cols) of the DMD

    def show(self, frame: np.ndarray, channel: str = "align") -> None:
        """Display a 0..1 frame. channel: 'align' (red, safe) or 'expose' (blue/UV)."""

    def blank(self) -> None: ...


class Camera(Protocol):
    shape: tuple[int, int]

    def grab(self) -> np.ndarray:
        """Grayscale float image."""


@dataclass
class Rig:
    stage: Stage
    projector: Projector
    camera: Camera

    def expose(self, frame: np.ndarray, seconds: float) -> None:
        """Default exposure: show on the exposure channel, wait, blank.

        Backends with hardware-timed exposure (LED enable line, DLP pattern mode)
        override this by providing an `expose` method on the projector.
        """
        native = getattr(self.projector, "expose", None)
        if native is not None:
            native(frame, seconds)
            return
        self.projector.show(frame, channel="expose")
        time.sleep(seconds)
        self.projector.blank()

    def grab_with(self, frame: np.ndarray) -> np.ndarray:
        self.projector.show(frame, channel="align")
        img = self.camera.grab()
        return img
