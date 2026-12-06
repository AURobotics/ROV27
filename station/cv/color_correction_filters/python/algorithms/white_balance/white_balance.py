"""Global Gray World white balance for OpenCV BGR images."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

PROJECT_DIR = Path(__file__).resolve().parents[2]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from algorithms.color_compensation.common import from_unit_float, to_unit_float


def white_balance(
    image_bgr: np.ndarray, max_gain: float = 4.0, eps: float = 1e-6
) -> np.ndarray:
    """Apply the project's global Gray World white-balance correction.

    Each channel is scaled toward the average of the three channel means.
    ``max_gain`` follows ``gray_world.py``; set it to 0 to disable the cap.
    """
    if max_gain < 0:
        raise ValueError("max_gain must be >= 0")
    if eps <= 0:
        raise ValueError("eps must be > 0")
    source = np.asarray(image_bgr)
    image, scale = to_unit_float(source)
    channel_means = image.mean(axis=(0, 1))
    gray_reference = float(channel_means.mean())
    gains = gray_reference / np.maximum(channel_means, eps)
    if max_gain > 0:
        gains = np.minimum(gains, max_gain)
    balanced = np.clip(image * gains.reshape(1, 1, 3), 0.0, 1.0)
    return from_unit_float(balanced, source.dtype, scale)


def _read_image(path: Path) -> np.ndarray | None:
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
    except (OSError, cv2.error):
        return None


def _save_image(path: Path, image: np.ndarray) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix.lower() or ".png", image)
    if not ok:
        return False
    try:
        encoded.tofile(str(path))
        return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply global Gray World white balance to one image.")
    parser.add_argument("image", type=Path, help="Input image path")
    parser.add_argument("--output", type=Path, help="Output image path")
    parser.add_argument("--max-gain", type=float, default=4.0, help="Maximum channel gain; 0 disables the cap")
    args = parser.parse_args()
    if args.max_gain < 0:
        parser.error("--max-gain must be >= 0")

    image_path = args.image.expanduser().resolve()
    if not image_path.is_file():
        parser.error(f"Image does not exist: {image_path}")
    image = _read_image(image_path)
    if image is None:
        parser.error(f"Cannot read image: {image_path}")
    output_path = args.output.expanduser().resolve() if args.output else (
        Path(__file__).resolve().parent / "results" / "white_balance" /
        f"{image_path.stem}_white_balance{image_path.suffix.lower()}"
    )
    try:
        result = white_balance(image, max_gain=args.max_gain)
    except ValueError as exc:
        parser.error(str(exc))
    if not _save_image(output_path, result):
        print(f"[ERROR] Cannot save {output_path}")
        return 1
    print(f"[IMAGE] {image_path} -> {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
