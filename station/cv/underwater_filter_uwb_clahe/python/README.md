# Underwater CLAHE filter

Importable, image-only BGR filter for ROS 2 CV code. It applies these stages in order:

1. Red/blue compensation.
2. Gray World white balance (maximum gain 4).
3. Global Gray World correction (maximum gain 4).
4. PSO-optimized CLAHE on the LAB lightness channel.

The PSO uses 8 particles, 6 iterations, a fixed NumPy seed, and searches on a reduced image with maximum side 256. These are the defaults from the existing research implementation. The filter does not read, write, or display images.

```python
from underwater_filter_uwb_clahe import UnderwaterClaheFilter

image_bgr = ...  # uint8 HxWx3 image, such as a cv_bridge passthrough image
enhanced_bgr = UnderwaterClaheFilter().apply(image_bgr)
```

You can also use the default convenience function:

```python
from underwater_filter_uwb_clahe import filter_uwb_clahe

enhanced_bgr = filter_uwb_clahe(image_bgr)
```

Dependencies: NumPy and OpenCV (`cv2`). The ROS station environment provides OpenCV through its CV bridge dependencies; standalone use needs both packages installed.

## Processing time

Measured on CPU with Python 3.13.14 and OpenCV 5.0.0 using the same 400x300 PNG input as the C++ run. Image loading was outside the timed section; OpenCL was disabled; 100 calls to `apply()` were timed with no warm-up run.

- Average: **108.039 ms/image** (about **9.256 FPS**)
- Median: **95.706 ms/image**
- Range: **84.183–406.264 ms/image**

See the feature-level [`TESTING.md`](../TESTING.md) for the Python/C++ output and speed comparison.
