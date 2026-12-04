# Testing and processing-time measurement

## Run the tests

From the repository root:

```powershell
python -m unittest discover -s station/cv -t station/cv -p "test_*.py" -v
```

The tests cover documented default parameters, sequential stage ordering, BGR image shape and type, input immutability, deterministic defaults, API equivalence, and invalid inputs/configuration.

## Python/C++ external comparison

The external comparison used the same 400x300 BGR pixels for both implementations. The source `2.jpg` was decoded once and saved as a lossless PNG; both implementations read that PNG. Image loading and saving were excluded from timings. OpenCL was disabled, and each implementation ran 100 times with no warm-up. Python timing used `time.perf_counter()` around `UnderwaterClaheFilter.apply()`; C++ timing used its CPU benchmark around the full pipeline. Both use the same default stage parameters and 8-particle by 6-iteration PSO.

Measured on the same Windows machine with Python 3.13.14, GCC 16.2, and OpenCV 5.0.0:

| Implementation | Timed runs | Average | Median | Range | Throughput |
|---|---:|---:|---:|---:|---:|
| Python | 100 | 108.039 ms | 95.706 ms | 84.183–406.264 ms | 9.256 FPS |
| C++ | 100 | 69.996 ms | Not reported by executable | 56.693–239.309 ms | 14.287 FPS |

On this run, C++ averaged about **1.54×** the Python throughput. Timing is hardware- and OpenCV-build-dependent; it is not a guaranteed camera frame rate.

### Output comparison

The final output images were also compared in memory as BGR `uint8` arrays, without lossy encoding. On the same 400x300 input, the results had MAE **0.3513**, RMSE **0.8670**, PSNR **49.370 dB**, and maximum absolute channel difference **9/255**. They are visually and numerically close, but not pixel-identical; the Python and C++ PSO implementations use different random-number generators.

## Build and tests

The six Python unit tests pass. Both CMake targets build with CMake 4.4.3, GCC 16.2, and OpenCV 5.0.0 on Windows/MSYS2 UCRT64. The C++ pipeline smoke test successfully wrote all four stage images and its comparison sheet to a temporary directory outside the repository.
