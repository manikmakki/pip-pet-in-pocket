#pragma once
#include "face.hpp"
#include "../core/independent.hpp"

namespace companion {
// Portable face adapter. Preparing pixels is not an action acknowledgement.
// Hosts call acknowledge only after drawing the prepared object/face frame.
class ActivityBody {
public:
    ActivityBody(Face& face, pip::Independent& play) : face_(face), play_(play) {}
    void prepare(double now, pip::Json facts, bool quiet);
    void draw(const Renderer& renderer, double now, std::vector<uint32_t>& pixels);
    pip::Json acknowledge(uint64_t token, double now);
    void interrupt(double now, const std::string& reason, bool hide = false, bool terminate = false);
    int layer(double now) const;
    uint64_t token() const { return receipt_; }
    pip::Json status(double now) const;
private:
    Face& face_;
    pip::Independent& play_;
    pip::Json object_ = nullptr, pending_ = nullptr;
    std::string shownId_;
    double nextTick_ = 0, objectUntil_ = 0;
    uint64_t revision_ = 0, serial_ = 0, receipt_ = 0, acknowledged_ = 0;
    bool paused_ = false;
    void offer(const pip::Json& packet, double now);
};
}
