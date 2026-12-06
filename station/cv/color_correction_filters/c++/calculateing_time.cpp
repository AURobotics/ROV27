// CPU benchmark for the existing Red-Blue -> White Balance -> Gray World -> PSO-CLAHE pipeline.
#include <opencv2/core/ocl.hpp>

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <string>
#include <vector>

// Reuse the exact existing C++ filter functions without changing that source.
// Rename its command-line entry point so this file can provide its own main().
#define main existingPipelineMain
#include "run_pipeline.cpp"
#undef main

namespace {
using BenchmarkClock = std::chrono::steady_clock;
constexpr int kMeasuredRuns = 100;

cv::Mat runFilterPipeline(const cv::Mat& input) {
    const cv::Mat redBlue = redBlueCompensation(input);
    const cv::Mat uwb = whiteBalance(redBlue);
    const cv::Mat gray = globalGrayWorld(uwb);
    return psoOptimizedClahe(gray);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: calculateing_time_cpp <input-image>\n";
        return 2;
    }

    const fs::path imagePath(argv[1]);
    if (!fs::is_regular_file(imagePath)) {
        std::cerr << "[ERROR] Input image not found: " << imagePath << '\n';
        return 2;
    }

    // Decode before timing and disable OpenCL to keep OpenCV work on the CPU.
    cv::ocl::setUseOpenCL(false);
    const cv::Mat image = cv::imread(imagePath.string(), cv::IMREAD_COLOR);
    if (image.empty()) {
        std::cerr << "[ERROR] Cannot read input image.\n";
        return 2;
    }

    // The reused PSO filter prints its selected parameters. Silence that output
    // during timed calls so console output is not part of the work.
    const std::ios::iostate oldCoutState = std::cout.rdstate();
    std::cout.setstate(std::ios::failbit);
    std::vector<double> durationsMs;
    durationsMs.reserve(kMeasuredRuns);
    for (int i = 0; i < kMeasuredRuns; ++i) {
        const auto started = BenchmarkClock::now();
        const cv::Mat output = runFilterPipeline(image);
        const auto finished = BenchmarkClock::now();
        if (output.empty()) {
            std::cout.clear(oldCoutState);
            std::cerr << "[ERROR] Filter pipeline returned an empty image.\n";
            return 1;
        }
        durationsMs.push_back(std::chrono::duration<double, std::milli>(finished - started).count());
    }
    std::cout.clear(oldCoutState);

    const double totalMs = std::accumulate(durationsMs.begin(), durationsMs.end(), 0.0);
    const double averageMs = totalMs / static_cast<double>(kMeasuredRuns);
    const double minimumMs = *std::min_element(durationsMs.begin(), durationsMs.end());
    const double maximumMs = *std::max_element(durationsMs.begin(), durationsMs.end());
    const double fps = averageMs > 0.0 ? 1000.0 / averageMs : 0.0;

    std::cout << std::fixed << std::setprecision(3);
    std::cout << "Underwater Image Enhancement CPU Benchmark (C++)\n";
    std::cout << "=================================================\n";
    std::cout << "Image:                 " << imagePath.filename().string() << '\n';
    std::cout << "Resolution:            " << image.cols << " x " << image.rows << " pixels\n";
    std::cout << "Pipeline:              Red-Blue -> UWB -> Global Gray -> PSO-CLAHE\n";
    std::cout << "Device:                CPU (OpenCV OpenCL disabled)\n";
    std::cout << "Warm-up runs:          0\n";
    std::cout << "Measured runs:         " << kMeasuredRuns << '\n';
    std::cout << "Average time:          " << averageMs << " ms/image\n";
    std::cout << "Minimum time:          " << minimumMs << " ms/image\n";
    std::cout << "Maximum time:          " << maximumMs << " ms/image\n";
    std::cout << "Throughput:            " << fps << " FPS\n";
    return 0;
}
