#include "independent.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include <stdexcept>

namespace pip {
namespace {
const Json calls = {{"discover", "curiosity"}, {"caught", "playfulness"}, {"miss", "uncertainty"},
    {"tidied", "contentment"}, {"bounce", "surprise"}, {"settled", "relaxation"}};
const Json expressiveSeconds = {{"caught", 1.6}, {"tidied", 3.}, {"settled", 1.7}, {"escaped", 1.7}};
void bounded(Json& value, size_t size) { while (value.size() > size) value.erase(value.begin()); }
double roundTo(double value, double scale) { return std::nearbyint(value * scale) / scale; }
bool yes(const Json& object, const char* key) { return object.contains(key) && object.at(key).is_boolean() && object.at(key).get<bool>(); }
bool no(const Json& object, const char* key) { return object.contains(key) && object.at(key).is_boolean() && !object.at(key).get<bool>(); }
}
Independent::Independent(std::string seed, double now, Random random, Random audioRandom,
    std::vector<std::string> families, bool simulated)
    : seed_(std::move(seed)), random_(std::move(random)), audioRandom_(std::move(audioRandom)),
      families_(std::move(families)), simulated_(simulated), clock_(now), resumeAfter_(now) {
    if (families_.empty() || std::set<std::string>(families_.begin(), families_.end()).size() != families_.size()) throw std::invalid_argument("Invalid activity families");
    familyReady_ = Json::object();
    for (const auto& f : families_) {
        if (f != "firefly" && f != "pebbles" && f != "ball") throw std::invalid_argument("Unknown activity family");
        familyReady_[f] = now;
    }
    nextStart_ = now + uniform(25, 55);
    counts_ = {{"starts", 0}, {"catches", 0}, {"misses", 0}, {"cleared", 0}, {"nudges", 0}, {"bounces", 0},
        {"completed", 0}, {"abandoned", 0}, {"suspended", 0}, {"resumed", 0}, {"rejected", 0}};
}
double Independent::uniform(double low, double high) { return low + (high - low) * random_(); }
size_t Independent::choice(size_t size) { return std::min(size - 1, static_cast<size_t>(random_() * size)); }
std::pair<double, double> Independent::bounds(const std::string& family) { return family == "firefly" ? std::make_pair(-.96, -.68) : std::make_pair(.68, .96); }
bool Independent::expressive(const std::string& name) { return expressiveSeconds.contains(name); }
void Independent::note(double now, const std::string& kind, Json facts) {
    Json entry = {{"at", roundTo(now, 1e6)}, {"kind", kind}, {"domain", "virtual"}, {"serial", ++traceSerial_}};
    entry.update(facts); trace_.push_back(std::move(entry)); bounded(trace_, 128);
}
void Independent::event(const std::string& kind, double chance) {
    world_["event"] = {{"id", world_.at("id").get<std::string>() + "-e" + std::to_string(++eventSerial_)}, {"kind", kind}, {"call", calls.at(kind)}};
    world_["event_age"] = 0.; world_["event_handled"] = false; world_["event_audible"] = audioRandom_() < chance;
}
void Independent::phase(const std::string& name) { world_["phase"] = name; world_["phase_age"] = 0.; }
void Independent::finish(double now, const std::string& reason) {
    if (!world_.is_null()) {
        const auto family = world_.at("family").get<std::string>();
        int cleared = 0; for (const auto& p : world_.value("pebbles", Json::array())) if (p.at("cleared").get<bool>()) ++cleared;
        Json record = {{"id", world_["id"]}, {"activity", family}, {"result", world_["completed_reason"].is_null() ? Json(reason) : world_["completed_reason"]},
            {"attempts", world_["attempts"]}, {"cleared", cleared}};
        if (development) {
            experiences.push_back({{"id", world_["id"]}, {"family", family}, {"fit", world_["initial_fit"]}, {"accepted_actions", world_["attempts"]},
                {"ending", reason == "Lost interest" || reason == "caught" || reason == "tidied" || reason == "played" ? "natural" : "interrupted"}, {"simulated", simulated_}});
            while (experiences.size() > 8) experiences.pop_front();
        }
        history_.push_back(record); bounded(history_, 8);
        auto& count = counts_[world_["completed_reason"].is_null() ? "abandoned" : "completed"]; count = count.get<uint64_t>() + 1;
        familyReady_[family] = now + 240.; note(now, "finished", record);
    }
    world_ = nullptr; suspendedAt_ = -1; lastGaze_ = nullptr; reason_ = reason;
    nextStart_ = now + uniform(90, 180);
}
void Independent::pause(double now, const std::string& reason, bool terminate) {
    reason_ = reason;
    if (terminate) {
        if (!world_.is_null()) finish(now, reason);
        nextStart_ = std::max(nextStart_, now + 25);
    } else if (!world_.is_null() && suspendedAt_ < 0) {
        if (!world_["completed_reason"].is_null()) { finish(now, world_["completed_reason"].get<std::string>()); return; }
        if (world_["pending"].get<bool>()) {
            phase(world_["family"] == "firefly" ? "track" : "observe");
            world_["pending"] = false; world_["pending_action"] = nullptr; world_["outcome_id"] = ""; world_["aim"] = nullptr;
        }
        world_["event"] = nullptr; world_["event_handled"] = true;
        suspendedAt_ = now; resumeAfter_ = now + 1.5; lastGaze_ = nullptr;
        counts_["suspended"] = counts_["suspended"].get<uint64_t>() + 1;
        note(now, "suspended", {{"reason", reason}, {"activity", world_["family"]}});
    }
}
std::pair<std::string, bool> Independent::blocked(const Json& body, bool quiet, bool session) const {
    if (quiet) return {"Quiet: resting", true};
    if (!yes(body, "ok")) return {"Body status temporarily unavailable", false};
    if (no(body, "active") || no(body, "visible")) return {"Body backgrounded", true};
    if (!yes(body, "active") || !yes(body, "visible")) return {"Body status temporarily unavailable", false};
    if (!yes(body.value("settings", Json::object()), "independent_enabled")) return {"Independent activity is off", true};
    const auto voice = body.value("voice_state", std::string("idle"));
    if (session || (voice != "idle" && voice != "disabled")) return {"Deliberate interaction", false};
    if (body.value("settings", Json::object()).value("open", false) || body.value("camera", Json::object()).value("open", false)) return {"Settings or camera", false};
    if (body.value("presentation", Json::object()).value("mode", std::string("face")) != "face") return {"Presentation owns the face", false};
    if (body.value("touching", false) || body.value("visual_active", false)) return {"Physical attention", false};
    return {"", false};
}
std::string Independent::select(double now) {
    std::vector<std::string> eligible, recent, alternatives;
    for (const auto& f : families_) if (now >= familyReady_[f].get<double>()) eligible.push_back(f);
    for (const auto& item : history_) recent.push_back(item.at("activity").get<std::string>());
    for (const auto& f : eligible) if (recent.empty() || f != recent.back()) alternatives.push_back(f);
    if (!alternatives.empty()) eligible = alternatives;
    if (eligible.empty()) {
        double earliest = 1e308; for (const auto& ready : familyReady_) earliest = std::min(earliest, ready.get<double>());
        nextStart_ = std::max(now + 3, earliest); return "";
    }
    if (!history_.empty() && random_() < .15) { nextStart_ = now + uniform(30, 60); return ""; }
    const auto multipliers = development ? development->selectionWeights() : Json::object();
    std::vector<double> weights; double total = 0;
    for (const auto& f : eligible) { const double weight = multipliers.value(f, 1.) / (1 + std::count(recent.begin(), recent.end(), f)); weights.push_back(weight); total += weight; }
    const double draw = random_() * total; double cumulative = 0;
    for (size_t i = 0; i < eligible.size(); ++i) { cumulative += weights[i]; if (draw < cumulative) return eligible[i]; }
    return eligible.back();
}
void Independent::start(double now, const std::string& family) {
    const auto [low, high] = bounds(family);
    world_ = {{"id", family + "-" + seed_ + "-" + std::to_string(++serial_)}, {"family", family}, {"phase", "discover"}, {"phase_age", 0.}, {"age", 0.},
        {"lifetime", uniform(12, 18)}, {"attempts", 0}, {"aim", nullptr}, {"x", uniform(-.87, .87)}, {"y", uniform(low, high)},
        {"vx", 0.}, {"vy", 0.}, {"pending", false}, {"pending_action", nullptr}, {"outcome_id", ""}, {"event", nullptr},
        {"event_age", 0.}, {"event_handled", true}, {"completed_reason", nullptr}, {"track_for", uniform(1.3, 2.5)}, {"charge", uniform(.2, .45)}};
    world_["initial_fit"] = development ? development->fit(family) : .5;
    if (family == "firefly") {
        const int direction = choice(2) ? 1 : -1;
        world_["vx"] = direction * uniform(.16, .42); world_["vy"] = uniform(-.08, .08); world_["turn"] = uniform(0, 6.2831853071795864769);
    } else if (family == "pebbles") {
        const int count = 3 + static_cast<int>(choice(3));
        world_["pebbles"] = Json::array();
        for (int i = 0; i < count; ++i) {
            const double x = -.7 + i * 1.4 / (count - 1) + uniform(-.06, .06), y = uniform(.68, .96);
            world_["pebbles"].push_back({{"id", "p" + std::to_string(i)}, {"x", x}, {"y", y}, {"cleared", false}});
        }
        world_["selected"] = nullptr; world_["lifetime"] = uniform(14, 21);
    } else {
        world_["nudges"] = 0; world_["max_nudges"] = 3 + static_cast<int>(choice(3)); world_["last_bounce"] = -10.; world_["restitution"] = uniform(.65, .88);
    }
    counts_["starts"] = counts_["starts"].get<uint64_t>() + 1;
    reason_ = "Playing in the virtual world: " + family;
    note(now, "started", {{"id", world_["id"]}, {"activity", family}}); event("discover", .5);
}
void Independent::move(double dt, double now) {
    auto& w = world_;
    while (dt > 1e-8) {
        const double step = std::min(.02, dt);
        for (const auto* key : {"age", "phase_age", "event_age"}) w[key] = w[key].get<double>() + step;
        const auto family = w["family"].get<std::string>();
        if (family == "firefly") {
            w["vx"] = std::clamp(w["vx"].get<double>() + std::sin(w["age"].get<double>() * 2 + w["turn"].get<double>()) * .13 * step, -.5, .5);
            w["vy"] = std::clamp(w["vy"].get<double>() + std::cos(w["age"].get<double>() * 3 + w["turn"].get<double>()) * .07 * step, -.12, .12);
        } else if (family == "ball") {
            w["vx"] = w["vx"].get<double>() * std::exp(-.38 * step); w["vy"] = w["vy"].get<double>() * std::exp(-.38 * step);
        }
        if (family != "pebbles" && !expressive(w["phase"].get<std::string>())) {
            bool bounced = false;
            for (const auto& [coordinate, velocity, limits] : std::vector<std::tuple<std::string, std::string, std::pair<double, double>>>{{"x", "vx", {-.87, .87}}, {"y", "vy", bounds(family)}}) {
                w[coordinate] = w[coordinate].get<double>() + w[velocity].get<double>() * step;
                if (w[coordinate].get<double>() < limits.first || w[coordinate].get<double>() > limits.second) {
                    w[coordinate] = std::clamp(w[coordinate].get<double>(), limits.first, limits.second);
                    w[velocity] = -w[velocity].get<double>() * w.value("restitution", 1.); bounced = true;
                }
            }
            if (bounced && family == "ball") {
                counts_["bounces"] = counts_["bounces"].get<uint64_t>() + 1;
                if (w["age"].get<double>() - w["last_bounce"].get<double>() > 1.5 && std::abs(w["vx"].get<double>()) + std::abs(w["vy"].get<double>()) > .12) {
                    w["last_bounce"] = w["age"]; note(now, "bounce", {{"id", w["id"]}, {"activity", "ball"}}); event("bounce", .5);
                }
            }
        }
        dt -= step;
    }
    if (!w["event"].is_null() && w["event_age"].get<double>() > 3) w["event"] = nullptr;
}
Json Independent::target() {
    if (world_["family"] == "pebbles") {
        std::vector<size_t> remaining;
        for (size_t i = 0; i < world_["pebbles"].size(); ++i) if (!world_["pebbles"][i]["cleared"].get<bool>()) remaining.push_back(i);
        if (world_["selected"].is_null() && !remaining.empty()) world_["selected"] = remaining[choice(remaining.size())];
        if (!world_["selected"].is_null()) {
            const auto& pebble = world_["pebbles"][world_["selected"].get<size_t>()]; world_["x"] = pebble["x"]; world_["y"] = pebble["y"];
        }
    }
    return {world_["x"], world_["y"]};
}
void Independent::propose(const std::string& kind, const std::string& name, double distance) {
    phase(name); world_["pending"] = true; world_["pending_action"] = kind; world_["distance"] = roundTo(distance, 1e4);
    world_["outcome_id"] = world_["id"].get<std::string>() + "-a" + std::to_string(world_["attempts"].get<int>() + 1);
    if (kind == "caught") event("caught", .85); else if (kind == "miss") event("miss", .35);
}
void Independent::settle(bool completed) {
    world_["pending"] = false; world_["pending_action"] = nullptr; world_["outcome_id"] = "";
    if (completed) world_["completed_reason"] = "played";
    phase(world_["family"] == "firefly" ? "escaped" : "settled"); event("settled", .2);
}
void Independent::progress(double now) {
    auto& w = world_; const auto name = w["phase"].get<std::string>(), family = w["family"].get<std::string>();
    if (expressive(name)) {
        if (w["pending"].get<bool>() && w["age"].get<double>() > w["lifetime"].get<double>() + .35) { finish(now, "Unpresented result expired"); return; }
        if (!w["pending"].get<bool>() && w["phase_age"].get<double>() >= expressiveSeconds.at(name).get<double>()) finish(now, w["completed_reason"].is_null() ? "Lost interest" : w["completed_reason"].get<std::string>());
        return;
    }
    if (w["age"].get<double>() >= w["lifetime"].get<double>()) { settle(family == "ball" && w["nudges"].get<int>() > 0); return; }
    if (name == "discover" && w["phase_age"].get<double>() >= .9) phase(family == "firefly" ? "track" : "observe");
    else if ((name == "track" || name == "observe") && w["phase_age"].get<double>() >= w["track_for"].get<double>()) {
        target();
        if (!lastGaze_.is_null() && now - lastGaze_[0].get<double>() <= .3) { w["aim"] = lastGaze_[1]; phase("aim"); }
    } else if (name == "aim" && w["phase_age"].get<double>() >= w["charge"].get<double>()) {
        const auto aim = w["aim"], point = target();
        const double distance = std::hypot((point[0].get<double>() - aim[0].get<double>()) * 175, (point[1].get<double>() - aim[1].get<double>()) * 120);
        const auto kind = distance > (family == "firefly" ? 18 : 20) ? "miss" : family == "firefly" ? "caught" : family == "pebbles" ? "clear" : "nudge";
        propose(kind, std::string(kind) == "clear" ? "cleared" : std::string(kind) == "nudge" ? "nudged" : kind, distance);
    } else if ((name == "miss" || name == "cleared" || name == "nudged") && !w["pending"].get<bool>() && w["phase_age"].get<double>() >= .85) {
        if (family == "firefly" && (w["attempts"].get<int>() >= 3 || random_() < .2)) settle();
        else if (family == "pebbles" && (w["attempts"].get<int>() >= 7 || random_() < .06)) settle();
        else if (family == "ball" && w["nudges"].get<int>() >= w["max_nudges"].get<int>()) settle(true);
        else { w["aim"] = nullptr; w["track_for"] = uniform(.9, 1.8); w["charge"] = uniform(.2, .45); phase(family == "firefly" ? "track" : "observe"); target(); }
    }
}
Json Independent::tick(double now, const Json& body, bool quiet, bool session) {
    if (!std::isfinite(now) || now < clock_) throw std::invalid_argument("Independent activity needs finite monotonic time");
    double elapsed = now - clock_; clock_ = now; lastPacket_ = nullptr;
    const auto [reason, terminate] = blocked(body, quiet, session);
    if (!reason.empty()) { pause(now, reason, terminate); return pausedSnapshot(now, body, session); }
    if (elapsed > 1) pause(now, "Caller stalled");
    if (suspendedAt_ >= 0) {
        if (now - suspendedAt_ > 20) finish(now, "Interrupted activity expired");
        else if (now < resumeAfter_) return pausedSnapshot(now, body, session);
        else { suspendedAt_ = -1; counts_["resumed"] = counts_["resumed"].get<uint64_t>() + 1; note(now, "resumed", {{"id", world_["id"]}, {"activity", world_["family"]}}); elapsed = 0; }
    }
    if (world_.is_null()) {
        if (now < nextStart_) return {{"active", false}, {"at", now}};
        const auto family = select(now); if (family.empty()) return {{"active", false}, {"at", now}};
        start(now, family); elapsed = 0;
    }
    move(std::min(elapsed, .2), now); target(); progress(now);
    if (world_.is_null()) return {{"active", false}, {"at", now}};
    lastPacket_ = snapshot(now, body); return lastPacket_;
}
Json Independent::pausedSnapshot(double now, const Json& body, bool session) {
    lastPacket_ = nullptr;
    if (suspendedAt_ >= 0 && now - suspendedAt_ > 20) finish(now, "Interrupted activity expired");
    const auto [reason, terminate] = blocked(body, false, session);
    const bool hidden = !yes(body, "ok") || !yes(body, "active") || !yes(body, "visible") || terminate ||
        (!reason.empty() && reason != "Physical attention");
    if (world_.is_null() || hidden) return {{"active", false}, {"at", now}};
    return snapshot(now, body, true);
}
Json Independent::snapshot(double now, const Json& body, bool paused) {
    auto& w = world_; const auto point = target(); const auto name = w["phase"].get<std::string>();
    Json gaze = ((name == "aim" || name == "miss" || name == "cleared" || name == "nudged") && !w["aim"].is_null()) ? w["aim"] : point;
    if (expressive(name)) gaze = {0., -.15};
    Json objects = Json::array();
    for (const auto& p : w.value("pebbles", Json::array())) if (!p["cleared"].get<bool>()) objects.push_back({{"id", p["id"]}, {"position", {p["x"], p["y"]}}});
    return {{"active", !paused}, {"visible", true}, {"at", now}, {"id", w["id"]}, {"seq", ++sequence_}, {"family", w["family"]},
        {"interaction_revision", body.value("interaction_revision", Json(-1))}, {"phase", paused ? (w["family"] == "firefly" ? "track" : "observe") : name},
        {"phase_age", paused ? Json(0.) : w["phase_age"]}, {"position", point}, {"velocity", paused ? Json({0., 0.}) : Json({w["vx"], w["vy"]})},
        {"gaze", gaze}, {"aim", w["aim"].is_null() ? point : w["aim"]}, {"outcome_id", paused ? Json("") : w["outcome_id"]},
        {"event", paused ? Json() : w["event"]}, {"objects", objects}};
}
Json Independent::presented(const Json& reply, double now) {
    if (lastPacket_.is_null() || world_.is_null()) return nullptr;
    const auto& packet = lastPacket_;
    if (!reply.is_object() || !yes(reply, "accepted") || reply.value("id", Json()) != packet["id"] || reply.value("seq", Json()) != packet["seq"] || now - packet["at"].get<double>() > .3) {
        counts_["rejected"] = counts_["rejected"].get<uint64_t>() + 1;
        pause(now, reply.is_object() ? reply.value("reason", std::string("Presentation declined or expired")).substr(0, 160) : "Presentation declined or expired"); return nullptr;
    }
    const auto gaze = reply.value("gaze", Json());
    if (gaze.is_array() && gaze.size() == 2 && std::all_of(gaze.begin(), gaze.end(), [](const auto& v) { return v.is_number() && std::isfinite(v.template get<double>()) && std::abs(v.template get<double>()) <= 1; })) lastGaze_ = {now, gaze};
    auto& w = world_;
    if (w["pending"].get<bool>()) {
        const auto kind = w["pending_action"].get<std::string>(); w["pending"] = false; w["pending_action"] = nullptr; w["attempts"] = w["attempts"].get<int>() + 1;
        if (kind == "caught" || kind == "miss") {
            const auto* key = kind == "caught" ? "catches" : "misses"; counts_[key] = counts_[key].get<uint64_t>() + 1;
            note(now, "attempt", {{"id", w["id"]}, {"activity", w["family"]}, {"outcome", kind}, {"attempt", w["attempts"]}, {"distance", w["distance"]}});
            if (kind == "caught") w["completed_reason"] = "caught";
        } else if (kind == "clear") {
            auto& pebble = w["pebbles"][w["selected"].get<size_t>()]; pebble["cleared"] = true; w["selected"] = nullptr;
            counts_["cleared"] = counts_["cleared"].get<uint64_t>() + 1;
            int remaining = 0; for (const auto& p : w["pebbles"]) if (!p["cleared"].get<bool>()) ++remaining;
            note(now, "cleared", {{"id", w["id"]}, {"object_id", pebble["id"]}, {"remaining", remaining}});
            if (!remaining) w["tidy_complete"] = true;
        } else if (kind == "nudge") {
            w["nudges"] = w["nudges"].get<int>() + 1; counts_["nudges"] = counts_["nudges"].get<uint64_t>() + 1;
            const int direction = w["x"].get<double>() > .35 ? -1 : w["x"].get<double>() < -.35 ? 1 : choice(2) ? 1 : -1;
            w["vx"] = direction * uniform(.45, .8); w["vy"] = uniform(-.12, .12);
            note(now, "nudged", {{"id", w["id"]}, {"velocity", {w["vx"], w["vy"]}}});
        }
    }
    if (w.value("tidy_complete", false) && w["phase"] != "tidied") {
        w["tidy_complete"] = false; w["completed_reason"] = "tidied"; phase("tidied"); event("tidied", .8); return nullptr;
    }
    const auto e = packet.value("event", Json());
    if (!e.is_null() && !w["event"].is_null() && e["id"] == w["event"]["id"] && !w["event_handled"].get<bool>()) {
        w["event_handled"] = true;
        if (w["event_audible"].get<bool>()) return {{"call", e["call"]}, {"source", "activity"}, {"event_id", e["id"]}, {"event_kind", e["kind"]},
            {"activity_id", w["id"]}, {"triggered_at", now}, {"expires_at", now + .35}};
    }
    return nullptr;
}
Json Independent::status(bool trace) const {
    Json result = {{"domain", "virtual"}, {"activity", world_.is_null() ? Json() : world_["family"]}, {"id", world_.is_null() ? Json() : world_["id"]},
        {"phase", world_.is_null() ? Json("rest") : world_["phase"]}, {"suspended", suspendedAt_ >= 0}, {"reason", reason_}, {"counts", counts_}, {"history", history_}, {"family_ready", familyReady_}};
    if (development) result["development"] = development->inspect();
    if (trace) result["trace"] = trace_;
    return result;
}
void Independent::replayStart(double now) {
    if (!simulated_) throw std::invalid_argument("Immediate activity start requires an isolated replay");
    nextStart_ = now;
}
}
