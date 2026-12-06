#include <opencv2/opencv.hpp>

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
