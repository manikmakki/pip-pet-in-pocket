#include "director.hpp"
#include <iostream>
int main() {
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            const auto spec=pip::Json::parse(line);const auto op=spec.at("op").get<std::string>();pip::Json result;
            if (op=="normalize") result=pip::normalizeDecision(spec.at("value"),spec.value("simulated",false));
            else if (op=="schema") result=pip::directorSchema(spec.at("base"),spec.at("request"));
            else if (op=="validate") result=pip::validateModelDecision(spec.at("value"),spec.at("request"));
            else if (op=="scripted") result=pip::scriptedDecision(spec.at("request"));
            else if (op=="fallback") result=pip::directorFallback(spec.at("request"));
            else if (op=="response") result=pip::modelResponse(spec.at("raw").get<std::string>(),spec.at("request"));
            else throw std::invalid_argument("Unknown operation");
            std::cout<<pip::Json({{"ok",true},{"value",result}}).dump(-1,' ',true)<<'\n';
        } catch (const std::exception& error) { std::cout<<pip::Json({{"ok",false},{"error",error.what()}}).dump(-1,' ',true)<<'\n'; }
    }
}
