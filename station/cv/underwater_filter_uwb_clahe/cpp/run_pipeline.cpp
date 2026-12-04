// C++ port of the Red-Blue -> White Balance -> Global Gray -> PSO-CLAHE pipeline.
#include <opencv2/opencv.hpp>
#include <opencv2/core/ocl.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <iomanip>
#include <limits>
#include <numeric>
#include <random>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

static cv::Mat toByteRoundEven(const cv::Mat& unit) {
    cv::Mat bounded, output;
    cv::max(unit, cv::Scalar::all(0.0), bounded);
    cv::min(bounded, cv::Scalar::all(1.0), bounded);
    bounded.convertTo(output, CV_8UC3, 255.0);
    return output;
}

static cv::Mat toByteHalfUp(const cv::Mat& unit) {
    cv::Mat bounded;
    cv::max(unit, cv::Scalar::all(0.0), bounded);
    cv::min(bounded, cv::Scalar::all(1.0), bounded);
    cv::Mat output(bounded.size(), CV_8UC3);
    for (int y = 0; y < bounded.rows; ++y) {
        const cv::Vec3f* src = bounded.ptr<cv::Vec3f>(y);
        cv::Vec3b* dst = output.ptr<cv::Vec3b>(y);
        for (int x = 0; x < bounded.cols; ++x)
            for (int c = 0; c < 3; ++c)
                dst[x][c] = static_cast<unsigned char>(std::floor(src[x][c] * 255.0f + 0.5f));
    }
    return output;
}

cv::Mat redBlueCompensation(const cv::Mat& image) {
    if (image.empty() || image.type() != CV_8UC3)
        CV_Error(cv::Error::StsBadArg, "Red-Blue compensation expects a non-empty CV_8UC3 BGR image");

    cv::Mat unit;
    image.convertTo(unit, CV_32FC3, 1.0 / 255.0);
    const cv::Scalar means = cv::mean(unit);
    const float greenMean = static_cast<float>(means[1]);
    cv::Mat output = unit.clone();
    for (int y = 0; y < unit.rows; ++y) {
        const cv::Vec3f* src = unit.ptr<cv::Vec3f>(y);
        cv::Vec3f* dst = output.ptr<cv::Vec3f>(y);
        for (int x = 0; x < unit.cols; ++x) {
            const float blue = src[x][0], green = src[x][1], red = src[x][2];
            dst[x][0] = blue + (greenMean - static_cast<float>(means[0])) * (1.0f - blue) * green;
            dst[x][2] = red + (greenMean - static_cast<float>(means[2])) * (1.0f - red) * green;
        }
    }
    cv::Mat bounded;
    cv::max(output, cv::Scalar::all(0.0), bounded);
    cv::min(bounded, cv::Scalar::all(1.0), bounded);
    cv::Mat result;
    bounded.convertTo(result, CV_8UC3, 255.0);
    return result;
}

cv::Mat whiteBalance(const cv::Mat& image, float maxGain = 4.0f, float eps = 1e-6f) {
    cv::Mat unit;
    image.convertTo(unit, CV_32FC3, 1.0 / 255.0);
    const cv::Scalar means = cv::mean(unit);
    const double reference = (means[0] + means[1] + means[2]) / 3.0;
    std::array<float, 3> gains{};
    for (int c = 0; c < 3; ++c) {
        gains[c] = static_cast<float>(reference / std::max(means[c], static_cast<double>(eps)));
        if (maxGain > 0.0f) gains[c] = std::min(gains[c], maxGain);
    }
    cv::Mat output = unit.clone();
    for (int y = 0; y < unit.rows; ++y) {
        const cv::Vec3f* src = unit.ptr<cv::Vec3f>(y);
        cv::Vec3f* dst = output.ptr<cv::Vec3f>(y);
        for (int x = 0; x < unit.cols; ++x)
            for (int c = 0; c < 3; ++c)
                dst[x][c] = std::clamp(src[x][c] * gains[c], 0.0f, 1.0f);
    }
    return toByteRoundEven(output);
}

