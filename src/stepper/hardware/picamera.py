"""Raspberry Pi CSI camera (HQ / Global Shutter) through Picamera2.

On current Raspberry Pi OS the CSI cameras live behind libcamera, and OpenCV's
VideoCapture usually can't open them. Picamera2 ships with Raspberry Pi OS
(`sudo apt install python3-picamera2`); create the venv with `--system-site-packages`
so it is importable.

Auto-exposure and auto-white-balance are switched off. Autofocus and mark-finding
compare frames, and AE/AWB changing between frames ruins that.
"""

from __future__ import annotations

import numpy as np

# Picamera2's "RGB888" is stored B, G, R in memory (same order as OpenCV).
_CHANNEL_INDEX = {"blue": 0, "green": 1, "red": 2, "gray": None}


class PiCamera:
    def __init__(
        self,
        size: tuple[int, int] = (2028, 1520),  # HQ camera 2x2-binned mode, full FOV
        exposure_us: int = 20000,
        gain: float = 1.0,
        channel: str = "red",
        average: int = 2,
        camera_num: int = 0,
    ):
        from picamera2 import Picamera2  # optional dependency, see module docstring

        self.cam = Picamera2(camera_num)
        cfg = self.cam.create_still_configuration(
            main={"size": tuple(size), "format": "RGB888"}, buffer_count=2
        )
        self.cam.configure(cfg)
        self.cam.set_controls(
            {
                "AeEnable": False,
                "AwbEnable": False,
                "ExposureTime": int(exposure_us),
                "AnalogueGain": float(gain),
            }
        )
        self.cam.start()
        self.channel = _CHANNEL_INDEX[channel]
        self.average = average
        f = self.cam.capture_array()
        self.shape = f.shape[:2]

    def _one(self) -> np.ndarray:
        f = self.cam.capture_array()
        img = f.mean(axis=2) if self.channel is None else f[..., self.channel]
        return img.astype(np.float32) / 255.0

    def grab(self) -> np.ndarray:
        self._one()  # drop a frame that may have started before the scene changed
        acc = self._one()
        for _ in range(self.average - 1):
            acc += self._one()
        return acc / self.average

    def close(self) -> None:
        self.cam.stop()
