#include "purr.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <stdexcept>

namespace pip {
namespace {
double smooth(double x) { x = std::clamp(x, 0., 1.); return x*x*(3-2*x); }
double n(const Json& p, const char* key) { return p.at(key).get<double>(); }
constexpr double pi = 3.14159265358979323846;
}
Json Purr::validate(const Json& input) {
    if (!input.is_object()) throw std::invalid_argument("Expected purr profile");
    Json p = {{"version",2},{"rate_hz",24.5},{"peak_ms",9},{"breath_ms",3700},
              {"depth",1},{"pauses",true},{"pause_ms",120},{"variation",.05}};
    if (input.contains("version") && input["version"] == 1) {
        p["version"] = 1; p["rate_hz"] = 25; p["breath_ms"] = 4000; p["depth"] = .67;
    }
    const Json bounds = {{"rate_hz",{10,30}},{"peak_ms",{3,15}},{"breath_ms",{2000,6000}},
                         {"depth",{0,1}},{"pause_ms",{80,200}},{"variation",{0,.1}}};
    for (auto it = input.begin(); it != input.end(); ++it) {
        if (!p.contains(it.key())) throw std::invalid_argument("Unknown purr setting: " + it.key());
        const auto& v = it.value();
        if (it.key() == "version") {
            if (!v.is_number() || (v != 1 && v != 2)) throw std::invalid_argument("Unsupported purr profile");
        } else if (it.key() == "pauses") {
            if (!v.is_boolean()) throw std::invalid_argument("Invalid pauses");
        } else if (!v.is_number() || !std::isfinite(v.get<double>()) || v < bounds.at(it.key())[0] || v > bounds.at(it.key())[1]) {
            throw std::invalid_argument("Invalid " + it.key());
        }
        p[it.key()] = v;
    }
    return p;
}
Purr::Purr(const Json& profile, double now, bool lab, uint32_t seed)
    : target_(validate(profile)), from_(target_), effective_(target_), blendAt_(now), last_(now),
      started_(now), deadline_(now+(lab?20000:10000)), lab_(lab), rng_(seed),
      lease_(lab?std::numeric_limits<double>::infinity():now+260), lastContact_(now), attackAt_(now) { cycle(); }
double Purr::random() { rng_ = rng_*1664525u+1013904223u; return rng_/4294967296.; }
void Purr::cycle() {
    pauses_ = target_.at("pauses").get<bool>(); pauseMs_ = n(target_,"pause_ms"); variation_ = n(target_,"variation");
    previousPeak_ = peakScale_ == 0 ? 1 : peakScale_;
    peakScale_ = 1+(random()*2-1)*variation_; durationScale_ = 1+(random()*2-1)*variation_;
    pause_ = pauses_ && cycleIndex_ == nextPause_;
    if (pause_) nextPause_ += 2+static_cast<int>(std::floor(random()*2));
}
Json Purr::effective(double now) const {
    Json p = target_; const double t = smooth((now-blendAt_)/250);
    for (const char* key : {"rate_hz","peak_ms","breath_ms","depth"}) p[key] = n(from_,key)+(n(target_,key)-n(from_,key))*t;
    return p;
}
double Purr::attack(double now) const { return attackFrom_+(1-attackFrom_)*smooth((now-attackAt_)/150); }
double Purr::engagement(double now) {
    if (!releaseAt_ && now >= lease_) { releaseAt_ = lease_; releaseFrom_ = attack(lease_); }
    return releaseAt_ ? releaseFrom_*(1-smooth((now-*releaseAt_)/180)) : attack(now);
}
void Purr::integrate(double now) {
    if (now < last_) throw std::invalid_argument("Purr clock moved backwards");
    const double finish = std::min(now,deadline_); double at = last_;
    while (at < finish) {
        double end = std::min(finish,at+10), dt = end-at;
        const Json a = effective(at), b = effective(end);
        const double before = rate(a,breathPhase_,at);
        breathPhase_ += dt*2/((n(a,"breath_ms")+n(b,"breath_ms"))*durationScale_);
        while (breathPhase_ >= 1-1e-10) { breathPhase_ = std::max(0.,breathPhase_-1); cycleIndex_++; cycle(); }
        pulsePhase_ += dt*(before+rate(b,breathPhase_,end))/2000; at = end;
    }
    last_ = now; effective_ = effective(now);
}
void Purr::release(double now) {
    integrate(now); const double value = engagement(now); contact_ = false; held_ = false;
    if (reason_ == "limit") rearm_ = true;
    if (!releaseAt_) { releaseAt_ = now; releaseFrom_ = value; }
}
bool Purr::sustain(double now) {
    if ((reason_ == "limit" || now >= deadline_) && contact_ && !rearm_) { stop("limit"); return false; }
    if (ended_ || now-lastContact_ >= 1000 || now >= deadline_) {
        if (ended_ && reason_ != "limit") return false;
        const double tail = maskUntil_; *this = Purr(target_,now,lab_,rng_); maskUntil_ = std::max(tail,maskUntil_);
    } else {
        integrate(now); const double value = engagement(now);
        if (releaseAt_) { attackAt_ = now; attackFrom_ = value; releaseAt_.reset(); }
    }
    contact_ = held_ = true; rearm_ = false; lastContact_ = now;
    lease_ = lab_ ? std::numeric_limits<double>::infinity() : now+260; return true;
}
bool Purr::renew(double now, double contactAt) {
    if (!std::isfinite(contactAt) || contactAt > now || now-contactAt > 260) return false;
    if (!sustain(now)) return false;
    lastContact_ = contactAt; lease_ = lab_ ? std::numeric_limits<double>::infinity() : contactAt+260;
    return true;
}
void Purr::update(const Json& patch, double now) {
    if (!patch.is_object()) throw std::invalid_argument("Expected purr patch");
    Json p = target_; for (auto it = patch.begin(); it != patch.end(); ++it) p[it.key()] = it.value();
    p = validate(p); integrate(now); from_ = effective_; target_ = p; blendAt_ = now;
}
double Purr::shape(double phase, const Json& p) const {
    const double depth = n(p,"depth"), fraction = pause_ && depth > 0 ? std::min(.2,pauseMs_/(n(p,"breath_ms")*durationScale_)) : 0;
    const double active = 1-fraction, x = std::min(1.,phase/active);
    const double wave = x < .4 ? .5-.5*std::cos(pi*x/.4) : .5+.5*std::cos(pi*(x-.4)/.6);
    double value = 1-depth+depth*wave;
    if (fraction && phase >= active) { const double q = (phase-active)/fraction; value = (1-depth)*(q<1./3?1-smooth(q*3):q<2./3?0:smooth((q-2./3)*3)); }
    return std::max(0.,value);
}
double Purr::pauseGain(double phase, const Json& p) const {
    if (!pause_ || n(p,"depth") == 0) return 1;
    const double fraction = std::min(.2,pauseMs_/(n(p,"breath_ms")*durationScale_)), q = (phase-(1-fraction))/fraction;
    return q<0?1:q<1./3?1-smooth(q*3):q<2./3?0:smooth((q-2./3)*3);
}
double Purr::rate(const Json& p, double phase, double now) {
    if (p.at("version") == 1) return n(p,"rate_hz");
    const double factor = previousPeak_+(peakScale_-previousPeak_)*smooth(phase/.1);
    const double peak = std::clamp(n(p,"rate_hz")*factor,5.,30.);
    return (5+(peak-5)*shape(phase,p))*pauseGain(phase,p)*engagement(now);
}
double Purr::width(double now) {
    if (effective_.at("version") == 2) return engagement(now)>0 && pauseGain(breathPhase_,effective_)>0 ? n(effective_,"peak_ms") : 0;
    const double factor = previousPeak_+(peakScale_-previousPeak_)*smooth(breathPhase_/.1);
    return std::clamp(n(effective_,"peak_ms")*factor*shape(breathPhase_,effective_)*engagement(now),0.,15.);
}
Json Purr::stop(const std::string& reason) { ended_ = true; held_ = false; reason_ = reason; return Json::array({{{"operation","stop"}}}); }
Json Purr::advance(double now, bool allowed) {
    if (ended_) return Json::array();
    if (!allowed) return stop("unavailable");
    if (now >= deadline_) return stop("limit");
    integrate(now); Json actions = Json::array();
    if (pulseEnd_ && now >= pulseEnd_) { actions.push_back({{"operation","stop"}}); pulseEnd_ = 0; }
    if (pulsePhase_ < 1) return actions;
    if (effective_.at("version") == 2 && engagement(now) == 0) { quiet_++; return actions; }
    const double slots = std::floor(pulsePhase_); pulsePhase_ -= slots; skipped_ += static_cast<int>(slots)-1;
    const double duration = std::min(std::floor(width(now)+.5),std::floor(deadline_-now));
    if (duration < 1) { quiet_++; return actions; }
    if (pulseEnd_) actions.push_back({{"operation","stop"}});
    pulseEnd_ = now+duration; maskUntil_ = std::max(maskUntil_,pulseEnd_+120);
    if (lastPulse_) { intervals_.push_back(now-*lastPulse_); if (intervals_.size()>200) intervals_.erase(intervals_.begin()); }
    lastPulse_ = now; pulses_++; actions.push_back({{"operation","start"},{"duration_ms",duration}}); return actions;
}
Json Purr::stats(double now) {
    const double value = ended_ ? 0 : engagement(now), sum = std::accumulate(intervals_.begin(),intervals_.end(),0.);
    const double w = ended_?0:width(now), hz = ended_?0:rate(effective_,breathPhase_,now);
    const std::string phase = ended_?reason_:value==0?"quiet":releaseAt_?"fading":pause_ && n(effective_,"depth")>0 && breathPhase_>1-pauseMs_/(n(effective_,"breath_ms")*durationScale_)?"pause":breathPhase_<.4?"rising":"falling";
    return {{"engaged",value>0&&!ended_},{"holding",held_&&!ended_},{"masked",now<maskUntil_},
        {"remaining_bound_ms",std::max(0.,pulseEnd_-now)},{"mask_remaining_ms",std::max(0.,maskUntil_-now)},
        {"phase",phase},{"breath_phase",breathPhase_},{"cycle",cycleIndex_},{"pause_cycle",pause_},
        {"requested_ms",w},{"gap_ms",hz>0?Json(1000/hz-w):Json(nullptr)},{"rate_hz",hz},
        {"peak_rate_hz",effective_["rate_hz"]},{"modulation",effective_["version"]==1?"pulse-width":"cadence"},
        {"pulses",pulses_},{"skipped_slots",skipped_},{"quiet_slots",quiet_},
        {"command_hz",sum?1000*intervals_.size()/sum:0},{"elapsed_ms",now-started_},{"profile",target_}};
}
}
