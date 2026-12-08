#include "acoustic.hpp"
#include "acoustic-body.hpp"
#include "jni-values.hpp"
#include <jni.h>
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeAcoustic_create(JNIEnv* env,jclass) {
    try { return reinterpret_cast<jlong>(new pip::AcousticAwareness()); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeAcoustic_destroy(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<pip::AcousticAwareness*>(handle); }
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeAcoustic_pause(JNIEnv*,jclass,jlong handle) { reinterpret_cast<pip::AcousticAwareness*>(handle)->pause(); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeAcoustic_feed(JNIEnv* env,jclass,jlong handle,jshortArray pcm,jint count,jdouble now,jboolean masked) {
    try {
        if (count<=0||count>1600||count>env->GetArrayLength(pcm)) throw std::invalid_argument("Invalid bounded PCM samples");
        std::vector<jshort> samples(count);env->GetShortArrayRegion(pcm,0,count,samples.data());std::vector<uint8_t> bytes(count*2);
        for (int i=0;i<count;++i) { const auto value=uint16_t(samples[i]);bytes[i*2]=value&255;bytes[i*2+1]=value>>8; }
        return pipjni::json(env,reinterpret_cast<pip::AcousticAwareness*>(handle)->feed(bytes,now,masked));
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeAcoustic_inspect(JNIEnv* env,jclass,jlong handle) { return pipjni::json(env,reinterpret_cast<pip::AcousticAwareness*>(handle)->inspect()); }
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeAcoustic_createReflex(JNIEnv*,jclass,jboolean isolated) { return reinterpret_cast<jlong>(new companion::AcousticBody(isolated)); }
