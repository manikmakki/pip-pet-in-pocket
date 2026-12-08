#pragma once
#include "character.hpp"
#include <map>
#include <optional>

namespace pip {
struct VisualControls { bool touching=false,session=false,foreground=true,enabled=true; };
// Anonymous, transient geometry only. Hosts own capture provenance and lifecycle;
// no image, identity, filesystem, model, audio or learning API enters this policy.
class VisualAttention {
public:
    void clear();
    void interrupt();
    Json update(const Json& observation,double now,VisualControls controls={});
    Json tick(double now,VisualControls controls={});
    Json snapshot(double now) const;
    const std::optional<std::string>& lastError() const { return error_; }
private:
    std::map<int64_t,Json> tracks_;
    int64_t next_=1;
    std::optional<double> lastFrame_,clock_,attentionAt_;
    std::optional<int64_t> selected_,returnId_,previousFace_;
    double selectedAt_=0,dwellUntil_=0,breakUntil_=0,quietUntil_=0;
    bool returning_=false,resumePending_=false,available_=false,handBlocked_=false;
    std::array<double,2> gaze_={0,0};
    std::optional<std::string> error_;
    void now(double at);
    void expire(double at);
    void associate(const Json& detections,double at);
    static void refresh(Json& track,const Json& detection,double at);
    bool visible(const Json* track,double at) const;
    bool present(const Json* track,double at) const;
    double score(const Json& track,double at) const;
    Json* find(std::optional<int64_t> id);
    void select(Json& track,double at,bool returning=false);
    Json command(double at,const std::string& state,const Json* track=nullptr,bool active=false,
        std::optional<std::array<double,2>> gaze=std::nullopt) const;
    Json follow(const Json& track,double at);
};

class ArrivalVoice {
public:
    void reset();
    Json observe(double at,const Json& faces,const Json& hands,const Json& command,double now,bool allowed=true);
    Json inspect() const;
private:
    uint64_t sequence_=0;
    std::optional<double> lastOffer_,lastFrame_,emptySince_,faceSince_;
    bool armed_=false,pending_=false;
};
}
