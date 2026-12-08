#pragma once
#include "third_party/nlohmann/json.hpp"
#include <array>
#include <functional>
#include <string>

namespace pip {
using Json = nlohmann::ordered_json;
using Random = std::function<double()>;
enum class Origin { Physical, Synthetic };
Json neutralDevelopment();
Json validateDevelopment(const Json& value);
Json newState(double now, const std::string& identity);
Json validateState(Json state);
Json validateProfile(Json profile);

class Development {
public:
    Development(Json& state, const Json& traits, bool isolated = false);
    double fit(const std::string& family) const;
    Json weights() const;
    Json selectionWeights() const;
    Json durations() const;
    Json inspect() const;
    bool bout(const Json& evidence);
    bool touch(const Json& event, Origin origin);
    bool enabled = true;
private:
    Json& state_;
    bool isolated_;
    std::array<double, 3> base_, inclinations_;
    bool update(const std::string& id, const std::string& domain,
                const std::string& behavior, double target, const std::string& eligibility);
};

// No platform APIs, clocks, timezone database, filesystem or model dependency.
// The host supplies wall time, its timezone's quiet-hours result and RNG draws.
class Character {
public:
    Character(Json profile, Json state, double now, bool quietHours, Random random);
    Character(const Character&) = delete;
    Character& operator=(const Character&) = delete;
    void advance(double now);
    bool interaction(const Json& event, double now, Origin origin);
    void cancelTouch();
    void rememberAttention(const Json& value);
    double familiarity() const;
    double quietSeconds(double now) const;
    Json preferences() const;
    std::string mood(double now, bool quietHours) const;
    std::string baseline(double now, bool quietHours) const;
    Json intent(double now, bool quietHours);
    void accepted(const Json& intent, double now, bool quietHours);
    Json context(double now, bool quietHours);
    const Json& state() const { return state_; }
    const Json& profile() const { return profile_; }
    Development& development() { return development_; }
    bool dirty = false;
private:
    Json profile_, state_;
    Development development_;
    Random random_;
    bool touching_ = false;
    Json welcome_ = nullptr, notes_ = Json::array(), lastDecision_;
    double nextCue_ = 0, lastAttempt_ = 0;
    double interval(bool resting);
    void note(double now, const std::string& kind, const std::string& reason, Json facts = Json::object());
};
}
