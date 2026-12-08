#include "acoustic.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>

namespace pip {
void AcousticAwareness::pause() { level_=0;floor_=.002;started_.reset();hot_=false; }
Json AcousticAwareness::feed(const std::vector<uint8_t>& pcm,double now,bool masked) {
    if (!std::isfinite(now)) throw std::invalid_argument("Expected a finite explicit timestamp");
    if (clock_&&now<*clock_) throw std::invalid_argument("Acoustic clock must not move backwards");
    const double dt=clock_?std::min(.2,now-*clock_):.05;clock_=now;
    if (pcm.empty()||pcm.size()>3200||pcm.size()%2) throw std::invalid_argument("Expected at most 100 ms of mono s16le PCM");
    if (masked) { pause();return nullptr; }
    int64_t sum=0;size_t crossings=0;bool previous=false;
    for (size_t i=0;i<pcm.size();i+=2) {
        const int raw=int(pcm[i])|(int(pcm[i+1])<<8),sample=raw>=32768?raw-65536:raw;
        sum+=int64_t(sample)*sample;const bool negative=sample<0;if (i&&negative!=previous) ++crossings;previous=negative;
    }
    const size_t count=pcm.size()/2;
    level_=std::min(1.,std::sqrt(double(sum)/count)/32768.);const double zcr=double(crossings)/std::max(size_t(1),count-1);
    if (!started_) { started_=now;floor_=std::max(.002,level_); }
    if (now-*started_<.8) { floor_+=(level_-floor_)*(1-std::exp(-dt*3));return nullptr; }
    const double threshold=std::max(.025,floor_*3.2);const bool hot=level_>=threshold,rising=hot&&!hot_;
    hot_=hot_?level_>=std::max(.012,floor_*1.6):hot;
    if (!hot) floor_=std::max(.001,floor_+(level_-floor_)*(1-std::exp(-dt*.3)));
    if (!rising||(lastEvent_&&now-*lastEvent_<2.5)) return nullptr;
    const auto signature=std::make_pair(int(std::nearbyint(std::log2(std::max(.001,level_)))),std::min(9,int(zcr*10)));
    const auto old=history_.find(signature);uint64_t repetitions=0;
    if (old!=history_.end()&&now-old->second.first<30) repetitions=old->second.second+1;
    history_[signature]={now,repetitions};
    if (history_.size()>16) {
        auto oldest=std::min_element(history_.begin(),history_.end(),[](const auto& a,const auto& b){
            return a.second.first==b.second.first?a.first<b.first:a.second.first<b.second.first;
        });history_.erase(oldest);
    }
    double strength=std::min(1.,.3+(level_-threshold)/std::max(.01,threshold*4));strength/=1+repetitions*.8;lastEvent_=now;
    if (strength<.25) return nullptr;
    ++events_;char rounded[64];const auto end=std::to_chars(rounded,rounded+sizeof(rounded),strength,std::chars_format::fixed,4).ptr;
    return {{"at",now},{"strength",std::stod(std::string(rounded,end))}};
}
Json AcousticAwareness::inspect() const {
    auto history=Json::array();for (const auto& [key,value]:history_) history.push_back({{"signature",{key.first,key.second}},{"at",value.first},{"repetitions",value.second}});
    return {{"level",level_},{"floor",floor_},{"events",events_},{"clock",clock_?Json(*clock_):Json()},
        {"started",started_?Json(*started_):Json()},{"last_event",lastEvent_?Json(*lastEvent_):Json()},{"hot",hot_},{"history",history}};
}
}
