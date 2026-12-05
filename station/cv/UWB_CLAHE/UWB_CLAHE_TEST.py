
import cv2
import time

from UWB_CLAHE import (
    underwater_white_balance,
    clahe_RGB,
)

IMAGE_PATH = "Images/image32.png"
ITERATIONS = 100
WARMUP_RUNS = 10


def process_image(image):
    balanced = underwater_white_balance(image)
    enhanced = clahe_RGB(balanced)
    return enhanced



def main():
    image = cv2.imread(IMAGE_PATH)

    if image is None:
        raise FileNotFoundError(f"Cannot load image: {IMAGE_PATH}")

    # Warm-up
    for _ in range(WARMUP_RUNS):
        output = process_image(image)

    # Benchmark
    start = time.perf_counter()

    for _ in range(ITERATIONS):
        output = process_image(image)

    elapsed = time.perf_counter() - start

    avg_ms = (elapsed * 1000) / ITERATIONS
    fps = 1000 / avg_ms

    print("===== Python Benchmark =====")
    print(f"Average Time: {avg_ms:.3f} ms/image")
    print(f"Processing FPS: {fps:.2f}")

    # Display original and enhanced images
    cv2.imshow("Original Image", image)
    cv2.imshow("UWB + CLAHE", output)

    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
