import cv2
import numpy as np

SIZE = 500
N = 10


def order_corners(pts):
    pts = np.array(pts, dtype=np.float32).reshape(4, 2)
    s = pts.sum(axis=1)
    d = pts[:, 1] - pts[:, 0]
    return np.array(
        [pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
        dtype=np.float32,
    )


def find_grid_corners(img):
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.Canny(gray, 30, 90)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError("no grid found")
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    peri = cv2.arcLength(hull, True)
    for eps in np.linspace(0.01, 0.1, 19):
        approx = cv2.approxPolyDP(hull, eps * peri, True)
        if len(approx) == 4:
            return order_corners(approx)
    return order_corners(cv2.boxPoints(cv2.minAreaRect(hull)))


def rectify(img, corners):
    dst = np.array([[0, 0], [SIZE, 0], [SIZE, SIZE], [0, SIZE]], dtype=np.float32)
    m = cv2.getPerspectiveTransform(np.array(corners, dtype=np.float32), dst)
    return cv2.warpPerspective(img, m, (SIZE, SIZE))


def read_grid(img, corners=None):
    if corners is None:
        corners = find_grid_corners(img)
    flat = rectify(img, corners)
    a = cv2.cvtColor(flat, cv2.COLOR_BGR2LAB)[:, :, 1].astype(np.float32)
    step = SIZE // N
    m = step // 4
    vals = np.array(
        [
            [np.median(a[r * step + m:(r + 1) * step - m, c * step + m:(c + 1) * step - m]) for c in range(N)]
            for r in range(N)
        ]
    )
    u8 = np.clip((vals - vals.min()) / (np.ptp(vals) + 1e-6) * 255, 0, 255).astype(np.uint8)
    t, _ = cv2.threshold(u8.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return u8 <= t


def compare(old_img, new_img, old_corners=None, new_corners=None):
    old = read_grid(old_img, old_corners)
    new = read_grid(new_img, new_corners)
    return {
        "turned_green": int((new & ~old).sum()),
        "turned_white": int((~new & old).sum()),
        "changed": int((new != old).sum()),
        "old": old,
        "new": new,
    }

def green_difference(old_img, new_img, old_corners=None, new_corners=None):
    old = read_grid(old_img, old_corners)
    new = read_grid(new_img, new_corners)
    return int(new.sum()) - int(old.sum())