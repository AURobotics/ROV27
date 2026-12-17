import time
import cv2
import numpy as np
import torch
from pipeline import Pipeline , stage1

WEIGHTS = "outputs/resuming_stage2_CNN/best.pth"
IMAGE = "real_images/image0.png"
SIZE = (640,480)
WARMUP = 10
ITERS = 100
AMP = False

def sync(dev):
    if dev.type == "cuda":
        torch.cuda.synchronize()

torch.backends.cudnn.benchmark = True
pipe = Pipeline(WEIGHTS, amp=AMP)
dev = pipe.device


img = cv2.imread(IMAGE)
out = pipe.process(img)
print("input:", img.shape, "| output:", out.shape)   
cv2.imwrite("out.png", np.hstack([img, out]))        


frame = cv2.resize(img, SIZE, interpolation=cv2.INTER_AREA)
t = {"stage1 (part of pre)": [], "pre": [], "net": [], "post": []}

with torch.inference_mode():
    for _ in range(WARMUP):
        pipe.process(frame)

    for _ in range(ITERS):
        a = time.perf_counter()
        stage1(frame)
        t["stage1 (part of pre)"].append(time.perf_counter() - a)

        a = time.perf_counter()
        x, dims = pipe.preprocess(frame)
        sync(dev)
        t["pre"].append(time.perf_counter() - a)

        a = time.perf_counter()
        y = pipe.forward(x)
        sync(dev)
        t["net"].append(time.perf_counter() - a)

        a = time.perf_counter()
        pipe.postprocess(y, dims)
        t["post"].append(time.perf_counter() - a)

ms = {k: 1000 * float(np.median(v)) for k, v in t.items()}
total = ms["pre"] + ms["net"] + ms["post"]
print(f"\nBenchmark at {SIZE[0]}x{SIZE[1]}, median of {ITERS} runs:")
for k, v in ms.items():
    print(f"  {k:22s}: {v:6.1f} ms")
print(f"  {'total':22s}: {total:6.1f} ms  (~{1000 / total:.1f} FPS)")
print("  30 FPS needs total < 33 ms")