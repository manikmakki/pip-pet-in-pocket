#include "activity-body.hpp"
#include <cassert>
#include <iostream>
#include <random>

using pip::Json;
static Json facts(bool touching = false) {
    return {{"ok", true}, {"active", true}, {"visible", true}, {"touching", touching},
        {"voice_state", "disabled"}, {"settings", {{"independent_enabled", true}}}};
}
struct Fixture {
    std::mt19937_64 rng{43}, audio{43 ^ 0x504950};
    Json developmentState = pip::neutralDevelopment();
    pip::Development development{developmentState, {{"curiosity", .68}, {"gentleness", .82}, {"playfulness", .45}}, true};
    pip::Independent play;
    companion::Face face;
    companion::Renderer renderer;
    companion::ActivityBody body;
    std::vector<uint32_t> pixels;
    explicit Fixture(const std::string& family)
        : play("isolated", 100, [this] { return std::generate_canonical<double, 53>(rng); },
            [this] { return std::generate_canonical<double, 53>(audio); }, {family}, true), body(face, play) {
        face.idle(100); play.development = &development; play.replayStart(100);
    }
    void step(double now, bool ack = true, bool touching = false, bool quiet = false) {
        body.prepare(now, facts(touching), quiet);
        face.update(now, 1. / 120);
        body.draw(renderer, now, pixels);
        if (ack) body.acknowledge(body.token(), now);
        while (!play.experiences.empty()) { development.bout(play.experiences.front()); play.experiences.pop_front(); }
    }
};
int main() {
    for (const auto& family : {"firefly", "pebbles", "ball"}) {
        Fixture f(family); bool painted = false;
        for (int i = 0; i < 35 * 120; ++i) {
            f.step(100 + i / 120.);
            if (f.body.layer(100 + i / 120.))
                for (auto pixel : f.pixels) if (pixel != 0x00030508) { painted = true; break; }
        }
        const auto counts = f.play.status()["counts"];
        assert(painted && f.body.status(135)["acknowledged_frames"].get<int>() > 0);
        assert(counts["catches"].get<int>() + counts["misses"].get<int>() + counts["cleared"].get<int>() + counts["nudges"].get<int>() > 0);
        assert(f.developmentState["activities"][family]["evidence"].get<int>() > 0);
    }
    {
        Fixture f("ball");
        for (int i = 0; i < 30 * 120; ++i) f.step(100 + i / 120., false);
        const auto counts = f.play.status()["counts"];
        assert(counts["nudges"] == 0 && f.developmentState["activities"]["ball"]["evidence"] == 0);
        assert(f.body.status(130)["acknowledged_frames"] == 0);
    }
    {
        Fixture f("firefly"); f.body.prepare(100, facts(), false);
        const auto token = f.body.token(); assert(token);
        f.body.acknowledge(token, 100.4);
        assert(f.play.status()["counts"]["rejected"] == 1);
        assert(f.body.status(100.4)["acknowledged_frames"] == 0 && f.body.layer(100.4) == 0);
    }
    {
        Fixture f("ball"); f.step(100);
        const auto initialId = f.play.world()["id"];
        f.body.prepare(100.2, facts(), false); const auto oldReceipt = f.body.token();
        const auto world = f.play.world(); const auto acknowledgements = f.body.status(100.2)["acknowledged_frames"];
        f.body.interrupt(100.21, "Physical attention"); f.face.touch(true, 240, 160, 100.21);
        f.body.acknowledge(oldReceipt, 100.22);
        assert(f.body.status(100.22)["acknowledged_frames"] == acknowledgements);
        for (int i = 0; i < 120; ++i) {
            const double now = 100.22 + i / 120.; f.step(now, true, true);
            assert(f.body.layer(now) == 2 && f.play.world()["id"] == initialId);
            for (const auto* key : {"x", "y", "age"}) assert(f.play.world()[key] == world[key]);
        }
        f.face.touch(false, 240, 160, 101.22);
        for (int i = 0; i < 7 * 120; ++i) f.step(101.23 + i / 120.);
        assert(f.play.world()["id"] == initialId && f.play.status()["counts"]["resumed"].get<int>() > 0);
        f.step(108.3, true, false, true);
        assert(f.play.world().is_null() && f.body.layer(108.3) == 0);
        assert(f.developmentState["activities"]["ball"]["evidence"] == 0);
    }
    std::cout << "Native activity rendering, causal acknowledgement, stale receipts, interruption, visibility, quiet and learning checks passed\n";
}
