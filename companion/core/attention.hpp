#pragma once
#include "director.hpp"
#include "perception.hpp"
#include <optional>
#include <set>
#include <vector>

namespace pip {
Json validateAttentionPersistent(const Json& state);

// Single-threaded activity.py actor. Hosts supply clocks, factual observations,
// body outcomes and one asynchronous director worker. takeRequest/complete are
// the queue boundary; no platform/network operation runs inside this class.
// Existing Independent remains a separate local play owner, not duplicated here.
class Attention {
public:
    Attention(double now,const Json& restored=nullptr,const Json& perceptionConfig=nullptr,
              bool simulated=false,bool conversationEnabled=false);
    bool directorEnabled=true,episodeAttention=false;
    double directorTimeout=2;
    Json environment=nullptr,passiveVisual=nullptr;
    std::set<std::string> episodeSources={"fp4.light","fp4.accelerometer"};
    std::set<std::string> physicalSources={"evdev","qt-touch"};
    void observe(const Json& observation,double now);
    void touch(const Json& event,double now);
    void syncTouch(bool touching,double now);
    Json converse(const std::string& text,const std::string& turnId,double now,const Json& visual=nullptr,
                  bool cameraAvailable=false,bool webAvailable=false,const Json& searchQuery=nullptr);
    void cancelConversation(double now,const Json& turnId=nullptr);
    Json conversationStatus(const std::string& turnId) const;
    void beginSession(const std::string& id,double now);
    void endSession(double now);
    Json webResult(const std::string& turnId,const Json& result,double now);
    Json step(double now,const Json& characterContext,bool quiet=false,bool bodyAvailable=true);
    Json takeRequest();
    bool complete(uint64_t id,uint64_t revision,const Json& value,const Json& error=nullptr);
    void actionResult(const std::string& id,const Json& result,double now);
    Json context(double now) const;
    Json persistent(double now) const;
    Json drainTrace();
    Json drainAmbient();
    void reconsider(const std::string& reason,double now,const Json& event=nullptr);
    void close();
    // Foreground-host extension: freeze relative deadlines, retain only ordinary
    // temporary history, and require fresh observations on re-entry.
    void pause(double now);
    void resume(double now);
    void configurePerception(const Json& config,double now);
private:
    bool simulated_,conversationEnabled_,available_=false,touching_=false,closed_=false;
    Json activity_=nullptr,suspended_=nullptr,wakeOn_=Json::array(),reviewAt_=nullptr;
    std::string summary_="Waiting for the first director opportunity.";
    Json episodes_=Json::array(),lastError_=nullptr,trace_=Json::array(),reason_="startup",results_=Json::array();
    std::vector<std::pair<Json,Json>> pending_;
    Json inFlight_=nullptr,request_=nullptr,completed_=nullptr,restoredElapsed_=nullptr;
    uint64_t revision_=0,requestNumber_=0,actionNumber_=0;
    Json actions_=Json::object(),conversation_=nullptr,history_=Json::array(),replies_=Json::object();
    Json session_=nullptr,sessionPrior_=nullptr,cameraRequested_=false,webRequested_=nullptr,ambient_=Json::array();
    double clock_;
    Perception perception_;
    Json perceptionConfig_,pausedAt_=nullptr,pausedReview_=nullptr;
    void note(double now,const char* kind,Json fields=Json::object());
    void wake(const std::string& reason,double now,const Json& event=nullptr);
    void events(const Json& events,double now);
    void advanceWork(double now);
    void request(double now,const Json& characterContext);
    Json apply(const Json& decision,double now,bool quiet,bool bodyAvailable);
    void remember(const std::string& turnId,Json value);
};
}