cv::Mat globalGrayWorld(const cv::Mat& image, float maxGain = 4.0f, float eps = 1e-6f) {
    cv::Mat unit;
    image.convertTo(unit, CV_32FC3, 1.0 / 255.0);
    const cv::Scalar means = cv::mean(unit);
    const double reference = (means[0] + means[1] + means[2]) / 3.0;
    std::array<float, 3> gains{};
    for (int c = 0; c < 3; ++c) {
        gains[c] = static_cast<float>(reference / std::max(means[c], static_cast<double>(eps)));
        if (maxGain > 0.0f) gains[c] = std::min(gains[c], maxGain);
    }
    cv::Mat output = unit.clone();
    for (int y = 0; y < unit.rows; ++y) {
        const cv::Vec3f* src = unit.ptr<cv::Vec3f>(y);
        cv::Vec3f* dst = output.ptr<cv::Vec3f>(y);
        for (int x = 0; x < unit.cols; ++x)
            for (int c = 0; c < 3; ++c)
                dst[x][c] = std::clamp(src[x][c] * gains[c], 0.0f, 1.0f);
    }
    return toByteHalfUp(output);
}

static cv::Mat applyClahe(const cv::Mat& channel, double clipLimit, int gridSize) {
    auto clahe = cv::createCLAHE(clipLimit, cv::Size(gridSize, gridSize));
    cv::Mat output;
    clahe->apply(channel, output);
    return output;
}

static double objective(const cv::Mat& source, const cv::Mat& enhanced) {
    std::array<double, 256> hist{};
    const int total = enhanced.rows * enhanced.cols;
    double sum = 0.0, sumSquares = 0.0;
    for (int y = 0; y < enhanced.rows; ++y) {
        const unsigned char* row = enhanced.ptr<unsigned char>(y);
        for (int x = 0; x < enhanced.cols; ++x) {
            const int value = row[x];
            hist[value] += 1.0;
            sum += value;
            sumSquares += static_cast<double>(value) * value;
        }
    }
    double entropy = 0.0;
    for (double count : hist) {
        if (count > 0.0) {
            const double p = count / total;
            entropy -= p * std::log2(p);
        }
    }
    const double mean = sum / total;
    const double variance = std::max(0.0, sumSquares / total - mean * mean);
    const double contrast = std::min(std::sqrt(variance) / 128.0, 1.0);
    const double sourceMean = cv::mean(source)[0];
    const double brightnessDrift = std::abs(mean - sourceMean) / 255.0;
    return 0.6 * (entropy / 8.0) + 0.4 * contrast - 0.2 * brightnessDrift;
}

struct Particle {
    std::array<double, 2> position{};
    std::array<double, 2> velocity{};
    std::array<double, 2> bestPosition{};
    double bestScore = -std::numeric_limits<double>::infinity();
};

static std::pair<double, int> optimizeClahe(const cv::Mat& lightness) {
    constexpr int particleCount = 8;
    constexpr int iterations = 6;
    const int maxGrid = std::max(2, std::min({16, lightness.rows, lightness.cols}));
    cv::Mat small = lightness;
    const double scale = std::min(1.0, 256.0 / std::max(lightness.rows, lightness.cols));
    if (scale < 1.0) {
        cv::resize(lightness, small,
                   cv::Size(std::max(1, static_cast<int>(std::round(lightness.cols * scale))),
                            std::max(1, static_cast<int>(std::round(lightness.rows * scale)))),
                   0, 0, cv::INTER_AREA);
    }

    std::mt19937_64 rng(0);
    std::uniform_real_distribution<double> clipDistribution(1.0, 6.0);
    std::uniform_real_distribution<double> gridDistribution(2.0, static_cast<double>(maxGrid));
    std::uniform_real_distribution<double> unitDistribution(0.0, 1.0);
    std::vector<Particle> particles(particleCount);
    for (auto& p : particles) {
        p.position = {clipDistribution(rng), gridDistribution(rng)};
        p.bestPosition = p.position;
    }
    std::array<double, 2> globalPosition = particles.front().position;
    double globalScore = -std::numeric_limits<double>::infinity();

    for (int iteration = 0; iteration < iterations; ++iteration) {
        for (auto& p : particles) {
            const double clip = p.position[0];
            const int grid = std::clamp(static_cast<int>(std::nearbyint(p.position[1])), 2, maxGrid);
            const double score = objective(small, applyClahe(small, clip, grid));
            if (score > p.bestScore) {
                p.bestScore = score;
                p.bestPosition = p.position;
            }
            if (score > globalScore) {
                globalScore = score;
                globalPosition = p.position;
            }
        }
        std::array<std::array<double, 2>, particleCount> rPersonal{};
        std::array<std::array<double, 2>, particleCount> rGlobal{};
        for (auto& randomPair : rPersonal)
            for (double& value : randomPair) value = unitDistribution(rng);
        for (auto& randomPair : rGlobal)
            for (double& value : randomPair) value = unitDistribution(rng);
        for (size_t particle = 0; particle < particles.size(); ++particle) {
            auto& p = particles[particle];
            for (int d = 0; d < 2; ++d) {
                p.velocity[d] = 0.5 * p.velocity[d]
                    + 1.4 * rPersonal[particle][d] * (p.bestPosition[d] - p.position[d])
                    + 1.4 * rGlobal[particle][d] * (globalPosition[d] - p.position[d]);
                p.position[d] = std::clamp(p.position[d] + p.velocity[d],
                                           d == 0 ? 1.0 : 2.0,
                                           d == 0 ? 6.0 : static_cast<double>(maxGrid));
            }
        }
    }
    return {globalPosition[0], std::clamp(static_cast<int>(std::nearbyint(globalPosition[1])), 2, maxGrid)};
}

