# Underwater Filter: FUnIE-GAN

Underwater color correction for the ROV camera, using the pretrained FUnIE-GAN
generator (Islam et al., "Fast Underwater Image Enhancement for Improved Visual
Perception", RA-L 2020). It removes the green/blue cast and restores natural colors.

## Setup

1. Install the requirements:
   ```
   pip install -r requirements.txt
   ```
2. Download the pretrained weights (not stored in this repo):
   `funie_generator.pth` from the `PyTorch/models/` folder of
   https://github.com/xahidbuffon/FUnIE-GAN

## Usage

Images (a single file or a folder):
```
python run_demo.py --weights funie_generator.pth --input my_images --output results
```

Video:
```
python run_demo.py --weights funie_generator.pth --input clip.mp4 --output clip_out.mp4
```

From other code:
```python
from underwater_filter_funiegan import Enhancer

enhancer = Enhancer("funie_generator.pth")   # uses the GPU if available, else CPU
out = enhancer.enhance(frame)                # BGR frame in, BGR frame out, same size
```

## Results

Tested on 23 paired underwater images (input + reference image), scored against the reference:

| Method                 | PSNR (dB) | SSIM  |
|------------------------|-----------|-------|
| No filter              | 17.23     | 0.699 |
| CLAHE                  | 15.52     | 0.634 |
| White balance + CLAHE  | 15.77     | 0.637 |
| **FUnIE-GAN**          | **22.39** | **0.739** |

FUnIE-GAN brought 21 of the 23 images closer to the reference. Speed was about
17-22 FPS on a 2-core CPU without a GPU; it is much faster on a GPU.

## Known limitations

- Every frame is resized to 256x256 for the model, then resized back, so
  high-resolution output (for example 1080p) is softer than the input.
- It can fail on very hazy, strongly green water or very low-resolution input
  (the output stays green and can show a grid pattern).
- The test images may overlap with the model's training data, so scores on our
  own ROV footage may be lower.
