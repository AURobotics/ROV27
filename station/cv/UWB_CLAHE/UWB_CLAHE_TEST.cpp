
#include <opencv2/opencv.hpp>
#include <iostream>
#include <chrono>
#include <iomanip>
#include <stdexcept>

// Function declarations
cv::Mat underwater_white_balance(const cv::Mat& image);
cv::Mat clahe_RGB(const cv::Mat& image);


const std::string IMAGE_PATH = "../Images/image32.png";

constexpr int ITERATIONS = 100;
constexpr int WARMUP_RUNS = 10;

int main()
{
    try
    {
        // Load original image
        cv::Mat image = cv::imread(IMAGE_PATH);

        if (image.empty())
            throw std::runtime_error("Failed to load image");

        cv::Mat output;

        // Warm-up
        for (int i = 0; i < WARMUP_RUNS; i++)
        {
            cv::Mat balanced = underwater_white_balance(image);
            output = clahe_RGB(balanced);
        }

        // Benchmark
        auto start = std::chrono::steady_clock::now();

        for (int i = 0; i < ITERATIONS; i++)
        {
            cv::Mat balanced = underwater_white_balance(image);
            output = clahe_RGB(balanced);
        }

        auto end = std::chrono::steady_clock::now();

        double elapsed =
            std::chrono::duration<double>(end - start).count();

        double avg_ms = (elapsed * 1000.0) / ITERATIONS;
        double fps = 1000.0 / avg_ms;

        // Print results
        std::cout << std::fixed << std::setprecision(3);

        std::cout << "\n===== C++ Benchmark =====\n";
        std::cout << "Resolution: "
                << image.cols << " x " << image.rows << '\n';

        std::cout << "Average Time: "
                << avg_ms << " ms/image\n";

        std::cout << std::setprecision(2);
        std::cout << "Processing FPS: "
                << fps << '\n';

        // Display images
        cv::imshow("Original Image", image);
        cv::imshow("UWB + CLAHE", output);

        cv::waitKey(0);
        cv::destroyAllWindows();
    }
    catch (const std::exception& e)
    {
        std::cerr << "Error: " << e.what() << '\n';
        return 1;
    }

    return 0;
}
