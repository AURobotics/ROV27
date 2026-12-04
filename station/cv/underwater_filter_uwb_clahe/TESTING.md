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
