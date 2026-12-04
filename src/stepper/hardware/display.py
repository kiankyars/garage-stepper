"""A DLP projector / light engine driven as an HDMI display.

The engine shows up as a second monitor. We open a borderless fullscreen window on
it and draw frames 1:1 at its native resolution (the frame must be exactly the DMD
size, and every "enhancement" in the projector menu - keystone, sharpening, dynamic
black, scaling, XPR - must be off).

Channels: 'align' is drawn into the red channel (does not expose positive resist),
'expose' into the channel wired to the exposing LED (blue on a stock projector; on a
405 nm LED swap, whichever channel's LED you replaced).

Pixel-shifting engines (e.g. the DLP230NP, a 960x540 array shown as 1080p): if the
shift can't be switched off, set input_scale = 2. Each mirror is then drawn as a 2x2
block of input pixels, so every shifted sub-frame carries the same pattern. What
remains is a fixed sub-mirror offset (calibration absorbs it) and a blur far below
the optical cutoff.
"""

from __future__ import annotations

import time

import numpy as np

_CHANNEL_INDEX = {"red": 2, "green": 1, "blue": 0}  # OpenCV is BGR


class HdmiProjector:
    def __init__(
        self,
        shape: tuple[int, int] = (480, 854),
        screen_x: int = 1920,
        screen_y: int = 0,
        expose_channel: str = "blue",
        align_channel: str = "red",
        align_gain: float = 1.0,
        window: str = "stepper-dmd",
        gray_lut: str | None = None,
        input_scale: int = 1,
    ):
        import cv2  # optional dependency: pip install opencv-python

        self.cv2 = cv2
        self.shape = shape
        self.window = window
        self.expose_idx = _CHANNEL_INDEX[expose_channel]
        self.align_idx = _CHANNEL_INDEX[align_channel]
        self.align_gain = align_gain
        self.input_scale = int(input_scale)
        # .npy from calibrate.gray_lut: linear dose (index/255) -> frame value
        self.lut = None if gray_lut is None else np.load(gray_lut)
        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
        cv2.moveWindow(window, screen_x, screen_y)
        cv2.setWindowProperty(window, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        self.blank()

    def _draw(self, rgb: np.ndarray) -> None:
        if self.input_scale > 1:
            k = self.input_scale
            rgb = np.repeat(np.repeat(rgb, k, axis=0), k, axis=1)
        self.cv2.imshow(self.window, rgb)
        self.cv2.waitKey(1)

    def show(self, frame: np.ndarray, channel: str = "align") -> None:
        f = np.asarray(frame, float)
        if f.shape != self.shape:
            raise ValueError(f"frame {f.shape} != DMD {self.shape}; frames must be 1:1")
        out = np.zeros((*self.shape, 3), np.uint8)
        idx = self.expose_idx if channel == "expose" else self.align_idx
        gain = 1.0 if channel == "expose" else self.align_gain
        f = np.clip(f * gain, 0, 1)
        if channel == "expose" and self.lut is not None:
            f = np.interp(f, np.linspace(0, 1, len(self.lut)), self.lut)
        out[..., idx] = np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8)
        self._draw(out)

    def blank(self) -> None:
        self._draw(np.zeros((*self.shape, 3), np.uint8))

    def expose(self, frame: np.ndarray, seconds: float) -> None:
        # Software timing: +-1 video frame (~17 ms). Under 1% of a multi-second dose.
        self.show(frame, channel="expose")
        time.sleep(seconds)
        self.blank()
