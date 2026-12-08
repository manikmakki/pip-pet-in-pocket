#pragma once
#include "character.hpp"
#include <deque>

namespace pip {
class Independent {
public:
    Independent(std::string seed, double now, Random random, Random audioRandom,
                std::vector<std::string> families = {"firefly", "pebbles", "ball"}, bool simulated = false);
    Json tick(double now, const Json& body, bool quiet = false, bool session = false);
    Json presented(const Json& reply, double now);
    Json pausedSnapshot(double now, const Json& body, bool session = false);
    void pause(double now, const std::string& reason, bool terminate = false);
    Json status(bool trace = false) const;
    bool occupied() const { return !world_.is_null() && suspendedAt_ < 0; }
    const Json& world() const { return world_; }
    Development* development = nullptr;
    std::deque<Json> experiences;
    // Explicitly isolated fixtures may start immediately; production never does.
    void replayStart(double now);
private:
    std::string seed_, reason_ = "Quiet observation before play";
    Random random_, audioRandom_;
    std::vector<std::string> families_;
    bool simulated_;
    double clock_, nextStart_, suspendedAt_ = -1, resumeAfter_;
    uint64_t sequence_ = 0, serial_ = 0, eventSerial_ = 0, traceSerial_ = 0;
    Json familyReady_, world_ = nullptr, lastGaze_ = nullptr, lastPacket_ = nullptr;
    Json history_ = Json::array(), trace_ = Json::array(), counts_;
    double uniform(double low, double high);
    size_t choice(size_t size);
    static std::pair<double, double> bounds(const std::string& family);
    static bool expressive(const std::string& phase);
    void note(double now, const std::string& kind, Json facts = Json::object());
    void event(const std::string& kind, double chance);
    void phase(const std::string& name);
    void finish(double now, const std::string& reason);
    std::pair<std::string, bool> blocked(const Json& body, bool quiet, bool session) const;
    std::string select(double now);
    void start(double now, const std::string& family);
    void move(double dt, double now);
    Json target();
    void propose(const std::string& kind, const std::string& phase, double distance);
    void settle(bool completed = false);
    void progress(double now);
    Json snapshot(double now, const Json& body, bool paused = false);
};
}
