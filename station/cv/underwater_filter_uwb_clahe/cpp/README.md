# C++ pipeline

The single C++ source file `run_pipeline.cpp` contains the image pipeline:
Red-Blue compensation, White Balance, Global Gray World, and PSO-CLAHE. It
also contains the CPU benchmark entry point. CMake builds the pipeline runner
and benchmark as separate executables from that same source. The runner saves
each stage, a comparison image, and per-stage timing.

## Build on Windows with MSYS2 UCRT64 OpenCV

From the repository root in PowerShell:

```powershell
$cpp = "station/cv/underwater_filter_uwb_clahe/cpp"
cmake -S $cpp -B "$env:TEMP/uwb-cpp-build" -G "MinGW Makefiles" `
  "-DCMAKE_CXX_COMPILER=C:/msys64/ucrt64/bin/g++.exe" `
  "-DOpenCV_DIR=C:/msys64/ucrt64/lib/cmake/opencv5"
cmake --build "$env:TEMP/uwb-cpp-build" --config Release
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
```

## Run

```powershell
& "$env:TEMP/uwb-cpp-build/run_pipeline.exe" "D:/path/to/image.jpg" --no-display
& "$env:TEMP/uwb-cpp-build/calculateing_time_cpp.exe" "D:/path/to/image.jpg"
```

The pipeline writes its stage images and comparison sheet under this folder's
`results/<image-name>/red_blue_white_global_gray_pso_clahe_cpp/`. Pass an
output directory before `--no-display` to choose another location. Omit
`--no-display` to show the comparison window. The benchmark reports average,
minimum, maximum, and throughput across 100 CPU runs.

## Processing time

Measured on CPU with GCC 16.2 and OpenCV 5.0.0 using the same 400x300 PNG input as the Python run. Image loading was outside the timed section; OpenCL was disabled; 100 pipeline calls were timed with no warm-up run.

- Average: **69.996 ms/image** (about **14.287 FPS**)
- Range: **56.693–239.309 ms/image**

See the feature-level [`TESTING.md`](../TESTING.md) for the Python/C++ output and speed comparison.
