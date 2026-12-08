#include "vocal.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec; std::cin >> spec; pip::Vocal voice; auto results = pip::Json::array();
        for (const auto& step : spec.at("steps")) {
            auto c = step; pip::Json result;
            if (c.at("op")=="offer") {
                c["op"] = "prepare"; result = voice.command(c);
                if (result.value("prepared",false)) {
                    const auto token = result["plan"]["token"];
                    result = voice.command({{"op","check"},{"token",token},{"now",c["now"]},{"body",c["body"]},{"busy",c.value("busy",false)}});
                    if (result.value("ready",false)) result = voice.command({{"op","confirm"},{"token",token},{"now",c["now"]}});
                }
            } else result = voice.command(c);
            results.push_back({{"response",result},{"state",voice.inspect(step.at("now"))}});
        }
        std::cout << results.dump();
    } catch (const std::exception& e) { std::cerr << e.what(); return 1; }
}
