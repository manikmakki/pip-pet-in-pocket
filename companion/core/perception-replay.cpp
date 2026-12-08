#include "perception.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec;std::cin>>spec;pip::Perception perception(spec.value("config",pip::Json()));auto results=pip::Json::array();
        for (const auto& c:spec.at("steps")) {
            const double now=c.at("now");const auto op=c.at("op").get<std::string>();auto events=pip::Json::array();
            if (op=="ingest") events=perception.ingest(c.at("observation"),now);
            else if (op=="tick") events=perception.tick(now);
            else if (op!="snapshot") throw std::invalid_argument("Unknown perception replay command");
            results.push_back({{"events",events},{"snapshot",perception.snapshot(now)},{"trace",perception.drainTrace()}});
        }
        std::cout<<results.dump();
    } catch (const std::exception& e) { std::cerr<<e.what();return 1; }
}
