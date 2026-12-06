"""Shared input/output helpers for the color compensation algorithms."""
from __future__ import annotations

import numpy as np


def to_unit_float(image: np.ndarray) -> tuple[np.ndarray, float]:
    """Return a validated BGR image in [0, 1] and the original value scale."""
    image = np.asarray(image)
    if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
        raise ValueError("image must be a non-empty three-channel BGR array")
    if np.issubdtype(image.dtype, np.integer):
        scale = float(np.iinfo(image.dtype).max)
    elif np.issubdtype(image.dtype, np.floating):
        if not np.isfinite(image).all():
            raise ValueError("image values must be finite")
        scale = 1.0 if image.min() >= 0.0 and image.max() <= 1.0 else 255.0
    else:
        raise TypeError("image dtype must be an integer or floating-point type")
    return np.clip(image.astype(np.float32) / scale, 0.0, 1.0), scale


def from_unit_float(image: np.ndarray, dtype: np.dtype, scale: float) -> np.ndarray:
    """Restore a normalized image to the source dtype and range."""
    image = np.clip(image, 0.0, 1.0)
    if np.issubdtype(dtype, np.integer):
        return np.rint(image * scale).astype(dtype)
    return (image * scale).astype(dtype)
