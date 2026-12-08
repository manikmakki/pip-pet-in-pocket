#include "purr.hpp"
#include <jni.h>
namespace {
pip::Purr* purr(jlong handle) { return reinterpret_cast<pip::Purr*>(handle); }
pip::Json profile(JNIEnv* env, jstring value) {
    const char* text = env->GetStringUTFChars(value,nullptr);
    if (!text) throw std::runtime_error("Profile unavailable");
    std::string copy(text); env->ReleaseStringUTFChars(value,text);
    return pip::Json::parse(copy);
}
void fail(JNIEnv* env, const std::exception& e) { env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),e.what()); }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativePurr_validate(JNIEnv* env, jclass, jstring input) {
    try { return env->NewStringUTF(pip::Purr::validate(profile(env,input)).dump().c_str()); }
    catch (const std::exception& e) { fail(env,e); return nullptr; }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativePurr_create(JNIEnv* env, jclass, jstring input, jdouble now, jint seed) {
    try { return reinterpret_cast<jlong>(new pip::Purr(profile(env,input),now,false,seed)); }
    catch (const std::exception& e) { fail(env,e); return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativePurr_destroy(JNIEnv*, jclass, jlong handle) { delete purr(handle); }
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativePurr_renew(JNIEnv* env, jclass, jlong handle, jdouble now, jdouble contact) {
    try { if (purr(handle)) purr(handle)->renew(now,contact); } catch (const std::exception& e) { fail(env,e); }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativePurr_release(JNIEnv* env, jclass, jlong handle, jdouble now) {
    try { if (purr(handle)) purr(handle)->release(now); } catch (const std::exception& e) { fail(env,e); }
}
extern "C" JNIEXPORT jint JNICALL
Java_org_pipcompanion_android_NativePurr_advance(JNIEnv* env, jclass, jlong handle, jdouble now, jboolean allowed) {
    try {
        int result = 0;
        if (purr(handle)) for (const auto& action : purr(handle)->advance(now,allowed))
            result = action.at("operation") == "start" ? action.at("duration_ms").get<int>() : -1;
        return result;
    } catch (const std::exception& e) { fail(env,e); return -1; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativePurr_status(JNIEnv* env, jclass, jlong handle, jdouble now) {
    try { return env->NewStringUTF((purr(handle)?purr(handle)->stats(now):pip::Json::object()).dump().c_str()); }
    catch (const std::exception& e) { fail(env,e); return nullptr; }
}
