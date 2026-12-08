#pragma once
#include "face.hpp"
#include "activity-body.hpp"
#include "../core/environment.hpp"

namespace companion {
// The same accepted-expression/one-shot-call bridge as mind.environmental_reaction.
// No English rendering or character-learning side effects exist here.
pip::Json environmentalReaction(pip::Environment& environment,const pip::Json& reaction,
    Face& face,ActivityBody* activity,double wall,double mono,bool allowed);
}
