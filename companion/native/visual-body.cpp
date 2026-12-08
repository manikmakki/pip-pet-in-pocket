#include "visual-body.hpp"
#include <algorithm>
#include <cmath>

namespace companion {
pip::Json VisualBody::step(Face& face,ActivityBody* activity,double now,const pip::Json& context,const pip::Json& frame) {
    if (!std::isfinite(now)) throw std::invalid_argument("Invalid visual clock");
    const auto owner=context.at("owner").get<std::string>();
    const int64_t generation=context.at("generation").get<int64_t>(),revision=context.at("revision").get<int64_t>();
    const double started=context.at("started_at").get<double>(),interaction=context.at("interaction_at").get<double>();
    const bool foreground=context.at("foreground").get<bool>(),enabled=context.at("enabled").get<bool>(),busy=context.at("busy").get<bool>();
    const bool eligible=foreground&&enabled&&!busy;
    if (!std::isfinite(started)||!std::isfinite(interaction)||generation<0||revision<0||owner.size()>64) throw std::invalid_argument("Invalid visual ownership");
    if (owner!=owner_||generation!=generation_||(eligible_&&!eligible)||now<lastNow_||now-lastNow_>1.5) {
        attention_=pip::VisualAttention();arrival_.reset();lastFrame_=-1;
    } else if (revision!=revision_) { arrival_.reset();attention_.interrupt(); }
    owner_=owner;generation_=generation;revision_=revision;interactionAt_=interaction;startedAt_=started;eligible_=eligible;lastNow_=now;
    const pip::VisualControls controls{face.touching,busy,foreground,enabled};
    pip::Json arrival=nullptr;bool validFrame=false;
    if (!frame.is_null()&&eligible) try {
        if (!frame.is_object()||!frame.contains("simulated")||!frame["simulated"].is_boolean()||(!isolated_&&frame["simulated"]==true)) throw std::invalid_argument("Visual simulation requires an isolated body");
        const double stamp=frame.at("at").get<double>();
        if (!std::isfinite(stamp)||stamp<startedAt_||stamp<interactionAt_||stamp<=lastFrame_||now-stamp>1||stamp>now+.1||
            frame.at("owner")!=owner_||frame.at("generation")!=generation_||frame.at("revision")!=revision_) throw std::invalid_argument("Obsolete visual result");
        command_=attention_.update(frame,now,controls);
        if (attention_.lastError()) throw std::invalid_argument("Invalid detector geometry");
        lastFrame_=stamp;validFrame=true;++frames_;
        int faces=0,hands=0;
        for (const auto& target:frame.at("targets")) { faces+=target.value("kind",pip::Json())=="face";hands+=target.value("kind",pip::Json())=="hand"; }
        arrival=arrival_.observe(stamp,faces,hands,command_,now,context.at("vocal_enabled").get<bool>()&&!face.touching);
    } catch (const std::exception&) { ++rejected_;arrival_.reset(); }
    if (!validFrame) command_=attention_.tick(now,controls);
    if (!eligible||face.touching||!context.at("vocal_enabled").get<bool>()||lastFrame_<0||now-lastFrame_>1) arrival_.reset();
    lastAccepted_=false;
    if (!eligible||!command_.at("active").get<bool>()) face.clearVisual(now);
    else {
        const auto& gaze=command_.at("gaze");const double hold=std::min(command_.at("hold_seconds").get<double>(),1-(now-lastFrame_));
        if (hold>0) lastAccepted_=face.visualAttention(command_.at("expression").get<std::string>(),gaze[0].get<float>(),gaze[1].get<float>(),
            command_.at("tilt").get<float>(),now,hold,command_.at("kind")=="hand");
        if (lastAccepted_) { ++accepted_;if (activity) activity->interrupt(now,"Physical visual attention"); }
    }
    auto offer=pip::Json();
    if (!arrival.is_null()&&lastAccepted_&&command_["kind"]=="face"&&command_["state"]=="attend") {
        ++arrivals_;offer={{"call","recognition"},{"source","arrival"},{"event_id",session_+"-"+arrival.at("event_id").get<std::string>()},
            {"triggered_at",now},{"expires_at",now+.4}};
    }
    return {{"command",command_},{"accepted",lastAccepted_},{"offer",offer}};
}
pip::Json VisualBody::inspect() const {
    // Production diagnostics omit target geometry and raw frames. Track state is
    // observable only in isolated policy replays and remains transient in Pip.
    return {{"command",command_},{"accepted",lastAccepted_},{"frames",frames_},{"rejected",rejected_},
        {"accepted_updates",accepted_},{"arrival_offers",arrivals_},{"arrival",arrival_.inspect()},
        {"generation",generation_},{"revision",revision_},{"last_frame_at",lastFrame_},{"eligible",eligible_},{"simulated",isolated_}};
}
}
