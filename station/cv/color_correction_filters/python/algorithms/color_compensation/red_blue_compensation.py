"""Independent red and blue channel compensation."""
from __future__ import annotations

import numpy as np

from .common import from_unit_float, to_unit_float


def red_blue_compensation(image: np.ndarray, alpha: float = 1.0) -> np.ndarray:
    """Adjust red and blue independently toward green, preserving green.

    Each adjustment uses the red-compensation per-pixel attenuation form,
    substituting blue for red for the blue channel. ``alpha`` controls strength.
    """
    if not np.isfinite(alpha):
        raise ValueError("alpha must be finite")
    source = np.asarray(image)
    unit, scale = to_unit_float(source)
    b, g, r = (unit[:, :, i] for i in range(3))
    green_mean = float(g.mean())
    corrected = unit.copy()
    corrected[:, :, 2] = r + alpha * (green_mean - float(r.mean())) * (1.0 - r) * g
    corrected[:, :, 0] = b + alpha * (green_mean - float(b.mean())) * (1.0 - b) * g
    return from_unit_float(corrected, source.dtype, scale)
