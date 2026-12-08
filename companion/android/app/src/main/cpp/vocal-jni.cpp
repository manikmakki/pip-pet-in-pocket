#include "vocal.hpp"
#include <jni.h>
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeVocal_create(JNIEnv*, jclass) { return reinterpret_cast<jlong>(new pip::Vocal()); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeVocal_command(JNIEnv* env, jclass, jlong handle, jstring input) {
    if (!handle) return env->NewStringUTF("{\"ok\":false,\"error\":\"Audio owner unavailable\"}");
    const char* text = env->GetStringUTFChars(input,nullptr);
    if (!text) return nullptr;
    std::string copy(text); env->ReleaseStringUTFChars(input,text);
    try {
        if (copy.size()>32768) throw std::invalid_argument("Audio command exceeds limit");
        auto result = reinterpret_cast<pip::Vocal*>(handle)->command(pip::Json::parse(copy));
        return env->NewStringUTF(result.dump(-1,' ',true).c_str());
    } catch (const std::exception& e) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),e.what()); return nullptr;
    }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeVocal_destroy(JNIEnv*, jclass, jlong handle) { delete reinterpret_cast<pip::Vocal*>(handle); }
