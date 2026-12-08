// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <espeak-ng/espeak_ng.h>
#include <espeak-ng/speak_lib.h>
#include <mutex>
#include <stdexcept>
#include <string>

// This header is compiled independently into two private DSOs. eSpeak's global
// state cannot be shared between its neural phonemizer and fallback versions.
class EspeakOwner {
    inline static std::mutex gate_;
    inline static bool occupied_=false;
public:
    explicit EspeakOwner(const std::string& directory) {
        std::lock_guard<std::mutex> lock(gate_);
        if (occupied_) throw std::runtime_error("Local voice engine already owned");
        espeak_ng_InitializePath(directory.c_str());
        espeak_ng_ERROR_CONTEXT context=nullptr;
        const auto status=espeak_ng_Initialize(&context);
        espeak_ng_ClearErrorContext(&context);
        if (status!=ENS_OK) { espeak_ng_Terminate();throw std::runtime_error("Local voice data did not load"); }
        // Use the status-returning API; espeak_Initialize's default error path
        // calls exit(1), which must never take the face down with a voice error.
        if (espeak_ng_InitializeOutput(ENOUTPUT_MODE_SYNCHRONOUS,0,nullptr)!=ENS_OK) {
            espeak_ng_Terminate();throw std::runtime_error("Local voice output did not initialize");
        }
        occupied_=true;
    }
    ~EspeakOwner() { std::lock_guard<std::mutex> lock(gate_);espeak_ng_Terminate();occupied_=false; }
    EspeakOwner(const EspeakOwner&)=delete;
    EspeakOwner& operator=(const EspeakOwner&)=delete;
};
