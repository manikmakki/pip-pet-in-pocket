#include "vocal.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pip {
namespace {
const Json files = {{"curiosity","01_curiosity.wav"},{"recognition","02_recognition.wav"},
    {"contentment","03_contentment.wav"},{"surprise","04_surprise.wav"},{"playfulness","05_playfulness.wav"},
    {"uncertainty","06_uncertainty.wav"},{"relaxation","07_relaxation.wav"}};
const Json calls = {{"discover","curiosity"},{"caught","playfulness"},{"miss","uncertainty"},
    {"tidied","contentment"},{"bounce","surprise"},{"settled","relaxation"}};
const Json cooldowns = {{"petting",30.},{"environment",90.},{"arrival",120.},{"activity",120.}};
bool number(const Json& j) { return j.is_number() && std::isfinite(j.get<double>()); }
bool yes(const Json& j, const char* key) { return j.is_object() && j.contains(key) && j[key] == true; }
bool truth(const Json& j) { return !j.is_null() && j != false && j != 0 && j != "" && j != Json::array() && j != Json::object(); }
Json objectAt(const Json& j, const char* key) { return j.is_object() && j.contains(key) && j[key].is_object() ? j[key] : Json::object(); }
std::string textAt(const Json& j, const char* key) { return j.is_object() && j.contains(key) && j[key].is_string() ? j[key].get<std::string>() : ""; }
Json invalid(const char* error) { return {{"ok",false},{"error",error}}; }
}
Json Vocal::drop(const std::string& reason) {
    state_["dropped"] = state_["dropped"].get<unsigned>()+1; state_["reason"] = reason;
    return {{"ok",true},{"accepted",false},{"reason",reason}};
}
Json Vocal::stop(const std::string& reason, double now, bool completed) {
    if (!pending_.is_null()) { pending_ = nullptr; drop(reason); }
    if (!current_.is_null()) {
        const char* count = completed ? "completed" : "cancelled";
        state_[count] = state_[count].get<unsigned>()+1; settlingUntil_ = now+.3;
    }
    current_ = nullptr; state_["active"] = false; state_["call"] = nullptr; state_["reason"] = reason;
    return {{"ok",true}};
}
std::string Vocal::bodyReason(const Json& body, const Json& m) const {
    const auto settings = objectAt(body,"settings"); const auto source = textAt(m,"source"), call = textAt(m,"call");
    if (!yes(body,"ok") || !yes(body,"visible") || !yes(body,"active")) return "Foreground body unavailable";
    if (disabled_ || !yes(settings,"vocal_enabled")) return "Experiment is off";
    if (truth(settings.value("open",Json(nullptr)))) return "Settings are open";
    if (source == "activity") {
        const auto a = objectAt(body,"independent"), e = objectAt(a,"event");
        const auto kind = textAt(e,"kind"), id = textAt(m,"event_id"), activity = textAt(m,"activity_id");
        const bool current = !e.empty() ? textAt(e,"id")==id && textAt(e,"call")==call && calls.contains(kind) && calls[kind]==call
            : textAt(a,"phase")=="caught" && textAt(a,"outcome_id")==id && call=="playfulness";
        if (!yes(settings,"independent_enabled") || truth(body.value("touching",Json(nullptr))) || truth(body.value("visual_active",Json(nullptr))) ||
            !yes(a,"active") || !current || activity.empty() || textAt(a,"id")!=activity) return "Activity context expired or interrupted";
    }
    if ((source=="environment" || source=="arrival") && truth(body.value("following_hand",Json(nullptr)))) return "Hand attention has priority";
    if (source=="arrival") {
        const auto v = objectAt(body,"passive_visual");
        if (!yes(settings,"passive_vision") || !yes(v,"available") || !truth(v.value("faces",Json(nullptr))) ||
            truth(body.value("touching",Json(nullptr)))) return "Arrival context unavailable";
    }
    return "";
}
Json Vocal::prepare(const Json& m, const Json& body, double now, bool busy, bool running) {
    const auto call = textAt(m,"call"), source = textAt(m,"source"), event = textAt(m,"event_id");
    const auto expires = m.value("expires_at",Json(nullptr));
    const bool mapping = (source=="petting" && call=="contentment") || (source=="environment" && (call=="curiosity" || call=="surprise")) ||
        (source=="arrival" && call=="recognition") || (source=="activity" && std::any_of(calls.begin(),calls.end(),[&](const Json& c){return c==call;}));
    if (!files.contains(call) || !mapping || event.empty() || event.size()>64 || !number(expires) || expires.get<double>()>now+1)
        return invalid("Invalid nonverbal call");
    if (expires.get<double>()<now) return drop("Expired context");
    if (std::find(seen_.begin(),seen_.end(),event)!=seen_.end()) return drop("Already considered");
    seen_.push_back(event); if (seen_.size()>64) seen_.pop_front();
    if (!running) return drop("Stopped");
    if (quiet_ || now>=quietUntil_) return drop("Quiet");
    if (busy || !current_.is_null() || !pending_.is_null()) return drop("Other interaction has priority");
    if (last_ && now-*last_<12) return drop("Global cooldown");
    if (lastSource_.contains(source) && now-lastSource_[source].get<double>()<cooldowns.at(source).get<double>()) return drop("Episode cooldown");
    const auto reason = bodyReason(body,m); if (!reason.empty()) return drop(reason);
    const auto setting = objectAt(body,"settings").value("vocal_volume",Json(.2));
    if (!number(setting)) return drop("Invalid volume");
    double gain = std::clamp(setting.get<double>(),0.,.5)*(source=="petting"?1:.5);
    if (call=="contentment" && source=="petting") gain = std::min(.5,gain*1.5);
    std::string file = files.at(call); double semitones = 0, variation = 1;
    if (call=="surprise" && surprise_%3==1) { file = "04_surprise_low.wav"; semitones = -.5; variation = .75; }
    if (call=="surprise" && surprise_%3==2) { file = "04_surprise_high.wav"; semitones = .5; variation = .9; }
    gain *= variation; if (gain<=0) return drop("Muted");
    pending_ = {{"message",m},{"requested_at",now},{"token",++sequence_},
        {"call",{{"call",call},{"source",source},{"event_id",event},{"variant",file},{"activity_id",source=="activity"?m.value("activity_id",Json(nullptr)):Json(nullptr)}}},
        {"gain",gain},{"variation_gain",variation},{"variation_semitones",semitones}};
    return {{"ok",true},{"prepared",true},{"plan",pending_}};
}
Json Vocal::check(const Json& body, double now, bool busy) {
    if (pending_.is_null()) return invalid("No pending call");
    const auto m = pending_.at("message"); std::string reason;
    if (now>=m.at("expires_at").get<double>() || quiet_ || now>=quietUntil_) reason = "Expired context";
    else if (busy || !current_.is_null()) reason = "Other interaction has priority";
    else reason = bodyReason(body,m);
    if (!reason.empty()) { pending_ = nullptr; return drop(reason); }
    pending_["checked_at"] = now;
    return {{"ok",true},{"ready",true}};
}
Json Vocal::command(const Json& c) {
    if (!c.is_object()) return invalid("Expected audio command");
    const auto nowValue = c.value("now",Json(nullptr)); if (!number(nowValue)) return invalid("Invalid audio clock");
    const double now = nowValue.get<double>(); const auto op = textAt(c,"op");
    if (op=="quiet") {
        const auto expires = c.value("expires_at",Json(nullptr));
        if (!c.contains("quiet") || !c["quiet"].is_boolean() || !number(expires) || !(now<expires.get<double>() && expires.get<double>()<=now+1.5)) {
            quiet_ = true; quietUntil_ = 0; stop("Quiet policy unavailable",now); return invalid("Invalid quiet lease");
        }
        quiet_ = c["quiet"].get<bool>(); quietUntil_ = expires;
        if (quiet_) stop("Quiet",now);
        return {{"ok",true}};
    }
    if (op=="settings") {
        if (!c.contains("enabled") || !c["enabled"].is_boolean() || !c.contains("volume") || !number(c["volume"]) || c["volume"]<0 || c["volume"]>.5)
            return invalid("Invalid vocal settings");
        disabled_ = !c["enabled"].get<bool>(); return stop(disabled_?"Experiment is off":"Settings changed",now);
    }
    if (op=="prepare") return prepare(c.value("message",Json::object()),c.value("body",Json::object()),now,c.value("busy",false),c.value("running",true));
    if (op=="check" || op=="confirm" || op=="fail") {
        if (pending_.is_null() || c.value("token",Json(nullptr))!=pending_["token"]) return invalid("Stale audio plan");
        if (op=="check") return check(c.value("body",Json::object()),now,c.value("busy",false));
        if (op=="fail") { pending_ = nullptr; return drop(c.value("reason",std::string("Audio playback unavailable"))); }
        // Host confirms a successful, freshly checked submission at its start
        // time. This does not claim speaker actuation or make character memories.
        if (!pending_.contains("checked_at") || now!=pending_["checked_at"].get<double>() || now<pending_["requested_at"].get<double>() || now>=pending_["message"]["expires_at"].get<double>()) { pending_ = nullptr; return drop("Expired context"); }
        current_ = pending_["call"]; last_ = now; lastSource_[textAt(current_,"source")] = now;
        if (current_["call"]=="surprise") surprise_++;
        state_["active"] = true; state_["call"] = current_; state_["reason"] = "Playing";
        for (const char* key : {"gain","variation_gain","variation_semitones"}) state_[key] = pending_[key];
        state_["accepted"] = state_["accepted"].get<unsigned>()+1;
        const double gain = pending_["gain"]; pending_ = nullptr;
        return {{"ok",true},{"accepted",true},{"gain",gain}};
    }
    if (op=="stop") return stop(c.value("reason",std::string("Cancelled")),now,c.value("completed",false));
    if (op=="tick") {
        if (current_.is_null()) return {{"ok",true}};
        std::string reason;
        if (quiet_ || now>=quietUntil_) reason = "Quiet";
        else if (c.value("busy",false)) reason = "Other interaction has priority";
        else if (!c.contains("body_at") || !number(c["body_at"]) || now-c["body_at"].get<double>()>.5 || now<c["body_at"].get<double>()) reason = "Foreground status expired";
        else reason = bodyReason(c.value("body",Json::object()),current_);
        if (!reason.empty()) return stop(reason,now);
        return {{"ok",true}};
    }
    if (op=="inspect") return inspect(now);
    return invalid("Unknown audio command");
}
Json Vocal::inspect(double now) const {
    auto result = state_; result["quiet"] = quiet_ || now>=quietUntil_;
    result["quiet_lease_ms"] = std::max(0.,quietUntil_-now)*1000;
    result["settling_until"] = settlingUntil_; result["pending"] = !pending_.is_null();
    result["surprise_index"] = surprise_; result["seen_count"] = seen_.size();
    return result;
}
}
