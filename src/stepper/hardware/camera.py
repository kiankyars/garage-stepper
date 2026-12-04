"""USB/UVC camera (or Raspberry Pi camera via libcamera's V4L2 shim) through OpenCV.

Lock exposure and gain: autofocus and mark-finding compare images, and auto-exposure
changing between frames ruins that.
"""

from __future__ import annotations

import numpy as np


class OpenCVCamera:
    def __init__(
        self,
        index: int = 0,
        width: int | None = None,
        height: int | None = None,
        exposure: float | None = None,
        gain: float | None = None,
        channel: str = "red",  # alignment light is red: use that channel (less noise)
        average: int = 2,
    ):
        import cv2  # optional dependency: pip install opencv-python

        self.cv2 = cv2
        self.cap = cv2.VideoCapture(index)
        if width:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        if height:
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if exposure is not None:
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)  # manual (V4L2 convention)
            self.cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
        if gain is not None:
            self.cap.set(cv2.CAP_PROP_GAIN, gain)
        self.channel = {"blue": 0, "green": 1, "red": 2, "gray": None}[channel]
        self.average = average
        ok, f = self.cap.read()
        if not ok:
            raise RuntimeError(f"camera {index} returned no frame")
        self.shape = f.shape[:2]

    def grab(self) -> np.ndarray:
        for _ in range(2):  # flush stale buffered frames
            self.cap.grab()
        acc = None
        for _ in range(self.average):
            ok, f = self.cap.read()
            if not ok:
                raise RuntimeError("camera read failed")
            img = (
                self.cv2.cvtColor(f, self.cv2.COLOR_BGR2GRAY)
                if self.channel is None
                else f[..., self.channel]
            ).astype(np.float32) / 255.0
            acc = img if acc is None else acc + img
        return acc / self.average
