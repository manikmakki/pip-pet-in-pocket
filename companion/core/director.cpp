#include "director.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include <stdexcept>

namespace pip {
namespace {
const std::set<std::string> operations={"start","continue","suspend","resume","finish","rest"};
const std::set<std::string> expressions={"neutral","curious","happy","content","surprised","focused","sleepy","sad","playful"};
const std::set<std::string> wakes={"light.changed","motion.changed","presence.arrived","presence.left","source.unknown","touch"};
void require(bool ok,const char* message) { if (!ok) throw std::invalid_argument(message); }
bool truth(const Json& value) {
    if (value.is_null()) return false;
    if (value.is_boolean()) return value.get<bool>();
    if (value.is_number()) return value.get<double>()!=0;
    if (value.is_string()) return !value.get_ref<const std::string&>().empty();
    return !value.empty();
}
Json get(const Json& value,const char* key,const Json& fallback=nullptr) {
    require(value.is_object(),"Expected an object");return value.value(key,fallback);
}
std::string text(const Json& value,size_t limit,const char* message) {
    require(value.is_string(),message);const auto result=value.get<std::string>();
    const auto size=std::count_if(result.begin(),result.end(),[](unsigned char c) { return (c&0xc0)!=0x80; });
    require(size>0&&static_cast<size_t>(size)<=limit,message);return result;
}
double number(const Json& value,double low,double high,const char* message) {
    require(value.is_number(),message);const double n=value.get<double>();
    require(std::isfinite(n)&&n>=low&&n<=high,message);return n;
}
bool member(const std::set<std::string>& values,const Json& value) { return value.is_string()&&values.count(value.get<std::string>()); }
bool space(unsigned p) {
    return (p>=9&&p<=13)||(p>=28&&p<=32)||p==0x85||p==0xa0||p==0x1680||
        (p>=0x2000&&p<=0x200a)||p==0x2028||p==0x2029||p==0x202f||p==0x205f||p==0x3000;
}
std::string words(const std::string& value) {
    std::string result;bool separated=false;
    for (size_t at=0;at<value.size();) {
        const size_t begin=at;unsigned p=static_cast<unsigned char>(value[at++]);
        if (p>=0xc0) {
            const size_t length=p<0xe0?2:p<0xf0?3:4;p&=length==2?0x1f:length==3?0xf:7;
            for (size_t i=1;i<length;++i) { require(at<value.size(),"Invalid Unicode text");p=(p<<6)|(static_cast<unsigned char>(value[at++])&0x3f); }
        }
        if (space(p)) { separated=!result.empty();continue; }
        if (separated) result+=' ';
        separated=false;result.append(value,begin,at-begin);
    }
    return result;
}
Json activity(const Json& value,bool simulated) {
    require(value.is_object(),"Activity must be an object");const auto kind=get(value,"kind");
    require(kind=="observe"||kind=="simulated_work"||kind=="rest","Unknown activity kind");
    require(kind!="simulated_work"||simulated,"Simulated work requires an isolated simulation");
    Json result={{"id",text(get(value,"id"),64,"Invalid activity id")},{"goal",text(get(value,"goal"),256,"Invalid activity goal")},
        {"kind",kind},{"progress",text(get(value,"progress","Not started."),256,"Invalid activity progress")},{"simulated",simulated}};
    if (value.contains("duration")) result["duration"]=number(value["duration"],.1,3600,"Invalid activity duration");
    if (value.contains("remaining")) result["remaining"]=number(value["remaining"],0,3600,"Invalid remaining duration");
    require(kind!="simulated_work"||result.contains("duration"),"Simulated work needs a finite duration");return result;
}
Json subscriptions(const Json& value) {
    require(value.is_array()&&value.size()<=wakes.size(),"Invalid wake subscriptions");std::set<std::string> unique;
    for (const auto& item:value) { require(member(wakes,item),"Unknown wake subscription");unique.insert(item.get<std::string>()); }
    return unique;
}
Json current(const Json& request) {
    const auto conversation=get(request,"conversation");return truth(conversation)?get(conversation,"current"):Json();
}
struct Tools { bool open=false,capture=false,web=false; };
Tools tools(const Json& request) {
    const auto turn=current(request);if (!truth(turn)) return {};
    const auto conversation=request.at("conversation");const auto session=get(conversation,"session_id");
    const auto visual=get(turn,"visual");const auto web=get(turn,"web");const bool camera=truth(get(turn,"camera_available"));
    Tools result{camera&&!truth(session)&&!truth(visual),camera&&truth(session)&&!truth(truth(visual)?get(visual,"fresh"):Json()),
        truth(get(turn,"web_available"))&&web.is_null()};
    if (!web.is_null()) result.open=result.capture=false;
    return result;
}
Json with(Json base,const Json& patch) { base.update(patch);return base; }
}

Json normalizeDecision(const Json& value,bool simulated) {
    require(value.is_object()&&member(operations,get(value,"operation")),"Invalid director operation");
    Json result={{"operation",value.at("operation")},{"activity",nullptr},{"wake_on",subscriptions(get(value,"wake_on",Json::array()))},
        {"review_after",nullptr},{"summary",text(get(value,"summary"),512,"Invalid decision summary")},{"actions",Json::array()},
        {"reply",nullptr},{"camera",get(value,"camera")},{"web",nullptr},{"ambient_reply",nullptr}};
    require(result["camera"].is_null()||result["camera"]=="open"||result["camera"]=="capture","Invalid camera action");
    const auto web=get(value,"web");
    if (!web.is_null()) {
        require(web.is_object()&&!truth(result["camera"])&&get(value,"reply").is_null(),"Invalid web request");
        const auto query=words(text(get(web,"query"),256,"Invalid web query"));require(!query.empty(),"Empty web query");result["web"]={{"query",query}};
    }
    const auto ambient=get(value,"ambient_reply");
    if (!ambient.is_null()) {
        require(ambient.is_object(),"Invalid ambient reply");result["ambient_reply"]={{"episode_id",text(get(ambient,"episode_id"),64,"Invalid episode id")},
            {"text",text(get(ambient,"text"),180,"Invalid ambient reply")}};
    }
    if (!get(value,"activity").is_null()) result["activity"]=activity(value.at("activity"),simulated);
    require((result["operation"]!="start"&&result["operation"]!="suspend")||!result["activity"].is_null(),"Starting or suspending needs an activity");
    if (!get(value,"review_after").is_null()) result["review_after"]=number(value.at("review_after"),.1,86400,"Invalid review delay");
    const auto actions=get(value,"actions",Json::array());require(actions.is_array()&&actions.size()<=2,"At most two expressive actions per decision");
    for (const auto& action:actions) {
        require(action.is_object()&&member(expressions,get(action,"expression")),"Invalid expressive action");
        result["actions"].push_back({{"expression",action.at("expression")},{"duration",number(get(action,"duration",1),.1,8,"Invalid expression duration")},
            {"x",number(get(action,"x",0),-1,1,"Invalid gaze x")},{"y",number(get(action,"y",0),-1,1,"Invalid gaze y")}});
    }
    const auto reply=get(value,"reply");
    if (!reply.is_null()) {
        require(reply.is_object(),"Invalid conversation reply");result["reply"]={{"turn_id",text(get(reply,"turn_id"),64,"Invalid turn id")},
            {"text",text(get(reply,"text"),400,"Invalid spoken reply")}};
    }
    return result;
}

Json directorSchema(const Json& base,const Json& request) {
    auto result=base;auto allowed=operations;
    if (request.at("activity").is_null()) { allowed.erase("continue");allowed.erase("suspend"); }
    if (request.at("suspended").is_null()) allowed.erase("resume");
    result["properties"]["operation"]["enum"]=allowed;
    const auto turn=current(request);const auto available=tools(request);
    if (available.web) result["properties"]["web"]={{"anyOf",Json::array({{{"type","null"}},{{"type","object"},{"additionalProperties",false},
        {"properties",{{"query",{{"type","string"},{"minLength",1},{"maxLength",256}}}}},{"required",Json::array({"query"})}}})}};
    if (available.open) result["properties"]["camera"]={{"enum",Json::array({nullptr,"open"})}};
    else if (available.capture) result["properties"]["camera"]={{"enum",Json::array({nullptr,"capture"})}};
    if (truth(turn)) {
        auto reply=result["properties"]["reply"]["anyOf"][1];reply["properties"]["turn_id"]={{"const",turn.at("turn_id")}};
        result["properties"]["reply"]=available.open||available.capture||available.web?
            Json({{"anyOf",Json::array({{{"type","null"}},reply})}}):reply;
    } else result["properties"]["reply"]={{"type","null"}};
    return result;
}
Json validateModelDecision(const Json& value,const Json& request) {
    const auto safe=normalizeDecision(value,request.at("simulated").get<bool>());const auto turn=current(request);const auto available=tools(request);
    require(safe["operation"]!="resume"||!request.at("suspended").is_null(),"No suspended activity to resume");
    if (safe["operation"]=="continue"&&!safe["activity"].is_null())
        require(!request.at("activity").is_null()&&safe["activity"]["id"]==request["activity"]["id"],"Continue cannot replace the current interest");
    require(!truth(get(value,"ambient_reply")),"Ambient English speech is disabled");const auto reply=get(value,"reply");
    if (truth(get(value,"web"))) require(available.web&&reply.is_null()&&!truth(get(value,"camera")),"Invalid web request");
    else if (truth(get(value,"camera"))) require(reply.is_null()&&((value["camera"]=="open"&&available.open)||(value["camera"]=="capture"&&available.capture)),"Invalid camera request");
    else if (truth(turn)) require(reply.is_object()&&get(reply,"turn_id")==turn.at("turn_id"),"Missing reply for the explicit conversation turn");
    else require(reply.is_null(),"Speech requires an explicit conversation turn");
    return value;
}

Json scriptedDecision(const Json& request) {
    const auto active=request.at("activity"),suspended=request.at("suspended"),changes=request.at("changes");const auto reason=request.at("wake_reason");
    std::set<std::string> types;for (const auto& change:changes) types.insert(change.at("type").get<std::string>());
    Json base={{"operation","continue"},{"wake_on",wakes},{"review_after",get(request,"review_after_remaining")},{"actions",Json::array()},
        {"summary","Continue observing without a visible reaction."}};
    const auto turn=current(request);
    if (truth(turn)) return with(base,{{"reply",{{"turn_id",turn.at("turn_id")},{"text","I'm here with you. My connection is resting, but we can still spend a quiet moment together."}}},
        {"summary","Acknowledge the explicit conversation with a local fallback."}});
    if (reason=="startup"&&truth(active)) return with(base,{{"wake_on",get(request,"wake_on",base["wake_on"])},
        {"summary","Resume the remembered interest with fresh observations; the offline interval is unknown."}});
    const auto interrupt=[&](const Json& pursuit,double review,Json action,const char* summary) {
        return with(base,{{"operation",truth(active)&&active.at("kind")!="rest"?"suspend":"start"},{"activity",pursuit},
            {"review_after",review},{"actions",Json::array({action})},{"summary",summary}});
    };
    if (types.count("touch")) return interrupt({{"id","attend-touch"},{"goal","Enjoy this touch, then return to the prior interest."},{"kind","observe"}},3,
        {{"expression","content"},{"duration",1.2}},"A physical interaction interrupted the current interest. Give it a moment of attention.");
    if (types.count("presence.arrived")) return interrupt({{"id","watch-arrival"},{"goal","Briefly attend to an anonymous arrival."},{"kind","observe"}},4,
        {{"expression","happy"},{"duration",1.2}},"Someone appeared nearby. Acknowledge the arrival without inferring identity or demanding a reply.");
    for (auto it=changes.rbegin();it!=changes.rend();++it) if (it->at("type")=="motion.changed") {
        const auto direction=get(*it,"direction",Json::array({0,0}));
        return interrupt({{"id","watch-motion"},{"goal","Watch the changed motion, then reconsider."},{"kind","observe"}},3,
            {{"expression","curious"},{"duration",1},{"x",direction.at(0)},{"y",direction.at(1)}},"Movement changed enough to investigate briefly. The prior pursuit can wait.");
    }
    if (types.count("light.changed")) return interrupt({{"id","watch-light"},{"goal","Consider the changed light."},{"kind","observe"}},3,
        {{"expression","curious"},{"duration",.8}},"The light changed. Notice it briefly rather than turning it into a demand for attention.");
    if (reason=="review"&&truth(suspended)) return with(base,{{"operation","resume"},{"summary","The brief interruption has settled. Resume the earlier interest."}});
    bool completed=false;for (const auto& result:request.at("results")) if (get(result,"kind")=="simulated_work"&&get(result,"status")=="completed") completed=true;
    if (reason=="task_completed"||completed||(reason=="review"&&truth(active)&&active.at("kind")=="observe")) return with(base,{{"operation","rest"},
        {"review_after",nullptr},{"summary","This interest has reached a stopping point. Rest until something relevant changes."}});
    if (active.is_null()) {
        if (request.at("simulated").get<bool>()) return with(base,{{"operation","start"},{"activity",{{"id","simulated-pattern"},
            {"goal","Simulate arranging a small pattern of imaginary pebbles."},{"kind","simulated_work"},{"duration",40}}},
            {"actions",Json::array({{{"expression","focused"},{"duration",1.5}}})},
            {"summary","Begin a labelled simulated pursuit; its progress is a demonstration, not a real-world accomplishment."}});
        return with(base,{{"operation","start"},{"activity",{{"id","watch-surroundings"},{"goal","Watch for meaningful environmental changes."},{"kind","observe"}}},
            {"review_after",45},{"actions",Json::array({{{"expression","curious"},{"duration",1}}})},
            {"summary","Settle into quiet observation and choose one later opportunity to rest."}});
    }
    return base;
}
Json directorFallback(const Json& request) {
    auto result=scriptedDecision(request);const auto turn=current(request);
    result["reply"]=truth(turn)?Json({{"turn_id",turn.at("turn_id")},{"text","My connection is taking a little nap. I'm still here with you."}}):Json();
    if (truth(turn)&&!get(turn,"web").is_null()&&!truth(get(turn.at("web"),"results")))
        result["reply"]["text"]="I couldn't get useful search results just now, so I can't verify that yet.";
    return result;
}
Json modelResponse(const std::string& raw,const Json& request) {
    require(raw.size()<=65536,"Model response exceeds bound");
    const auto parse=[](const std::string& input) {
        std::vector<std::set<std::string>> keys;
        return Json::parse(input,[&](int depth,Json::parse_event_t event,Json& value) {
            require(depth<=32,"Model JSON nesting exceeds bound");
            if (event==Json::parse_event_t::object_start) keys.emplace_back();
            else if (event==Json::parse_event_t::key) require(keys.back().insert(value.get<std::string>()).second,"Duplicate model JSON key");
            else if (event==Json::parse_event_t::object_end) keys.pop_back();
            return true;
        });
    };
    const auto value=parse(raw);const auto& choice=value.at("choices").at(0);
    require(choice.at("finish_reason")=="stop","Model response was not complete");
    const auto& content=choice.at("message").at("content");require(content.is_string(),"Missing bounded model content");
    const auto& input=content.get_ref<const std::string&>();const auto count=std::count_if(input.begin(),input.end(),[](unsigned char c) { return (c&0xc0)!=0x80; });
    require(count<=12000,"Missing bounded model content");const auto result=parse(input);require(result.is_object(),"Expected a model JSON object");
    return validateModelDecision(result,request);
}
}
