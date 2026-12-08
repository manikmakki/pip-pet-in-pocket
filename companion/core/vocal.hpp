#pragma once
#include "character.hpp"
#include <deque>
#include <optional>
#include <string>

namespace pip {
// Portable nonverbal policy from fairphone/voice.py; no audio/device APIs.
// Preparing consumes an event once. A host must recheck before submission and
// confirm only successful submission; a pending plan is never a playback queue.
class Vocal {
public:
    Json command(const Json& command);
    Json inspect(double now) const;
private:
    bool quiet_ = true, disabled_ = false;
    double quietUntil_ = 0, settlingUntil_ = 0;
    std::optional<double> last_;
    Json lastSource_ = Json::object(), current_ = nullptr, pending_ = nullptr;
    Json state_ = {{"active",false},{"call",nullptr},{"accepted",0},{"dropped",0},
                   {"completed",0},{"cancelled",0},{"reason","Experiment is off"}};
    unsigned surprise_ = 0, sequence_ = 0;
    Json drop(const std::string& reason);
    Json stop(const std::string& reason, double now, bool completed = false);
    std::string bodyReason(const Json& body, const Json& message) const;
    Json prepare(const Json& message, const Json& body, double now, bool busy, bool running);
    Json check(const Json& body, double now, bool busy);
    std::deque<std::string> seen_;
};
}
