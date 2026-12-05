#include <opencv2/opencv.hpp>
#include <iostream>
#include <vector>
#include <stdexcept>

cv::Mat underwater_white_balance(const cv::Mat& image)
{
    if(image.empty())
        throw std::invalid_argument("Input image is empty");

    if(image.type() != CV_8UC3)
        throw std::invalid_argument("Expected 8-bit BGR image");

    // Split
    std::vector<cv::Mat> channels;
    cv::split(image,channels);

    // Extract channels
    cv::Mat b = channels[0];
    cv::Mat g = channels[1];
    cv::Mat r = channels[2]; 

    // Mean
    double mean_b = cv::mean(b)[0];
    double mean_g = cv::mean(g)[0];
    double mean_r = cv::mean(r)[0];

    // Gain
    double gain_b = mean_g / (mean_b + 1e-6);
    double gain_r = mean_g / (mean_r + 1e-6);

    // Corrected 
    cv::Mat corrected_b , corrected_r,green_float;
    b.convertTo(corrected_b,CV_32F,gain_b);
    r.convertTo(corrected_r,CV_32F,gain_r);
    g.convertTo(green_float,CV_32F);

    // Merge
    cv::Mat corrected;
    cv::merge(
        std::vector<cv::Mat>{
            corrected_b,
            green_float,
            corrected_r
        },
        corrected
    );

    cv::Mat result;
    corrected.convertTo(result,CV_8UC3);

    return result;
}


cv::Mat clahe_RGB(const cv::Mat& image)
{
    if(image.empty())
        throw std::invalid_argument("Input image is empty");

    if(image.type() != CV_8UC3)
        throw std::invalid_argument("Expected 8-bit BGR image");

    std::vector<cv::Mat> channels;
    cv::split(image, channels);

    cv::Mat b = channels[0];
    cv::Mat g = channels[1];
    cv::Mat r = channels[2];

    //Clahe
    cv::Ptr<cv::CLAHE> clahe = cv::createCLAHE(
        2.0,
        cv::Size(8,8)
    );

    cv::Mat b_clahe,g_clahe,r_clahe;
    clahe->apply(b,b_clahe);
    clahe->apply(g,g_clahe);
    clahe->apply(r,r_clahe);

    cv::Mat result;
    cv::merge(
        std::vector<cv::Mat>{
            b_clahe,
            g_clahe,
            r_clahe
        },
        result
    );

    return result;
}