static cv::Mat psoOptimizedClahe(const cv::Mat& image) {
    cv::Mat lab;
    cv::cvtColor(image, lab, cv::COLOR_BGR2Lab);
    std::vector<cv::Mat> channels;
    cv::split(lab, channels);
    const auto parameters = optimizeClahe(channels[0]);
    channels[0] = applyClahe(channels[0], parameters.first, parameters.second);
    cv::merge(channels, lab);
    cv::Mat output;
    cv::cvtColor(lab, output, cv::COLOR_Lab2BGR);
    std::cout << "[PSO PARAMETERS] clipLimit=" << parameters.first
              << ", tileGrid=" << parameters.second << "x" << parameters.second << '\n';
    return output;
}

static cv::Mat comparisonSheet(const std::vector<std::pair<std::string, cv::Mat>>& items) {
    constexpr int tileWidth = 480, tileHeight = 300, columns = 3;
    const int rows = static_cast<int>((items.size() + columns - 1) / columns);
    cv::Mat sheet(rows * tileHeight, columns * tileWidth, CV_8UC3, cv::Scalar::all(0));
    for (size_t i = 0; i < items.size(); ++i) {
        const cv::Mat& image = items[i].second;
        const double scale = std::min(static_cast<double>(tileWidth) / image.cols,
                                      static_cast<double>(tileHeight) / image.rows);
        cv::Mat resized;
        cv::resize(image, resized, cv::Size(std::max(1, static_cast<int>(std::round(image.cols * scale))),
                                            std::max(1, static_cast<int>(std::round(image.rows * scale)))),
                   0, 0, scale < 1.0 ? cv::INTER_AREA : cv::INTER_LINEAR);
        const int x0 = static_cast<int>(i % columns) * tileWidth;
        const int y0 = static_cast<int>(i / columns) * tileHeight;
        const int x = x0 + (tileWidth - resized.cols) / 2;
        const int y = y0 + (tileHeight - resized.rows) / 2;
        resized.copyTo(sheet(cv::Rect(x, y, resized.cols, resized.rows)));
        cv::putText(sheet, items[i].first, cv::Point(x0 + 8, y0 + 24),
                    cv::FONT_HERSHEY_SIMPLEX, 0.58, cv::Scalar(255, 255, 255), 2, cv::LINE_AA);
    }
    return sheet;
}

