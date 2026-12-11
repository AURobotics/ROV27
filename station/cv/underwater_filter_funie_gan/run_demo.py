import argparse
import time
from pathlib import Path

import cv2

from funie_filter import Enhancer


VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def run_video(enhancer, src, dst):
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    writer = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    count = 0
    start = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        writer.write(enhancer.enhance(frame))
        count += 1
    elapsed = time.time() - start
    cap.release()
    writer.release()
    print(f"{count} frames, {count / elapsed:.1f} FPS")


def run_images(enhancer, src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.suffix.lower() in IMAGE_EXT)
    start = time.time()
    for f in files:
        cv2.imwrite(str(dst / f.name), enhancer.enhance(cv2.imread(str(f))))
    elapsed = time.time() - start
    print(f"{len(files)} images, {len(files) / elapsed:.1f} FPS")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--weights", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    enhancer = Enhancer(args.weights)
    src, dst = Path(args.input), Path(args.output)
    if src.suffix.lower() in VIDEO_EXT:
        run_video(enhancer, src, dst)
    else:
        run_images(enhancer, src, dst)


if __name__ == "__main__":
    main()
