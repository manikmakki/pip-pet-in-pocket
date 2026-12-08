#include "environment-body.hpp"

namespace companion {
pip::Json environmentalReaction(pip::Environment& env,const pip::Json& reaction,
    Face& face,ActivityBody* activity,double wall,double mono,bool allowed) {
    if (activity) activity->interrupt(mono,"Environmental attention");
    const auto id=reaction.at("episode_id").get<std::string>();
    if (!env.episodes().contains(id)||wall>env.episodes()[id]["expires_at"].get<double>()) return nullptr;
    const auto expression=reaction.at("expression").get<std::string>();
    const bool accepted=allowed&&face.offer(expression,1.5,0,0,mono);
    if (!env.claim(id,wall,"local")) return nullptr;
    const auto kind=env.episodes()[id]["kind"].get<std::string>();
    const std::string call=kind=="brightened"?"curiosity":(kind=="movement"||kind=="pickup")&&expression=="surprised"?"surprise":"";
    if (call.empty()||!accepted) { env.delivered(id,false);return nullptr; }
    return {{"call",call},{"source","environment"},{"event_id",id},{"triggered_at",mono},{"expires_at",mono+.5}};
}
}
