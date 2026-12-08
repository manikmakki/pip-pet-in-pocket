#include "vision-detector.hpp"
#include "visual-body.hpp"
#include "jni-values.hpp"
#include <jni.h>
namespace {
std::vector<unsigned char> bytes(JNIEnv* env,jbyteArray input,size_t maximum) {
    const auto size=env->GetArrayLength(input);if (size<=0||size_t(size)>maximum) throw std::invalid_argument("Invalid visual buffer size");
    std::vector<unsigned char> data(size);env->GetByteArrayRegion(input,0,size,reinterpret_cast<jbyte*>(data.data()));return data;
}
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeVision_createDetector(JNIEnv* env,jclass,jbyteArray face,jbyteArray palm) {
    try { return reinterpret_cast<jlong>(new companion::VisionDetector(bytes(env,face,300000),bytes(env,palm,4000000))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeVision_destroyDetector(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<companion::VisionDetector*>(handle); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeVision_detect(JNIEnv* env,jclass,jlong handle,jbyteArray input,jint width,jint height,jint rotation,jboolean mirror,jboolean jpeg) {
    try {
        auto data=bytes(env,input,640*640*3/2);
        auto image=jpeg?companion::VisionDetector::jpeg(data):companion::VisionDetector::i420(data,width,height);
        return pipjni::json(env,reinterpret_cast<companion::VisionDetector*>(handle)->detect(image,rotation,mirror));
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeVision_createBody(JNIEnv* env,jclass,jstring session,jboolean isolated) {
    try { return reinterpret_cast<jlong>(new companion::VisualBody(pipjni::string(env,session,40),isolated)); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeVision_destroyBody(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<companion::VisualBody*>(handle); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeVision_inspectBody(JNIEnv* env,jclass,jlong handle) {
    return pipjni::json(env,reinterpret_cast<companion::VisualBody*>(handle)->inspect());
}
