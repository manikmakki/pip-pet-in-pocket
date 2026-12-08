#include "attention.hpp"
#include <iostream>
#include <memory>
int main() {
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            const auto spec=pip::Json::parse(line);const bool sim=spec.value("simulated",false),conversation=spec.value("conversation",false);
            const auto config=spec.value("perception_config",pip::Json());
            auto actor=std::make_unique<pip::Attention>(spec.value("start",0.),spec.value("restored",pip::Json()),config,sim,conversation);
            pip::Json requests=pip::Json::array(),outputs=pip::Json::array();
            for (const auto& event:spec.at("steps")) {
                const double now=event.at("now").get<double>();const auto op=event.at("op").get<std::string>();pip::Json value=nullptr;
                if (op=="step") value=actor->step(now,event.value("character",pip::Json::object()),event.value("quiet",false),event.value("body_available",true));
                else if (op=="take") { value=actor->takeRequest();if (!value.is_null()) requests.push_back(value); }
                else if (op=="complete") {
                    const auto request=requests.at(event.value("request",requests.size()-1));
                    const auto decision=event.contains("value")?event.at("value"):pip::scriptedDecision(request);
                    value=actor->complete(event.value("id",request.at("request_id").get<uint64_t>()),event.value("revision",request.at("revision").get<uint64_t>()),decision,event.value("error",pip::Json()));
                } else if (op=="observe") actor->observe(event.at("observation"),now);
                else if (op=="touch") actor->touch(event.at("event"),now);
                else if (op=="sync_touch") actor->syncTouch(event.at("touching").get<bool>(),now);
                else if (op=="converse") value=actor->converse(event.at("text").get<std::string>(),event.at("turn_id").get<std::string>(),now,event.value("visual",pip::Json()),event.value("camera_available",false),event.value("web_available",false),event.value("search_query",pip::Json()));
                else if (op=="cancel") actor->cancelConversation(now,event.value("turn_id",pip::Json()));
                else if (op=="conversation") value=actor->conversationStatus(event.at("turn_id").get<std::string>());
                else if (op=="begin_session") actor->beginSession(event.at("session_id").get<std::string>(),now);
                else if (op=="end_session") actor->endSession(now);
                else if (op=="web_result") value=actor->webResult(event.at("turn_id").get<std::string>(),event.at("result"),now);
                else if (op=="action_result") actor->actionResult(event.at("id").get<std::string>(),event.at("result"),now);
                else if (op=="environment") { actor->environment=event.at("value");actor->episodeAttention=event.value("episode_attention",false); }
                else if (op=="visual") actor->passiveVisual=event.at("value");
                else if (op=="timeout") actor->directorTimeout=event.at("seconds").get<double>();
                else if (op=="reconsider") actor->reconsider(event.at("reason").get<std::string>(),now,event.value("event",pip::Json()));
                else if (op=="director") actor->directorEnabled=event.at("enabled").get<bool>();
                else if (op=="trace") value=actor->drainTrace();
                else if (op=="ambient") value=actor->drainAmbient();
                else if (op=="restart") actor=std::make_unique<pip::Attention>(now,actor->persistent(event.value("saved_at",now)),config,sim,conversation);
                else if (op=="close") actor->close();
                else if (op=="pause") actor->pause(now);
                else if (op=="resume") actor->resume(now);
                else throw std::invalid_argument("Unknown replay operation");
                outputs.push_back({{"result",value},{"context",actor->context(now)},{"persistent",actor->persistent(now)}});
            }
            std::cout<<pip::Json({{"ok",true},{"value",outputs}}).dump(-1,' ',true)<<'\n';
        } catch (const std::exception& error) { std::cout<<pip::Json({{"ok",false},{"error",error.what()}}).dump(-1,' ',true)<<'\n'; }
    }
}
