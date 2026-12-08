#include "purr.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec; std::cin >> spec;
        pip::Purr p(spec.value("profile",pip::Json::object()),0,spec.value("lab",false),spec.value("seed",1u));
        pip::Json result = pip::Json::array();
        for (const auto& step : spec.at("steps")) {
            const double now = step.at("now"); pip::Json actions = pip::Json::array(), accepted = nullptr;
            const auto op = step.value("op",std::string("advance"));
            if (op == "advance") actions = p.advance(now,step.value("allowed",true));
            else if (op == "sustain") accepted = p.sustain(now);
            else if (op == "release") p.release(now);
            else if (op == "stop") actions = p.stop(step.value("reason",std::string("stopped")));
            else if (op == "update") p.update(step.at("patch"),now);
            if (step.value("sample",true)) result.push_back({{"actions",actions},{"accepted",accepted},{"status",p.stats(now)}});
        }
        std::cout << result.dump();
    } catch (const std::exception& e) { std::cerr << e.what(); return 1; }
}
