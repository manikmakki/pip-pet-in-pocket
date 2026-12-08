#include "vision-detector.hpp"
#include <opencv2/core/ocl.hpp>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>
#include <algorithm>
#include <cmath>

namespace companion {
VisionDetector::VisionDetector(const std::vector<unsigned char>& face,const std::vector<unsigned char>& palm) {
    cv::setNumThreads(1);cv::ocl::setUseOpenCL(false);
    face_=cv::FaceDetectorYN::create("onnx",face,{},cv::Size(320,320),.75f,.3f,64,cv::dnn::DNN_BACKEND_OPENCV,cv::dnn::DNN_TARGET_CPU);
    palm_=cv::dnn::readNetFromONNX(palm);palm_.setPreferableBackend(cv::dnn::DNN_BACKEND_OPENCV);palm_.setPreferableTarget(cv::dnn::DNN_TARGET_CPU);
    for (const auto [size,repeats]:{std::pair<int,int>{24,2},{12,6}})
        for (int y=0;y<size;++y) for (int x=0;x<size;++x) for (int r=0;r<repeats;++r)
            anchors_.emplace_back((x+.5f)/size,(y+.5f)/size);
}
cv::Mat VisionDetector::i420(const std::vector<unsigned char>& bytes,int width,int height) {
    if (width<16||height<16||width>640||height>640||width%2||height%2||bytes.size()!=size_t(width*height*3/2)) throw std::invalid_argument("Invalid bounded YUV frame");
    cv::Mat image;cv::cvtColor(cv::Mat(height*3/2,width,CV_8UC1,const_cast<unsigned char*>(bytes.data())),image,cv::COLOR_YUV2BGR_I420);return image;
}
cv::Mat VisionDetector::jpeg(const std::vector<unsigned char>& bytes) {
    // Read SOF before decoding, as in vision.py: compressed dimensions must not
    // trigger an unexpected allocation. This path is only for isolated fixtures.
    if (bytes.size()<4||bytes.size()>60*1024||bytes[0]!=255||bytes[1]!=216) throw std::invalid_argument("Invalid bounded JPEG");
    size_t offset=2;int width=0,height=0;
    while (offset+3<bytes.size()) {
        if (bytes[offset]!=255) break;
        while (offset<bytes.size()&&bytes[offset]==255) ++offset;
        if (offset>=bytes.size()) break;const int marker=bytes[offset++];
        if (marker==0xd9||marker==0xda) break;
        if (marker==1||(marker>=0xd0&&marker<=0xd8)) continue;
        if (offset+2>bytes.size()) break;
        const size_t length=size_t(bytes[offset])*256+bytes[offset+1];
        if (length<2||offset+length>bytes.size()) break;
        if ((marker==0xc0||marker==0xc1||marker==0xc2)&&length>=8) {
            height=bytes[offset+3]*256+bytes[offset+4];width=bytes[offset+5]*256+bytes[offset+6];break;
        }offset+=length;
    }
    if (width<16||height<16||width>640||height>640) throw std::invalid_argument("Invalid JPEG dimensions");
    cv::Mat image=cv::imdecode(bytes,cv::IMREAD_COLOR|cv::IMREAD_IGNORE_ORIENTATION);
    if (image.empty()||image.cols!=width||image.rows!=height) throw std::invalid_argument("Invalid JPEG data");return image;
}
pip::Json VisionDetector::target(const char* kind,const cv::Rect2d& box,double confidence,int width,int height) {
    const double x1=std::clamp(box.x/width,0.,1.),y1=std::clamp(box.y/height,0.,1.);
    const double x2=std::clamp((box.x+box.width)/width,x1,1.),y2=std::clamp((box.y+box.height)/height,y1,1.);
    return {{"kind",kind},{"box",{x1,y1,x2-x1,y2-y1}},{"confidence",confidence}};
}
pip::Json VisionDetector::detect(cv::Mat image,int clockwise,bool mirrored) {
    if (image.empty()||image.cols>640||image.rows>640||image.type()!=CV_8UC3) throw std::invalid_argument("Invalid detector image");
    if (clockwise!=0&&clockwise!=90&&clockwise!=180&&clockwise!=270) throw std::invalid_argument("Invalid image orientation");
    if (clockwise) cv::rotate(image,image,clockwise==90?cv::ROTATE_90_CLOCKWISE:clockwise==180?cv::ROTATE_180:cv::ROTATE_90_COUNTERCLOCKWISE);
    if (mirrored) cv::flip(image,image,1);
    const int width=image.cols,height=image.rows;cv::Mat faces;face_->setInputSize(image.size());face_->detect(image,faces);
    auto targets=pip::Json::array();
    for (int i=0;i<std::min(8,faces.rows);++i) {
        const auto* f=faces.ptr<float>(i);targets.push_back(target("face",{f[0],f[1],f[2],f[3]},f[14],width,height));
    }
    const double scale=192./std::max(width,height);const int w=std::max(1,int(width*scale)),h=std::max(1,int(height*scale));
    const int left=(192-w)/2,top=(192-h)/2;cv::Mat canvas=cv::Mat::zeros(192,192,CV_8UC3),resized;
    cv::resize(image,resized,cv::Size(w,h));resized.copyTo(canvas(cv::Rect(left,top,w,h)));
    cv::cvtColor(canvas,canvas,cv::COLOR_BGR2RGB);canvas.convertTo(canvas,CV_32F,1./255);
    const int shape[4]={1,192,192,3};cv::Mat blob(4,shape,CV_32F,canvas.data);palm_.setInput(blob);
    std::vector<cv::Mat> outputs;palm_.forward(outputs,palm_.getUnconnectedOutLayersNames());cv::Mat regression,logits;
    for (const auto& out:outputs) {
        if (out.dims<2) continue;
        if (out.size[out.dims-1]==18) regression=out.reshape(1,int(anchors_.size()));
        else if (out.size[out.dims-1]==1) logits=out.reshape(1,int(anchors_.size()));
    }
    if (regression.rows!=2016||regression.cols!=18||logits.rows!=2016||logits.cols!=1) throw std::runtime_error("Unexpected palm tensor dimensions");
    std::vector<cv::Rect2d> boxes;std::vector<float> scores;
    for (size_t i=0;i<anchors_.size();++i) {
        const float logit=logits.at<float>(int(i));const float score=1.f/(1.f+std::exp(-std::clamp(logit,-80.f,80.f)));
        if (!std::isfinite(score)||score<.65f) continue;
        const auto* d=regression.ptr<float>(int(i));const float cx=d[0]+anchors_[i].x*192,cy=d[1]+anchors_[i].y*192;
        const float bw=std::max(d[2],0.f),bh=std::max(d[3],0.f);
        if (!std::isfinite(cx)||!std::isfinite(cy)||!std::isfinite(bw)||!std::isfinite(bh)) continue;
        boxes.emplace_back((cx-bw/2-left)/scale,(cy-bh/2-top)/scale,bw/scale,bh/scale);scores.push_back(score);
    }
    std::vector<int> keep;cv::dnn::NMSBoxes(boxes,scores,.65f,.3f,keep,1.f,32);
    for (size_t i=0;i<std::min(size_t(8),keep.size());++i) targets.push_back(target("hand",boxes[keep[i]],scores[keep[i]],width,height));
    auto bounded=pip::Json::array();for (const auto& t:targets) if (t["box"][2].get<double>()>0&&t["box"][3].get<double>()>0) bounded.push_back(t);
    return {{"targets",bounded},{"width",width},{"height",height}};
}
}
