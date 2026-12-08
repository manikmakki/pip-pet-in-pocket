#pragma once
#include "../core/character.hpp"
#include <opencv2/core.hpp>
#include <opencv2/dnn.hpp>
#include <opencv2/objdetect.hpp>

namespace companion {
// CPU-only, single-worker detector. Frames/landmarks remain temporary Mats;
// output is bounded anonymous normalized geometry, never recognition/identity.
class VisionDetector {
public:
    VisionDetector(const std::vector<unsigned char>& face,const std::vector<unsigned char>& palm);
    pip::Json detect(cv::Mat image,int clockwise,bool mirrored);
    static cv::Mat i420(const std::vector<unsigned char>& bytes,int width,int height);
    static cv::Mat jpeg(const std::vector<unsigned char>& bytes);
private:
    cv::Ptr<cv::FaceDetectorYN> face_;
    cv::dnn::Net palm_;
    std::vector<cv::Point2f> anchors_;
    static pip::Json target(const char* kind,const cv::Rect2d& box,double confidence,int width,int height);
};
}
