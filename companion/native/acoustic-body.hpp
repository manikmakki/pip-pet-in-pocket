#pragma once
#include "activity-body.hpp"
namespace companion {
// Shared face reflex, with fresh physical provenance and current host ownership.
class AcousticBody {
public:
    explicit AcousticBody(bool isolated=false):isolated_(isolated) {}
    bool apply(Face& face,ActivityBody* activity,double now,const pip::Json& context,const pip::Json& event);
    pip::Json inspect() const;
private:
    bool isolated_=false;
    std::string owner_;
    int64_t generation_=-1;
    uint64_t lastSequence_=0,accepted_=0,rejected_=0;
    double lastAccepted_=-10;
};
}
