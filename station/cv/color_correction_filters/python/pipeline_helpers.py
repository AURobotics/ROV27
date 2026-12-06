"""Small image I/O and comparison helpers for the standalone pipeline."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def read_image(path: Path) -> np.ndarray | None:
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
    except (OSError, cv2.error):
        return None


def save_image(path: Path, image: np.ndarray) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix.lower() or ".png", image)
    if not ok:
        return False
    try:
        encoded.tofile(str(path))
        return True
    except OSError:
        return False


def comparison(items: list[tuple[str, np.ndarray]], tile_w: int = 480, tile_h: int = 300) -> np.ndarray:
    columns = 2 if len(items) <= 4 else 4
    rows = (len(items) + columns - 1) // columns
    sheet = np.zeros((rows * tile_h, columns * tile_w, 3), dtype=np.uint8)
    for index, (label, image) in enumerate(items):
        height, width = image.shape[:2]
        scale = min(tile_w / width, tile_h / height)
        new_width = max(1, round(width * scale))
        new_height = max(1, round(height * scale))
        interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        resized = cv2.resize(image, (new_width, new_height), interpolation=interpolation)
        x0, y0 = (index % columns) * tile_w, (index // columns) * tile_h
        x, y = x0 + (tile_w - new_width) // 2, y0 + (tile_h - new_height) // 2
        sheet[y:y + new_height, x:x + new_width] = resized
        (label_width, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.58, 2)
        cv2.rectangle(sheet, (x0, y0), (x0 + min(tile_w - 1, label_width + 16), y0 + 30), (0, 0, 0), -1)
        cv2.putText(sheet, label, (x0 + 8, y0 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2, cv2.LINE_AA)
    return sheet
