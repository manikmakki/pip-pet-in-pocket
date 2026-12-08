#pragma once
#include "activity-body.hpp"
#include "../core/visual-attention.hpp"

namespace companion {
// Main-thread adapter for physical detector results. Lifecycle/capture/revision
// gates apply before geometry can obtain a face lease. No learning is performed.
class VisualBody {
public:
    explicit VisualBody(std::string session,bool isolated=false):session_(std::move(session)),isolated_(isolated) {}
    pip::Json step(Face& face,ActivityBody* activity,double now,const pip::Json& context,const pip::Json& frame=nullptr);
    pip::Json inspect() const;
private:
    pip::VisualAttention attention_;
    pip::ArrivalVoice arrival_;
    std::string session_,owner_;
    bool isolated_=false,eligible_=false;
    int64_t generation_=-1,revision_=-1;
    double interactionAt_=0,startedAt_=0,lastFrame_=-1,lastNow_=-1;
    uint64_t frames_=0,rejected_=0,accepted_=0,arrivals_=0;
    pip::Json command_=nullptr;
    bool lastAccepted_=false;
};
}
