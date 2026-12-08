#include "character-runtime.hpp"
#include <jni.h>
#include <set>

namespace {
std::string string(JNIEnv* env, jstring value) {
    if (!value) throw std::invalid_argument("Missing character input");
    const jchar* chars = env->GetStringChars(value, nullptr);
    if (!chars) throw std::runtime_error("Cannot read character input");
    const std::u16string utf16(chars, chars + env->GetStringLength(value));
    env->ReleaseStringChars(value, chars);
    std::string result;
    for (size_t i = 0; i < utf16.size(); ++i) {
        uint32_t point = utf16[i];
        if (point >= 0xd800 && point <= 0xdbff) {
            if (++i == utf16.size() || utf16[i] < 0xdc00 || utf16[i] > 0xdfff) throw std::invalid_argument("Invalid Unicode surrogate");
            point = 0x10000 + ((point - 0xd800) << 10) + (utf16[i] - 0xdc00);
        } else if (point >= 0xdc00 && point <= 0xdfff) throw std::invalid_argument("Invalid Unicode surrogate");
        if (point < 0x80) result += static_cast<char>(point);
        else if (point < 0x800) {
            result += static_cast<char>(0xc0 | (point >> 6)); result += static_cast<char>(0x80 | (point & 0x3f));
        } else if (point < 0x10000) {
            result += static_cast<char>(0xe0 | (point >> 12)); result += static_cast<char>(0x80 | ((point >> 6) & 0x3f)); result += static_cast<char>(0x80 | (point & 0x3f));
        } else {
            result += static_cast<char>(0xf0 | (point >> 18)); result += static_cast<char>(0x80 | ((point >> 12) & 0x3f));
            result += static_cast<char>(0x80 | ((point >> 6) & 0x3f)); result += static_cast<char>(0x80 | (point & 0x3f));
        }
    }
    if (result.size() > 524288) throw std::invalid_argument("Character input exceeds size limit");
    return result;
}
void failure(JNIEnv* env, const std::exception& error) {
    env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"), error.what());
}
pip::Json parse(const std::string& input) {
    std::vector<std::set<std::string>> objects;
    return pip::Json::parse(input, [&objects](int depth, pip::Json::parse_event_t event, pip::Json& value) {
        if (depth > 32) throw std::invalid_argument("Character JSON nesting exceeds limit");
        if (event == pip::Json::parse_event_t::object_start) objects.emplace_back();
        else if (event == pip::Json::parse_event_t::key && !objects.back().insert(value.get<std::string>()).second)
            throw std::invalid_argument("Duplicate character JSON key");
        else if (event == pip::Json::parse_event_t::object_end) objects.pop_back();
        return true;
    });
}
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeCharacter_newState(JNIEnv* env, jclass, jdouble now, jstring id) {
    try { return env->NewStringUTF(pip::newState(now, string(env, id)).dump(-1, ' ', true).c_str()); }
    catch (const std::exception& error) { failure(env, error); return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeCharacter_validate(JNIEnv* env, jclass, jstring input) {
    try {
        const auto original = parse(string(env, input));
        const auto state = pip::validateState(original);
        const auto oldDevelopment = original.value("development", pip::Json());
        return env->NewStringUTF(pip::Json({{"state", state}, {"development_recovered", !oldDevelopment.is_null() && oldDevelopment != state["development"]}}).dump(-1, ' ', true).c_str());
    } catch (const std::exception& error) { failure(env, error); return nullptr; }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeCharacter_create(JNIEnv* env, jclass, jstring profile, jstring state,
    jdouble now, jboolean quiet, jlong seed, jstring session, jstring clip) {
    try {
        return reinterpret_cast<jlong>(new CharacterRuntime(parse(string(env, profile)),
            parse(string(env, state)), now, quiet, static_cast<uint64_t>(seed), string(env, session), string(env, clip)));
    } catch (const std::exception& error) { failure(env, error); return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeCharacter_destroy(JNIEnv*, jclass, jlong handle) {
    delete reinterpret_cast<CharacterRuntime*>(handle);
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeCharacter_snapshot(JNIEnv* env, jclass, jlong handle) {
    auto* runtime = reinterpret_cast<CharacterRuntime*>(handle);
    if (!runtime) return env->NewStringUTF("{}");
    const auto result = runtime->character->state().dump(-1, ' ', true);
    runtime->character->dirty = false;
    return env->NewStringUTF(result.c_str());
}
extern "C" JNIEXPORT jboolean JNICALL
Java_org_pipcompanion_android_NativeCharacter_dirty(JNIEnv*, jclass, jlong handle) {
    const auto* runtime = reinterpret_cast<CharacterRuntime*>(handle);
    return runtime && runtime->character->dirty;
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeCharacter_attention(JNIEnv* env,jclass,jlong handle) {
    const auto* runtime=reinterpret_cast<CharacterRuntime*>(handle);
    return env->NewStringUTF((runtime?runtime->character->state().value("attention",pip::Json()):pip::Json()).dump(-1,' ',true).c_str());
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeCharacter_rememberAttention(JNIEnv* env,jclass,jlong handle,jstring value) {
    try {
        auto* runtime=reinterpret_cast<CharacterRuntime*>(handle);if (!runtime) return;
        runtime->character->rememberAttention(parse(string(env,value)));
    } catch (const std::exception& error) { failure(env,error); }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeCharacter_inspect(JNIEnv* env, jclass, jlong handle, jdouble now, jboolean quiet) {
    auto* runtime = reinterpret_cast<CharacterRuntime*>(handle);
    if (!runtime) return env->NewStringUTF("{}");
    return env->NewStringUTF(pip::Json({{"context", runtime->character->context(now, quiet)},
        {"development", runtime->character->development().inspect()}}).dump(-1, ' ', true).c_str());
}
