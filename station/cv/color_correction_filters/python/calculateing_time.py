"""Benchmark the existing underwater enhancement pipeline on CPU."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np

RUN_DIR = Path(__file__).resolve().parent
PROJECT_DIR = RUN_DIR
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from algorithms.color_compensation.red_blue_compensation import red_blue_compensation
from algorithms.contrast_enhancement.pso_optimized_clahe import pso_optimized_clahe
from algorithms.gray_world.gray_world import gray_world
from algorithms.white_balance.white_balance import white_balance

ITERATIONS = 100


def filter_pipeline(image_bgr: np.ndarray) -> np.ndarray:
    """Run the existing pipeline in its established order.

    Red-Blue Compensation -> White Balance (UWB) -> Global Gray World ->
    PSO-Optimized CLAHE. This function only composes existing filters.
    """
    red_blue_result = red_blue_compensation(image_bgr)
    white_balanced = white_balance(red_blue_result)
    gray_world_result, _, _ = gray_world(white_balanced)
    return pso_optimized_clahe(gray_world_result)


def _read_image(path: Path) -> np.ndarray | None:
    """Decode an image before timing; support Windows paths safely."""
    try:
        encoded = np.fromfile(str(path), dtype=np.uint8)
        if encoded.size == 0:
            return None
        return cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Measure CPU processing time for the existing underwater enhancement pipeline."
    )
    parser.add_argument("image", type=Path, help="Input image path")
    args = parser.parse_args()

    # Resolve relative paths from either the current directory or project root.
    image_arg = args.image.expanduser()
    image_path = image_arg.resolve()
    if not image_path.is_file() and not image_arg.is_absolute():
        image_path = (RUN_DIR.parents[1] / image_arg).resolve()
    if not image_path.is_file():
        parser.error(f"Image does not exist: {image_path}")

    # Decode before timing. Disable OpenCV OpenCL so its operations stay on CPU.
    cv2.ocl.setUseOpenCL(False)
    image = _read_image(image_path)
    if image is None:
        parser.error(f"Cannot decode image: {image_path}")
    height, width = image.shape[:2]

    durations_seconds: list[float] = []
    for _ in range(ITERATIONS):
        started = perf_counter()
        filter_pipeline(image)
        durations_seconds.append(perf_counter() - started)

    durations_ms = [elapsed * 1000.0 for elapsed in durations_seconds]
    average_ms = sum(durations_ms) / ITERATIONS
    minimum_ms = min(durations_ms)
    maximum_ms = max(durations_ms)
    fps = 1000.0 / average_ms if average_ms > 0.0 else float("inf")

    print("Underwater Image Enhancement CPU Benchmark")
    print("=" * 44)
    print(f"Image:                 {image_path.name}")
    print(f"Resolution:            {width} x {height} pixels")
    print("Pipeline:              Red-Blue -> UWB -> Global Gray -> PSO-CLAHE")
    print("Device:                CPU (OpenCV OpenCL disabled)")
    print("Warm-up runs:          0")
    print(f"Measured runs:         {ITERATIONS}")
    print(f"Average time:          {average_ms:.3f} ms/image")
    print(f"Minimum time:          {minimum_ms:.3f} ms/image")
    print(f"Maximum time:          {maximum_ms:.3f} ms/image")
    print(f"Throughput:            {fps:.2f} FPS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


