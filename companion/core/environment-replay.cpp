#include "environment.hpp"
#include <iostream>
#include <memory>
int main() {
    try {
        pip::Json spec;std::cin>>spec;const auto policy=spec.value("policy",pip::Json());
        const std::string light=spec.value("light_source",std::string("fp4.light")),motion=spec.value("motion_source",std::string("fp4.accelerometer"));
        auto env=std::make_unique<pip::Environment>(spec.value("restored",pip::Json()),policy,light,motion);
        auto results=pip::Json::array();
        for (const auto& c:spec.at("steps")) {
            pip::Json result=nullptr;bool error=false;const double now=c.at("now");const auto op=c.at("op").get<std::string>();
            try {
                if (op=="controls") env->controls(now,c.at("foreground"),c.at("blocked"),c.at("quiet"));
                else if (op=="power") env->power(c.at("online"),now);
                else if (op=="observe") env->observe(c.at("observation"),now);
                else if (op=="tick") env->tick(now);
                else if (op=="claim") result=env->claim(c.at("id"),now,c.value("delivery",std::string("local")));
                else if (op=="reactions") result=env->takeReactions();
                else if (op=="restart") env=std::make_unique<pip::Environment>(c.value("restored",env->persistent()),policy,light,motion);
                else if (op=="sample") {
                    const double peak=c.value("peak",0.);
                    env->observe({{"source",light},{"kind","light"},{"at",now},{"confidence",.9},{"simulated",true},
                        {"value",c.value("light",.6)},{"delivery","on_change"}},now);
                    env->observe({{"source",motion},{"kind","motion"},{"at",now},{"confidence",.9},{"simulated",true},
                        {"value",{{"x",c.value("x",0.)},{"y",c.value("y",1.)},{"strength",std::min(1.,peak)}}},
                        {"features",{{"peak",peak},{"jerk",c.value("jerk",0.)},{"self_haptic",c.value("own",false)}}}},now);
                    env->tick(now);
                } else throw std::invalid_argument("Unknown environment replay command");
            } catch (const std::exception&) { error=true; }
            if (c.value("sample",true)) results.push_back({{"result",result},{"error",error},{"context",env->context()},
                {"persistent",env->persistent()},{"trace",env->trace()},{"reactions",env->pendingReactions()}});
        }
        std::cout<<results.dump();
    } catch (const std::exception& e) { std::cerr<<e.what();return 1; }
}
