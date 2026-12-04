"""Illumination non-uniformity correction.

Projector illumination is typically +/-10-20% across the field, which is a +/-10-20%
dose error - enough to swing CD by a lot near the resolution limit. Measure the
field once, then pre-compensate the pattern:

* HDMI/video mode: multiply the frame by a gain map (gray = PWM duty, time-averaged
  over a multi-second exposure).
* Pattern/trigger mode (binary frames, exact timing): split the exposure into
  sub-exposures where bright regions drop out early.
"""

from __future__ import annotations

import numpy as np


def gain_map(measured: np.ndarray, smooth_px: int = 15, floor: float = 0.5) -> np.ndarray:
    """Measured intensity of an all-on frame (DMD coordinates) -> per-mirror gain <= 1.

    The dimmest point gets gain 1; everything else is attenuated to match it. `floor`
    refuses to waste more than (1-floor) of the light anywhere.
    """
    m = np.asarray(measured, float)
    if smooth_px > 1:
        m = _box_blur(m, smooth_px)
    m = np.maximum(m, 1e-9)
    g = m.min() / m
    if g.min() < floor:
        # Too non-uniform to fully correct without throwing light away; clip the
        # hottest regions (they'll be slightly over-exposed) rather than dim everything.
        g = np.maximum(g, floor)
    return g


def apply_gain(frame: np.ndarray, gain: np.ndarray, levels: int = 255) -> np.ndarray:
    out = np.clip(np.asarray(frame, float) * gain, 0, 1)
    return np.round(out * levels) / levels


def binary_subexposures(
    frame: np.ndarray, gain: np.ndarray, n: int = 8
) -> list[tuple[np.ndarray, float]]:
    """Decompose frame*gain into n binary frames of equal duration 1/n each.

    Mirror is ON in sub-frame k if its target duty > k/n. Sum of durations of the
    frames it is ON in == quantised target duty.
    """
    target = np.clip(np.asarray(frame, float) * gain, 0, 1)
    q = np.round(target * n)
    return [((q > k).astype(float), 1.0 / n) for k in range(n)]


def uniformity(measured: np.ndarray) -> float:
    """(max - min) / (max + min) of the measured field: the usual spec number."""
    m = np.asarray(measured, float)
    return float((m.max() - m.min()) / (m.max() + m.min()))


def _box_blur(a: np.ndarray, k: int) -> np.ndarray:
    pad = k // 2
    p = np.pad(a, pad, mode="edge")
    c = np.pad(p, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    s = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return s[: a.shape[0], : a.shape[1]] / (k * k)
