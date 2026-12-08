#include "visual-attention.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <set>
#include <tuple>

namespace pip {
namespace {
double number(const Json& v) {
    if (!v.is_number() || v.is_boolean() || !std::isfinite(v.get<double>())) throw std::invalid_argument("Expected a finite number");
    return v.get<double>();
}
double n(const Json& v,const char* key) { return v.at(key).get<double>(); }
std::array<double,2> center(const Json& box) { return {box[0].get<double>()+box[2].get<double>()/2,box[1].get<double>()+box[3].get<double>()/2}; }
double distance(const std::array<double,2>& a,const std::array<double,2>& b) { return std::hypot(a[0]-b[0],a[1]-b[1]); }
double overlap(const Json& a,const Json& b) {
    auto d=[](const Json& v,int i){return v[i].get<double>();};
    const double width=std::max(0.,std::min(d(a,0)+d(a,2),d(b,0)+d(b,2))-std::max(d(a,0),d(b,0)));
    const double height=std::max(0.,std::min(d(a,1)+d(a,3),d(b,1)+d(b,3))-std::max(d(a,1),d(b,1)));
    const double intersection=width*height;return intersection/std::max(1e-9,d(a,2)*d(a,3)+d(b,2)*d(b,3)-intersection);
}
double round5(double value) {
    char text[64];auto end=std::to_chars(text,text+sizeof(text),value,std::chars_format::fixed,5).ptr;
    return std::stod(std::string(text,end));
}
bool blocked(VisualControls c) { return c.touching||c.session||!c.foreground||!c.enabled; }
bool isKind(const Json& v,const char* kind) { return v["kind"]==kind; }
}
void VisualAttention::clear() {
    tracks_.clear();selected_.reset();returnId_.reset();previousFace_.reset();returning_=false;resumePending_=false;
    breakUntil_=0;lastFrame_.reset();available_=false;gaze_={0,0};handBlocked_=false;quietUntil_=0;
}
void VisualAttention::interrupt() { handBlocked_=true;selected_.reset();returnId_.reset();breakUntil_=0;quietUntil_=0; }
void VisualAttention::now(double at) {
    number(at);if (clock_&&at<*clock_) throw std::invalid_argument("Attention clock must not move backwards");clock_=at;
}
Json* VisualAttention::find(std::optional<int64_t> id) { auto it=id?tracks_.find(*id):tracks_.end();return it==tracks_.end()?nullptr:&it->second; }
void VisualAttention::expire(double at) {
    for (auto it=tracks_.begin();it!=tracks_.end();) { if (at-n(it->second,"last_seen")>1.6) it=tracks_.erase(it);else ++it; }
}
void VisualAttention::associate(const Json& detections,double at) {
    std::vector<std::tuple<double,int64_t,size_t>> candidates;
    for (const auto& [id,track]:tracks_) for (size_t i=0;i<detections.size();++i) {
        const auto& d=detections[i];if (track["kind"]!=d["kind"]) continue;
        const double dist=distance(center(track["raw_box"]),center(d["box"])),iou=overlap(track["raw_box"],d["box"]);
        if (dist<=.24||iou>=.1) candidates.emplace_back(dist-iou*.15,id,i);
    }
    std::sort(candidates.begin(),candidates.end());std::set<int64_t> matched;std::set<size_t> used;
    for (const auto& [cost,id,index]:candidates) {
        (void)cost;if (matched.count(id)||used.count(index)) continue;
        refresh(tracks_.at(id),detections[index],at);matched.insert(id);used.insert(index);
    }
    for (size_t i=0;i<detections.size();++i) {
        if (used.count(i)||tracks_.size()>=8) continue;
        const auto id=next_++;auto track=detections[i];
        track.update({{"id",id},{"raw_box",track["box"]},{"first_seen",at},{"last_seen",at},{"motion",0.},{"growth",0.},
            {"approaching",false},{"retreating",false},{"attended",0.},{"cooldown",0.}});tracks_.emplace(id,std::move(track));
    }
}
void VisualAttention::refresh(Json& track,const Json& detection,double at) {
    const double dt=std::max(.02,at-n(track,"last_seen"));const auto old=track["raw_box"],box=detection["box"];
    const double dist=distance(center(old),center(box));
    const double growth=(box[2].get<double>()*box[3].get<double>()/std::max(1e-6,old[2].get<double>()*old[3].get<double>())-1)/dt;
    const double alpha=1-std::exp(-dt/.18);
    for (size_t i=0;i<4;++i) track["box"][i]=track["box"][i].get<double>()+alpha*(box[i].get<double>()-track["box"][i].get<double>());
    track["motion"]=std::min(1.,dist/dt);track["growth"]=std::clamp(growth,-4.,4.);
    track["approaching"]=isKind(track,"hand")&&growth>.35&&box[2].get<double>()*box[3].get<double>()>.012;
    track["retreating"]=isKind(track,"hand")&&growth<-.3;track["raw_box"]=box;
    track["confidence"]=detection["confidence"];track["last_seen"]=at;
}
bool VisualAttention::visible(const Json* track,double at) const {
    if (!track) return false;
    const double grace=lastFrame_&&n(*track,"last_seen")>=*lastFrame_?1.:.6;return at-n(*track,"last_seen")<=grace;
}
bool VisualAttention::present(const Json* track,double at) const { return visible(track,at)&&lastFrame_&&n(*track,"last_seen")>=*lastFrame_; }
double VisualAttention::score(const Json& track,double at) const {
    const double age=std::max(0.,at-n(track,"first_seen")),novelty=1.2/(1+age/3+n(track,"attended"));
    const double grace=present(&track,at)?1.:.6,recent=std::max(0.,1-(at-n(track,"last_seen"))/grace);
    return recent*(novelty+std::min(.6,n(track,"motion"))+(isKind(track,"hand")?.4:0)+(track["approaching"]==true?1.5:0));
}
void VisualAttention::select(Json& track,double at,bool returning) {
    selected_=track["id"].get<int64_t>();selectedAt_=at;returning_=returning;dwellUntil_=at+(returning?1.2:2.6);
}
Json VisualAttention::command(double at,const std::string& state,const Json* track,bool active,std::optional<std::array<double,2>> gaze) const {
    const auto g=gaze.value_or(active?gaze_:std::array<double,2>{0,0});
    return {{"active",active},{"at",at},{"state",state},{"track_id",track?track->at("id"):Json()},
        {"kind",track?track->at("kind"):Json()},{"gaze",{round5(g[0]),round5(g[1])}},
        {"expression",track&&isKind(*track,"hand")?"curious":"neutral"},{"tilt",0.},{"hold_seconds",active?.65:0.}};
}
Json VisualAttention::update(const Json& observation,double at,VisualControls controls) {
    now(at);if (blocked(controls)) return tick(at,controls);
    double stamp=0;bool available=false;auto detections=Json::array();
    try {
        if (!observation.is_object()) throw std::invalid_argument("Observation must be an object");
        stamp=number(observation.value("at",Json()));
        if (stamp>at+.1||at-stamp>1) throw std::invalid_argument("Stale or future visual observation");
        if (lastFrame_&&stamp<=*lastFrame_) throw std::invalid_argument("Out-of-order visual observation");
        if (!observation.contains("available")||!observation["available"].is_boolean()) throw std::invalid_argument("Availability must be boolean");
        available=observation["available"].get<bool>();
        if (available) {
            const auto raw=observation.value("targets",Json());
            if (!raw.is_array()||raw.size()>24) throw std::invalid_argument("Targets must be a bounded list");
            for (const auto& target:raw) {
                if (!target.is_object()||!(target.value("kind",Json())=="face"||target.value("kind",Json())=="hand")) continue;
                try {
                    const double confidence=number(target.value("confidence",Json()));const auto box=target.value("box",Json());
                    if (!box.is_array()||box.size()!=4) continue;
                    const double x=number(box[0]),y=number(box[1]),w=number(box[2]),h=number(box[3]);
                    if (confidence<.55||confidence>1||std::min(x,y)<0||std::min(w,h)<=0||x+w>1.000001||y+h>1.000001) continue;
                    detections.push_back({{"kind",target["kind"]},{"box",{x,y,w,h}},{"confidence",confidence}});
                } catch (const std::invalid_argument&) { continue; }
            }
            std::sort(detections.begin(),detections.end(),[](const Json& a,const Json& b) {
                if (a["confidence"]!=b["confidence"]) return a["confidence"].get<double>()>b["confidence"].get<double>();
                if (a["kind"]!=b["kind"]) return a["kind"].get<std::string>()<b["kind"].get<std::string>();
                return a["box"]<b["box"];
            });while (detections.size()>8) detections.erase(detections.end()-1);
        }
    } catch (const std::invalid_argument& e) { error_=e.what();return tick(at); }
    if (!available) { clear();lastFrame_=stamp;return command(at,"unavailable"); }
    error_.reset();available_=true;lastFrame_=stamp;expire(at);associate(detections,stamp);
    if (std::none_of(detections.begin(),detections.end(),[](const Json& d){return isKind(d,"hand");})) handBlocked_=false;
    return tick(at);
}
Json VisualAttention::tick(double at,VisualControls controls) {
    const auto previous=attentionAt_;now(at);attentionAt_=at;
    if (blocked(controls)) {
        auto* selected=find(selected_);if (selected&&isKind(*selected,"face")) previousFace_=(*selected)["id"].get<int64_t>();
        resumePending_=true;interrupt();if (!controls.foreground||!controls.enabled) clear();expire(at);return command(at,"suppressed");
    }
    if (!available_||!lastFrame_||at-*lastFrame_>1) { clear();return command(at,"unavailable"); }
    expire(at);auto* selected=find(selected_);if (!selected) selected_.reset();
    if (resumePending_) {
        resumePending_=false;auto* face=find(previousFace_);if (present(face,at)) { select(*face,at,true);selected=face; }
    }
    if (selected&&previous) (*selected)["attended"]=n(*selected,"attended")+std::min(.2,std::max(0.,at-*previous));
    std::vector<Json*> visibleTracks,hands;
    for (auto& [id,track]:tracks_) {
        (void)id;if (visible(&track,at)) {
            visibleTracks.push_back(&track);if (present(&track,at)&&isKind(track,"hand")&&!handBlocked_) hands.push_back(&track);
        }
    }
    auto best=[&](const std::vector<Json*>& values) { return *std::max_element(values.begin(),values.end(),[&](const Json* a,const Json* b){
        const double sa=score(*a,at),sb=score(*b,at);return sa==sb?(*a)["id"].get<int64_t>()>(*b)["id"].get<int64_t>():sa<sb;
    }); };
    if (selected&&isKind(*selected,"hand")&&!present(selected,at)) { selected_.reset();returnId_.reset();breakUntil_=0;quietUntil_=at+1;selected=nullptr; }
    if (!hands.empty()&&(!selected||!isKind(*selected,"hand"))) {
        if (selected&&isKind(*selected,"face")) previousFace_=(*selected)["id"].get<int64_t>();
        select(*best(hands),at);returnId_.reset();breakUntil_=0;selected=find(selected_);
    }
    if (selected&&isKind(*selected,"hand")) return follow(*selected,at);
    if (at<quietUntil_) return command(at,"idle");
    if (selected&&!visible(selected,at)) { selected_.reset();selected=nullptr; }
    if (selected&&at>=dwellUntil_) {
        (*selected)["cooldown"]=at+5+std::min(8.,n(*selected,"attended"));returnId_=returning_?std::nullopt:std::optional<int64_t>((*selected)["id"].get<int64_t>());
        selected_.reset();breakUntil_=at+1.1;returning_=false;selected=nullptr;
    }
    if (!selected&&at<breakUntil_) { const double direction=returnId_.value_or(0)%2?-1:1;return command(at,"avert",nullptr,true,std::array<double,2>{direction*.55,.15}); }
    if (!selected) {
        auto* returning=find(returnId_);returnId_.reset();
        if (present(returning,at)) { select(*returning,at,true);selected=returning; }
        else {
            std::vector<Json*> eligible;for (auto* t:visibleTracks) if (!isKind(*t,"hand")&&present(t,at)&&at>=n(*t,"cooldown")) eligible.push_back(t);
            if (!eligible.empty()) { selected=best(eligible);select(*selected,at); }
        }
    }
    if (!selected) return command(at,"idle");
    return follow(*selected,at);
}
Json VisualAttention::follow(const Json& track,double at) {
    const auto c=center(track["box"]);gaze_={std::clamp(c[0]*2-1,-1.,1.),std::clamp(c[1]*2-1,-1.,1.)};
    const std::string state=!present(&track,at)?"occluded":returning_?"return_glance":track["approaching"]==true?"anticipate":track["retreating"]==true?"retreat":"attend";
    return command(at,state,&track,true);
}
Json VisualAttention::snapshot(double at) const {
    number(at);auto targets=Json::array();for (const auto& [id,track]:tracks_) { (void)id;if (at-n(track,"last_seen")<=1.6) targets.push_back(track); }
    return {{"available",available_&&lastFrame_&&at-*lastFrame_<=1},{"targets",targets},{"selected",selected_?Json(*selected_):Json()},{"last_error",error_?Json(*error_):Json()}};
}
void ArrivalVoice::reset() { lastFrame_.reset();emptySince_.reset();faceSince_.reset();armed_=false;pending_=false; }
Json ArrivalVoice::observe(double at,const Json& faces,const Json& hands,const Json& command,double now,bool allowed) {
    const bool counts=faces.is_number_integer()&&!faces.is_boolean()&&hands.is_number_integer()&&!hands.is_boolean()&&faces>=0&&faces<=8&&hands>=0&&hands<=8;
    if (!allowed||!counts||!std::isfinite(at)||!std::isfinite(now)||!(now-at>=0&&now-at<=1)||(lastFrame_&&at<=*lastFrame_)) { reset();return nullptr; }
    if (lastFrame_&&at-*lastFrame_>1) reset();
    lastFrame_=at;
    if (faces==0) { faceSince_.reset();pending_=false;if (!emptySince_) emptySince_=at;if (at-*emptySince_>=10) armed_=true;return nullptr; }
    emptySince_.reset();if (!faceSince_) { faceSince_=at;pending_=armed_;armed_=false; }
    if (!pending_) return nullptr;
    if (hands!=0||now-*faceSince_>2) { pending_=false;return nullptr; }
    if (at-*faceSince_>=1&&command.is_object()&&command.value("active",Json())==true&&command.value("kind",Json())=="face"&&command.value("state",Json())=="attend") {
        pending_=false;if (lastOffer_&&now-*lastOffer_<120) return nullptr;lastOffer_=now;++sequence_;
        return {{"event_id","arrival-"+std::to_string(sequence_)},{"triggered_at",now}};
    }return nullptr;
}
Json ArrivalVoice::inspect() const { return {{"armed",armed_},{"pending",pending_},{"offers",sequence_}}; }
}
