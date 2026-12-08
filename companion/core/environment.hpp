#pragma once
#include "character.hpp"
#include <deque>
#include <map>
#include <optional>
#include <string>

namespace pip {
Json environmentPolicy(const Json& value = nullptr);
class EnvironmentalBaseline {
public:
    EnvironmentalBaseline(const Json& saved = nullptr, const Json& policy = nullptr);
    void interrupt();
    void add(double value, double now, bool stable = true);
    void revalidate();
    void reference(double value, double now);
    Json saved() const;
    Json status() const;
    bool ready = false;
    std::optional<double> center;
    double noise = 0;
private:
    Json policy_;
    std::deque<std::pair<double,double>> samples_;
    std::optional<double> started_, stableSince_, lastSample_;
    bool restored_ = false;
};

class Environment {
public:
    // Bind physical source names at the host boundary. Default names preserve
    // reference fixtures; Android supplies its own, never impersonates an FP4.
    Environment(const Json& restored = nullptr, const Json& policy = nullptr,
                std::string lightSource = "fp4.light", std::string motionSource = "fp4.accelerometer");
    void controls(double now, bool foreground, bool blocked, bool quiet);
    void power(const Json& online, double now);
    void observe(const Json& observation, double now);
    void tick(double now);
    Json takeReactions();
    bool claim(const std::string& id, double now, const std::string& delivery);
    Json context() const;
    Json persistent() const;
    const Json& episodes() const { return episodes_; }
    const Json& trace() const { return trace_; }
    const Json& pendingReactions() const { return reactions_; }
    void delivered(const std::string& id, bool vocal);
private:
    Json policy_, sources_ = Json::object(), episodes_ = Json::object();
    Json reactions_ = Json::array(), trace_ = Json::array(), power_ = nullptr, motionCandidate_ = nullptr;
    std::map<std::string,EnvironmentalBaseline> stats_;
    std::map<std::string,double> lastLearn_;
    uint64_t counter_ = 0;
    std::optional<double> powerChanged_, motionStill_, lightSince_, lightLevel_, lastLightAt_, lightLastChange_;
    std::optional<std::pair<double,double>> lastPose_;
    std::string lightSource_, motionSource_, movementEpisode_, lightCandidate_, lightEpisode_;
    double unstableUntil_ = 0, now_ = 0;
    bool motionActive_ = false, blocked_ = true, quiet_ = false, foreground_ = false;
    EnvironmentalBaseline& stat(const std::string& key);
    EnvironmentalBaseline& learn(const std::string& key, double value, double now, bool stable = true);
    void note(double now, const std::string& kind, Json fields = Json::object());
    void episode(const std::string& kind, double now, const Json& facts, const std::string& expression,
                 const std::vector<std::string>& phrases = {}, bool speechEligible = true);
    void resetSource(const std::string& source, const std::string& kind, double now);
    bool handling() const;
    void quietLight(double value, double now);
    void light(double value, double now, bool first);
    void motion(double x, double y, double strength, double peak, double jerk, bool own, double now, bool first);
    void matureLight(double now);
};
}
