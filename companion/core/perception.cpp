#include "perception.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <optional>
#include <stdexcept>
#include <vector>

namespace pip {
namespace {
const Json defaults={
    {"light",{{"delta",.15},{"persist_seconds",.6},{"cooldown_seconds",5.},{"stale_seconds",20.},{"min_confidence",.5},{"habituation_seconds",60.}}},
    {"motion",{{"delta",.22},{"persist_seconds",.15},{"cooldown_seconds",1.},{"stale_seconds",5.},{"min_confidence",.5},{"habituation_seconds",20.}}},
    {"presence",{{"delta",1.},{"persist_seconds",.7},{"cooldown_seconds",2.},{"stale_seconds",10.},{"min_confidence",.6},{"habituation_seconds",60.}}}};
double number(const Json& v, std::optional<double> low = {}, std::optional<double> high = {}) {
    if (!v.is_number()) throw std::invalid_argument("expected a finite number");
    const double value=v.get<double>();
    if (!std::isfinite(value)||(low&&value<*low)||(high&&value>*high)) throw std::invalid_argument("number outside allowed range");
    return value;
}
double n(const Json& v,const char* key) { return v.at(key).get<double>(); }
Json value(const std::string& kind,const Json& v) {
    if (kind=="presence") { if (!v.is_boolean()) throw std::invalid_argument("presence value must be boolean");return v; }
    if (kind=="light") return number(v,0,1);
    if (!v.is_object()||v.size()!=3||!v.contains("x")||!v.contains("y")||!v.contains("strength")) throw std::invalid_argument("motion needs x, y and strength");
    return {{"x",number(v.at("x"),-1,1)},{"y",number(v.at("y"),-1,1)},{"strength",number(v.at("strength"),0,1)}};
}
double distance(const std::string& kind,const Json& a,const Json& b) {
    if (kind=="presence") return a!=b?1:0;
    if (kind=="light") return std::abs(a.get<double>()-b.get<double>());
    return std::max(std::min(1.,std::hypot(n(a,"x")-n(b,"x"),n(a,"y")-n(b,"y"))),std::abs(n(a,"strength")-n(b,"strength")));
}
double rounded(double v,int places) {
    char buffer[80];const auto result=std::to_chars(buffer,buffer+sizeof buffer,v,std::chars_format::fixed,places);
    if (result.ec!=std::errc()) throw std::runtime_error("Perception rounding unavailable");
    return std::stod(std::string(buffer,result.ptr));
}
std::vector<std::string> sortedKeys(const Json& object) {
    std::vector<std::string> result;for (auto it=object.begin();it!=object.end();++it) result.push_back(it.key());
    std::sort(result.begin(),result.end());return result;
}
}
bool Perception::sourceName(const Json& s) {
    if (!s.is_string()) return false;
    const auto& text=s.get_ref<const std::string&>();size_t points=0;
    for (unsigned char c:text) { if (c<32) return false;if ((c&0xc0)!=0x80) ++points; }
    return points>0&&points<=64;
}
Perception::Perception(const Json& config):config_(config.is_null()?Json::object():config) {
    if (!config_.is_object()||config_.size()>32) throw std::invalid_argument("configuration must map at most 32 sources");
    for (auto it=config_.begin();it!=config_.end();++it) {
        if (!sourceName(it.key())||!it.value().is_object()) throw std::invalid_argument("invalid source configuration");
        for (auto setting=it.value().begin();setting!=it.value().end();++setting) {
            if (!defaults["light"].contains(setting.key())) throw std::invalid_argument("unknown attention setting: "+setting.key());
            const double v=number(setting.value(),0,setting.key()=="min_confidence"?std::optional<double>(1):std::nullopt);
            if ((setting.key()=="delta"||setting.key()=="stale_seconds")&&v<=0) throw std::invalid_argument(setting.key()+" must be positive");
        }
    }
}
void Perception::note(const std::string& type,double now,const Json& source,Json fields) {
    Json entry={{"type",type},{"at",now}};if (!source.is_null()) entry["source"]=source;entry.update(fields);
    trace_.push_back(entry);while (trace_.size()>256) trace_.erase(trace_.begin());
}
Json Perception::settings(const std::string& source,const std::string& kind) const {
    Json result=defaults.at(kind);if (config_.contains(source)) result.update(config_.at(source));return result;
}
Json Perception::ingest(const Json& o,double now) {
    number(now);const auto source=o.is_object()?o.value("source",Json()):Json();auto events=tickSkipping(now,source);
    std::string key,kind;Json configured,reading;double at=0,confidence=0;bool simulated=false,connected=true;
    try {
        if (!o.is_object()||!sourceName(source)) throw std::invalid_argument("invalid observation/source");
        key=source.get<std::string>();
        const auto type=o.value("kind",Json());if (!type.is_string()||!defaults.contains(type.get<std::string>())) throw std::invalid_argument("unknown observation kind");
        kind=type.get<std::string>();configured=settings(key,kind);at=number(o.value("at",Json()));confidence=number(o.value("confidence",Json()),0,1);
        const auto sim=o.value("simulated",Json()),conn=o.value("connected",Json(true));
        if (!sim.is_boolean()||!conn.is_boolean()) throw std::invalid_argument("simulated/connected must be boolean");
        simulated=sim.get<bool>();connected=conn.get<bool>();reading=connected?value(kind,o.value("value",Json())):Json();
        if (at>now+1) throw std::invalid_argument("future observation");
        if (at<now-n(configured,"stale_seconds")) throw std::invalid_argument("old observation");
        if (sources_.contains(key)&&sources_[key]["kind"]!=kind) throw std::invalid_argument("source kind cannot change");
        if (sources_.contains(key)&&at<=n(sources_[key],"last_received_at")) throw std::invalid_argument("out-of-order observation");
        if (confidence<n(configured,"min_confidence")&&connected) throw std::invalid_argument("low confidence");
        if (!sources_.contains(key)&&sources_.size()>=32) throw std::invalid_argument("source capacity reached");
    } catch (const std::invalid_argument& e) { note("filter",now,sourceName(source)?source:Json(),{{"reason",e.what()}});return events; }
    note("observation",now,key,{{"kind",kind},{"observed_at",at},{"confidence",confidence},{"value",reading},{"simulated",simulated},{"connected",connected}});
    if (!sources_.contains(key)) sources_[key]={{"source",key},{"kind",kind},{"known",false},{"value",nullptr},{"at",at},{"confidence",0.},
        {"simulated",simulated},{"reference",nullptr},{"candidate",nullptr},{"last_event_at",nullptr},{"last_received_at",at},{"signatures",Json::object()}};
    else if (sources_[key]["known"].get<bool>()&&now-n(sources_[key],"at")>n(configured,"stale_seconds")) {
        note("disconnect",now,key,{{"reason","stale"}});events.push_back(unknown(sources_[key],now));
    }
    auto& s=sources_[key];s["last_received_at"]=at;
    if (!connected) {
        s["at"]=at;s["simulated"]=simulated;note("disconnect",now,key);
        if (s["known"].get<bool>()) events.push_back(unknown(s,now));
        return events;
    }
    const bool known=s["known"].get<bool>();s["known"]=true;s["value"]=reading;s["at"]=at;s["confidence"]=confidence;s["simulated"]=simulated;
    if (o.contains("features")&&o["features"].is_object()) s["self_haptic"]=o["features"].value("self_haptic",Json())==true;
    if (!known) {
        s["reference"]=reading;s["candidate"]=nullptr;s["signatures"]=Json::object();s["last_event_at"]=nullptr;
        note("baseline",now,key,{{"value",reading},{"simulated",simulated}});return events;
    }
    const double delta=kind=="presence"?1:n(configured,"delta"),change=distance(kind,s["reference"],reading);auto& candidate=s["candidate"];
    if (change<delta*.65) {
        if (!candidate.is_null()) note("filter",now,key,{{"reason","candidate returned to baseline"}});
        candidate=nullptr;
    } else if (change>=delta||!candidate.is_null()) {
        if (candidate.is_null()||distance(kind,candidate["anchor"],reading)>delta*.5) {
            candidate={{"since",now},{"anchor",reading},{"value",reading}};note("candidate",now,key,{{"value",reading}});
        } else candidate["value"]=reading;
    } else note("filter",now,key,{{"reason","below change threshold"}});
    const auto event=mature(s,now);if (!event.is_null()) events.push_back(event);return events;
}
Json Perception::unknown(Json& s,double now) {
    s["known"]=false;s["value"]=nullptr;s["confidence"]=0.;s["candidate"]=nullptr;s["reference"]=nullptr;
    Json e={{"type","source.unknown"},{"source",s["source"]},{"at",now},{"confidence",0.},{"value",nullptr},{"salience",.35},{"habituated",false},{"simulated",s["simulated"]}};
    note("event",now,s["source"],{{"event",e}});return e;
}
Json Perception::mature(Json& s,double now) {
    auto& c=s["candidate"];if (!s["known"].get<bool>()||c.is_null()) return nullptr;
    const auto configured=settings(s["source"],s["kind"]);
    if (now-n(c,"since")+1e-9<n(configured,"persist_seconds")) return nullptr;
    if (!s["last_event_at"].is_null()&&now-n(s,"last_event_at")+1e-9<n(configured,"cooldown_seconds")) return nullptr;
    const auto v=c["value"],before=s["reference"];const auto kind=s["kind"].get<std::string>();std::string type,signature;double salience=0;
    if (kind=="presence") { type=v.get<bool>()?"presence.arrived":"presence.left";signature=v.get<bool>()?"True":"False";salience=.8; }
    else if (kind=="light") { type="light.changed";signature=v.get<double>()>before.get<double>()?"brighter":"darker";salience=std::min(1.,.5*distance(kind,before,v)/n(configured,"delta")); }
    else {
        type="motion.changed";
        signature=std::to_string(static_cast<int>(std::nearbyint((n(v,"x")-n(before,"x"))*2)))+":"+
            std::to_string(static_cast<int>(std::nearbyint((n(v,"y")-n(before,"y"))*2)))+":"+
            std::to_string(static_cast<int>(std::nearbyint((n(v,"strength")-n(before,"strength"))*2)));
        salience=std::min(1.,.5*distance(kind,before,v)/n(configured,"delta"));
    }
    auto& history=s["signatures"];unsigned repeated=0;
    if (history.contains(signature)&&now-history[signature][0].get<double>()<n(configured,"habituation_seconds")) repeated=history[signature][1].get<unsigned>()+1;
    history[signature]={now,repeated};
    if (history.size()>16) {
        std::string oldest;double oldestAt=0;
        for (auto it=history.begin();it!=history.end();++it) if (oldest.empty()||it.value()[0].get<double>()<oldestAt||(it.value()[0].get<double>()==oldestAt&&it.key()<oldest)) { oldest=it.key();oldestAt=it.value()[0]; }
        history.erase(oldest);
    }
    if (repeated) { salience*=std::max(.15,1/(1+repeated*.9));note("habituation",now,s["source"],{{"signature",signature},{"repetitions",repeated},{"salience",salience}}); }
    Json e={{"type",type},{"source",s["source"]},{"at",now},{"confidence",s["confidence"]},{"value",v},
        {"salience",rounded(salience*n(s,"confidence"),6)},{"habituated",repeated!=0},{"simulated",s["simulated"]}};
    if (kind=="motion") e["direction"]={v["x"],v["y"]};
    s["reference"]=v;c=nullptr;s["last_event_at"]=now;note("event",now,s["source"],{{"event",e}});return e;
}
Json Perception::tickSkipping(double now,const Json& skip) {
    number(now);Json events=Json::array();
    for (const auto& key:sortedKeys(sources_)) {
        if (skip==key) continue;
        auto& s=sources_[key];if (!s["known"].get<bool>()) continue;
        const auto configured=settings(key,s["kind"]);
        if (now-n(s,"at")>n(configured,"stale_seconds")) { note("disconnect",now,key,{{"reason","stale"}});events.push_back(unknown(s,now)); }
        else { const auto e=mature(s,now);if (!e.is_null()) events.push_back(e); }
    }
    return events;
}
Json Perception::tick(double now) { return tickSkipping(now,nullptr); }
Json Perception::snapshot(double now) const {
    number(now);Json result=Json::object();
    for (const auto& key:sortedKeys(sources_)) {
        const auto& s=sources_[key];const bool known=s["known"].get<bool>()&&now-n(s,"at")<=n(settings(key,s["kind"]),"stale_seconds");
        result[key]={{"source",key},{"kind",s["kind"]},{"value",known?s["value"]:Json()},{"known",known},{"at",s["at"]},
            {"confidence",known?s["confidence"]:Json(0.)},{"simulated",s["simulated"]}};
        if (s.contains("self_haptic")) result[key]["self_haptic"]=known&&s["self_haptic"].get<bool>();
    }
    return result;
}
Json Perception::drainTrace() { auto result=trace_;trace_.clear();return result; }
}
