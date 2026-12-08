#include "speech-recognizer.hpp"
#include "jni-values.hpp"
#include <jni.h>
#include <cstdlib>
#include <thread>
#include <chrono>
namespace {
std::vector<unsigned char> bytes(JNIEnv* env,jbyteArray input) {
    const auto size=env->GetArrayLength(input);
    if (size<0||size>480000) throw std::invalid_argument("Speech PCM exceeds 15 seconds");
    std::vector<unsigned char> value(size);
    if (size) env->GetByteArrayRegion(input,0,size,reinterpret_cast<jbyte*>(value.data()));
    return value;
}
companion::SpeechRecognizer* engine(jlong handle) { return reinterpret_cast<companion::SpeechRecognizer*>(handle); }
uint64_t token(jlong value) { if (value<=0) throw std::invalid_argument("Speech token must be positive");return uint64_t(value); }
}
extern "C" JNIEXPORT jlong JNICALL Java_org_pipcompanion_android_NativeSpeech_create(JNIEnv* env,jclass,jstring path) {
    try { return reinterpret_cast<jlong>(new companion::SpeechRecognizer(pipjni::string(env,path,4096))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeSpeech_destroy(JNIEnv*,jclass,jlong handle) { delete engine(handle); }
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeSpeech_cancel(JNIEnv* env,jclass,jlong handle,jlong through) {
    try { engine(handle)->cancel(token(through)); } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeSpeech_begin(JNIEnv* env,jclass,jlong handle,jlong value) {
    try { engine(handle)->begin(token(value)); } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jstring JNICALL Java_org_pipcompanion_android_NativeSpeech_feed(JNIEnv* env,jclass,jlong handle,jbyteArray pcm,jboolean final) {
    try { return pipjni::json(env,engine(handle)->feed(bytes(env,pcm),final)); }
    catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL Java_org_pipcompanion_android_NativeSpeech_recognize(JNIEnv* env,jclass,jlong handle,jlong value,jbyteArray pcm) {
    try { return pipjni::json(env,engine(handle)->recognize(token(value),bytes(env,pcm))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL Java_org_pipcompanion_android_NativeSpeech_inspect(JNIEnv* env,jclass,jlong handle) {
    return pipjni::json(env,engine(handle)->inspect());
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeSpeech_testAbort(JNIEnv*,jclass) { std::abort(); }
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeSpeech_testHang(JNIEnv*,jclass,jint milliseconds) {
    if (milliseconds>0&&milliseconds<=5000) std::this_thread::sleep_for(std::chrono::milliseconds(milliseconds));
}
