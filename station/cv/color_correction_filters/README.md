# Final Pipeline

This folder contains standalone copies of the pipeline code. The original `D:\MATE27\algorithms` source files are not needed to import or execute either implementation. Keep input images wherever convenient; relative paths in the example commands resolve from the project root.

## Python

Only the Red-Blue color compensation implementation is included under `python/algorithms/color_compensation/`; its support helpers are local. The remaining pipeline stages (White Balance, Global Gray World, and PSO-CLAHE) remain in their own local folders.

Install Python dependencies if needed:

```powershell
python -m pip install -r "Final pipeline/python/requirements.txt"
```

Run the pipeline and save its stage images and comparison:

```powershell
python "Final pipeline/python/run_pipeline.py" data/samples/2.jpg --no-display
```

Run the 100-iteration CPU benchmark:

```powershell
python "Final pipeline/python/calculateing_time.py" data/samples/2.jpg
```

Pipeline images are saved under `Final pipeline/python/results/`.

## C++

The C++ color algorithms are separate `.cpp` files under `c++/algorithms/` (without `.hpp` files). Their declarations are at the top of `run_pipeline.cpp`; the pipeline and timing program use those same algorithms in the complete pipeline. PSO-CLAHE remains in `run_pipeline.cpp`. OpenCV development libraries are the only external build dependency.

Build from the project root with the existing MSYS2 OpenCV installation:

```powershell
cmake -S "Final pipeline/c++" -B build/final-pipeline-cpp -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release -DOpenCV_DIR="C:/msys64/ucrt64/lib/cmake/opencv5" -DCMAKE_CXX_COMPILER="C:/msys64/ucrt64/bin/g++.exe"
cmake --build build/final-pipeline-cpp --config Release
```

Run the C++ pipeline:

```powershell
build/final-pipeline-cpp/run_pipeline.exe data/samples/2.jpg --no-display
```

Run the C++ CPU benchmark:

```powershell
build/final-pipeline-cpp/calculateing_time_cpp.exe data/samples/2.jpg
```

C++ pipeline images are saved under `Final pipeline/c++/results/`.

Both timing programs decode the image before measurement and measure 100 pipeline executions without warm-up. They report average, minimum, and maximum milliseconds per image plus FPS. OpenCV OpenCL is disabled in both benchmarks.
