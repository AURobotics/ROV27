"""Importable underwater BGR-image filter.

Pipeline: red/blue compensation -> white balance -> global Gray World ->
image-adaptive PSO-optimized CLAHE on the LAB lightness channel.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class UnderwaterClaheConfig:
    """Parameters for the underwater enhancement pipeline."""

    red_blue_alpha: float = 1.0
    white_balance_max_gain: float = 4.0
    gray_world_max_gain: float = 4.0
    pso_particles: int = 8
    pso_iterations: int = 6
    max_search_side: int = 256


class UnderwaterClaheFilter:
    """Apply red/blue compensation, two white-balance stages, and PSO-CLAHE.

    Input and output images are uint8 OpenCV BGR arrays. The filter has no
    file or display side effects, so it can be called directly from a ROS node.
    """

    def __init__(self, config: UnderwaterClaheConfig | None = None) -> None:
        self.config = config or UnderwaterClaheConfig()
        self._validate_config()

    def _validate_config(self) -> None:
        cfg = self.config
        if not np.isfinite(cfg.red_blue_alpha):
            raise ValueError("red_blue_alpha must be finite")
        gains = (cfg.white_balance_max_gain, cfg.gray_world_max_gain)
        if not all(np.isfinite(gain) and gain >= 0 for gain in gains):
            raise ValueError("maximum gains must be finite and >= 0")
        if cfg.pso_particles < 1 or cfg.pso_iterations < 1:
            raise ValueError("PSO particles and iterations must be >= 1")
        if cfg.max_search_side < 1:
            raise ValueError("max_search_side must be >= 1")

    @staticmethod
    def _validate_image(image_bgr: np.ndarray) -> np.ndarray:
        image = np.asarray(image_bgr)
        if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
            raise ValueError("image must be a non-empty three-channel BGR array")
        if image.dtype != np.uint8:
            raise TypeError("image must have dtype uint8")
        return image

    @staticmethod
    def _to_uint8_round_even(unit_image: np.ndarray) -> np.ndarray:
        return np.rint(np.clip(unit_image, 0.0, 1.0) * 255.0).astype(np.uint8)

    @staticmethod
    def _to_uint8_half_up(unit_image: np.ndarray) -> np.ndarray:
        return (np.clip(unit_image, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    def _red_blue_compensation(self, image_bgr: np.ndarray) -> np.ndarray:
        image = image_bgr.astype(np.float32) / 255.0
        blue, green, red = (image[:, :, channel] for channel in range(3))
        green_mean = float(green.mean())
        red_mean = float(red.mean())
        blue_mean = float(blue.mean())

        corrected = image.copy()
        alpha = self.config.red_blue_alpha
        corrected[:, :, 2] = red + alpha * (green_mean - red_mean) * (1.0 - red) * green
        corrected[:, :, 0] = blue + alpha * (green_mean - blue_mean) * (1.0 - blue) * green
        return self._to_uint8_round_even(corrected)

    @staticmethod
    def _gray_world(image_bgr: np.ndarray, max_gain: float, half_up: bool) -> np.ndarray:
        image = image_bgr.astype(np.float32) / 255.0
        channel_means = image.mean(axis=(0, 1))
        gray_reference = float(channel_means.mean())
        gains = gray_reference / np.maximum(channel_means, 1e-6)
        if max_gain > 0:
            gains = np.minimum(gains, max_gain)

        corrected = np.clip(image * gains.reshape(1, 1, 3), 0.0, 1.0)
        if half_up:
            return UnderwaterClaheFilter._to_uint8_half_up(corrected)
        return UnderwaterClaheFilter._to_uint8_round_even(corrected)

    @staticmethod
    def _apply_clahe(lightness: np.ndarray, clip_limit: float, grid_size: int) -> np.ndarray:
        clahe = cv2.createCLAHE(
            clipLimit=float(clip_limit),
            tileGridSize=(int(grid_size), int(grid_size)),
        )
        return clahe.apply(lightness)

    @staticmethod
    def _objective(source_l: np.ndarray, enhanced_l: np.ndarray) -> float:
        histogram = np.bincount(enhanced_l.ravel(), minlength=256).astype(np.float64)
        probabilities = histogram / histogram.sum()
        nonzero = probabilities > 0
        entropy = -float(np.sum(probabilities[nonzero] * np.log2(probabilities[nonzero]))) / 8.0
        contrast = min(float(enhanced_l.std()) / 128.0, 1.0)
        brightness_drift = abs(float(enhanced_l.mean()) - float(source_l.mean())) / 255.0
        return 0.6 * entropy + 0.4 * contrast - 0.2 * brightness_drift

    def _pso_parameters(self, lightness: np.ndarray) -> tuple[float, int]:
        cfg = self.config
        height, width = lightness.shape
        max_grid = float(max(2, min(16, height, width)))
        scale = min(1.0, cfg.max_search_side / max(height, width))
        if scale < 1.0:
            search_image = cv2.resize(
                lightness,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            search_image = lightness

        lower = np.array([1.0, 2.0], dtype=np.float64)
        upper = np.array([6.0, max_grid], dtype=np.float64)
        rng = np.random.default_rng(0)
        positions = rng.uniform(lower, upper, size=(cfg.pso_particles, 2))
        velocities = np.zeros_like(positions)
        personal_positions = positions.copy()
        personal_scores = np.full(cfg.pso_particles, -np.inf, dtype=np.float64)
        global_position = positions[0].copy()
        global_score = -np.inf

        for _ in range(cfg.pso_iterations):
            for index, position in enumerate(positions):
                clip_limit = float(position[0])
                grid_size = int(np.clip(round(position[1]), 2, max_grid))
                enhanced = self._apply_clahe(search_image, clip_limit, grid_size)
                score = self._objective(search_image, enhanced)
                if score > personal_scores[index]:
                    personal_scores[index] = score
                    personal_positions[index] = position.copy()
                if score > global_score:
                    global_score = score
                    global_position = position.copy()

            r_personal = rng.random((cfg.pso_particles, 2))
            r_global = rng.random((cfg.pso_particles, 2))
            velocities = (
                0.5 * velocities
                + 1.4 * r_personal * (personal_positions - positions)
                + 1.4 * r_global * (global_position - positions)
            )
            positions = np.clip(positions + velocities, lower, upper)

        return (
            float(global_position[0]),
            int(np.clip(round(global_position[1]), 2, max_grid)),
        )

    def _pso_optimized_clahe(self, image_bgr: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
        lightness, channel_a, channel_b = cv2.split(lab)
        clip_limit, grid_size = self._pso_parameters(lightness)
        lightness = self._apply_clahe(lightness, clip_limit, grid_size)
        enhanced_lab = cv2.merge((lightness, channel_a, channel_b))
        return cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)

    def apply(self, image_bgr: np.ndarray) -> np.ndarray:
        """Return the enhanced BGR image, applying each stage to its predecessor."""
        image = self._validate_image(image_bgr)
        compensated = self._red_blue_compensation(image)
        balanced = self._gray_world(
            compensated,
            max_gain=self.config.white_balance_max_gain,
            half_up=False,
        )
        gray_corrected = self._gray_world(
            balanced,
            max_gain=self.config.gray_world_max_gain,
            half_up=True,
        )
        return self._pso_optimized_clahe(gray_corrected)


def filter_uwb_clahe(image_bgr: np.ndarray) -> np.ndarray:
    """Convenience function using the default underwater filter parameters."""
    return UnderwaterClaheFilter().apply(image_bgr)