#ifdef UNDERWATER_BENCHMARK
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

    cv::ocl::setUseOpenCL(false);
    const cv::Mat image = cv::imread(imagePath.string(), cv::IMREAD_COLOR);
    if (image.empty()) {
        std::cerr << "[ERROR] Cannot read input image.\n";
        return 2;
    }

    constexpr int measuredRuns = 100;
    const std::ios::iostate oldCoutState = std::cout.rdstate();
    std::cout.setstate(std::ios::failbit);
    std::vector<double> durationsMs;
    durationsMs.reserve(measuredRuns);
    for (int i = 0; i < measuredRuns; ++i) {
        const auto started = Clock::now();
        const cv::Mat redBlue = redBlueCompensation(image);
        const cv::Mat balanced = whiteBalance(redBlue);
        const cv::Mat gray = globalGrayWorld(balanced);
        const cv::Mat output = psoOptimizedClahe(gray);
        const auto finished = Clock::now();
        if (output.empty()) {
            std::cout.clear(oldCoutState);
            std::cerr << "[ERROR] Filter pipeline returned an empty image.\n";
            return 1;
        }
        durationsMs.push_back(std::chrono::duration<double, std::milli>(finished - started).count());
    }
    std::cout.clear(oldCoutState);

    const double totalMs = std::accumulate(durationsMs.begin(), durationsMs.end(), 0.0);
    const double averageMs = totalMs / static_cast<double>(measuredRuns);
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
    std::cout << "Measured runs:         " << measuredRuns << '\n';
    std::cout << "Average time:          " << averageMs << " ms/image\n";
    std::cout << "Minimum time:          " << minimumMs << " ms/image\n";
    std::cout << "Maximum time:          " << maximumMs << " ms/image\n";
    std::cout << "Throughput:            " << fps << " FPS\n";
    return 0;
}
#else
int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "Usage: run_pipeline <input-image> [output-directory] [--no-display]\n";
        return 2;
    }
    const fs::path inputPath(argv[1]);
    fs::path requestedOutput;
    bool display = true;
    for (int i = 2; i < argc; ++i) {
        const std::string argument(argv[i]);
        if (argument == "--no-display") display = false;
        else if (requestedOutput.empty()) requestedOutput = argument;
        else {
            std::cerr << "[ERROR] Unexpected argument: " << argument << '\n';
            return 2;
        }
    }
    if (!fs::is_regular_file(inputPath)) {
        std::cerr << "[ERROR] Input image not found: " << inputPath << '\n';
        return 2;
    }
    const cv::Mat original = cv::imread(inputPath.string(), cv::IMREAD_COLOR);
    if (original.empty()) {
        std::cerr << "[ERROR] Cannot read input image.\n";
        return 2;
    }
    const std::string stem = inputPath.stem().string();
    const fs::path outputRoot =
#ifdef PIPELINE_OUTPUT_ROOT
        fs::path(PIPELINE_OUTPUT_ROOT);
#else
        fs::absolute(fs::path(argv[0])).parent_path() / "results";
#endif
    const fs::path outputDir = !requestedOutput.empty()
        ? requestedOutput
        : outputRoot / stem / "red_blue_white_global_gray_pso_clahe_cpp";
    fs::create_directories(outputDir);

    std::vector<std::pair<std::string, cv::Mat>> stages;
    stages.emplace_back("Original", original);
    std::vector<double> times;
    std::vector<std::string> labels = {"Red-Blue", "White Balance", "Global Gray", "PSO-CLAHE"};
    auto totalStart = Clock::now();
    cv::Mat current = original.clone();
    auto start = Clock::now(); current = redBlueCompensation(current); times.push_back(std::chrono::duration<double>(Clock::now() - start).count()); stages.emplace_back(labels[0], current);
    start = Clock::now(); current = whiteBalance(current); times.push_back(std::chrono::duration<double>(Clock::now() - start).count()); stages.emplace_back(labels[1], current);
    start = Clock::now(); current = globalGrayWorld(current); times.push_back(std::chrono::duration<double>(Clock::now() - start).count()); stages.emplace_back(labels[2], current);
    start = Clock::now(); current = psoOptimizedClahe(current); times.push_back(std::chrono::duration<double>(Clock::now() - start).count()); stages.emplace_back(labels[3], current);
    const double totalSeconds = std::chrono::duration<double>(Clock::now() - totalStart).count();

    const std::array<std::string, 4> filenames = {
        "01_red_blue_compensation", "02_white_balance", "03_global_gray_world", "04_pso_optimized_clahe"
    };
    for (size_t i = 0; i < filenames.size(); ++i) {
        const fs::path path = outputDir / (stem + "_" + filenames[i] + inputPath.extension().string());
        if (!cv::imwrite(path.string(), stages[i + 1].second)) {
            std::cerr << "[ERROR] Could not save " << path << '\n';
            return 1;
        }
        std::cout << "[SAVED] " << path << '\n';
    }
    const fs::path comparisonPath = outputDir / (stem + "_stage_comparison.jpg");
    if (!cv::imwrite(comparisonPath.string(), comparisonSheet(stages))) {
        std::cerr << "[ERROR] Could not save " << comparisonPath << '\n';
        return 1;
    }
    std::cout << "[COMPARISON] " << comparisonPath << '\n';
    std::cout << "[PROCESSING TIME]\n";
    for (size_t i = 0; i < labels.size(); ++i)
        std::cout << "  " << labels[i] << ": " << times[i] << " seconds\n";
    std::cout << "  Total: " << totalSeconds << " seconds\n";
    if (display) {
        cv::imshow("Red-Blue -> White Balance -> Global Gray -> PSO-CLAHE", comparisonSheet(stages));
        cv::waitKey(0);
        cv::destroyAllWindows();
    }
    return 0;
}
#endif
