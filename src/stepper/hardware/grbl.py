"""XYZ stage driven by any GRBL-compatible controller (GRBL 1.1 on an Arduino CNC
shield, FluidNC on an ESP32, grblHAL...). Units on the wire are mm; the API is um.

Anti-backlash: every axis approaches its target from the same side (negative), by
overshooting and coming back. With an open-loop leadscrew stage that buys
repeatability of a few um, which is all the stepper needs: the camera measures the
residual error and the pattern is re-rendered to absorb it.
"""

from __future__ import annotations

import re
import time

_STATUS = re.compile(r"<(\w+)[|,].*?[MW]Pos:([-\d.]+),([-\d.]+),([-\d.]+)")


class GrblStage:
    def __init__(
        self,
        port: str,
        baud: int = 115200,
        feed_mm_min: float = 300.0,
        z_feed_mm_min: float = 30.0,
        approach_um: float = 30.0,
        settle_s: float = 0.3,
        timeout_s: float = 60.0,
    ):
        import serial  # optional dependency: pip install pyserial

        self.ser = serial.Serial(port, baud, timeout=0.2)
        self.feed = feed_mm_min
        self.z_feed = z_feed_mm_min
        self.approach = approach_um
        self.settle = settle_s
        self.timeout = timeout_s
        time.sleep(2.0)  # GRBL resets on connect
        self.ser.reset_input_buffer()
        self._cmd("$X")  # clear alarm lock (no limit switches on a minimal build)
        self._cmd("G21 G90")  # mm, absolute
        self._pos = list(self._query())

    # --- protocol -------------------------------------------------------------
    def _cmd(self, line: str) -> None:
        self.ser.write((line + "\n").encode())
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            resp = self.ser.readline().decode(errors="ignore").strip()
            if resp == "ok":
                return
            if resp.startswith("error") or resp.startswith("ALARM"):
                raise RuntimeError(f"GRBL: {line!r} -> {resp}")
        raise TimeoutError(f"GRBL: no ok for {line!r}")

    def _query(self) -> tuple[str, float, float, float]:
        self.ser.write(b"?")
        deadline = time.time() + 2.0
        while time.time() < deadline:
            m = _STATUS.search(self.ser.readline().decode(errors="ignore"))
            if m:
                state, x, y, z = m.groups()
                self._state = state
                return (float(x) * 1000, float(y) * 1000, float(z) * 1000)
        raise TimeoutError("GRBL: no status report")

    def _wait_idle(self) -> None:
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            self._query()
            if self._state == "Idle":
                time.sleep(self.settle)
                return
            time.sleep(0.05)
        raise TimeoutError("GRBL: move did not finish")

    def _go(self, axes: dict[str, float], feed: float) -> None:
        words = " ".join(f"{a}{v / 1000:.4f}" for a, v in axes.items())
        self._cmd(f"G1 {words} F{feed:.1f}")
        self._wait_idle()

    # --- Stage protocol ---------------------------------------------------------
    def move_to(self, x: float | None = None, y: float | None = None, z: float | None = None):
        xy = {a: v for a, v in (("X", x), ("Y", y)) if v is not None}
        if xy:
            self._go({a: v - self.approach for a, v in xy.items()}, self.feed)
            self._go(xy, self.feed)
        if z is not None:
            self._go({"Z": z - self.approach / 10}, self.z_feed)
            self._go({"Z": z}, self.z_feed)
        for i, v in enumerate((x, y, z)):
            if v is not None:
                self._pos[i] = v

    def position(self) -> tuple[float, float, float]:
        return tuple(self._pos)  # type: ignore[return-value]

    def home(self) -> None:
        self._cmd("$H")
        self._wait_idle()
        self._pos = list(self._query())

    def zero_here(self) -> None:
        """Make the current position (0, 0, 0) in work coordinates."""
        self._cmd("G10 L20 P1 X0 Y0 Z0")
        self._pos = [0.0, 0.0, 0.0]
