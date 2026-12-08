#include "speech-recognizer.hpp"
#include <algorithm>
#include <chrono>
#include <stdexcept>

namespace companion {
namespace {
constexpr size_t maximum=16000*2*15;
// The C API supplies UTF-8. Match Python's [:1000] codepoint bound rather than
// truncating a multi-byte character midway through its representation.
std::string bounded(std::string value) {
    size_t count=0,end=0;
    while (end<value.size()) {
        if ((static_cast<unsigned char>(value[end])&0xc0)!=0x80&&++count>1000) break;
        ++end;
    }
    value.resize(end);return value;
}
std::string text(const char* result,const char* key) {
    if (!result) throw std::runtime_error("Speech decoder returned no result");
    return bounded(pip::Json::parse(result).value(key,std::string()));
}
void append(std::string& result,const std::string& segment) {
    if (segment.empty()) return;
    if (!result.empty()) result+=' ';
    result=bounded(result+segment);
}
}
SpeechRecognizer::SpeechRecognizer(const std::string& directory) {
    vosk_set_log_level(-1);model_=vosk_model_new(directory.c_str());
    if (!model_) throw std::runtime_error("Local speech model did not load");
}
SpeechRecognizer::~SpeechRecognizer() { release();if (model_) vosk_model_free(model_); }
void SpeechRecognizer::release() noexcept { if (decoder_) vosk_recognizer_free(decoder_);decoder_=nullptr;finished_=true; }
void SpeechRecognizer::cancel(uint64_t through) noexcept {
    auto old=cancelledThrough_.load();
    while (through>old&&!cancelledThrough_.compare_exchange_weak(old,through)) {}
}
void SpeechRecognizer::current() const {
    if (!token_||token_<=cancelledThrough_.load()) throw std::runtime_error("Speech utterance cancelled");
}
void SpeechRecognizer::begin(uint64_t token) {
    if (token==0||token<=token_) throw std::invalid_argument("Speech token must increase");
    release();token_=token;bytes_=0;current();
    decoder_=vosk_recognizer_new(model_,16000);
    if (!decoder_) throw std::runtime_error("Recognizer creation failed");
    finished_=false;
    try { current(); } catch (...) { release();throw; }
}
pip::Json SpeechRecognizer::decode(const std::vector<unsigned char>& pcm,bool final,size_t block) {
    std::string segments;
    try {
        current();
        if (!decoder_||finished_) throw std::logic_error("No open speech utterance");
        if (pcm.size()%2||pcm.size()>maximum-bytes_) throw std::invalid_argument("Expected at most 15 seconds of mono s16le PCM");
        for (size_t offset=0;offset<pcm.size();offset+=block) {
            current();auto size=std::min(block,pcm.size()-offset);
            const auto accepted=vosk_recognizer_accept_waveform(decoder_,reinterpret_cast<const char*>(pcm.data()+offset),int(size));
            if (accepted<0) throw std::runtime_error("Speech decoding failed");
            bytes_+=size;current();
            if (accepted) append(segments,text(vosk_recognizer_result(decoder_),"text"));
        }
        std::string partial;
        if (final) append(segments,text(vosk_recognizer_final_result(decoder_),"text"));
        else partial=text(vosk_recognizer_partial_result(decoder_),"partial");
        current();
        if (final) release();
        return {{"text",segments},{"partial",partial},{"final",final},{"audio_seconds",bytes_/32000.0}};
    } catch (...) { release();throw; }
}
pip::Json SpeechRecognizer::feed(const std::vector<unsigned char>& pcm,bool final) {
    if (pcm.size()>8000) { release();throw std::invalid_argument("Speech stream block exceeds 250 ms"); }
    return decode(pcm,final,4000);
}
pip::Json SpeechRecognizer::recognize(uint64_t token,const std::vector<unsigned char>& pcm) {
    if (pcm.size()>maximum||pcm.size()%2) throw std::invalid_argument("Expected at most 15 seconds of mono s16le PCM");
    begin(token);const auto started=std::chrono::steady_clock::now();auto result=decode(pcm,true,8000);
    result["decode_seconds"]=std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count();
    result["engine"]="vosk-small-en-us-0.15";return result;
}
pip::Json SpeechRecognizer::inspect() const {
    return {{"engine","vosk-small-en-us-0.15"},{"runtime","vosk-android-0.3.75"},{"sample_rate",16000},
        {"maximum_seconds",15},{"stream_open",decoder_!=nullptr},{"frames",bytes_/2},
        {"token",token_},{"cancelled_through",cancelledThrough_.load()},{"pcm_retained",false}};
}
}
