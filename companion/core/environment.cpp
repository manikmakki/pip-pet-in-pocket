#include "environment.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace pip {
namespace {
double number(const Json& value, double low, double high) {
    if (!value.is_number() || !std::isfinite(value.get<double>()) || value<low || value>high)
        throw std::invalid_argument("Invalid environmental measurement");
    return value.get<double>();
}
double n(const Json& value, const char* key) { return value.at(key).get<double>(); }
double rounded(double value, int places) {
    char buffer[80]; const auto result=std::to_chars(buffer,buffer+sizeof buffer,value,std::chars_format::fixed,places);
    if (result.ec!=std::errc()) throw std::runtime_error("Environmental rounding unavailable");
    return std::stod(std::string(buffer,result.ptr));
}
void bound(Json& array, size_t maximum) { while (array.size()>maximum) array.erase(array.begin()); }
double median(std::vector<double> values) {
    std::sort(values.begin(),values.end()); const auto size=values.size();
    return size%2?values[size/2]:(values[size/2-1]+values[size/2])/2;
}
}
Json environmentPolicy(const Json& input) {
    Json result={{"version",1},{"history_seconds",300},{"sample_seconds",1},{"calibration_seconds",30},{"revalidation_seconds",10},
        {"light_change",.22},{"light_persistence_seconds",8},{"light_rearm_stable_seconds",30},{"light_reference_seconds",30},
        {"motion_peak_g",.22},{"motion_jolt_g",.9},{"motion_orientation_delta",.25},{"motion_persistence_seconds",1},
        {"motion_evidence_gap_seconds",.6},{"motion_settle_seconds",20},{"motion_still_g",.08}};
    const Json ranges={{"history_seconds",{60,900}},{"sample_seconds",{.5,2}},{"calibration_seconds",{10,120}},{"revalidation_seconds",{5,60}},
        {"light_change",{.1,.6}},{"light_persistence_seconds",{3,30}},{"light_rearm_stable_seconds",{10,120}},{"light_reference_seconds",{10,120}},
        {"motion_peak_g",{.12,.8}},{"motion_jolt_g",{.7,3}},{"motion_orientation_delta",{.15,.7}},{"motion_persistence_seconds",{.6,4}},
        {"motion_evidence_gap_seconds",{.3,1}},{"motion_settle_seconds",{10,60}},{"motion_still_g",{.04,.15}}};
    if (!input.is_null()) {
        if (!input.is_object() || !input.contains("version") || input["version"]!=1) throw std::invalid_argument("Invalid environmental policy");
        for (auto it=input.begin();it!=input.end();++it) {
            if (!result.contains(it.key())) throw std::invalid_argument("Invalid environmental policy");
            if (it.key()!="version") result[it.key()]=number(it.value(),ranges.at(it.key())[0],ranges.at(it.key())[1]);
        }
    }
    if (result["motion_still_g"]>=result["motion_peak_g"] || result["motion_jolt_g"]<=result["motion_peak_g"])
        throw std::invalid_argument("Invalid motion hysteresis");
    return result;
}
EnvironmentalBaseline::EnvironmentalBaseline(const Json& saved, const Json& policy) : policy_(environmentPolicy(policy)) {
    if (saved.is_object()) { center=number(saved.value("center",Json()),-4,4); noise=number(saved.value("noise",Json()),0,4); restored_=true; }
}
void EnvironmentalBaseline::interrupt() { if (!ready) { stableSince_.reset(); samples_.clear(); } }
void EnvironmentalBaseline::add(double value, double now, bool stable) {
    if (!started_) started_=now;
    while (!samples_.empty() && now-samples_.front().first>n(policy_,"history_seconds")) samples_.pop_front();
    if (!stable) { interrupt(); return; }
    if (!stableSince_) stableSince_=now;
    samples_.emplace_back(now,value); while (samples_.size()>1802) samples_.pop_front(); lastSample_=now;
    std::vector<double> values; for (const auto& sample:samples_) values.push_back(sample.second);
    const double middle=median(values); for (auto& v:values) v=std::abs(v-middle);
    const double deviation=median(values)*1.4826, required=n(policy_,restored_?"revalidation_seconds":"calibration_seconds");
    if (!ready) {
        if (!center) center=middle;
        if (now-*stableSince_>=required && samples_.size()>=static_cast<size_t>(std::max(3,int(required/3)))) { center=middle;noise=deviation;ready=true; }
    } else { center=middle;noise=deviation; }
}
void EnvironmentalBaseline::revalidate() { ready=false;started_.reset();stableSince_.reset();samples_.clear();restored_=center.has_value(); }
void EnvironmentalBaseline::reference(double value, double now) { center=value;samples_.clear();samples_.emplace_back(now,value);stableSince_=now;lastSample_=now; }
Json EnvironmentalBaseline::saved() const { return center?Json{{"center",*center},{"noise",noise}}:Json(); }
Json EnvironmentalBaseline::status() const {
    return {{"center",center?Json(*center):Json()},{"noise",rounded(noise,5)},{"ready",ready},{"revalidated",restored_&&ready},
        {"window_seconds",policy_["history_seconds"]},{"stable_samples",samples_.size()},
        {"stable_span_seconds",!stableSince_||!lastSample_?0:rounded(*lastSample_-*stableSince_,2)}};
}
Environment::Environment(const Json& restored, const Json& policy, std::string lightSource, std::string motionSource)
    : policy_(environmentPolicy(policy)),lightSource_(std::move(lightSource)),motionSource_(std::move(motionSource)) {
    auto valid=[](const std::string& s){return !s.empty()&&s.size()<=64&&std::all_of(s.begin(),s.end(),[](unsigned char c){return c>=32;});};
    if (!valid(lightSource_) || !valid(motionSource_) || lightSource_==motionSource_) throw std::invalid_argument("Invalid environmental source binding");
    if (!restored.is_null()) {
        if (!restored.is_object() || restored.value("version",Json())!=1) throw std::invalid_argument("Invalid calibration version");
        counter_=static_cast<uint64_t>(number(restored.value("counter",Json(0)),0,1e9));
        const auto baselines=restored.value("baselines",Json::object());
        if (!baselines.is_object()) throw std::invalid_argument("Invalid calibration baselines");
        for (auto it=baselines.begin();it!=baselines.end();++it) {
            if ((it.key()!="light" && it.key()!="motion" && it.key()!="tilt_x" && it.key()!="tilt_y") || !it.value().is_object())
                throw std::invalid_argument("Invalid calibration baseline");
            stats_.emplace(it.key(),EnvironmentalBaseline(it.value(),policy_));
        }
    }
}
EnvironmentalBaseline& Environment::stat(const std::string& key) { return stats_.try_emplace(key,Json(),policy_).first->second; }
void Environment::note(double now, const std::string& kind, Json fields) {
    Json entry={{"at",now},{"kind",kind}}; entry.update(fields);trace_.push_back(entry);bound(trace_,96);
}
void Environment::controls(double now, bool foreground, bool blocked, bool quiet) {
    now_=now;foreground_=foreground;blocked_=blocked;quiet_=quiet;
    if (blocked_||quiet_||!foreground_) {
        for (auto& e:episodes_) if (!e["acknowledged"].get<bool>()) { e["acknowledged"]=true;e["delivery"]="suppressed"; }
        reactions_.clear();
    }
}
void Environment::power(const Json& online, double now) {
    if (!online.is_null()&&!online.is_boolean()) throw std::invalid_argument("Invalid external power state");
    if (online!=power_) powerChanged_=now;
    power_=online;
}
EnvironmentalBaseline& Environment::learn(const std::string& key, double value, double now, bool stable) {
    auto& s=stat(key);if (!stable) { s.interrupt();return s; }
    const auto found=lastLearn_.find(key);
    if (now-(found==lastLearn_.end()?-1e9:found->second)>=n(policy_,"sample_seconds")) { s.add(value,now);lastLearn_[key]=now; }
    return s;
}
void Environment::episode(const std::string& kind, double now, const Json& facts, const std::string& expression,
                          const std::vector<std::string>& phrases, bool speechEligible) {
    ++counter_;Json recent=nullptr;
    for (auto it=episodes_.rbegin();it!=episodes_.rend();++it) if (now-n(*it,"at")<1) { recent=*it;break; }
    const auto id="environment-"+std::to_string(counter_);
    Json e={{"id",id},{"kind",kind},{"at",now},{"expires_at",now+8},{"facts",facts},{"confidence",.85},
        {"baseline_confidence","revalidated stable observations"},{"novelty","new situation"},{"speech_eligible",speechEligible},
        {"acknowledged",false},{"delivery",nullptr}};
    e["acknowledgment_group"]=recent.is_null()?Json(id):recent.value("acknowledgment_group",recent["id"]);
    if (kind=="pickup" || kind=="movement") { e["phase"]=kind=="pickup"?"pickup":"moving";movementEpisode_=id; }
    if (!speechEligible) { e["acknowledged"]=true;e["delivery"]="silent"; }
    else if (!recent.is_null()&&recent["acknowledged"].get<bool>()) { e["acknowledged"]=true;e["delivery"]="correlated"; }
    else if (blocked_||quiet_||!foreground_) { e["acknowledged"]=true;e["delivery"]="suppressed"; }
    episodes_[id]=e;bound(episodes_,8);note(now,"episode",{{"episode",e}});
    reactions_.push_back({{"episode_id",id},{"expression",expression},{"text",phrases.empty()||!speechEligible?Json():Json(phrases[(counter_-1)%phrases.size()])}});bound(reactions_,16);
}
void Environment::resetSource(const std::string& source, const std::string& kind, double now) {
    sources_.erase(source);
    if (kind=="motion") { motionActive_=false;motionStill_.reset();motionCandidate_=nullptr;lastPose_.reset(); }
    else { lightCandidate_.clear();lightLevel_.reset();lastLightAt_.reset();lightEpisode_.clear();lightLastChange_.reset(); }
    const auto keys=kind=="light"?std::vector<std::string>{"light"}:std::vector<std::string>{"motion","tilt_x","tilt_y"};
    for (const auto& key:keys) if (stats_.count(key)) stats_.at(key).revalidate();
    note(now,"unknown",{{"source",source}});
}
void Environment::observe(const Json& o, double now) {
    now_=now;const auto source=o.value("source",std::string()),kind=o.value("kind",std::string());
    if (!((source==lightSource_&&kind=="light") || (source==motionSource_&&kind=="motion"))) return;
    if (!o.contains("simulated") || !o["simulated"].is_boolean()) return;
    const double stamp=number(o.value("at",Json()),0,1e12), confidence=number(o.value("confidence",Json()),0,1);
    if (confidence<.5 || stamp>now+1 || now-stamp>5) return;
    const bool first=!sources_.contains(source);
    if (!first && stamp<=n(sources_[source],"at")) return;
    if (o.contains("connected") && o["connected"]==false) { resetSource(source,kind,now);return; }
    Json value;double x=0,y=0,strength=0,peak=0,jerk=0;bool own=false;
    if (kind=="light") value=number(o.at("value"),0,1);
    else {
        value=o.at("value");x=number(value.at("x"),-1,1);y=number(value.at("y"),-1,1);strength=number(value.at("strength"),0,1);
        const auto f=o.value("features",Json::object());
        peak=number(f.is_object()?f.value("peak",Json(strength)):Json(strength),0,4);
        jerk=number(f.is_object()?f.value("jerk",Json(0)):Json(0),0,100);own=f.is_object()&&f.value("self_haptic",Json())==true;
    }
    sources_[source]={{"at",stamp},{"kind",kind},{"delivery",o.value("delivery",std::string("periodic"))},{"value",value}};
    if (kind=="light") light(value.get<double>(),now,first);else motion(x,y,strength,peak,jerk,own,now,first);
}
bool Environment::handling() const { return motionActive_||!motionCandidate_.is_null(); }
void Environment::quietLight(double value, double now) { lightLevel_=value;lastLightAt_=now;lightCandidate_.clear();lightSince_.reset(); }
void Environment::light(double value, double now, bool first) {
    const bool ready=stat("light").ready,stable=!handling()&&lightCandidate_.empty();auto& s=learn("light",value,now,stable);
    if (first||!ready||!s.ready||handling()) { quietLight(value,now);return; }
    const double delta=std::max(n(policy_,"light_change"),6*s.noise);
    if (std::abs(value-*lightLevel_)>=delta) {
        const std::string direction=value<*lightLevel_?"darkened":"brightened";
        if (lightCandidate_!=direction) { lightCandidate_=direction;lightSince_=now; }
    } else if (!lightCandidate_.empty() && ((lightCandidate_=="darkened"&&value>*lightLevel_-delta*.65)||(lightCandidate_=="brightened"&&value<*lightLevel_+delta*.65))) {
        lightCandidate_.clear();lightSince_.reset();
    }
    if (lightCandidate_.empty()) { const double elapsed=lastLightAt_?std::clamp(now-*lastLightAt_,0.,5.):0;*lightLevel_+=(1-std::exp(-elapsed/n(policy_,"light_reference_seconds")))*(value-*lightLevel_); }
    lastLightAt_=now;matureLight(now);
}
void Environment::motion(double x, double y, double strength, double peak, double jerk, bool own, double now, bool first) {
    const double step=lastPose_?std::hypot(x-lastPose_->first,y-lastPose_->second):0;lastPose_=std::make_pair(x,y);
    if (!own&&(peak>.1||jerk>1.5||step>.04)) unstableUntil_=now+.8;
    const bool stable=!motionActive_&&motionCandidate_.is_null()&&!own&&now>=unstableUntil_;
    const bool ready=stat("motion").ready&&stat("tilt_x").ready&&stat("tilt_y").ready;
    auto& m=learn("motion",strength,now,stable);auto& tx=learn("tilt_x",x,now,stable);auto& ty=learn("tilt_y",y,now,stable);
    if (first||!ready||!m.ready||!tx.ready||!ty.ready) return;
    const double tilt=std::hypot(x-*tx.center,y-*ty.center), threshold=std::max(n(policy_,"motion_peak_g"),*m.center+6*m.noise);
    const bool dynamic=!own&&peak>=threshold,oriented=tilt>=std::max(n(policy_,"motion_orientation_delta"),6*std::max(tx.noise,ty.noise));
    const bool jolt=!own&&peak>=std::max(n(policy_,"motion_jolt_g"),threshold*2);
    if (motionActive_) {
        const bool still=(own||(peak<std::max(n(policy_,"motion_still_g"),*m.center+3*m.noise)&&jerk<1.2))&&step<.025;
        if (still) {
            if (!motionStill_) motionStill_=now;
            if (now-*motionStill_>=n(policy_,"motion_settle_seconds")) {
                motionActive_=false;motionStill_.reset();tx.reference(x,now);ty.reference(y,now);
                if (sources_.contains(lightSource_)) quietLight(n(sources_[lightSource_],"value"),now);
                if (episodes_.contains(movementEpisode_)) { auto& e=episodes_[movementEpisode_];e["phase"]="settled";e["updated_at"]=now;reactions_.push_back({{"episode_id",movementEpisode_},{"expression","content"},{"text",nullptr}});bound(reactions_,16); }
                note(now,"settled");
            }
        } else { motionStill_.reset();if (episodes_.contains(movementEpisode_)) { episodes_[movementEpisode_]["phase"]="carrying";episodes_[movementEpisode_]["updated_at"]=now; } }
        return;
    }
    if (!dynamic&&!oriented) { if (!motionCandidate_.is_null()&&now-n(motionCandidate_,"last")>n(policy_,"motion_evidence_gap_seconds")) motionCandidate_=nullptr;return; }
    if (motionCandidate_.is_null() || now-n(motionCandidate_,"last")>n(policy_,"motion_evidence_gap_seconds")) motionCandidate_={{"since",now},{"last",now},{"peak",peak},{"dynamic",dynamic}};
    else { motionCandidate_["last"]=now;motionCandidate_["peak"]=std::max(peak,n(motionCandidate_,"peak"));motionCandidate_["dynamic"]=motionCandidate_["dynamic"].get<bool>()||dynamic; }
    const auto candidate=motionCandidate_;
    if (!jolt&&now-n(candidate,"since")<n(policy_,"motion_persistence_seconds")) return;
    motionCandidate_=nullptr;motionActive_=true;motionStill_.reset();
    const bool departed=power_==false&&powerChanged_&&now-*powerChanged_<10,speak=candidate["dynamic"].get<bool>()||tilt>=.4;
    std::vector<std::string> phrases=candidate["dynamic"].get<bool>()?std::vector<std::string>{"Oh! We're moving.","Whee!"}:std::vector<std::string>{"Ooh, a new angle."};
    if (jolt) phrases={"Oh! That was a jolt."};
    episode(departed?"pickup":"movement",now,{{"peak_acceleration_g",rounded(n(candidate,"peak"),3)},
        {"orientation_change",rounded(tilt,3)},{"evidence_seconds",rounded(now-n(candidate,"since"),2)},{"external_power",power_}},
        candidate["dynamic"].get<bool>()?"surprised":"curious",phrases,speak);
    if (sources_.contains(lightSource_)) quietLight(n(sources_[lightSource_],"value"),now);
}
void Environment::matureLight(double now) {
    const auto found=stats_.find("light");
    if (!sources_.contains(lightSource_)||found==stats_.end()||!found->second.ready||lightCandidate_.empty()) return;
    const auto& s=found->second;
    if (handling()) { quietLight(n(sources_[lightSource_],"value"),now);return; }
    if (now-*lightSince_<n(policy_,"light_persistence_seconds")) return;
    const double value=n(sources_[lightSource_],"value");const std::string kind=lightCandidate_;quietLight(value,now);
    if (episodes_.contains(lightEpisode_)&&lightLastChange_&&now-*lightLastChange_<n(policy_,"light_rearm_stable_seconds")) {
        auto& e=episodes_[lightEpisode_];e["phase"]="fluctuating";e["updated_at"]=now;e["facts"]["light_level"]=rounded(value,3);
        lightLastChange_=now;note(now,"light_fluctuation",{{"episode_id",lightEpisode_}});return;
    }
    episode(kind,now,{{"light_level",rounded(value,3)},{"baseline",rounded(*s.center,3)},{"stable_seconds",policy_["light_persistence_seconds"]}},
        kind=="darkened"?"sleepy":"curious",kind=="darkened"?std::vector<std::string>{"Oh, it's darker in here.","The light changed."}:std::vector<std::string>{"Ooh, brighter!","There's more light now."});
    lightEpisode_="environment-"+std::to_string(counter_);lightLastChange_=now;
}
void Environment::tick(double now) {
    now_=now;std::vector<std::pair<std::string,std::string>> stale;
    for (auto it=sources_.begin();it!=sources_.end();++it) if (now-n(it.value(),"at")>5) stale.emplace_back(it.key(),it.value()["kind"].get<std::string>());
    for (const auto& source:stale) resetSource(source.first,source.second,now);
    if (!motionCandidate_.is_null()&&now-n(motionCandidate_,"last")>n(policy_,"motion_evidence_gap_seconds")) motionCandidate_=nullptr;
    matureLight(now);
    for (auto& e:episodes_) if (now>n(e,"expires_at")&&!e["acknowledged"].get<bool>()) { e["acknowledged"]=true;e["delivery"]="expired"; }
}
Json Environment::takeReactions() { Json result=reactions_;reactions_.clear();return result; }
bool Environment::claim(const std::string& id, double now, const std::string& delivery) {
    if (!episodes_.contains(id)) return false;
    auto& e=episodes_[id];
    if (e["acknowledged"].get<bool>()||!e.value("speech_eligible",true)||now>n(e,"expires_at")||blocked_||quiet_||!foreground_) return false;
    e["acknowledged"]=true;e["delivery"]=delivery;
    for (auto& related:episodes_) if (related["id"]!=id && related.value("acknowledgment_group",Json())==e.value("acknowledgment_group",Json())) { related["acknowledged"]=true;related["delivery"]="correlated"; }
    note(now,"acknowledged",{{"episode_id",id},{"delivery",delivery}});return true;
}
void Environment::delivered(const std::string& id, bool vocal) {
    if (episodes_.contains(id) && episodes_[id]["acknowledged"].get<bool>() && episodes_[id]["delivery"]=="local") episodes_[id]["delivery"]=vocal?"vocal":"silent";
}
Json Environment::context() const {
    Json baselines=Json::object(),episodes=Json::array();for (const auto& entry:stats_) baselines[entry.first]=entry.second.status();for (const auto& e:episodes_) episodes.push_back(e);
    return {{"baselines",baselines},{"episodes",episodes},{"external_power",power_},{"moving",motionActive_},{"handling_candidate",!motionCandidate_.is_null()},
        {"light_speech","quiet during handling; new settled changes require sustained evidence"},{"policy",policy_},{"foreground",foreground_},{"speech_blocked",blocked_||quiet_}};
}
Json Environment::persistent() const {
    Json baselines=Json::object();for (const auto& entry:stats_) { const auto value=entry.second.saved();if (!value.is_null()) baselines[entry.first]=value; }
    return {{"version",1},{"counter",counter_},{"baselines",baselines}};
}
}
