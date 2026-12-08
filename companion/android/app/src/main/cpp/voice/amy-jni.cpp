// SPDX-License-Identifier: GPL-3.0-only
// Phoneme clause handling follows Piper 1.8.0 espeakbridge.c; see licenses/tts.
#include "espeak-owner.hpp"
#include "jni-values.hpp"
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <memory>
#include <mutex>

namespace {
class Amy {
    EspeakOwner phonemizer_;
    Ort::Env environment_{ORT_LOGGING_LEVEL_ERROR,"pip-local-voice"};
    Ort::SessionOptions options_;
    Ort::Session session_{nullptr};
    std::atomic<uint64_t> cancelledThrough_{0};
    std::mutex gate_;
    std::shared_ptr<Ort::RunOptions> running_;
    uint64_t token_=0;
public:
    Amy(const std::string& directory,const std::string& model):phonemizer_(directory) {
        environment_.DisableTelemetryEvents();
        if (espeak_SetVoiceByName("en-us")!=EE_OK) throw std::runtime_error("Amy phonemizer voice unavailable");
        options_.SetIntraOpNumThreads(1);options_.SetInterOpNumThreads(1);options_.SetLogSeverityLevel(3);
        session_=Ort::Session(environment_,model.c_str(),options_);
    }
    void begin(uint64_t token) {
        std::lock_guard<std::mutex> lock(gate_);
        if (!token||token<=token_) throw std::invalid_argument("Voice token must increase");
        token_=token;
        if (token_<=cancelledThrough_.load()) throw std::runtime_error("Voice utterance cancelled");
    }
    void cancel(uint64_t through) {
        auto previous=cancelledThrough_.load();
        while (through>previous&&!cancelledThrough_.compare_exchange_weak(previous,through)) {}
        std::lock_guard<std::mutex> lock(gate_);
        if (token_<=through&&running_) running_->SetTerminate();
    }
    bool running() { std::lock_guard<std::mutex> lock(gate_);return bool(running_); }
    pip::Json clauses(const std::string& value) {
        if (value.size()>1600||value.find('\0')!=std::string::npos) throw std::invalid_argument("Invalid phonemizer input");
        if (espeak_SetVoiceByName("en-us")!=EE_OK) throw std::runtime_error("Amy phonemizer voice unavailable");
        const void* text=value.c_str();pip::Json result=pip::Json::array();size_t bytes=0;
        while (text) {
            int end=0;const auto* previous=text;
            const auto* phonemes=espeak_TextToPhonemesWithTerminator(&text,espeakCHARS_AUTO,espeakPHONEMES_IPA,&end);
            if (!phonemes||text==previous) throw std::runtime_error("Local phonemizer did not advance");
            end&=0xfffff;std::string punctuation;
            switch (end) {
                case 40|0x80000:punctuation=".";break;
                case 40|0x2000|0x80000:punctuation="?";break;
                case 45|0x3000|0x80000:punctuation="!";break;
                case 20|0x1000|0x40000:punctuation=",";break;
                case 30|0x40000:punctuation=":";break;
                case 30|0x1000|0x40000:punctuation=";";break;
            }
            const std::string phones(phonemes);bytes+=phones.size();
            if (result.size()>=1024||bytes>64000) throw std::runtime_error("Local phonemizer result exceeds limit");
            result.push_back({{"phones",phones},{"terminator",punctuation},{"end_sentence",(end&0x80000)!=0}});
        }
        return result;
    }
    std::vector<int16_t> infer(const std::vector<int64_t>& ids) {
        if (ids.empty()||ids.size()>16000||std::any_of(ids.begin(),ids.end(),[](auto i){return i<0||i>255;})) throw std::invalid_argument("Invalid Amy phoneme IDs");
        auto run=std::make_shared<Ort::RunOptions>();
        {
            std::lock_guard<std::mutex> lock(gate_);
            if (!token_||token_<=cancelledThrough_.load()) throw std::runtime_error("Voice utterance cancelled");
            running_=run;
        }
        try {
            const std::array<int64_t,2> shape{1,int64_t(ids.size())};const int64_t length=int64_t(ids.size());
            const std::array<int64_t,1> lengthShape{1},scaleShape{3};std::array<float,3> scales{.667f,1.f,.8f};
            auto memory=Ort::MemoryInfo::CreateCpu(OrtArenaAllocator,OrtMemTypeDefault);
            std::array<Ort::Value,3> inputs{
                Ort::Value::CreateTensor<int64_t>(memory,const_cast<int64_t*>(ids.data()),ids.size(),shape.data(),shape.size()),
                Ort::Value::CreateTensor<int64_t>(memory,const_cast<int64_t*>(&length),1,lengthShape.data(),1),
                Ort::Value::CreateTensor<float>(memory,scales.data(),scales.size(),scaleShape.data(),1)};
            const std::array<const char*,3> names{"input","input_lengths","scales"};const char* output="output";
            auto values=session_.Run(*run,names.data(),inputs.data(),inputs.size(),&output,1);
            const auto count=values[0].GetTensorTypeAndShapeInfo().GetElementCount();
            if (!count||count>16000*300) throw std::runtime_error("Amy audio exceeds bounded output");
            const auto* samples=values[0].GetTensorData<float>();float peak=0;
            for (size_t i=0;i<count;i++) {
                if (!std::isfinite(samples[i])) throw std::runtime_error("Amy returned invalid samples");
                peak=std::max(peak,std::abs(samples[i]));
            }
            std::vector<int16_t> pcm(count,0);
            if (peak>=1e-8f) for (size_t i=0;i<count;i++) pcm[i]=int16_t(std::clamp(samples[i]/peak,-1.f,1.f)*32767.f);
            std::lock_guard<std::mutex> lock(gate_);running_.reset();
            if (token_<=cancelledThrough_.load()) throw std::runtime_error("Voice utterance cancelled");
            return pcm;
        } catch (...) { std::lock_guard<std::mutex> lock(gate_);running_.reset();throw; }
    }
};
Amy* engine(jlong handle) { return reinterpret_cast<Amy*>(handle); }
uint64_t token(jlong value) { if (value<=0) throw std::invalid_argument("Invalid voice token");return uint64_t(value); }
}
extern "C" JNIEXPORT jlong JNICALL Java_org_pipcompanion_android_NativeAmy_create(JNIEnv* env,jclass,jstring data,jstring model) {
    try { return reinterpret_cast<jlong>(new Amy(pipjni::string(env,data,256),pipjni::string(env,model,256))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeAmy_destroy(JNIEnv*,jclass,jlong handle) { delete engine(handle); }
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeAmy_begin(JNIEnv* env,jclass,jlong handle,jlong value) {
    try { engine(handle)->begin(token(value)); } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeAmy_cancel(JNIEnv* env,jclass,jlong handle,jlong value) {
    try { engine(handle)->cancel(token(value)); } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jboolean JNICALL Java_org_pipcompanion_android_NativeAmy_isRunning(JNIEnv*,jclass,jlong handle) { return engine(handle)->running(); }
extern "C" JNIEXPORT jstring JNICALL Java_org_pipcompanion_android_NativeAmy_clauses(JNIEnv* env,jclass,jlong handle,jstring text) {
    try { return pipjni::json(env,engine(handle)->clauses(pipjni::string(env,text,1600))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jshortArray JNICALL Java_org_pipcompanion_android_NativeAmy_infer(JNIEnv* env,jclass,jlong handle,jlongArray input) {
    try {
        const auto count=env->GetArrayLength(input);if (count<=0||count>16000) throw std::invalid_argument("Invalid Amy phoneme count");
        std::vector<int64_t> ids(count);env->GetLongArrayRegion(input,0,count,reinterpret_cast<jlong*>(ids.data()));
        auto pcm=engine(handle)->infer(ids);auto result=env->NewShortArray(jsize(pcm.size()));
        if (result) env->SetShortArrayRegion(result,0,jsize(pcm.size()),reinterpret_cast<const jshort*>(pcm.data()));
        return result;
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
