# Testing and processing-time measurement

## Run the tests

From the repository root:

```powershell
python -m unittest discover -s station/cv -t station/cv -p "test_*.py" -v
```

The tests cover documented default parameters, sequential stage ordering, BGR image shape and type, input immutability, deterministic defaults, API equivalence, and invalid inputs/configuration.

## Processing-time measurement

Timing is measured with `time.perf_counter()` around `UnderwaterClaheFilter.apply()`. Input creation and file I/O are excluded. The benchmark uses a deterministic synthetic BGR `uint8` image at 400x300, performs one warm-up run, then reports the median of five runs. This includes red/blue compensation, both Gray World stages, all 48 PSO candidate evaluations, and final CLAHE application.

Measured locally on Python 3.13.14 and OpenCV 5.0.0 with the default filter configuration:

| Input | Warm-up | Timed runs | Median | Range | FPS equivalent |
|---|---:|---:|---:|---:|---:|
| Synthetic BGR `uint8`, 400x300 | 1 | 5 | 0.090912 s | 0.088795–0.092939 s | 11.00 |

The FPS equivalent is the reciprocal of the median single-image processing time. Timing is hardware- and OpenCV-build-dependent; it is not a guaranteed camera frame rate.

## C++ build and smoke test

Built both CMake targets with CMake 4.4.3, GCC 16.2, and OpenCV 5.0.0 on Windows/MSYS2 UCRT64. Ran `run_pipeline.exe` and `calculateing_time_cpp.exe` on `2.jpg` (400x300). The pipeline successfully wrote all four stage images and the comparison sheet. The consolidated single-file C++ source produced images pixel-identical to the previous split-source build. The CPU benchmark completed 100 measured runs: average 66.828 ms/image, minimum 59.835 ms, maximum 259.575 ms (14.964 FPS equivalent). Smoke-test outputs were directed to temporary directories outside the repository.
