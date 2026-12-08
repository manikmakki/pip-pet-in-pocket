#pragma once
#include "character.hpp"
#include <cstdint>
#include <optional>
#include <vector>

namespace pip {
// Hardware-free port of fairphone/purr.js. All times are monotonic milliseconds.
class Purr {
public:
    static Json validate(const Json& input);
    Purr(const Json& profile, double now, bool lab = false, uint32_t seed = 1);
    void update(const Json& patch, double now);
    bool sustain(double now);
    bool renew(double now, double contactAt); // Adapter accounts for input-to-worker latency.
    void release(double now);
    Json stop(const std::string& reason = "stopped");
    Json advance(double now, bool allowed);
    Json stats(double now);
private:
    Json target_, from_, effective_;
    double blendAt_, last_, started_, deadline_;
    bool lab_;
    uint32_t rng_;
    int cycleIndex_ = 0, nextPause_ = 1;
    double breathPhase_ = 0, pulsePhase_ = 1;
    bool held_ = true, contact_ = true, rearm_ = false, ended_ = false;
    std::string reason_;
    double lease_, lastContact_, attackAt_, attackFrom_ = 0, releaseFrom_ = 0;
    std::optional<double> releaseAt_, lastPulse_;
    double pulseEnd_ = 0, maskUntil_ = 0;
    int pulses_ = 0, skipped_ = 0, quiet_ = 0;
    std::vector<double> intervals_;
    bool pause_ = false, pauses_ = true;
    double pauseMs_ = 120, variation_ = .05, previousPeak_ = 1, peakScale_ = 1, durationScale_ = 1;
    double random();
    void cycle();
    Json effective(double now) const;
    void integrate(double now);
    double attack(double now) const;
    double engagement(double now);
    double shape(double phase, const Json& p) const;
    double pauseGain(double phase, const Json& p) const;
    double rate(const Json& p, double phase, double now);
    double width(double now);
};
}
