#include "independent.hpp"
#include <iostream>
#include <memory>

int main() {
    try {
        pip::Json spec; std::cin >> spec;
        auto tape = [](pip::Json values) -> pip::Random {
            auto state = std::make_shared<std::pair<pip::Json, size_t>>(std::move(values), 0);
            return [state]() { return state->first.at(state->second++).get<double>(); };
        };
        const bool isolated = spec.value("isolated", false);
        pip::Independent play("1", 0, tape(spec.at("draws")), tape(spec.at("audio_draws")),
            spec.value("families", std::vector<std::string>{"firefly", "pebbles", "ball"}), isolated);
        pip::Json devState = pip::neutralDevelopment();
        pip::Development development(devState, {{"curiosity", .68}, {"playfulness", .45}, {"gentleness", .82}}, isolated);
        if (spec.value("development", true)) play.development = &development;
        if (spec.value("immediate", false)) play.replayStart(0);
        pip::Json results = pip::Json::array();
        for (const auto& step : spec.at("steps")) {
            const double now = step.at("now").get<double>();
            const auto packet = play.tick(now, step.at("body"), step.value("quiet", false), step.value("session", false));
            pip::Json call = nullptr;
            if (packet.at("active").get<bool>() && step.value("ack", std::string("yes")) != "none") {
                const auto mode = step.value("ack", std::string("yes"));
                const bool pending = !packet.at("outcome_id").get<std::string>().empty();
                call = play.presented({{"accepted", mode != "reject" && !(mode == "reject_pending" && pending)},
                    {"id", packet.at("id")}, {"seq", packet.at("seq").get<int64_t>() - (mode == "old_sequence")},
                    {"gaze", packet.at("gaze")}}, now + (mode == "expired" ? .4 : 0));
            }
            pip::Json experiences = pip::Json::array();
            while (!play.experiences.empty()) {
                auto evidence = play.experiences.front(); play.experiences.pop_front();
                experiences.push_back(evidence); if (play.development) development.bout(evidence);
            }
            if (step.value("sample", true)) results.push_back({{"packet", packet}, {"call", call},
                {"status", play.status(true)}, {"world", play.world()}, {"experiences", experiences}});
        }
        std::cout << results.dump() << '\n';
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
