#include "acoustic.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec;std::cin>>spec;pip::AcousticAwareness policy;auto results=pip::Json::array();
        for (const auto& step:spec.at("steps")) {
            auto event=pip::Json();std::string error;
            try {
                if (step.at("op")=="pause") policy.pause();
                else {
                    if (!step.at("now").is_number()||step.at("now").is_boolean()) throw std::invalid_argument("Expected a finite explicit timestamp");
                    std::vector<uint8_t> bytes;
                    if (!step.at("pcm").is_array()) throw std::invalid_argument("Expected at most 100 ms of mono s16le PCM");
                    for (const auto& b:step.at("pcm")) bytes.push_back(b.get<uint8_t>());
                    event=policy.feed(bytes,step.at("now"),step.value("masked",false));
                }
            } catch (const std::exception& e) { error=e.what(); }
            results.push_back({{"event",event},{"state",policy.inspect()},{"error",error.empty()?pip::Json():pip::Json(error)}});
        }
        std::cout<<results.dump();
    } catch (const std::exception& e) { std::cerr<<e.what();return 1; }
}
