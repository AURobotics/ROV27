\# UWB + CLAHE Underwater Image Enhancement



\## Overview



This module implements a two-stage underwater image enhancement pipeline:



1\. \*\*Underwater White Balance (UWB):\*\* Corrects red and blue color imbalance using channel mean values.

2\. \*\*CLAHE:\*\* Enhances local contrast independently across BGR channels.



Pipeline: `Input Image -> UWB -> CLAHE -> Enhanced Image`



\## Parameters



\- CLAHE clipLimit: `2.0`

\- CLAHE tileGridSize: `(8, 8)`

\- UWB epsilon: `1e-6`



\## Files



\- `UWB\_CLAHE.py`: Python implementation.

\- `UWB\_CLAHE.cpp`: C++ implementation.

\- `UWB\_CLAHE\_TEST.py`: Python benchmark and visual test.

\- `UWB\_CLAHE\_TEST.cpp`: C++ benchmark and visual test.



\## Python Dependencies



\- Python 3

\- NumPy

\- OpenCV (`opencv-python`)



Install:



```bash

pip install numpy opencv-python

```



\## C++ Requirements



\- C++ compiler

\- OpenCV C++ development libraries



Configure include and library paths according to your local environment.



\## Testing



The test scripts use an external image path. No images or datasets are included in this repository.



\- Python test: `Images/image32.png`

\- C++ test: `../Images/image32.png`



\## Usage



Python functions:



\- `underwater\_white\_balance(image)`

\- `clahe\_RGB(image)`



C++ functions:



\- `underwater\_white\_balance(image)`

\- `clahe\_RGB(image)`



