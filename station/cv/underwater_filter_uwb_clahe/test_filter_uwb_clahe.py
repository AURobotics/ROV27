"""Unit tests for the importable underwater CLAHE filter."""
from __future__ import annotations

import unittest
from unittest import mock

import numpy as np

from . import UnderwaterClaheConfig, UnderwaterClaheFilter, filter_uwb_clahe


class UnderwaterClaheFilterTests(unittest.TestCase):
    @staticmethod
    def sample_image() -> np.ndarray:
        y, x = np.indices((72, 96))
        blue = (2 * x + y) % 256
        green = (3 * y + 40) % 256
        red = (x + 2 * y + 80) % 256
        return np.stack((blue, green, red), axis=2).astype(np.uint8)

    def test_documented_default_parameters(self) -> None:
        config = UnderwaterClaheConfig()
        self.assertEqual(config.red_blue_alpha, 1.0)
        self.assertEqual(config.white_balance_max_gain, 4.0)
        self.assertEqual(config.gray_world_max_gain, 4.0)
        self.assertEqual(config.pso_particles, 8)
        self.assertEqual(config.pso_iterations, 6)
        self.assertEqual(config.max_search_side, 256)

    def test_pipeline_order_and_sequential_inputs(self) -> None:
        image = self.sample_image()
        original = image.copy()
        filter_instance = UnderwaterClaheFilter()
        calls: list[tuple[str, np.ndarray, dict[str, object]]] = []

        def stage(name: str, output_value: int):
            def run(input_image: np.ndarray, **kwargs: object) -> np.ndarray:
                calls.append((name, input_image.copy(), kwargs))
                return np.full_like(input_image, output_value)
            return run

        with (
            mock.patch.object(
                filter_instance, "_red_blue_compensation", side_effect=stage("red_blue", 11)
            ),
            mock.patch.object(
                filter_instance,
                "_gray_world",
                side_effect=stage("gray_world", 22),
            ) as gray_world,
            mock.patch.object(
                filter_instance, "_pso_optimized_clahe", side_effect=stage("clahe", 44)
            ),
        ):
            result = filter_instance.apply(image)

        self.assertEqual([name for name, _, _ in calls], ["red_blue", "gray_world", "gray_world", "clahe"])
        np.testing.assert_array_equal(calls[0][1], original)
        np.testing.assert_array_equal(calls[1][1], np.full_like(image, 11))
        np.testing.assert_array_equal(calls[2][1], np.full_like(image, 22))
        np.testing.assert_array_equal(calls[3][1], np.full_like(image, 22))
        self.assertEqual(gray_world.call_args_list[0].kwargs, {"max_gain": 4.0, "half_up": False})
        self.assertEqual(gray_world.call_args_list[1].kwargs, {"max_gain": 4.0, "half_up": True})
        np.testing.assert_array_equal(result, np.full_like(image, 44))
        np.testing.assert_array_equal(image, original)

    def test_apply_returns_valid_image_without_mutating_input(self) -> None:
        image = self.sample_image()
        original = image.copy()

        result = UnderwaterClaheFilter().apply(image)

        self.assertEqual(result.shape, image.shape)
        self.assertEqual(result.dtype, np.uint8)
        self.assertTrue(np.isfinite(result).all())
        np.testing.assert_array_equal(image, original)

    def test_fixed_seed_is_deterministic_and_function_matches_class(self) -> None:
        image = self.sample_image()
        class_result = UnderwaterClaheFilter().apply(image)
        function_result = filter_uwb_clahe(image)

        np.testing.assert_array_equal(function_result, class_result)

    def test_rejects_invalid_image_inputs(self) -> None:
        filter_instance = UnderwaterClaheFilter()
        with self.assertRaises(ValueError):
            filter_instance.apply(np.zeros((32, 32), dtype=np.uint8))
        with self.assertRaises(ValueError):
            filter_instance.apply(np.zeros((0, 32, 3), dtype=np.uint8))
        with self.assertRaises(TypeError):
            filter_instance.apply(np.zeros((32, 32, 3), dtype=np.float32))

    def test_rejects_invalid_gain_configuration(self) -> None:
        for value in (-1.0, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                UnderwaterClaheFilter(
                    UnderwaterClaheConfig(white_balance_max_gain=value)
                )


if __name__ == "__main__":
    unittest.main()
