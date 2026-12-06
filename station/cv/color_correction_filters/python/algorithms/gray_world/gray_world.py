"""Global Gray World color correction for images and videos.

Examples:
    python gray_world.py "D:/ROV Data/image.jpg"
    python gray_world.py "D:/ROV Data/video.mp4"
    python gray_world.py "D:/ROV Data" --recursive
    python gray_world.py "D:/ROV Data/video.mp4" --max-frames 300
    python gray_world.py image.jpg --output results/corrected.png

Supported input: common image formats, common video formats, or a folder.
Video output is MP4 and does not retain the source audio track.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".wmv", ".webm"}


def gray_world(image_bgr: np.ndarray, max_gain: float = 4.0, eps: float = 1e-6):
    """Apply global Gray World white balance to an 8-bit BGR image."""
    image = image_bgr.astype(np.float32) / 255.0
    channel_means = image.mean(axis=(0, 1))  # OpenCV order: B, G, R
    gray_reference = float(channel_means.mean())
    gains = gray_reference / np.maximum(channel_means, eps)
    if max_gain > 0:
        gains = np.minimum(gains, max_gain)
    corrected = np.clip(image * gains.reshape(1, 1, 3), 0.0, 1.0)
    return (corrected * 255.0 + 0.5).astype(np.uint8), channel_means, gains


def read_image(path: Path) -> np.ndarray | None:
    """Read images safely, including paths containing non-ASCII characters on Windows."""
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        if raw.size == 0:
            return None
        return cv2.imdecode(raw, cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


def save_image(path: Path, image: np.ndarray) -> bool:
    """Save images safely, including paths containing non-ASCII characters on Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    extension = path.suffix.lower() or ".png"
    ok, encoded = cv2.imencode(extension, image)
    if not ok:
        return False
    try:
        encoded.tofile(str(path))
        return True
    except OSError:
        return False


def process_video(input_path: Path, output_path: Path, args: argparse.Namespace) -> bool:
    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        print(f"[ERROR] Cannot open video: {input_path}", file=sys.stderr)
        return False

    fps = capture.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(fps) or fps <= 0:
        fps = 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width <= 0 or height <= 0:
        capture.release()
        print(f"[ERROR] Invalid video dimensions: {input_path}", file=sys.stderr)
        return False

    output_path = output_path.with_suffix(".mp4")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        capture.release()
        print(f"[ERROR] Cannot create MP4 output: {output_path}", file=sys.stderr)
        return False

    frame_count = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            result, _, _ = gray_world(frame, max_gain=args.max_gain)
            writer.write(result)
            frame_count += 1
            if frame_count % 100 == 0:
                print(f"  Processed {frame_count} frames...")
            if args.max_frames > 0 and frame_count >= args.max_frames:
                break
    finally:
        capture.release()
        writer.release()

    if frame_count == 0:
        print(f"[ERROR] No frames were read from: {input_path}", file=sys.stderr)
        return False
    print(f"[VIDEO] {input_path.name} -> {output_path} ({frame_count} frames, {fps:.2f} FPS)")
    return True


def process_one(input_path: Path, output_path: Path, args: argparse.Namespace) -> bool:
    suffix = input_path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        image = read_image(input_path)
        if image is None:
            print(f"[ERROR] Cannot read image: {input_path}", file=sys.stderr)
            return False
        result, means, gains = gray_world(image, max_gain=args.max_gain)
        if not save_image(output_path, result):
            print(f"[ERROR] Cannot save image: {output_path}", file=sys.stderr)
            return False
        print(f"[IMAGE] {input_path.name} -> {output_path}")
        print(f"        Input BGR means: {means.round(4)} | Gains: {gains.round(4)}")
        return True
    if suffix in VIDEO_EXTENSIONS:
        return process_video(input_path, output_path, args)
    print(f"[SKIP] Unsupported file type: {input_path}")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Global Gray World for images, videos, and folders")
    parser.add_argument("input", help="Image/video file path, or a folder containing media")
    parser.add_argument("--output", help="Output file path for one file, or output folder for folder input")
    parser.add_argument("--recursive", action="store_true", help="Include files in subfolders when input is a folder")
    parser.add_argument("--max-gain", type=float, default=4.0, help="Maximum channel gain; 0 disables the cap (default: 4)")
    parser.add_argument("--max-frames", type=int, default=0, help="Maximum video frames to process; 0 means all frames")
    args = parser.parse_args()

    if args.max_gain < 0 or args.max_frames < 0:
        parser.error("--max-gain and --max-frames must be >= 0")

    input_path = Path(args.input).expanduser()
    if not input_path.exists():
        print(f"[ERROR] Input does not exist: {input_path}", file=sys.stderr)
        return 1

    if input_path.is_file():
        if input_path.suffix.lower() in IMAGE_EXTENSIONS:
            default_output = Path(__file__).resolve().parents[1] / "results" / "global_gray_world" / (input_path.stem + "_gray_world" + input_path.suffix)
        elif input_path.suffix.lower() in VIDEO_EXTENSIONS:
            default_output = Path(__file__).resolve().parents[1] / "results" / "global_gray_world" / (input_path.stem + "_gray_world.mp4")
        else:
            print(f"[ERROR] Unsupported file type: {input_path.suffix}", file=sys.stderr)
            return 1
        output_path = Path(args.output).expanduser() if args.output else default_output
        if input_path.suffix.lower() in VIDEO_EXTENSIONS and output_path.suffix.lower() != ".mp4":
            output_path = output_path.with_suffix(".mp4")
        return 0 if process_one(input_path, output_path, args) else 1

    output_dir = Path(args.output).expanduser() if args.output else Path(__file__).resolve().parents[1] / "results" / "global_gray_world" / input_path.name
    output_dir.mkdir(parents=True, exist_ok=True)
    candidates = input_path.rglob("*") if args.recursive else input_path.iterdir()
    files = [p for p in candidates if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS]
    # Avoid re-processing prior outputs if the chosen output folder is inside the input folder.
    output_resolved = output_dir.resolve()
    files = [p for p in files if output_resolved not in p.resolve().parents and p.resolve() != output_resolved]
    if not files:
        print(f"[ERROR] No supported images/videos found in: {input_path}", file=sys.stderr)
        return 1

    succeeded = 0
    for source in sorted(files):
        relative = source.relative_to(input_path)
        output_name = relative.stem + "_gray_world" + (".mp4" if relative.suffix.lower() in VIDEO_EXTENSIONS else relative.suffix)
        destination = output_dir / relative.parent / output_name
        succeeded += int(process_one(source, destination, args))
    print(f"\nFinished: {succeeded}/{len(files)} files processed. Results: {output_dir}")
    return 0 if succeeded == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
