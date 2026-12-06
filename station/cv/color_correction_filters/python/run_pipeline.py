"""Run Red-Blue -> White Balance -> Global Gray -> PSO-optimized CLAHE."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

import cv2

RUN_DIR = Path(__file__).resolve().parent
PROJECT_DIR = RUN_DIR
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from algorithms.color_compensation.red_blue_compensation import red_blue_compensation
from pipeline_helpers import comparison, read_image, save_image
from algorithms.contrast_enhancement.pso_optimized_clahe import pso_optimized_clahe
from algorithms.gray_world.gray_world import gray_world
from algorithms.white_balance.white_balance import white_balance


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply Red-Blue compensation, White Balance, Global Gray World, then image-optimized CLAHE."
    )
    parser.add_argument("image", type=Path, help="Input image")
    parser.add_argument("--output", type=Path, help="Output folder (default: Final pipeline/python/results/<image>/red_blue_white_global_gray_pso_clahe)")
    parser.add_argument("--no-display", action="store_true", help="Save results without opening the final preview")
    args = parser.parse_args()

    image_arg = args.image.expanduser()
    image_path = image_arg.resolve()
    if not image_path.is_file() and not image_arg.is_absolute():
        image_path = (RUN_DIR.parents[1] / image_arg).resolve()
    if not image_path.is_file():
        parser.error(f"Image does not exist: {image_path}")
    original = read_image(image_path)
    if original is None:
        parser.error(f"Cannot read image: {image_path}")

    output_dir = args.output.expanduser().resolve() if args.output else (
        RUN_DIR / "results" / image_path.stem / "red_blue_white_global_gray_pso_clahe"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = image_path.suffix.lower()

    items = [("Original", original)]
    stage_times = []
    pipeline_started = perf_counter()

    print("[1/5] Red-Blue compensation")
    stage_started = perf_counter()
    red_blue_result = red_blue_compensation(original.copy())
    stage_times.append(("Red-Blue compensation", perf_counter() - stage_started))
    stages = [("01_red_blue_compensation", "Red-Blue", red_blue_result)]

    print("[2/5] White Balance")
    stage_started = perf_counter()
    white_balance_result = white_balance(stages[-1][2])
    stage_times.append(("White Balance", perf_counter() - stage_started))
    stages.append(("02_white_balance", "White Balance", white_balance_result))

    print("[3/5] Global Gray World")
    stage_started = perf_counter()
    global_gray_result = gray_world(stages[-1][2])[0]
    stage_times.append(("Global Gray World", perf_counter() - stage_started))
    stages.append(("03_global_gray_world", "Global Gray World", global_gray_result))

    print("[4/4] PSO-Optimized CLAHE (parameters selected from this image)")
    stage_started = perf_counter()
    pso_result = pso_optimized_clahe(stages[-1][2])
    stage_times.append(("PSO-Optimized CLAHE", perf_counter() - stage_started))
    stages.append(("04_pso_optimized_clahe", "PSO-Optimized CLAHE", pso_result))
    processing_seconds = perf_counter() - pipeline_started

    print("\n[PROCESSING TIME]")
    for stage_name, seconds in stage_times:
        print(f"  {stage_name}: {seconds:.4f} seconds")
    print(f"  Total algorithm processing: {processing_seconds:.4f} seconds")

    for name, label, result in stages:
        target = output_dir / f"{image_path.stem}_{name}{suffix}"
        if not save_image(target, result):
            print(f"[ERROR] Could not save {target}", file=sys.stderr)
            return 1
        print(f"[SAVED] {target}")
        items.append((label, result))

    comparison_image = comparison(items)
    comparison_path = output_dir / f"{image_path.stem}_stage_comparison.jpg"
    if not save_image(comparison_path, comparison_image):
        print(f"[ERROR] Could not save {comparison_path}", file=sys.stderr)
        return 1
    print(f"[COMPARISON] {comparison_path}")

    print(f"[FINAL OUTPUT] {target}")
    print(f"[OUTPUT DIRECTORY] {output_dir}")
    if not args.no_display:
        try:
            cv2.imshow("Original -> Red-Blue -> White Balance -> Global Gray -> PSO CLAHE", comparison_image)
            print("[PREVIEW] Press any key to close the stage comparison.")
            cv2.waitKey(0)
            cv2.destroyAllWindows()
        except cv2.error as exc:
            print(f"[WARNING] Preview unavailable: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


