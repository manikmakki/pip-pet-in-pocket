#pragma once
#include "character.hpp"
#include <map>
#include <optional>

namespace pip {
// Original local onset/novelty policy: mono 16 kHz signed little-endian PCM,
// at most 100 ms per call. No PCM, transcript, identity or direction is retained.
class AcousticAwareness {
public:
    void pause();
    Json feed(const std::vector<uint8_t>& pcm,double now,bool masked=false);
    Json inspect() const;
private:
    double level_=0,floor_=.002;
    uint64_t events_=0;
    std::optional<double> clock_,started_,lastEvent_;
    bool hot_=false;
    std::map<std::pair<int,int>,std::pair<double,uint64_t>> history_;
};
}
