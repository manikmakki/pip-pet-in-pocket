#include "environment-body.hpp"
#include "../android/app/src/main/cpp/environment-runtime.hpp"
#include <cassert>
#include <iostream>

namespace {
pip::Json light(double value,double at,bool simulated=true) {
    return {{"source","fp4.light"},{"kind","light"},{"at",at},{"confidence",.9},{"simulated",simulated},{"value",value},{"delivery","on_change"}};
}
pip::Json movement(double peak,double at,bool own=false,double x=0,double y=1) {
    return {{"source","fp4.accelerometer"},{"kind","motion"},{"at",at},{"confidence",.9},{"simulated",true},
        {"value",{{"x",x},{"y",y},{"strength",std::min(1.,peak)}}},{"features",{{"peak",peak},{"jerk",0},{"self_haptic",own}}}};
}
struct Scene {
    pip::Environment env;companion::Face face;double now=100;
    explicit Scene(double baseline=.2) { env.controls(now,true,false,false);face.idle(now);advance(35,baseline);env.takeReactions(); }
    void advance(double seconds,double level=.2,double peak=0,bool own=false,double x=0,double y=1) {
        for (int i=0;i<int(std::round(seconds/.2));++i) {
            now+=.2;env.observe(light(level,now),now);env.observe(movement(peak,now,own,x,y),now);env.tick(now);
        }
    }
    pip::Json react(bool allowed=true) {
        auto offers=pip::Json::array();for (const auto& r:env.takeReactions()) {
            auto offer=companion::environmentalReaction(env,r,face,nullptr,now,now,allowed);if (!offer.is_null()) offers.push_back(offer);
        }return offers;
    }
};
}
int main() {
    { Scene s;s.advance(9,.8);auto offers=s.react();assert(offers.size()==1);assert(offers[0]["call"]=="curiosity");
      assert(offers[0]["expires_at"].get<double>()==s.now+.5);assert(s.face.currentExpression=="curious");
      s.env.delivered("environment-1",true);assert(s.env.episodes()["environment-1"]["delivery"]=="vocal");assert(s.react().empty()); }
    { Scene s(.6);s.advance(9,0);assert(s.react().empty());assert(s.face.currentExpression=="sleepy");assert(s.env.episodes()["environment-1"]["delivery"]=="silent"); }
    { Scene s;s.advance(9,.8);s.face.touch(true,200,200,s.now,true);assert(s.react().empty());
      s.face.cancelTouch(s.now+.1);assert(s.env.episodes()["environment-1"]["delivery"]=="silent");assert(s.react().empty()); }
    { Scene s;s.env.controls(s.now,true,false,true);s.advance(9,.8);assert(s.react(false).empty());
      assert(s.env.episodes()["environment-1"]["delivery"]=="suppressed");s.env.controls(s.now,true,false,false);assert(s.react().empty()); }
    { Scene s;s.advance(1.4,.2,.4);auto offers=s.react();assert(offers.size()==1&&offers[0]["call"]=="surprise"); }
    { Scene s;s.advance(3,.2,1.1,true);assert(s.env.episodes().empty());s.advance(1.4,.2,1.1,true,.5,.7);
      assert(s.react().empty());assert(s.face.currentExpression=="curious"); }
    { Scene s;s.advance(9,.8);pip::Independent play("environment-scene",s.now,[]{return .2;},[]{return .2;},{"ball"},true);play.replayStart(s.now);
      companion::ActivityBody body(s.face,play);pip::Json facts={{"ok",true},{"active",true},{"visible",true},{"settings",{{"independent_enabled",true}}}};
      body.prepare(s.now,facts,false);const auto old=body.token();assert(old);body.acknowledge(old,s.now);
      const auto position=body.status(s.now)["position"];const auto reactions=s.env.takeReactions();assert(reactions.size()==1);
      auto offer=companion::environmentalReaction(s.env,reactions[0],s.face,&body,s.now,s.now,true);
      assert(!offer.is_null());assert(body.status(s.now)["paused"]==true);assert(body.layer(s.now)!=0);
      assert(body.acknowledge(old,s.now).is_null());body.prepare(s.now+.2,facts,false);
      assert(body.status(s.now+.2)["position"]==position);assert(play.status()["counts"]["nudges"]==0); }
    { EnvironmentRuntime r(nullptr,nullptr,nullptr,"test",false);r.clock(1000,0);auto fake=light(.4,1000);fake["source"]="android.light";r.ingest(fake);
      assert(r.rejected==1&&r.environment.context()["episodes"].empty());assert(r.perception.snapshot(1000).empty());
      for (int i=1;i<=35;++i) { r.clock(1000+i,i);auto real=light(.4,1000+i,false);real["source"]="android.light";r.ingest(real);r.tick(); }
      assert(r.environment.context()["baselines"]["light"]["ready"]==true);r.clock(2000,1000);
      assert(r.clockResets==1&&r.environment.context()["episodes"].empty());assert(r.environment.context()["baselines"]["light"]["ready"]==false);
      assert(r.perception.snapshot(2000).empty()); }
    std::cout<<"PASS native environmental expression/call priority, one-shot delivery, haptic exclusion and production isolation\n";
}
