#pragma once
#include "character.hpp"
#include <atomic>
#include <cstdint>
#include <string>
#include <vector>
#include <vosk_api.h>

namespace companion {
// One speech worker owns all decoder/model operations. Only cancel() may run
// elsewhere. Tokens are monotonic and a cancelled token cannot be resurrected.
class SpeechRecognizer {
public:
    explicit SpeechRecognizer(const std::string& directory);
    ~SpeechRecognizer();
    SpeechRecognizer(const SpeechRecognizer&)=delete;
    SpeechRecognizer& operator=(const SpeechRecognizer&)=delete;
    void cancel(uint64_t through) noexcept;
    void begin(uint64_t token);
    pip::Json feed(const std::vector<unsigned char>& pcm,bool final);
    pip::Json recognize(uint64_t token,const std::vector<unsigned char>& pcm);
    pip::Json inspect() const;
private:
    VoskModel* model_=nullptr;
    VoskRecognizer* decoder_=nullptr;
    std::atomic<uint64_t> cancelledThrough_{0};
    uint64_t token_=0;
    size_t bytes_=0;
    bool finished_=true;
    void current() const;
    void release() noexcept;
    pip::Json decode(const std::vector<unsigned char>& pcm,bool final,size_t block);
};
}
