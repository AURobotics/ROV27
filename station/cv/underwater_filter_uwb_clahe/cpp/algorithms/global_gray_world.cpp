#include <opencv2/opencv.hpp>

#include <algorithm>
#include <array>

namespace {
cv::Mat toByteHalfUp(const cv::Mat& unit) {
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
}

cv::Mat globalGrayWorld(const cv::Mat& image, float maxGain, float eps) {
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
