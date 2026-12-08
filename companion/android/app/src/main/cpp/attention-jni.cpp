#include "attention.hpp"
#include "jni-values.hpp"
#include <jni.h>
#include <cmath>
#include <memory>

namespace {
pip::Attention* actor(jlong handle) {
    if (!handle) throw std::invalid_argument("Attention is unavailable");
    return reinterpret_cast<pip::Attention*>(handle);
}
void invalidJson(JNIEnv* env) { env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"Invalid bounded attention JSON"); }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeAttention_create(JNIEnv* env,jclass,jdouble now,jstring options) {
    try {
        const auto config=pipjni::parse(pipjni::string(env,options));
        auto value=std::make_unique<pip::Attention>(now,config.value("restored",pip::Json()),config.value("perception_config",pip::Json()),
            config.value("simulated",false),config.value("conversation_enabled",false));
        value->directorEnabled=config.value("director_enabled",true);value->directorTimeout=config.value("timeout",2.);
        for (const auto* key:{"physical_sources","episode_sources"}) if (config.contains(key)) {
            const auto& sources=config.at(key);
            if (!sources.is_array()||sources.size()>32) throw std::invalid_argument("Invalid attention source binding");
            std::set<std::string> names;
            for (const auto& source:sources) {
                if (!source.is_string()||source.get_ref<const std::string&>().empty()||source.get_ref<const std::string&>().size()>256)
                    throw std::invalid_argument("Invalid attention source binding");
                names.insert(source.get<std::string>());
            }
            if (std::string(key)=="physical_sources") value->physicalSources=names;else value->episodeSources=names;
        }
        return reinterpret_cast<jlong>(value.release());
    } catch (const pip::Json::exception&) { invalidJson(env);return 0; }
    catch (const std::exception& error) { pipjni::failure(env,error);return 0; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeAttention_destroy(JNIEnv*,jclass,jlong handle) { delete reinterpret_cast<pip::Attention*>(handle); }
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeAttention_command(JNIEnv* env,jclass,jlong handle,jstring input) {
    try {
        auto* a=actor(handle);const auto command=pipjni::parse(pipjni::string(env,input));
        const auto op=command.at("op").get<std::string>();const double now=command.value("now",0.);pip::Json value=nullptr;
        if (!std::isfinite(now)) throw std::invalid_argument("Invalid attention clock");
        if (op=="step") value=a->step(now,command.value("character",pip::Json::object()),command.value("quiet",false),command.value("body_available",true));
        else if (op=="take") value=a->takeRequest();
        else if (op=="complete") value=a->complete(command.at("id").get<uint64_t>(),command.at("revision").get<uint64_t>(),command.at("value"),command.value("error",pip::Json()));
        else if (op=="observe") a->observe(command.at("observation"),now);
        else if (op=="touch") a->touch(command.at("event"),now);
        else if (op=="sync_touch") a->syncTouch(command.at("touching").get<bool>(),now);
        else if (op=="converse") value=a->converse(command.at("text").get<std::string>(),command.at("turn_id").get<std::string>(),now,
            command.value("visual",pip::Json()),command.value("camera_available",false),command.value("web_available",false),command.value("search_query",pip::Json()));
        else if (op=="cancel") a->cancelConversation(now,command.value("turn_id",pip::Json()));
        else if (op=="conversation") value=a->conversationStatus(command.at("turn_id").get<std::string>());
        else if (op=="begin_session") a->beginSession(command.at("session_id").get<std::string>(),now);
        else if (op=="end_session") a->endSession(now);
        else if (op=="web_result") value=a->webResult(command.at("turn_id").get<std::string>(),command.at("result"),now);
        else if (op=="action_result") a->actionResult(command.at("id").get<std::string>(),command.at("result"),now);
        else if (op=="environment") { a->environment=command.at("value");a->episodeAttention=command.value("episode_attention",false); }
        else if (op=="visual") a->passiveVisual=command.at("value");
        else if (op=="timeout") a->directorTimeout=command.at("seconds").get<double>();
        else if (op=="director") a->directorEnabled=command.at("enabled").get<bool>();
        else if (op=="reconsider") a->reconsider(command.at("reason").get<std::string>(),now,command.value("event",pip::Json()));
        else if (op=="status") value=a->context(now);
        else if (op=="persistent") value=a->persistent(now);
        else if (op=="trace") value=a->drainTrace();
        else if (op=="ambient") value=a->drainAmbient();
        else if (op=="close") a->close();
        else if (op=="pause") a->pause(now);
        else if (op=="resume") a->resume(now);
        else if (op=="perception_config") a->configurePerception(command.at("value"),now);
        else throw std::invalid_argument("Unknown attention command");
        return pipjni::json(env,value);
    } catch (const pip::Json::exception&) { invalidJson(env);return nullptr; }
    catch (const std::exception& error) { pipjni::failure(env,error);return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeAttention_contract(JNIEnv* env,jclass,jstring input) {
    try {
        const auto command=pipjni::parse(pipjni::string(env,input));const auto op=command.at("op").get<std::string>();pip::Json value;
        if (op=="schema") value=pip::directorSchema(command.at("base"),command.at("request"));
        else if (op=="normalize") value=pip::normalizeDecision(command.at("value"),command.value("simulated",false));
        else if (op=="validate") value=pip::validateModelDecision(command.at("value"),command.at("request"));
        else if (op=="scripted") value=pip::scriptedDecision(command.at("request"));
        else if (op=="fallback") value=pip::directorFallback(command.at("request"));
        else if (op=="persistent") value=pip::validateAttentionPersistent(command.at("value"));
        else if (op=="response") value=pip::modelResponse(command.at("raw").get<std::string>(),command.at("request"));
        else throw std::invalid_argument("Unknown director contract command");
        return pipjni::json(env,value);
    } catch (const pip::Json::exception&) { invalidJson(env);return nullptr; }
    catch (const std::exception& error) { pipjni::failure(env,error);return nullptr; }
}
