#include "character.hpp"
#include <iostream>
#include <memory>

int main() {
    try {
        pip::Json spec; std::cin >> spec;
        const auto profile = spec.at("profile");
        const double start = spec.at("start").get<double>();
        auto draws = std::make_shared<std::pair<pip::Json, size_t>>(spec.value("draws", pip::Json::array()), 0);
        auto random = [draws]() {
            if (draws->first.empty()) return .5;
            const double value = draws->first.at(draws->second++).get<double>();
            if (value < 0 || value >= 1) throw std::invalid_argument("Invalid random draw");
            return value;
        };
        auto state = spec.value("state", pip::newState(start, "12345678-1234-4567-89ab-123456789abc"));
        auto character = std::make_unique<pip::Character>(profile, state, start, spec.value("quiet", false), random);
        pip::Json results = pip::Json::array();
        for (const auto& step : spec.at("steps")) {
            const double now = step.at("now").get<double>();
            const bool quiet = step.value("quiet", false);
            const auto action = step.at("action").get<std::string>();
            pip::Json result = nullptr;
            if (action == "interaction") {
                const auto event = step.at("event");
                const auto source = event.value("source", std::string());
                result = character->interaction(event, now, source == "qt-touch" || source == "evdev" ? pip::Origin::Physical : pip::Origin::Synthetic);
            } else if (action == "advance") character->advance(now);
            else if (action == "bout") result = character->development().bout(step.at("evidence"));
            else if (action == "learning") character->development().enabled = step.at("enabled").get<bool>();
            else if (action == "intent") {
                result = character->intent(now, quiet);
                if (!result.is_null() && step.value("accepted", false)) character->accepted(result, now, quiet);
            } else if (action == "restart") {
                state = character->state();
                character = std::make_unique<pip::Character>(profile, state, now, quiet, random);
            } else throw std::invalid_argument("Unknown replay step");
            results.push_back({{"result", result}, {"context", character->context(now, quiet)},
                {"state", character->state()}, {"development", character->development().inspect()}});
        }
        std::cout << results.dump() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n'; return 1;
    }
}
