#include "environment-runtime.hpp"
#include "sensor-filter.hpp"
#include "jni-values.hpp"

extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeEnvironment_validate(JNIEnv* env,jclass,jstring saved,jstring policy,jstring config) {
    try {
        const auto options=pipjni::parse(pipjni::string(env,policy)),attention=pipjni::parse(pipjni::string(env,config));
        pip::Environment model(pipjni::parse(pipjni::string(env,saved)),options,"android.light","android.accelerometer");(void)pip::Perception(attention);
        return pipjni::json(env,{{"calibration",model.persistent()},{"policy",pip::environmentPolicy(options)}});
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeEnvironment_create(JNIEnv* env,jclass,jstring saved,jstring policy,jstring config,jstring session,jboolean isolated) {
    try { return reinterpret_cast<jlong>(new EnvironmentRuntime(pipjni::parse(pipjni::string(env,saved)),pipjni::parse(pipjni::string(env,policy)),
        pipjni::parse(pipjni::string(env,config)),pipjni::string(env,session,64),isolated)); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeEnvironment_destroy(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<EnvironmentRuntime*>(handle); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeEnvironment_snapshot(JNIEnv* env,jclass,jlong handle) {
    return pipjni::json(env,reinterpret_cast<EnvironmentRuntime*>(handle)->environment.persistent());
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeEnvironment_inspect(JNIEnv* env,jclass,jlong handle,jdouble now) {
    try { return pipjni::json(env,reinterpret_cast<EnvironmentRuntime*>(handle)->inspect(now)); }
    catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeEnvironment_delivered(JNIEnv* env,jclass,jlong handle,jstring session,jstring id,jboolean accepted) {
    try {
        auto* model=reinterpret_cast<EnvironmentRuntime*>(handle);
        if (model&&model->session==pipjni::string(env,session,64)) model->environment.delivered(pipjni::string(env,id,64),accepted);
    } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeSensors_create(JNIEnv*,jclass) { return reinterpret_cast<jlong>(new pip::SensorFilter("android.light","android.accelerometer")); }
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeSensors_destroy(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<pip::SensorFilter*>(handle); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeSensors_motion(JNIEnv* env,jclass,jlong handle,jdouble x,jdouble y,jdouble z,jdouble mono,jdouble epoch,jboolean own) {
    return pipjni::json(env,reinterpret_cast<pip::SensorFilter*>(handle)->acceleration(x,y,z,mono,epoch,own));
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeSensors_light(JNIEnv* env,jclass,jlong handle,jdouble lux,jdouble mono,jdouble epoch) {
    return pipjni::json(env,reinterpret_cast<pip::SensorFilter*>(handle)->light(lux,mono,epoch));
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeSensors_health(JNIEnv* env,jclass,jlong handle,jdouble mono,jdouble epoch,jboolean connected) {
    return pipjni::json(env,reinterpret_cast<pip::SensorFilter*>(handle)->health(mono,epoch,connected));
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeSensors_status(JNIEnv* env,jclass,jlong handle) {
    return pipjni::json(env,reinterpret_cast<pip::SensorFilter*>(handle)->status());
}
