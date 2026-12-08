#include "jni-values.hpp"
#include <opencv2/imgproc.hpp>
#include <opencv2/imgcodecs.hpp>
#include <jni.h>

// No detector, file, model, character or camera handle. The sole Android camera
// adapter supplies bounded copied I420; output has pixels only, no EXIF metadata.
extern "C" JNIEXPORT jbyteArray JNICALL
Java_org_pipcompanion_android_NativeVision_encodeCameraImage(JNIEnv* env,jclass,jbyteArray input,jint width,jint height,jint rotation) {
    try {
        if (width<16||height<16||width>1024||height>1024||width%2||height%2||
            (rotation!=0&&rotation!=90&&rotation!=180&&rotation!=270)||
            env->GetArrayLength(input)!=width*height*3/2) throw std::invalid_argument("Invalid camera image");
        std::vector<unsigned char> raw(width*height*3/2);
        env->GetByteArrayRegion(input,0,raw.size(),reinterpret_cast<jbyte*>(raw.data()));
        cv::Mat yuv(height*3/2,width,CV_8UC1,raw.data()),image;
        cv::cvtColor(yuv,image,cv::COLOR_YUV2BGR_I420);
        std::fill(raw.begin(),raw.end(),0);
        if (rotation) cv::rotate(image,image,rotation==90?cv::ROTATE_90_CLOCKWISE:rotation==180?cv::ROTATE_180:cv::ROTATE_90_COUNTERCLOCKWISE);
        std::vector<unsigned char> encoded;
        do {
            encoded.clear();
            if (!cv::imencode(".jpg",image,encoded,{cv::IMWRITE_JPEG_QUALITY,75})) throw std::runtime_error("Camera image encoding failed");
            if (encoded.size()<=512*1024) break;
            cv::resize(image,image,cv::Size(image.cols*3/4,image.rows*3/4),0,0,cv::INTER_AREA);
        } while (image.cols>32&&image.rows>32);
        if (encoded.empty()||encoded.size()>512*1024) throw std::runtime_error("Camera image exceeds bound");
        auto result=env->NewByteArray(encoded.size());
        if (result) env->SetByteArrayRegion(result,0,encoded.size(),reinterpret_cast<const jbyte*>(encoded.data()));
        std::fill(encoded.begin(),encoded.end(),0);image.setTo(cv::Scalar());return result;
    } catch (const std::exception&) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"Camera image unavailable");return nullptr;
    }
}
