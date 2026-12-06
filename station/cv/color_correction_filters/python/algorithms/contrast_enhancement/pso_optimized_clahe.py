"""PSO-optimized CLAHE on LAB lightness."""
from __future__ import annotations

import cv2
import numpy as np

from .common import apply_clahe, validate_bgr


def _objective(source_l: np.ndarray, enhanced_l: np.ndarray) -> float:
    """No-reference score: entropy and contrast, with a brightness-drift cost."""
    histogram = np.bincount(enhanced_l.ravel(), minlength=256).astype(np.float64)
    probabilities = histogram / histogram.sum()
    nonzero = probabilities > 0
    entropy = -float(np.sum(probabilities[nonzero] * np.log2(probabilities[nonzero]))) / 8.0
    contrast = min(float(enhanced_l.std()) / 128.0, 1.0)
    brightness_drift = abs(float(enhanced_l.mean()) - float(source_l.mean())) / 255.0
    return 0.6 * entropy + 0.4 * contrast - 0.2 * brightness_drift


def _pso_parameters(
    l_channel: np.ndarray, particles: int = 8, iterations: int = 6
) -> tuple[float, int]:
    """Search clip limit and square tile grid using deterministic PSO.

    The search uses a reduced luminance image (maximum side 256) and the
    no-reference objective above. It is a practical heuristic, not a parameter
    recipe claimed by a specific paper.
    """
    h, w = l_channel.shape
    max_grid = float(max(2, min(16, h, w)))
    bounds_low = np.array([1.0, 2.0], dtype=np.float64)
    bounds_high = np.array([6.0, max_grid], dtype=np.float64)
    rng = np.random.default_rng(0)

    scale = min(1.0, 256.0 / max(h, w))
    if scale < 1.0:
        small = cv2.resize(
            l_channel,
            (max(1, round(w * scale)), max(1, round(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = l_channel

    positions = rng.uniform(bounds_low, bounds_high, size=(particles, 2))
    velocities = np.zeros_like(positions)
    personal_positions = positions.copy()
    personal_scores = np.full(particles, -np.inf, dtype=np.float64)
    global_position = positions[0].copy()
    global_score = -np.inf

    for _ in range(iterations):
        for index, position in enumerate(positions):
            clip_limit = float(position[0])
            grid_size = int(np.clip(round(position[1]), 2, max_grid))
            score = _objective(small, apply_clahe(small, clip_limit, grid_size))
            if score > personal_scores[index]:
                personal_scores[index] = score
                personal_positions[index] = position.copy()
            if score > global_score:
                global_score = score
                global_position = position.copy()

        r_personal = rng.random((particles, 2))
        r_global = rng.random((particles, 2))
        velocities = (
            0.5 * velocities
            + 1.4 * r_personal * (personal_positions - positions)
            + 1.4 * r_global * (global_position - positions)
        )
        positions = np.clip(positions + velocities, bounds_low, bounds_high)

    return float(global_position[0]), int(np.clip(round(global_position[1]), 2, max_grid))


def pso_optimized_clahe(image_bgr: np.ndarray) -> np.ndarray:
    """Apply LAB-L CLAHE with parameters chosen by a small deterministic PSO.

    The objective combines normalized luminance entropy and contrast while
    penalizing changes to mean brightness.
    """
    image = validate_bgr(image_bgr)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    clip_limit, grid_size = _pso_parameters(lab[:, :, 0])
    lab[:, :, 0] = apply_clahe(lab[:, :, 0], clip_limit, grid_size)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
