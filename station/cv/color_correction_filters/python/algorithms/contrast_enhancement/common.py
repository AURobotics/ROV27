"""Shared CLAHE input validation and channel processing helpers."""
from __future__ import annotations

import cv2
import numpy as np


def validate_bgr(image: np.ndarray) -> np.ndarray:
    image = np.asarray(image)
    if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
        raise ValueError("image must be a non-empty three-channel BGR image")
    if image.dtype != np.uint8:
        raise TypeError("CLAHE methods expect an 8-bit uint8 BGR image")
    return image


def apply_clahe(channel: np.ndarray, clip_limit: float = 2.0, tile_grid_size: int = 8) -> np.ndarray:
    if not np.isfinite(clip_limit) or clip_limit <= 0:
        raise ValueError("clip_limit must be finite and > 0")
    if tile_grid_size < 2:
        raise ValueError("tile_grid_size must be >= 2")
    clahe = cv2.createCLAHE(
        clipLimit=float(clip_limit),
        tileGridSize=(int(tile_grid_size), int(tile_grid_size)),
    )
    return clahe.apply(channel)
