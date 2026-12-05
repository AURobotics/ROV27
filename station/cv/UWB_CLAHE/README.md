# UWB + CLAHE
### Underwater Image Enhancement

A lightweight underwater image enhancement pipeline implemented in **Python** and **C++** using OpenCV.

## Overview

The pipeline consists of two sequential processing stages:

1. **Underwater White Balance (UWB)**  
   Corrects red and blue color imbalance by calculating channel means and applying gain compensation.

2. **Contrast Limited Adaptive Histogram Equalization (CLAHE)**  
   Enhances local image contrast independently across the BGR channels.

**Processing Pipeline**

`Input Image → UWB → CLAHE → Enhanced Image`

## Configuration

| Parameter | Value |
|---|---|
| UWB epsilon | `1e-6` |
| CLAHE Clip Limit | `2.0` |
| CLAHE Tile Grid Size | `(8, 8)` |
| Color Format | BGR |
| Image Type | 8-bit, 3-channel |

## Project Structure

```text
UWB_CLAHE/
├── UWB_CLAHE.py
├── UWB_CLAHE.cpp
├── UWB_CLAHE_TEST.py
├── UWB_CLAHE_TEST.cpp
└── README.md
```

## Requirements

### Python

- Python 3
- NumPy
- OpenCV (`opencv-python`)

Install dependencies:

```bash
pip install numpy opencv-python
```

### C++

- C++ compiler
- OpenCV C++ development libraries

Configure the OpenCV include and library paths according to your development environment.

## Usage

### Python

Import the enhancement functions:

```python
from UWB_CLAHE import (
    underwater_white_balance,
    clahe_RGB
)

balanced = underwater_white_balance(image)
enhanced = clahe_RGB(balanced)
```

The input image must be an 8-bit, three-channel BGR image.

### C++

The C++ implementation provides equivalent processing functions:

```cpp
cv::Mat balanced = underwater_white_balance(image);
cv::Mat enhanced = clahe_RGB(balanced);
```

The input must be a non-empty `CV_8UC3` image.

## Testing & Benchmarking

The test files provide:

- Image loading and validation.
- Warm-up iterations.
- Processing time measurement.
- Average execution time (ms/image).
- Processing speed (FPS).
- Original and enhanced image visualization.

**Test Files**

| File | Description |
|---|---|
| `UWB_CLAHE_TEST.py` | Python testing and benchmarking |
| `UWB_CLAHE_TEST.cpp` | C++ testing and benchmarking |

### Test Image

No images or datasets are included in this repository.

Provide your own test image and update the `IMAGE_PATH` constant in the Python test or `IMAGE_PATH` in the C++ test to point to its location.

## Notes

- Both implementations follow the same processing order: UWB followed by CLAHE.
- Python and C++ implementations use the same algorithm parameters.
- Benchmark results depend on the hardware, compiler, OpenCV build, and image resolution.
- The implementation is designed to be reusable and integrated into the ROV computer vision pipeline.
