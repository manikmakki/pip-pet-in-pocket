#include "character.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <numeric>
#include <regex>
#include <set>
#include <sstream>
#include <stdexcept>

namespace pip {
namespace {
const std::array<std::string, 3> families = {"firefly", "pebbles", "ball"};
const std::array<std::string, 4> gestures = {"tap", "double_tap", "stroke", "hold"};
const std::array<std::string, 2> gentle = {"stroke", "hold"};
double clamp(double value, double low = 0, double high = 1) { return std::clamp(value, low, high); }
void require(bool value, const char* reason) { if (!value) throw std::invalid_argument(reason); }
bool number(const Json& value, double low, double high) {
    return value.is_number() && std::isfinite(value.get<double>()) && value.get<double>() >= low && value.get<double>() <= high;
}
bool text(const Json& value, size_t limit, bool nonempty = false) {
    if (!value.is_string()) return false;
    const auto& string = value.get_ref<const std::string&>();
    const auto count = std::count_if(string.begin(), string.end(), [](unsigned char c) { return (c & 0xc0) != 0x80; });
    return static_cast<size_t>(count) <= limit && (!nonempty || !string.empty());
}
size_t pythonJsonSpaces(const Json& value) {
    size_t size = value.is_object() ? value.size() : 0;
    if (value.is_object() || value.is_array()) {
        if (!value.empty()) size += value.size() - 1;
        for (const auto& child : value) size += pythonJsonSpaces(child);
    }
    return size;
}
template<size_t N> bool contains(const std::array<std::string, N>& values, const std::string& value) {
    return std::find(values.begin(), values.end(), value) != values.end();
}
void bound(Json& values, size_t size) { while (values.size() > size) values.erase(values.begin()); }
bool uuid(const Json& value) {
    return value.is_string() && std::regex_match(value.get<std::string>(),
        std::regex("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"));
}
double rounded(double value, int digits) {
    const double scale = std::pow(10., digits);
    return std::nearbyint(value * scale) / scale;
}
Json validateAttention(const Json& a) {
    require(a.is_object() && a.value("version", 0) == 1, "Unsupported attention state");
    require(number(a.at("saved_at"), 0, 1e12), "Invalid attention saved time");
    const bool simulated = a.value("simulated", false);
    const std::set<std::string> wakes = {"light.changed", "motion.changed", "presence.arrived", "presence.left", "source.unknown", "touch"};
    const auto subscriptions = a.value("wake_on", Json::array());
    require(subscriptions.is_array() && subscriptions.size() <= wakes.size(), "Invalid wake subscriptions");
    for (const auto& wake : subscriptions) require(wake.is_string() && wakes.count(wake.get<std::string>()), "Unknown wake");
    std::set<std::string> uniqueWakes;
    for (const auto& wake : subscriptions) uniqueWakes.insert(wake.get<std::string>());
    Json result = {{"version", 1}, {"saved_at", a.at("saved_at")}, {"simulated", simulated},
        {"activity", nullptr}, {"suspended", nullptr}, {"wake_on", uniqueWakes},
        {"review_remaining", a.value("review_remaining", Json())},
        {"summary", a.value("summary", Json("Waiting for fresh observations."))}, {"episodes", Json::array()}};
    for (const auto* key : {"activity", "suspended"}) {
        const auto activity = a.value(key, Json());
        if (activity.is_null()) continue;
        require(activity.is_object() && text(activity.at("id"), 64, true) && text(activity.at("goal"), 256, true), "Invalid pursuit");
        const auto kind = activity.at("kind").get<std::string>();
        require(kind == "observe" || kind == "rest" || (kind == "simulated_work" && simulated), "Invalid pursuit kind");
        require(text(activity.value("progress", Json("Not started.")), 256, true), "Invalid pursuit progress");
        for (const auto* duration : {"duration", "remaining"})
            if (activity.contains(duration)) require(number(activity.at(duration), std::string(duration) == "duration" ? .1 : 0, 3600), "Invalid pursuit duration");
        require(kind != "simulated_work" || activity.contains("duration"), "Missing simulated duration");
        result[key] = {{"id", activity.at("id")}, {"goal", activity.at("goal")}, {"kind", kind},
            {"progress", activity.value("progress", Json("Not started."))}, {"simulated", simulated}};
        for (const auto* duration : {"duration", "remaining"})
            if (activity.contains(duration)) result[key][duration] = activity.at(duration);
    }
    if (a.contains("review_remaining") && !a.at("review_remaining").is_null())
        require(number(a.at("review_remaining"), 0, 86400), "Invalid review delay");
    require(text(a.value("summary", Json("Waiting for fresh observations.")), 512, true), "Invalid attention summary");
    const auto episodes = a.value("episodes", Json::array());
    require(episodes.is_array() && episodes.size() <= 12, "Invalid episodes");
    for (const auto& episode : episodes) {
        require(number(episode.at("at"), 0, 1e12) && text(episode.at("summary"), 512, true), "Invalid episode");
        result["episodes"].push_back({{"at", episode.at("at")}, {"summary", episode.at("summary")}});
    }
    return result;
}
}

Json neutralDevelopment() {
    Json result = {{"version", 1}, {"balance", {1., 1., 1.}}, {"activities", Json::object()},
                   {"social", Json::object()}, {"seen", Json::array()}, {"updates", Json::array()}};
    for (const auto& f : families) result["activities"][f] = {{"fit", .5}, {"evidence", 0}};
    for (const auto& g : gentle) result["social"][g] = {{"duration", 3.5}, {"evidence", 0}};
    return result;
}
Json validateDevelopment(const Json& v) {
    try {
        require(v.is_object() && v.size() == 6 && v.at("version") == 1, "Invalid development version");
        const auto& balance = v.at("balance");
        require(balance.is_array() && balance.size() == 3, "Invalid balance");
        for (const auto& x : balance) require(number(x, .25, 3), "Invalid balance value");
        for (const auto* group : {"activities", "social"}) {
            const bool activity = std::string(group) == "activities";
            const auto expected = activity ? std::vector<std::string>(families.begin(), families.end()) : std::vector<std::string>(gentle.begin(), gentle.end());
            require(v.at(group).is_object() && v.at(group).size() == expected.size(), "Invalid development keys");
            for (const auto& key : expected) {
                const auto& e = v.at(group).at(key);
                require(number(e.at(activity ? "fit" : "duration"), activity ? 0 : 2.8, activity ? 1 : 4.2), "Invalid estimate");
                require(e.at("evidence").is_number_integer() && number(e.at("evidence"), 0, 1000000), "Invalid evidence");
            }
        }
        require(v.at("seen").is_array() && v.at("seen").size() <= 64, "Invalid IDs");
        for (const auto& id : v.at("seen")) require(text(id, 160), "Invalid ID");
        require(v.at("updates").is_array() && v.at("updates").size() <= 16 && v.dump(-1, ' ', true).size() + pythonJsonSpaces(v) <= 16000, "Invalid summaries");
        for (const auto& update : v.at("updates")) {
            require(update.is_object() && update.size() == 7 && text(update.at("id"), 160) && text(update.at("eligibility"), 160), "Invalid summary");
            const auto domain = update.at("domain").get<std::string>(), behavior = update.at("behavior").get<std::string>();
            require((domain == "activity" && contains(families, behavior)) || (domain == "social" && contains(gentle, behavior)), "Invalid summary context");
            for (const auto* key : {"before", "after", "target"}) require(number(update.at(key), -1e308, 1e308), "Invalid summary value");
        }
        return v;
    } catch (const std::exception&) { return neutralDevelopment(); }
}
Json newState(double now, const std::string& identity) {
    Json state = {{"development", neutralDevelopment()}, {"version", 1}, {"id", identity}, {"created_at", now}, {"saved_at", now},
        {"last_contact", 0}, {"last_interaction", 0}, {"last_learn", 0}, {"last_encounter", 0}, {"last_learning_gesture", ""},
        {"encounters", 0}, {"meaningful_seconds", 0.}, {"comfort", .66}, {"energy", .8}, {"interest", .45},
        {"preferences", {{"stroke", 3.}, {"hold", 3.}, {"play", 3.}}}, {"counts", Json::object()},
        {"last_region", {0., 0.}}, {"recent", Json::array()}, {"quiet_until", 0}, {"initiatives", 0}, {"last_initiative", 0},
        {"last_decision", {{"kind", "settle"}, {"reason", "Starting a new local character."}}}};
    for (const auto& gesture : gestures) state["counts"][gesture] = 0;
    return validateState(state);
}
Json validateState(Json s) {
    require(s.is_object() && s.at("version") == 1, "Unsupported continuity state version");
    require(uuid(s.at("id")), "Invalid character UUID");
    if (!s.contains("last_learning_gesture")) s["last_learning_gesture"] = "";
    const auto gesture = s.at("last_learning_gesture").get<std::string>();
    require(gesture.empty() || contains(gestures, gesture), "Invalid learned gesture");
    if (!s.contains("last_decision")) s["last_decision"] = {{"kind", "settle"}, {"reason", "Resuming remembered state."}};
    require(text(s.at("last_decision").at("kind"), 64) && text(s.at("last_decision").at("reason"), 256), "Invalid remembered decision");
    for (const auto* key : {"created_at", "saved_at", "last_contact", "last_interaction", "last_learn", "last_encounter", "meaningful_seconds", "quiet_until", "last_initiative"})
        require(number(s.at(key), 0, 1e308), "Invalid state time");
    for (const auto* key : {"comfort", "energy", "interest"}) require(number(s.at(key), 0, 1), "Invalid affect");
    for (const auto* key : {"encounters", "initiatives"}) require(s.at(key).is_number_integer() && number(s.at(key), 0, 1e15), "Invalid counter");
    for (const auto& key : gestures) require(s.at("counts").at(key).is_number_integer() && number(s.at("counts").at(key), 0, 1e15), "Invalid touch count");
    for (const auto* key : {"stroke", "hold", "play"}) require(number(s.at("preferences").at(key), 3, 1e308), "Invalid touch preference");
    require(s.at("last_region").is_array() && s.at("last_region").size() == 2, "Invalid region");
    for (const auto& x : s.at("last_region")) require(number(x, -1, 1), "Invalid region value");
    require(s.at("recent").is_array() && s.at("recent").size() <= 24, "Invalid recent memory");
    for (const auto& memory : s.at("recent"))
        require(contains(gestures, memory.at("gesture").get<std::string>()) && memory.at("source") == "local_touch" &&
                number(memory.at("at"), 0, 1e308) && number(memory.at("seconds"), 0, 3600), "Invalid touch memory");
    if (s.contains("attention") && !s.at("attention").is_null()) s["attention"] = validateAttention(s.at("attention"));
    s["development"] = validateDevelopment(s.value("development", Json()));
    return s; // Preserve unknown surrounding fields for forward-compatible history.
}
Json validateProfile(Json p) {
    require(text(p.at("name"), 40, true) && text(p.at("timezone"), 128, true) && p.at("description").is_string(), "Invalid profile");
    for (const auto* key : {"curiosity", "playfulness", "gentleness"}) require(number(p.at("traits").at(key), 0, 1), "Invalid trait");
    for (const auto& value : p.at("timing")) require(number(value, 1, 86400), "Invalid timing");
    for (const auto* prefix : {"awake", "resting"}) {
        const auto base = std::string(prefix) + "_peek_";
        require(p.at("timing").at(base + "min_seconds") <= p.at("timing").at(base + "max_seconds"), "Invalid peek interval");
    }
    for (const auto& value : p.at("quiet_hours"))
        require(value.is_string() && std::regex_match(value.get<std::string>(), std::regex("([01][0-9]|2[0-3]):[0-5][0-9]")), "Invalid quiet time");
    for (const auto& value : p.at("learning")) require(number(value, 1e-300, 1e308), "Invalid learning constant");
    return p;
}

Development::Development(Json& state, const Json& traits, bool isolated) : state_(state), isolated_(isolated) {
    base_ = {.75 + traits.at("playfulness").get<double>(), .75 + traits.at("gentleness").get<double>(), .75 + traits.at("curiosity").get<double>()};
    for (size_t i = 0; i < 3; ++i) inclinations_[i] = base_[i] * state_.at("balance").at(i).get<double>();
}
double Development::fit(const std::string& family) const {
    const auto found = std::find(families.begin(), families.end(), family);
    require(found != families.end(), "Unknown activity family");
    return inclinations_[std::distance(families.begin(), found)] / std::accumulate(inclinations_.begin(), inclinations_.end(), 0.);
}
Json Development::weights() const {
    Json result = Json::object();
    for (const auto& family : families) {
        const auto& entry = state_.at("activities").at(family);
        result[family] = 1 + .3 * (entry.at("fit").get<double>() - .5) * std::min(1., entry.at("evidence").get<double>() / 5);
    }
    return result;
}
Json Development::selectionWeights() const {
    auto result = weights();
    for (const auto& family : families) result[family] = result.at(family).get<double>() * clamp(3 * fit(family), .8, 1.2);
    return result;
}
Json Development::durations() const {
    Json result = Json::object();
    for (const auto& gesture : gentle) {
        const auto& entry = state_.at("social").at(gesture);
        result[gesture] = entry.at("evidence").get<int>() >= 5 ? entry.at("duration").get<double>() : 3.5;
    }
    return result;
}
bool Development::update(const std::string& id, const std::string& domain, const std::string& behavior, double target, const std::string& eligibility) {
    if (!enabled || id.empty() || id.size() > 160 || std::find(state_["seen"].begin(), state_["seen"].end(), Json(id)) != state_["seen"].end()) return false;
    auto& entry = state_[domain == "activity" ? "activities" : "social"][behavior];
    const auto* key = domain == "activity" ? "fit" : "duration";
    const double before = entry.at(key).get<double>();
    entry[key] = before + .04 * (target - before);
    entry["evidence"] = std::min(1000000, entry.at("evidence").get<int>() + 1);
    state_["seen"].push_back(id); bound(state_["seen"], 64);
    state_["updates"].push_back({{"id", id}, {"domain", domain}, {"behavior", behavior}, {"before", before},
        {"after", entry[key]}, {"target", target}, {"eligibility", eligibility}});
    bound(state_["updates"], 16);
    return true;
}
bool Development::bout(const Json& e) {
    try {
        if ((e.value("simulated", false) && !isolated_) || !contains(families, e.value("family", std::string())) ||
            e.value("accepted_actions", 0) < 1 || e.value("ending", std::string()) != "natural" || !number(e.at("fit"), 0, 1)) return false;
        const auto family = e.at("family").get<std::string>();
        const bool changed = update(e.value("id", std::string()), "activity", family, std::min(1., e.at("fit").get<double>() * 1.5),
            "Natural bout with native-acknowledged action; target is initial inclination fit");
        if (changed) for (size_t i = 0; i < 3; ++i) {
            inclinations_[i] = clamp(inclinations_[i] * (families[i] == family ? .72 : 1.08), .5, 2.);
            state_["balance"][i] = inclinations_[i] / base_[i];
        }
        return changed;
    } catch (const std::exception&) { return false; }
}
bool Development::touch(const Json& e, Origin origin) {
    try {
        if (origin != Origin::Physical || (e.value("simulated", false) && !isolated_) || !contains(gentle, e.value("event", std::string())) || !number(e.at("duration"), .7, 3600)) return false;
        return update(e.value("event_id", std::string()), "social", e.at("event").get<std::string>(),
            2.8 + 1.4 * std::min(1., e.at("duration").get<double>() / 6), "Completed physical gentle gesture, rate-limited by character");
    } catch (const std::exception&) { return false; }
}
Json Development::inspect() const {
    Json inclinations = Json::object();
    for (size_t i = 0; i < 3; ++i) inclinations[families[i]] = inclinations_[i];
    return {{"state", state_}, {"enabled", enabled}, {"isolated", isolated_}, {"habit_multipliers", weights()},
        {"selection_multipliers", selectionWeights()}, {"inclinations", inclinations}, {"response_seconds", durations()}, {"rate", .04}, {"minimum_evidence", 5}};
}

Character::Character(Json profile, Json state, double now, bool quietHours, Random random)
    : profile_(validateProfile(std::move(profile))), state_(validateState(std::move(state))),
      development_(state_["development"], profile_["traits"]), random_(std::move(random)), lastDecision_(state_["last_decision"]) {
    nextCue_ = now + interval(false);
    advance(now);
    nextCue_ = now + interval(mood(now, quietHours) == "resting");
}
double Character::interval(bool resting) {
    const auto prefix = resting ? "resting" : "awake";
    const auto& timing = profile_["timing"];
    const double low = timing.at(std::string(prefix) + "_peek_min_seconds").get<double>();
    const double high = timing.at(std::string(prefix) + "_peek_max_seconds").get<double>();
    return (low + (high - low) * random_()) * (1.25 - .5 * profile_["traits"]["curiosity"].get<double>()) * (1 + .2 * profile_["traits"]["gentleness"].get<double>());
}
double Character::quietSeconds(double now) const {
    const double contact = state_.at("last_contact").get<double>();
    return std::max(0., now - (contact ? contact : state_.at("created_at").get<double>()));
}
double Character::familiarity() const { return 1 - std::exp(-state_.at("meaningful_seconds").get<double>() / profile_["learning"]["familiarity_seconds_scale"].get<double>()); }
void Character::advance(double now) {
    require(std::isfinite(now) && now >= 0, "Invalid character time");
    const double dt = clamp(now - state_["saved_at"].get<double>(), 0, 7 * 86400);
    const bool resting = quietSeconds(now) >= profile_["timing"]["settle_after_seconds"].get<double>();
    const std::array<std::tuple<const char*, double, double>, 3> targets = {{
        {"comfort", .66 + .08 * familiarity(), 240}, {"interest", .45, 100}, {"energy", resting ? .9 : .72, 600}}};
    for (const auto& [key, target, tau] : targets)
        state_[key] = target + (state_[key].get<double>() - target) * std::exp(-dt / tau);
    state_["saved_at"] = std::max(now, state_["saved_at"].get<double>());
    if (!welcome_.is_null() && now > welcome_["until"].get<double>()) welcome_ = nullptr;
}
Json Character::preferences() const {
    const auto& evidence = state_.at("preferences");
    double total = 0;
    for (const auto& value : evidence) total += value.get<double>();
    Json weights = Json::object(); std::string best; double highest = -1;
    for (auto it = evidence.begin(); it != evidence.end(); ++it) {
        const double weight = it.value().get<double>() / total; weights[it.key()] = weight;
        if (weight > highest) { highest = weight; best = it.key(); }
    }
    const double confidence = std::min(1., (total - 9) / 20);
    return {{"weights", weights}, {"confidence", confidence}, {"favorite", confidence >= .12 && highest > .4 ? best : "still_learning"}};
}
std::string Character::mood(double now, bool quietHours) const {
    if (touching_) return "engaged";
    if (quietSeconds(now) >= profile_["timing"]["settle_after_seconds"].get<double>() || (quietHours && quietSeconds(now) > 30)) return "resting";
    if (state_["comfort"].get<double>() > .72) return "content";
    if (state_["interest"].get<double>() > .6) return "curious";
    return "peaceful";
}
std::string Character::baseline(double now, bool quietHours) const {
    return mood(now, quietHours) == "resting" ? "sleepy" : state_["comfort"].get<double>() > .72 - .09 * familiarity() ? "content" : "neutral";
}
void Character::note(double now, const std::string& kind, const std::string& reason, Json facts) {
    facts["at"] = now; facts["kind"] = kind; facts["reason"] = reason;
    notes_.push_back(std::move(facts)); bound(notes_, 64);
}
bool Character::interaction(const Json& event, double now, Origin origin) {
    if (origin != Origin::Physical || !event.is_object() || (event.contains("event") && !event["event"].is_string())) return false;
    const auto kind = event.value("event", std::string());
    if (kind != "contact" && !contains(gestures, kind)) return false;
    for (const auto* key : {"duration", "x", "y", "travel"}) if (!number(event.value(key, Json(0)), -1e308, 1e308)) return false;
    advance(now);
    const double previous = state_["last_interaction"].get<double>(), gap = previous ? std::max(0., now - previous) : 0;
    state_["last_contact"] = now; dirty = true;
    if (kind == "contact") {
        touching_ = true; state_["interest"] = std::max(.58, state_["interest"].get<double>());
        if (!previous || gap >= profile_["timing"]["return_after_seconds"].get<double>())
            welcome_ = {{"not_before", now + 3}, {"until", now + 22}, {"reason", !previous ? "First encounter." : "Touch returned after a quiet interval."}};
        return true;
    }
    touching_ = false;
    const double duration = clamp(event.value("duration", 0.), 0, 3600);
    if (duration < .035) return true;
    if (!previous || gap >= profile_["timing"]["encounter_gap_seconds"].get<double>()) {
        state_["encounters"] = state_["encounters"].get<int64_t>() + 1; state_["last_encounter"] = now;
    }
    state_["last_interaction"] = now; state_["counts"][kind] = state_["counts"][kind].get<int64_t>() + 1;
    for (size_t i = 0; i < 2; ++i) {
        const double position = event.value(i == 0 ? "x" : "y", 0.);
        const double center = i == 0 ? 240 : 160;
        state_["last_region"][i] = .75 * state_["last_region"][i].get<double>() + .25 * clamp((position - center) / center, -1, 1);
    }
    state_["recent"].push_back({{"at", now}, {"gesture", kind}, {"seconds", rounded(duration, 3)}, {"source", "local_touch"}}); bound(state_["recent"], 24);
    const double elapsed = now - state_["last_learn"].get<double>();
    const bool paired = kind == "double_tap" && state_["last_learning_gesture"] == "tap" && elapsed >= 0 && elapsed <= .6;
    if (elapsed >= profile_["learning"]["minimum_interval_seconds"].get<double>() || paired) {
        if (!paired) { state_["last_learn"] = now; state_["meaningful_seconds"] = state_["meaningful_seconds"].get<double>() + std::min(4., duration + .3); }
        development_.touch(event, origin);
        state_["last_learning_gesture"] = kind;
        state_["interest"] = clamp(state_["interest"].get<double>() + (kind == "tap" || kind == "double_tap" ? .12 : .04));
        if (kind == "stroke" || kind == "hold") {
            const double quality = clamp(duration / 2, .2, 1);
            state_["preferences"][kind] = state_["preferences"][kind].get<double>() + quality;
            state_["comfort"] = clamp(state_["comfort"].get<double>() + .07 * quality);
        } else if (kind == "double_tap") {
            state_["preferences"]["play"] = state_["preferences"]["play"].get<double>() + .5;
            state_["energy"] = clamp(state_["energy"].get<double>() - .015);
        }
        double evidence = -9;
        for (const auto& value : state_["preferences"]) evidence += value.get<double>();
        if (evidence > 30) for (auto& value : state_["preferences"]) value = 3 + (value.get<double>() - 3) * 30 / evidence;
    }
    if (!welcome_.is_null()) welcome_["not_before"] = now + 3.1;
    nextCue_ = now + interval(false);
    note(now, "interaction", "A completed local touch gesture.", {{"gesture", kind}, {"seconds", rounded(duration, 3)}});
    return true;
}
void Character::cancelTouch() { touching_ = false; welcome_ = nullptr; }
void Character::rememberAttention(const Json& value) { state_["attention"]=validateAttention(value);dirty=true; }
Json Character::intent(double now, bool quietHours) {
    advance(now);
    if (touching_ || now < state_["quiet_until"].get<double>() || now - lastAttempt_ < 1) return nullptr;
    if (!welcome_.is_null() && now >= welcome_["not_before"].get<double>()) {
        lastAttempt_ = now; return {{"kind", "welcome"}, {"command", "offer greeting"}, {"reason", welcome_["reason"]}};
    }
    if (now < nextCue_ || quietHours || quietSeconds(now) < 12) return nullptr;
    lastAttempt_ = now;
    const bool resting = mood(now, quietHours) == "resting";
    const auto favorite = preferences()["favorite"].get<std::string>();
    const bool playful = !resting && favorite == "play" && state_["energy"].get<double>() > .5 && random_() < .25 + .6 * profile_["traits"]["playfulness"].get<double>();
    const bool savor = !resting && (favorite == "stroke" || favorite == "hold") && state_["comfort"].get<double>() > .68;
    const auto name = playful ? "playful" : savor ? "content" : "curious";
    const double duration = resting ? 1.3 : 1.7 + .5 * profile_["traits"]["gentleness"].get<double>();
    const double amplitude = .22 + .2 * (1 - profile_["traits"]["gentleness"].get<double>());
    const auto id = state_["id"].get<std::string>();
    const bool odd = std::stoi(id.substr(id.size() - 1), nullptr, 16) % 2;
    const double habit = odd ? -amplitude : amplitude;
    const double x = random_() < .55 && !state_["recent"].empty() ? clamp(state_["last_region"][0].get<double>(), -.65, .65) : habit;
    const double y = resting ? -.12 : -.2;
    std::ostringstream command;
    command << "offer " << name << ' ' << duration << ' ' << std::fixed << std::setprecision(3) << x << ' ' << std::defaultfloat << y;
    return {{"kind", resting ? "resting_peek" : playful ? "playful_invitation" : savor ? "savor" : "curious_peek"}, {"command", command.str()},
        {"reason", resting ? "A brief, quiet look around while resting." : playful ? "A short invitation shaped by a learned preference for playful touches." :
                   savor ? "Settling into a gentler expression associated with familiar touch patterns." : "Curiosity after a quiet spell; no response is required."}};
}
void Character::accepted(const Json& intent, double now, bool quietHours) {
    state_["initiatives"] = state_["initiatives"].get<int64_t>() + 1; state_["last_initiative"] = now;
    lastDecision_ = {{"kind", intent.at("kind")}, {"reason", intent.at("reason")}}; state_["last_decision"] = lastDecision_;
    if (intent.at("kind") == "welcome") welcome_ = nullptr;
    nextCue_ = now + interval(mood(now, quietHours) == "resting");
    note(now, "initiative", intent.at("reason").get<std::string>(), {{"action", intent.at("kind")}}); dirty = true;
}
Json Character::context(double now, bool quietHours) {
    advance(now); Json affect = Json::object();
    for (const auto* key : {"comfort", "energy", "interest"}) affect[key] = rounded(state_[key].get<double>(), 4);
    Json recent = state_["recent"]; bound(recent, 8);
    return {{"name", profile_["name"]}, {"identity", state_["id"]}, {"temperament", profile_["description"]}, {"traits", profile_["traits"]},
        {"mood", mood(now, quietHours)}, {"baseline", baseline(now, quietHours)}, {"affect", affect}, {"familiarity", rounded(familiarity(), 4)},
        {"encounters", state_["encounters"]}, {"preferences", preferences()}, {"quiet_seconds", rounded(quietSeconds(now), 1)}, {"quiet_hours", quietHours},
        {"quiet_until", state_["quiet_until"]}, {"touching", touching_}, {"counts", state_["counts"]}, {"recent_memories", recent},
        {"initiatives", state_["initiatives"]}, {"last_decision", lastDecision_}, {"next_possible_initiative_in", std::max(0., rounded(nextCue_ - now, 1))},
        {"memory_scope", "Local touch patterns; no person recognition, microphone, camera, or conversation memory."}};
}
}
