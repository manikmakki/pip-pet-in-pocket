#include "visual-attention.hpp"
#include <iostream>
int main() {
    try {
        pip::Json spec;std::cin>>spec;pip::VisualAttention attention;pip::ArrivalVoice arrival;auto results=pip::Json::array();
        for (const auto& step:spec.at("steps")) {
            const double now=step.at("now");const std::string op=step.at("op");auto command=pip::Json();
            const auto c=step.value("controls",pip::Json::object());
            pip::VisualControls controls{c.value("touching",false),c.value("session",false),c.value("foreground",true),c.value("enabled",true)};
            if (op=="update") command=attention.update(step.at("observation"),now,controls);
            else if (op=="tick") command=attention.tick(now,controls);
            else if (op=="clear") attention.clear();
            else if (op=="interrupt") attention.interrupt();
            else if (op=="arrival_reset") arrival.reset();
            else if (op=="arrival") command=arrival.observe(step.at("at"),step.at("faces"),step.at("hands"),step.at("command"),now,step.value("allowed",true));
            else throw std::invalid_argument("Unknown visual replay command");
            results.push_back({{"command",command},{"snapshot",attention.snapshot(now)},{"arrival",arrival.inspect()}});
        }
        std::cout<<results.dump();
    } catch (const std::exception& e) { std::cerr<<e.what();return 1; }
}
