#include "attention.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <locale>
#include <sstream>
#include <stdexcept>

namespace pip {
namespace {
void require(bool value,const char* message) { if (!value) throw std::invalid_argument(message); }
bool truth(const Json& value) {
    if (value.is_null()) return false;
    if (value.is_boolean()) return value.get<bool>();
    if (value.is_number()) return value.get<double>()!=0;
    if (value.is_string()) return !value.get_ref<const std::string&>().empty();
    return !value.empty();
}
double number(const Json& value,double low,double high,const char* name) {
    require(value.is_number(),name);const double n=value.get<double>();require(std::isfinite(n)&&n>=low&&n<=high,name);return n;
}
std::string text(const Json& value,size_t limit,const char* name) {
    require(value.is_string(),name);const auto s=value.get<std::string>();
    const auto n=std::count_if(s.begin(),s.end(),[](unsigned char c) { return (c&0xc0)!=0x80; });
    require(n>0&&static_cast<size_t>(n)<=limit,name);return s;
}
bool space(unsigned p) { return (p>=9&&p<=13)||(p>=28&&p<=32)||p==0x85||p==0xa0||p==0x1680||
    (p>=0x2000&&p<=0x200a)||p==0x2028||p==0x2029||p==0x202f||p==0x205f||p==0x3000; }
std::string strip(const std::string& value) {
    size_t begin=value.size(),end=0;
    for (size_t at=0;at<value.size();) {
        const size_t start=at;unsigned p=static_cast<unsigned char>(value[at++]);
        if (p>=0xc0) {
            const size_t length=p<0xe0?2:p<0xf0?3:4;p&=length==2?0x1f:length==3?0xf:7;
            for (size_t i=1;i<length;++i) { require(at<value.size(),"Invalid Unicode text");p=(p<<6)|(static_cast<unsigned char>(value[at++])&0x3f); }
        }
        if (!space(p)) { begin=std::min(begin,start);end=at; }
    }
    return end>begin?value.substr(begin,end-begin):"";
}
void bound(Json& list,size_t count) { while (list.size()>count) list.erase(list.begin()); }
std::string trunc(const std::string& value,size_t limit) {
    size_t n=0,at=0;while (at<value.size()) {
        if ((static_cast<unsigned char>(value[at])&0xc0)!=0x80&&n++==limit) break;
        ++at;
    }
    return value.substr(0,at);
}
std::string general(double n) { std::ostringstream out;out.imbue(std::locale::classic());out<<std::setprecision(6)<<std::defaultfloat<<n;return out.str(); }
const Json expressions=Json::array({"content","curious","focused","happy","neutral","playful","sad","sleepy","surprised"});
}

Json validateAttentionPersistent(const Json& state) {
    require(state.is_object()&&(state.value("version",Json())==1||state.value("version",Json())==true),"Unsupported activity state");
    const auto sim=state.value("simulated",Json(false));require(sim.is_boolean(),"Invalid simulation flag");const bool simulated=sim.get<bool>();
    const auto normalized=normalizeDecision({{"operation","rest"},{"summary",state.value("summary",Json("Waiting for fresh observations."))},
        {"wake_on",state.value("wake_on",Json::array())}},simulated);
    Json result={{"version",1},{"saved_at",number(state.value("saved_at",Json()),0,1e12,"Invalid saved time")},{"simulated",simulated},
        {"activity",nullptr},{"suspended",nullptr},{"wake_on",normalized.at("wake_on")},{"review_remaining",nullptr},
        {"summary",normalized.at("summary")},{"episodes",Json::array()}};
    for (const auto* key:{"activity","suspended"}) if (!state.value(key,Json()).is_null())
        result[key]=normalizeDecision({{"operation","start"},{"summary","Validate pursuit."},{"activity",state.at(key)}},simulated).at("activity");
    if (!state.value("review_remaining",Json()).is_null()) result["review_remaining"]=number(state.at("review_remaining"),0,86400,"Invalid review delay");
    const auto episodes=state.value("episodes",Json::array());require(episodes.is_array()&&episodes.size()<=12,"Invalid activity episodes");
    for (const auto& episode:episodes) {
        require(episode.is_object(),"Invalid activity episode");
        result["episodes"].push_back({{"at",number(episode.value("at",Json()),0,1e12,"Invalid episode time")},
            {"summary",text(episode.value("summary",Json()),512,"Invalid episode summary")}});
    }
    return result;
}
Attention::Attention(double now,const Json& restored,const Json& config,bool simulated,bool conversationEnabled):
    simulated_(simulated),conversationEnabled_(conversationEnabled),clock_(now),perception_(config),perceptionConfig_(config) {
    require(std::isfinite(now),"Invalid attention clock");
    if (!restored.is_null()) {
        const auto data=validateAttentionPersistent(restored);require(data.at("simulated")==simulated_,"Cannot mix simulation and production activity memories");
        activity_=data.at("activity");suspended_=data.at("suspended");wakeOn_=data.at("wake_on");summary_=data.at("summary").get<std::string>();episodes_=data.at("episodes");
        restoredElapsed_=std::max(0.,now-data.at("saved_at").get<double>());
        if (!data.at("review_remaining").is_null()) reviewAt_=now+std::max(.1,data.at("review_remaining").get<double>());
        note(now,"restore",{{"elapsed",restoredElapsed_},{"summary","Fresh observations required; no offline events reconstructed."}});
    }
    wake("startup",now);
}
void Attention::note(double now,const char* kind,Json fields) {
    fields["at"]=now;fields["kind"]=kind;fields["simulated"]=simulated_;trace_.push_back(fields);bound(trace_,256);
}
Json Attention::drainTrace() { auto value=trace_;trace_=Json::array();return value; }
Json Attention::drainAmbient() { auto value=ambient_;ambient_=Json::array();return value; }
void Attention::wake(const std::string& reason,double now,const Json& event) {
    if (!event.is_null()) {
        const Json key=Json::array({event.at("type"),event.value("source",Json(""))});
        const auto found=std::find_if(pending_.begin(),pending_.end(),[&](const auto& item) { return item.first==key; });
        if (found!=pending_.end()) found->second=event;else pending_.emplace_back(key,event);
        while (pending_.size()>16) pending_.erase(pending_.begin());
    }
    if (reason=="environment"&&!conversation_.is_null()&&!inFlight_.is_null()&&inFlight_.value("conversation_turn_id",Json())==conversation_.at("turn_id")) {
        note(now,"coalesced",{{"reason","Keep the explicit conversation response; reconsider environmental changes afterward."}});return;
    }
    ++revision_;if (reason=="touch"||reason_!="touch") reason_=reason;
    note(now,"wake",{{"reason",reason},{"revision",revision_}});
}
void Attention::reconsider(const std::string& reason,double now,const Json& event) { wake(reason,now,event); }
void Attention::beginSession(const std::string& id,double now) {
    text(id,64,"Invalid session id");if (session_==id) return;if (truth(session_)) endSession(now);
    sessionPrior_=persistent(now);cancelConversation(now);session_=id;history_=Json::array();replies_=Json::object();++revision_;
}
void Attention::endSession(double now) {
    if (session_.is_null()) return;
    cancelConversation(now);activity_=sessionPrior_.at("activity");suspended_=sessionPrior_.at("suspended");wakeOn_=sessionPrior_.at("wake_on");
    summary_=sessionPrior_.at("summary").get<std::string>();episodes_=sessionPrior_.at("episodes");
    reviewAt_=sessionPrior_.at("review_remaining").is_null()?Json():Json(now+sessionPrior_.at("review_remaining").get<double>());
    session_=nullptr;sessionPrior_=nullptr;history_=Json::array();replies_=Json::object();results_=Json::array();trace_=Json::array();
    cameraRequested_=false;webRequested_=nullptr;wake("startup",now);
}
Json Attention::converse(const std::string& raw,const std::string& turnId,double now,const Json& visual,bool cameraAvailable,bool webAvailable,const Json& searchQuery) {
    require(conversationEnabled_&&pausedAt_.is_null(),"Conversation is not enabled");const auto value=strip(text(raw,1000,"Invalid conversation text"));require(!value.empty(),"Conversation text is empty");
    text(turnId,64,"Invalid turn id");Json query=nullptr;
    if (!searchQuery.is_null()) {
        require(webAvailable,"Search unavailable");query=normalizeDecision({{"operation","rest"},{"summary","Validate query."},{"web",{{"query",searchQuery}}}},simulated_).at("web").at("query");
    }
    const auto previous=conversationStatus(turnId);
    if (previous.at("status")!="unknown"&&!(truth(cameraRequested_)&&truth(conversation_)&&conversation_.at("turn_id")==turnId&&truth(visual))) return previous;
    cancelConversation(now);replies_.erase(turnId);cameraRequested_=false;webRequested_=nullptr;
    conversation_={{"turn_id",turnId},{"text",value},{"at",now},{"visual",visual},{"camera_available",cameraAvailable},{"web_available",webAvailable},{"web",nullptr}};
    wake("conversation",now);if (!query.is_null()) { webRequested_={{"query",query}};reason_=nullptr; }
    return conversationStatus(turnId);
}
Json Attention::webResult(const std::string& turnId,const Json& result,double now) {
    require(truth(conversation_)&&conversation_.at("turn_id")==turnId&&truth(webRequested_),"No matching pending web request");
    require(result.at("query")==webRequested_.at("query"),"Search query mismatch");conversation_["web"]=result;webRequested_=nullptr;wake("conversation",now);return conversationStatus(turnId);
}
void Attention::remember(const std::string& turnId,Json value) { value["turn_id"]=turnId;replies_[turnId]=value;bound(replies_,8); }
void Attention::cancelConversation(double now,const Json& turnId) {
    if (conversation_.is_null()||(!turnId.is_null()&&conversation_.at("turn_id")!=turnId)) return;
    remember(conversation_.at("turn_id").get<std::string>(),{{"status","cancelled"}});conversation_=nullptr;cameraRequested_=false;webRequested_=nullptr;++revision_;
    if (reason_=="conversation") reason_=pending_.empty()?Json():Json("environment");
    note(now,"conversation_cancelled",{{"reason","A newer interaction superseded the pending reply."}});
}
Json Attention::conversationStatus(const std::string& turnId) const {
    if (!conversation_.is_null()&&conversation_.at("turn_id")==turnId) {
        if (truth(webRequested_)) return {{"turn_id",turnId},{"status","web_requested"},{"web",webRequested_}};
        if (truth(cameraRequested_)) return {{"turn_id",turnId},{"status","camera_requested"},{"camera",cameraRequested_}};
        return {{"turn_id",turnId},{"status",truth(inFlight_)&&inFlight_.value("conversation_turn_id",Json())==turnId?"thinking":"queued"}};
    }
    return replies_.value(turnId,Json({{"turn_id",turnId},{"status","unknown"}}));
}
void Attention::events(const Json& values,double now) {
    for (const auto& event:values) {
        const auto source=event.value("source",std::string());const auto kind=event.value("type",std::string());
        if (episodeAttention&&episodeSources.count(source)&&(kind=="light.changed"||kind=="motion.changed")) {
            note(now,"attention",{{"event",event},{"wake",false},{"reason","Learned environmental episodes own this source; raw observations remain available."}});continue;
        }
        const bool relevant=std::find(wakeOn_.begin(),wakeOn_.end(),kind)!=wakeOn_.end();const double salience=event.value("salience",0.);
        const bool shouldWake=salience>=.5||(relevant&&salience>=.15&&!truth(event.value("habituated",Json())));
        note(now,"attention",{{"event",event},{"wake",shouldWake},{"reason",shouldWake?"meaningful subscribed or salient change":"below attention threshold or habituated"}});
        if (shouldWake) wake("environment",now,event);
    }
}
void Attention::observe(const Json& observation,double now) {
    if (!pausedAt_.is_null()) return;
    require(!closed_,"Activity runtime is closed");require(observation.is_object(),"Observation must be an object");
    require(!truth(observation.value("simulated",Json()))||simulated_,"Simulated observations require isolated simulation mode");
    auto value=observation;if (!value.contains("simulated")) value["simulated"]=false;if (simulated_) value["simulated"]=true;
    note(now,"observation",{{"observation",value}});events(perception_.ingest(value,now),now);
}
void Attention::touch(const Json& event,double now) {
    if (!pausedAt_.is_null()) return;
    const auto source=event.value("source",std::string());const bool synthetic=source=="simulation"||source=="simulated"||source=="replay";
    if (!physicalSources.count(source)&&!(simulated_&&synthetic)) { note(now,"attention",{{"wake",false},{"reason","Ignoring nonphysical control touch."}});return; }
    const auto kind=event.value("event",event.value("kind",std::string()));
    if (kind=="contact") { touching_=true;++revision_;note(now,"attention",{{"wake",false},{"reason","Physical contact interrupts; wait for release."},{"revision",revision_}}); }
    else if (kind=="tap"||kind=="double_tap"||kind=="stroke"||kind=="hold") {
        touching_=false;wake("touch",now,{{"type","touch"},{"source","touch"},{"at",now},{"gesture",kind},{"simulated",simulated_}});
    }
}
void Attention::syncTouch(bool touching,double now) {
    if (touching==touching_) return;
    touching_=touching;
    if (touching) { ++revision_;note(now,"attention",{{"wake",false},{"reason","Body snapshot recovered contact; wait for release."},{"revision",revision_}}); }
    else wake("touch",now,{{"type","touch"},{"source","body_snapshot"},{"at",now},{"gesture","release_recovered"},{"recovered",true},{"simulated",simulated_}});
}
void Attention::advanceWork(double now) {
    const double elapsed=std::max(0.,now-clock_);clock_=std::max(clock_,now);
    if (touching_||!available_||!truth(activity_)||activity_.at("kind")!="simulated_work") return;
    const double duration=activity_.at("duration").get<double>();const double remaining=std::max(0.,activity_.value("remaining",duration)-elapsed);
    activity_["remaining"]=remaining;const auto percent=static_cast<long>(std::nearbyint(100*(1-remaining/duration)));
    activity_["progress"]="Simulated progress: "+std::to_string(percent)+"%.";
    if (remaining==0) {
        Json result={{"id",activity_.at("id")},{"kind","simulated_work"},{"status","completed"},{"simulated",true},
            {"summary","Labelled mock pursuit completed; no external work performed."}};
        results_.push_back(result);bound(results_,8);note(now,"completion",{{"result",result}});activity_=nullptr;wake("task_completed",now);
    }
}
void Attention::request(double now,const Json& characterContext) {
    ++requestNumber_;Json changes=Json::array();for (const auto& item:pending_) changes.push_back(item.second);
    Json memories=Json::array();for (size_t i=episodes_.size()>8?episodes_.size()-8:0;i<episodes_.size();++i) memories.push_back(episodes_[i]);
    request_={{"request_id",requestNumber_},{"revision",revision_},{"environment",environment},{"at",now},{"wake_reason",reason_},{"changes",changes},
        {"observations",perception_.snapshot(now)},{"activity",activity_},{"suspended",suspended_},{"wake_on",wakeOn_},
        {"review_after_remaining",reviewAt_.is_null()?Json():Json(std::max(.1,reviewAt_.get<double>()-now))},{"results",results_},{"memories",memories},
        {"character",characterContext},{"simulated",simulated_},{"restored_elapsed_seconds",restoredElapsed_},
        {"conversation",conversationEnabled_?Json({{"session_id",session_},{"current",conversation_},{"recent",truth(conversation_)?history_:Json::array()}}):Json()},
        {"capabilities",{{"observe",true},{"expressions",expressions},{"wait",true},{"rest",true},{"simulated_work",simulated_},{"speech",conversationEnabled_&&!conversation_.is_null()}}}};
    if (!conversation_.is_null()&&passiveVisual.is_object()&&passiveVisual.value("available",Json())==true&&passiveVisual.contains("at")&&
        (passiveVisual.at("at").is_number()||passiveVisual.at("at").is_boolean())) {
        const double at=passiveVisual.at("at").is_boolean()?(passiveVisual.at("at").get<bool>()?1.:0.):passiveVisual.at("at").get<double>();
        if (now-at>=0&&now-at<3) {
            auto visual=Json::object();for (const auto* key:{"at","available","faces","hands","attention"}) if (passiveVisual.contains(key)) visual[key]=passiveVisual.at(key);
            request_["passive_visual"]=visual;
        }
    }
    pending_.clear();reason_=nullptr;restoredElapsed_=nullptr;
    inFlight_={{"id",requestNumber_},{"revision",revision_},{"at",now},{"timed_out",false},
        {"conversation_turn_id",truth(conversation_)?conversation_.at("turn_id"):Json()},{"results",results_}};
    auto inspected=request_;auto& conversation=inspected["conversation"];
    if (truth(conversation)&&truth(conversation.at("current"))&&truth(conversation.at("current").at("web"))) {
        auto& web=conversation["current"]["web"];web={{"query",web.at("query")},{"error",web.at("error")},
            {"evidence","Page text omitted from trace; transient director input only."}};
    }
    note(now,"request",{{"request",inspected}});
}
Json Attention::takeRequest() { auto value=request_;request_=nullptr;return value; }
bool Attention::complete(uint64_t id,uint64_t revision,const Json& value,const Json& error) {
    if (!completed_.is_null()||!pausedAt_.is_null()) return false;
    completed_={{"id",id},{"revision",revision},{"value",value},{"error",error}};return true;
}
Json Attention::apply(const Json& decision,double now,bool quiet,bool bodyAvailable) {
    const auto ambient=decision.value("ambient_reply",Json());
    if (!ambient.is_null()) {
        const auto env=truth(environment)?environment:Json::object();const auto episodes=env.value("episodes",Json::array());Json eligible=nullptr;
        for (const auto& episode:episodes) if (episode.at("id")==ambient.at("episode_id")&&!truth(episode.at("acknowledged"))&&now<=episode.at("expires_at").get<double>()) { eligible=episode;break; }
        if (truth(eligible)&&bodyAvailable&&!quiet&&!truth(session_)&&!truth(conversation_)&&!touching_&&!truth(env.value("speech_blocked",Json(true)))) {
            auto result=ambient;result["expires_at"]=eligible.at("expires_at");ambient_.push_back(result);bound(ambient_,4);
        }
    }
    const auto reply=decision.at("reply");
    if (truth(decision.value("web",Json()))) {
        require(truth(conversation_)&&truth(conversation_.at("web_available"))&&!truth(conversation_.at("web")),"Search requires an eligible conversation");
        webRequested_=decision.at("web");return Json::array();
    }
    if (truth(decision.value("camera",Json()))) {
        require(!conversation_.is_null()&&truth(conversation_.at("camera_available"))&&reply.is_null()&&
            !(decision.at("camera")=="open"&&truth(session_))&&!(decision.at("camera")=="capture"&&!truth(session_)),"Camera opening requires an eligible conversation");
        cameraRequested_=decision.at("camera");return Json::array();
    }
    require(reply.is_null()||(!conversation_.is_null()&&reply.at("turn_id")==conversation_.at("turn_id")),"Speech requires the current explicit conversation turn");
    require(conversation_.is_null()||!reply.is_null(),"The explicit conversation needs a reply");
    if (conversation_.is_null()) {
        const auto operation=decision.at("operation");const auto incoming=decision.at("activity");
        if (operation=="suspend") {
            if (truth(activity_)&&activity_.at("kind")!="rest"&&suspended_.is_null()) suspended_=activity_;
            activity_=incoming;
        } else if (operation=="start") activity_=incoming;
        else if (operation=="continue"&&!incoming.is_null()) {
            require(!activity_.is_null()&&incoming.at("id")==activity_.at("id"),"Continue cannot replace the active activity");
            for (const auto* key:{"goal","progress"}) if (incoming.contains(key)) activity_[key]=incoming.at(key);
        } else if (operation=="resume") {
            require(!suspended_.is_null(),"There is no suspended pursuit to resume");activity_=suspended_;suspended_=nullptr;
        } else if (operation=="finish") activity_=nullptr;
        else if (operation=="rest") activity_={{"id","rest"},{"goal","Rest while sensing remains active."},{"kind","rest"},
            {"progress","Waiting for a relevant change."},{"simulated",simulated_}};
        wakeOn_=decision.at("wake_on");reviewAt_=decision.at("review_after").is_null()?Json():Json(now+decision.at("review_after").get<double>());
        summary_=decision.at("summary").get<std::string>();episodes_.push_back({{"at",now},{"summary",summary_}});bound(episodes_,12);
        available_=true;lastError_=nullptr;clock_=now;
        note(now,"decision",{{"operation",operation},{"summary",summary_},{"wake_on",wakeOn_},{"review_at",reviewAt_}});
        note(now,"activity",{{"activity",activity_},{"suspended",suspended_}});
    }
    if (!reply.is_null()) {
        std::string label;const auto visual=conversation_.at("visual");
        if (truth(visual)) label=" [Image: "+visual.at("facing").get<std::string>()+" camera, captured "+visual.at("captured_at").dump()+"; earlier observation, not live video.]";
        history_.push_back({{"role","user"},{"content",conversation_.at("text").get<std::string>()+label}});
        history_.push_back({{"role","assistant"},{"content",reply.at("text")}});bound(history_,8);
        const auto web=conversation_.at("web");auto sources=Json::array();
        if (truth(web)) for (const auto& result:web.at("results")) {
            bool read=false;for (const auto& page:web.at("pages")) if (page.value("requested_url",page.at("url"))==result.at("url")) read=true;
            sources.push_back({{"title",result.at("title")},{"url",result.at("url")},{"read",read}});
        }
        remember(reply.at("turn_id").get<std::string>(),{{"status","ready"},{"text",reply.at("text")},{"sources",sources}});
        conversation_=nullptr;if (!pending_.empty()) reason_="environment";note(now,"conversation_ready",{{"turn_id",reply.at("turn_id")}});
    }
    auto outputs=Json::array();
    for (const auto& action:decision.at("actions")) {
        const auto id="action-"+std::to_string(++actionNumber_);
        auto output=action;output["id"]=id;output["command"]="offer "+action.at("expression").get<std::string>()+" "+general(action.at("duration").get<double>())+" "+
            general(action.at("x").get<double>())+" "+general(action.at("y").get<double>());output["simulated"]=simulated_;
        actions_[id]=revision_;bound(actions_,32);note(now,"action",output);
        if (quiet||!bodyAvailable||touching_) actionResult(id,{{"accepted",false},{"reason",quiet?"quiet":"body unavailable or physical touch"}},now);
        else outputs.push_back(output);
    }
    return outputs;
}
Json Attention::step(double now,const Json& characterContext,bool quiet,bool bodyAvailable) {
    auto outputs=Json::array();if (closed_||!pausedAt_.is_null()) return outputs;
    events(perception_.tick(now),now);advanceWork(now);
    if (truth(inFlight_)) {
        const double timeout=number(directorTimeout,.05,30,"Invalid director timeout");
        if (now-inFlight_.at("at").get<double>()>=timeout&&!inFlight_.at("timed_out").get<bool>()) {
            inFlight_["timed_out"]=true;available_=false;lastError_="Director response timed out; local behavior remains available.";note(now,"error",{{"error",lastError_}});
        }
    }
    if (!completed_.is_null()) {
        const auto completed=completed_;completed_=nullptr;const auto inFlight=inFlight_;inFlight_=nullptr;
        if (inFlight.is_null()||completed.at("id")!=inFlight.at("id")||completed.at("revision")!=revision_||truth(inFlight.at("timed_out"))||touching_) {
            note(now,"stale",{{"request_id",completed.at("id")},{"revision",completed.at("revision")},{"current_revision",revision_},
                {"reason","Superseded, interrupted, or timed out result discarded."}});if (!conversation_.is_null()) reason_="conversation";
        } else if (truth(completed.at("error"))) {
            available_=false;lastError_=completed.at("error");note(now,"error",{{"error",lastError_}});
        } else {
            try {
                outputs=apply(normalizeDecision(completed.at("value"),simulated_),now,quiet,bodyAvailable);
                auto keep=Json::array();for (const auto& result:results_) if (std::find(inFlight.at("results").begin(),inFlight.at("results").end(),result)==inFlight.at("results").end()) keep.push_back(result);
                results_=keep;
            } catch (const std::exception& error) { available_=false;lastError_=error.what();note(now,"error",{{"error",lastError_}}); }
        }
    }
    if (!reviewAt_.is_null()&&now>=reviewAt_.get<double>()) { reviewAt_=nullptr;wake("review",now); }
    if (directorEnabled&&inFlight_.is_null()&&!reason_.is_null()&&!touching_&&!truth(cameraRequested_)&&!truth(webRequested_)&&(!truth(session_)||!conversation_.is_null())) request(now,characterContext);
    return outputs;
}
void Attention::actionResult(const std::string& id,const Json& result,double now) {
    if (!actions_.contains(id)) return;
    const auto revision=actions_.at(id);actions_.erase(id);const auto accepted=result.value("accepted",Json());
    Json safe={{"accepted",accepted.is_boolean()&&accepted.get<bool>()},{"reason",nullptr}};
    const auto reason=result.value("reason",Json(truth(accepted)?"accepted":"declined"));
    const auto string=reason.is_string()?reason.get<std::string>():reason.is_null()?"None":reason.is_boolean()?(reason.get<bool>()?"True":"False"):reason.dump();
    safe["reason"]=trunc(string,256);note(now,"action_result",{{"id",id},{"result",safe},{"superseded",revision!=revision_}});
    safe["id"]=id;safe["kind"]="expression";safe["simulated"]=simulated_;results_.push_back(safe);bound(results_,8);
}
Json Attention::context(double now) const {
    Json baseline=nullptr;if (available_&&!activity_.is_null()&&!touching_) {
        const auto kind=activity_.at("kind");baseline=kind=="observe"?"neutral":kind=="simulated_work"?"focused":"sleepy";
    }
    return {{"available",available_},{"busy",!inFlight_.is_null()},{"activity",activity_},{"suspended",suspended_},{"wake_on",wakeOn_},
        {"review_at",reviewAt_},{"summary",summary_},{"baseline",baseline},{"revision",revision_},{"last_error",lastError_},{"simulated",simulated_},
        {"perception",perception_.snapshot(now)},{"episodes",episodes_},{"trace_count",trace_.size()},{"session",session_},{"touching",touching_},{"independent",nullptr}};
}
Json Attention::persistent(double now) const {
    if (truth(session_)) { auto value=sessionPrior_;value["saved_at"]=now;return validateAttentionPersistent(value); }
    return validateAttentionPersistent({{"version",1},{"saved_at",now},{"simulated",simulated_},{"activity",activity_},{"suspended",suspended_},
        {"wake_on",wakeOn_},{"review_remaining",!pausedAt_.is_null()?pausedReview_:reviewAt_.is_null()?Json():Json(std::max(0.,reviewAt_.get<double>()-now))},{"summary",summary_},{"episodes",episodes_}});
}
void Attention::close() { closed_=true; }
void Attention::pause(double now) {
    if (!pausedAt_.is_null()) return;
    if (!session_.is_null()) endSession(now);
    cancelConversation(now);pausedReview_=reviewAt_.is_null()?Json():Json(std::max(0.,reviewAt_.get<double>()-now));pausedAt_=now;
    inFlight_=nullptr;request_=nullptr;completed_=nullptr;pending_.clear();results_=Json::array();actions_=Json::object();touching_=false;
    perception_=Perception(perceptionConfig_);passiveVisual=nullptr;environment=nullptr;trace_=Json::array();
}
void Attention::resume(double now) {
    if (pausedAt_.is_null()) return;
    restoredElapsed_=std::max(0.,now-pausedAt_.get<double>());reviewAt_=pausedReview_.is_null()?Json():Json(now+pausedReview_.get<double>());
    pausedAt_=nullptr;pausedReview_=nullptr;clock_=now;available_=false;lastError_=nullptr;wake("startup",now);
}
void Attention::configurePerception(const Json& config,double now) {
    if (config==perceptionConfig_) return;
    perception_=Perception(config);perceptionConfig_=config;pending_.clear();wake("startup",now);
}
}
