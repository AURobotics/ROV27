import json
import sys
from pathlib import Path

import cv2
import numpy as np

CELL = 60
PAD = 80
BG = (110, 95, 55)
GREEN = (76, 177, 34)
LINE = (192, 192, 192)


def render(grid):
    side = CELL * 10
    img = np.full((side + 2 * PAD, side + 2 * PAD, 3), BG, np.uint8)
    for r in range(10):
        for c in range(10):
            x, y = PAD + c * CELL, PAD + r * CELL
            cv2.rectangle(img, (x, y), (x + CELL, y + CELL), GREEN if grid[r, c] else (255, 255, 255), -1)
    for i in range(11):
        p = PAD + i * CELL
        cv2.line(img, (p, PAD), (p, PAD + side), LINE, 4)
        cv2.line(img, (PAD, p), (PAD + side, p), LINE, 4)
    return img


def distort(img, rng, level):
    if level == 0:
        return img
    h, w = img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    jitter = rng.uniform(-1, 1, (4, 2)) * 0.05 * level * np.float32([w, h])
    m = cv2.getPerspectiveTransform(src, (src + jitter).astype(np.float32))
    out = cv2.warpPerspective(img, m, (w, h), borderValue=BG)
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-6, 6) * level, 1.0)
    out = cv2.warpAffine(out, rot, (w, h), borderValue=BG).astype(np.float32)
    out *= np.float32([1.0, 0.95, 1.0 - 0.25 * level])
    haze = np.float32([150, 160, 110])
    alpha = 0.12 * level
    out = out * (1 - alpha) + haze * alpha
    out = cv2.GaussianBlur(out, (0, 0), 0.8 * level)
    out += rng.normal(0, 3 * level, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8)


def main(out_dir="test_images", count=60, seed=0):
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    labels = {}
    for i in range(count):
        level = i % 3
        old = rng.random((10, 10)) < 0.5
        flips = np.zeros(100, bool)
        flips[rng.choice(100, rng.integers(3, 16), replace=False)] = True
        new = old ^ flips.reshape(10, 10)
        cv2.imwrite(str(out / f"{i:03d}_old.png"), render(old))
        cv2.imwrite(str(out / f"{i:03d}_new.png"), distort(render(new), rng, level))
        labels[f"{i:03d}"] = {
            "level": level,
            "turned_green": int((new & ~old).sum()),
            "turned_white": int((~new & old).sum()),
        }
    (out / "labels.json").write_text(json.dumps(labels, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["test_images"]))
