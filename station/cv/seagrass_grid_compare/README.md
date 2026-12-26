# Seagrass Grid Compare

Compares two 10x10 seagrass grids (old reference vs current camera view) and counts how many squares turned green or white.

## Usage
```python
from grid_compare import compare
result = compare(old_img, new_img)
print(result["turned_green"], result["turned_white"], result["changed"])
```

## Test
```
pip install opencv-python numpy
python make_test_images.py
python evaluate.py
```
Expected: about 59 of 60 synthetic pairs correct.

## Limits
- One grid per image, on a plain background
- Tested only on synthetic images and one sample, not on real pool footage
- If grid detection fails, pass corners manually: `compare(old, new, old_corners, new_corners)`