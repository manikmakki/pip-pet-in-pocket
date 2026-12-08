#include "acoustic-body.hpp"
#include <cmath>
namespace companion {
bool AcousticBody::apply(Face& face,ActivityBody* activity,double now,const pip::Json& context,const pip::Json& event) {
    if (event.is_null()) return false;
    try {
        const auto owner=context.at("owner").get<std::string>();const int64_t generation=context.at("generation").get<int64_t>();
        if (owner!=owner_||generation!=generation_) { owner_=owner;generation_=generation;lastSequence_=0; }
        if (!event.is_object()||!event.contains("simulated")||!event["simulated"].is_boolean()||(!isolated_&&event["simulated"]==true)) throw std::invalid_argument("Nonphysical acoustic event");
        const auto sequence=event.at("sequence").get<uint64_t>();const double at=event.at("at").get<double>(),strength=event.at("strength").get<double>();
        const double captured=event.at("captured_at").get<double>(),sourceAt=context.at("source_at").get<double>(),interaction=context.at("interaction_at").get<double>();
        if (!std::isfinite(now)||!std::isfinite(at)||!std::isfinite(strength)||!std::isfinite(captured)||!std::isfinite(sourceAt)||strength<0||strength>1||
            !std::isfinite(interaction)||at>now+.1||now-at>.5||captured<interaction||captured>now+.1||now-captured>.5||now-sourceAt>2||sourceAt>now+.1||
            event.at("owner")!=owner_||event.at("generation")!=generation_||event.at("revision")!=context.at("revision")||sequence<=lastSequence_)
            throw std::invalid_argument("Obsolete acoustic event");
        lastSequence_=sequence;
        if (!context.at("enabled").get<bool>()||!context.at("foreground").get<bool>()||!context.at("source_active").get<bool>()||
            context.at("busy").get<bool>()||context.at("own_sound").get<bool>()||now-lastAccepted_<=3) { ++rejected_;return false; }
        const bool accepted=face.offer("curious",.8,face.gazeX,face.gazeY,now);
        if (!accepted) { ++rejected_;return false; }
        if (activity) activity->interrupt(now,"Local acoustic attention");
        face.tilt(float(-.04-.05*strength),now,.8);face.blink(now);lastAccepted_=now;++accepted_;return true;
    } catch (const std::exception&) { ++rejected_;return false; }
}
pip::Json AcousticBody::inspect() const { return {{"accepted",accepted_},{"rejected",rejected_},{"last_accepted_at",lastAccepted_},{"simulated",isolated_}}; }
}
