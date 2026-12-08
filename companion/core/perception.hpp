#pragma once
#include "character.hpp"

namespace pip {
// Bounded factual observations, persistence/hysteresis and habituation from
// perception.py. The host supplies calibrated values and an explicit clock.
class Perception {
public:
    explicit Perception(const Json& config = nullptr);
    Json ingest(const Json& observation, double now);
    Json tick(double now);
    Json snapshot(double now) const;
    Json drainTrace();
private:
    Json config_,sources_=Json::object(),trace_=Json::array();
    static bool sourceName(const Json& source);
    Json settings(const std::string& source, const std::string& kind) const;
    void note(const std::string& kind, double now, const Json& source = nullptr, Json fields = Json::object());
    Json tickSkipping(double now, const Json& source);
    Json unknown(Json& state, double now);
    Json mature(Json& state, double now);
};
}
