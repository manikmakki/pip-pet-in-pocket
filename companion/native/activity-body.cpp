#include "activity-body.hpp"
#include <algorithm>

namespace companion {
void ActivityBody::offer(const pip::Json& packet, double now) {
    const bool active = packet.value("active", false);
    if (!active && !packet.value("visible", false)) {
        object_ = nullptr; pending_ = nullptr; receipt_ = 0; objectUntil_ = 0;
        if (play_.world().is_null()) shownId_.clear();
        face_.clearActivity(now); return;
    }
    if (packet.at("interaction_revision").get<uint64_t>() != revision_ || now - packet.at("at").get<double>() > .25) return;
    if (active) {
        const auto name = packet.at("phase").get<std::string>();
        const auto expression = name == "caught" ? "happy" : name == "tidied" ? "content" : name == "aim" ? "focused" :
            name == "escaped" || name == "settled" ? "content" : "curious";
        const bool accepted = face_.activityAttention(expression, packet.at("gaze")[0].get<float>(), packet.at("gaze")[1].get<float>(), now, .35);
        if (!accepted) {
            play_.presented({{"accepted", false}, {"id", packet.at("id")}, {"seq", packet.at("seq")}, {"reason", "Higher priority face pose"}}, now);
            receipt_ = 0; pending_ = nullptr; paused_ = true; face_.clearActivity(now);
            return;
        }
        pending_ = packet; receipt_ = ++serial_;
    } else {
        if (packet.at("id") != shownId_ || !packet.at("event").is_null() || packet.at("outcome_id") != "" ||
            packet.at("velocity") != pip::Json({0., 0.})) return;
        receipt_ = 0; pending_ = nullptr; face_.clearActivity(now);
    }
    object_ = packet; objectUntil_ = packet.at("at").get<double>() + .35; paused_ = !active;
}
void ActivityBody::prepare(double now, pip::Json facts, bool quiet) {
    const auto voice = facts.value("voice_state", std::string("idle"));
    const bool hidden = quiet || !facts.value("active", false) || !facts.value("visible", false) ||
        !facts.value("settings", pip::Json::object()).value("independent_enabled", false) ||
        facts.value("settings", pip::Json::object()).value("open", false) ||
        facts.value("camera", pip::Json::object()).value("open", false) ||
        facts.value("presentation", pip::Json::object()).value("mode", std::string("face")) != "face" ||
        (voice != "idle" && voice != "disabled");
    if (hidden) { objectUntil_ = 0; receipt_ = 0; pending_ = nullptr; face_.clearActivity(now); }
    if (now < nextTick_ && !hidden) return;
    nextTick_ = now + .1;
    facts["interaction_revision"] = revision_;
    offer(play_.tick(now, facts, quiet), now);
}
int ActivityBody::layer(double now) const {
    if (object_.is_null() || now >= objectUntil_) return 0;
    return object_.at("family") == "firefly" ? 1 : 2;
}
void ActivityBody::draw(const Renderer& renderer, double now, std::vector<uint32_t>& pixels) {
    pixels.assign(Width * Height, 0x00030508);
    if (!layer(now)) return;
    const auto& p = object_;
    const auto phase = p.at("phase").get<std::string>();
    const bool settled = phase == "caught" || phase == "tidied" || phase == "escaped" || phase == "settled";
    const double dt = face_.activityActive(now) && !paused_ ? std::clamp(now - p.at("at").get<double>(), 0., .15) : 0;
    const bool lower = p.at("family") != "firefly";
    ActivityVisual visual;
    visual.family = p.at("family").get<std::string>(); visual.phase = phase;
    visual.x = std::clamp(p.at("position")[0].get<double>() + (settled ? 0 : p.at("velocity")[0].get<double>() * dt), -.87, .87);
    visual.y = std::clamp(p.at("position")[1].get<double>() + (settled ? 0 : p.at("velocity")[1].get<double>() * dt), lower ? .68 : -.96, lower ? .96 : -.68);
    visual.aimX = p.at("aim")[0].get<float>(); visual.aimY = p.at("aim")[1].get<float>(); visual.phaseAge = p.at("phase_age").get<double>() + dt;
    if ((paused_ || !face_.activityActive(now)) && (phase == "aim" || phase == "miss" || phase == "cleared" || phase == "nudged")) {
        visual.phase = lower ? "observe" : "track"; visual.phaseAge = 0;
    }
    for (const auto& object : p.at("objects")) visual.objects.push_back({object.at("position")[0].get<float>(), object.at("position")[1].get<float>()});
    renderer.drawActivity(visual, now, pixels);
}
pip::Json ActivityBody::acknowledge(uint64_t token, double now) {
    if (!token || token != receipt_ || pending_.is_null()) return nullptr;
    receipt_ = 0;
    const bool accepted = layer(now) && now - pending_.at("at").get<double>() <= .3 &&
        pending_.at("interaction_revision").get<uint64_t>() == revision_ && face_.activityActive(now);
    if (accepted) { shownId_ = pending_.at("id").get<std::string>(); ++acknowledged_; }
    const auto result = play_.presented({{"accepted", accepted}, {"id", pending_.at("id")}, {"seq", pending_.at("seq")},
        {"gaze", {face_.gazeX, face_.gazeY}}, {"reason", accepted ? "drawn" : "Draw expired or preempted"}}, now);
    pending_ = nullptr; return result;
}
void ActivityBody::interrupt(double now, const std::string& reason, bool hide, bool terminate) {
    ++revision_; receipt_ = 0; pending_ = nullptr; nextTick_ = 0;
    face_.clearActivity(now); play_.pause(now, reason, terminate); paused_ = true;
    if (hide) { objectUntil_ = 0; object_ = nullptr; if (terminate || play_.world().is_null()) shownId_.clear(); }
}
pip::Json ActivityBody::status(double now) const {
    return {{"visible", layer(now) != 0}, {"layer", layer(now)}, {"paused", paused_ || !face_.activityActive(now)},
        {"position", object_.is_null() ? pip::Json() : object_.at("position")},
        {"id", object_.is_null() ? pip::Json() : object_.at("id")}, {"phase", object_.is_null() ? pip::Json() : object_.at("phase")},
        {"receipt", receipt_}, {"acknowledged_frames", acknowledged_}, {"interaction_revision", revision_}, {"lease_until", objectUntil_}};
}
}
