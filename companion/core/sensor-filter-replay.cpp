#include "sensor-filter.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec;std::cin>>spec;pip::SensorFilter filter;auto result=pip::Json::array();
        for (const auto& c:spec.at("steps")) {
            const auto op=c.at("op").get<std::string>();const double mono=c.at("mono"),epoch=1000+mono;pip::Json reading=nullptr;
            if (op=="motion") reading=filter.acceleration(c.at("x"),c.at("y"),c.at("z"),mono,epoch,c.value("own",false));
            else if (op=="light") reading=filter.light(c.at("lux"),mono,epoch);
            else if (op=="health") reading=filter.health(mono,epoch,c.value("connected",true));
            else if (op=="stop") reading=filter.disconnected(epoch);
            result.push_back({{"reading",reading},{"status",filter.status()}});
        }
        std::cout<<result.dump();
    } catch (const std::exception& e) { std::cerr<<e.what();return 1; }
}
