// SPDX-License-Identifier: GPL-3.0-or-later
#include "espeak-owner.hpp"
#include "jni-values.hpp"
#include <atomic>
#include <chrono>
#include <vector>
namespace {
class Fallback {
    EspeakOwner library_;
    std::atomic<uint64_t> cancelledThrough_{0};
    uint64_t token_=0;
    std::vector<int16_t> pcm_;
    std::chrono::steady_clock::time_point deadline_;
    bool failed_=false;
    std::atomic<bool> running_{false};
    inline static Fallback* current_=nullptr;
    static int receive(short* samples,int count,espeak_EVENT*) noexcept {
        auto* self=current_;if (!self) return 1;
        if (self->token_<=self->cancelledThrough_.load()||std::chrono::steady_clock::now()>=self->deadline_||count<0||self->pcm_.size()+size_t(count)>22050*300) {
            self->failed_=true;return 1;
        }
        if (samples&&count) try { self->pcm_.insert(self->pcm_.end(),samples,samples+count); }
        catch (...) { self->failed_=true;return 1; }
        return 0;
    }
public:
    explicit Fallback(const std::string& directory):library_(directory) {
        if (espeak_ng_GetSampleRate()!=22050||espeak_SetVoiceByName("en-us")!=EE_OK||espeak_SetParameter(espeakRATE,155,0)!=EE_OK) throw std::runtime_error("Fallback voice unavailable");
        espeak_SetSynthCallback(receive);
    }
    void cancel(uint64_t through) noexcept {
        auto previous=cancelledThrough_.load();while (through>previous&&!cancelledThrough_.compare_exchange_weak(previous,through)) {}
    }
    bool running() const { return running_.load(); }
    std::vector<int16_t> synthesize(uint64_t token,const std::string& text) {
        if (!token||token<=token_) throw std::invalid_argument("Voice token must increase");
        token_=token;
        if (token_<=cancelledThrough_.load()) throw std::runtime_error("Voice utterance cancelled");
        if (text.empty()||text.size()>1600||text.find('\0')!=std::string::npos) throw std::invalid_argument("Invalid spoken text");
        if (espeak_SetVoiceByName("en-us")!=EE_OK||espeak_SetParameter(espeakRATE,155,0)!=EE_OK) throw std::runtime_error("Fallback voice unavailable");
        pcm_.clear();failed_=false;deadline_=std::chrono::steady_clock::now()+std::chrono::seconds(8);current_=this;
        running_.store(true);
        const auto status=espeak_Synth(text.c_str(),text.size()+1,0,POS_CHARACTER,0,espeakCHARS_AUTO|espeakPHONEMES|espeakENDPAUSE,nullptr,nullptr);
        running_.store(false);current_=nullptr;
        if (status!=EE_OK||failed_||token_<=cancelledThrough_.load()||pcm_.empty()) {
            std::fill(pcm_.begin(),pcm_.end(),0);pcm_.clear();espeak_Cancel();throw std::runtime_error("Fallback synthesis cancelled or unavailable");
        }
        return std::move(pcm_);
    }
};
Fallback* engine(jlong handle) { return reinterpret_cast<Fallback*>(handle); }
uint64_t token(jlong value) { if (value<=0) throw std::invalid_argument("Invalid voice token");return uint64_t(value); }
}
extern "C" JNIEXPORT jlong JNICALL Java_org_pipcompanion_android_NativeFallback_create(JNIEnv* env,jclass,jstring data) {
    try { return reinterpret_cast<jlong>(new Fallback(pipjni::string(env,data,256))); }
    catch (const std::exception& e) { pipjni::failure(env,e);return 0; }
}
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeFallback_destroy(JNIEnv*,jclass,jlong handle) { delete engine(handle); }
extern "C" JNIEXPORT void JNICALL Java_org_pipcompanion_android_NativeFallback_cancel(JNIEnv* env,jclass,jlong handle,jlong value) {
    try { engine(handle)->cancel(token(value)); } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jboolean JNICALL Java_org_pipcompanion_android_NativeFallback_isRunning(JNIEnv*,jclass,jlong handle) { return engine(handle)->running(); }
extern "C" JNIEXPORT jshortArray JNICALL Java_org_pipcompanion_android_NativeFallback_synthesize(JNIEnv* env,jclass,jlong handle,jlong value,jstring text) {
    try {
        auto pcm=engine(handle)->synthesize(token(value),pipjni::string(env,text,1600));auto result=env->NewShortArray(jsize(pcm.size()));
        if (result) env->SetShortArrayRegion(result,0,jsize(pcm.size()),reinterpret_cast<const jshort*>(pcm.data()));return result;
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
