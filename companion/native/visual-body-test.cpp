#include "visual-body.hpp"
#include <cassert>
#include <iostream>
using pip::Json;
int main() {
    companion::Face face;face.idle(100);companion::VisualBody body("test");
    Json context={{"owner","test-body"},{"generation",1},{"revision",0},{"started_at",100},{"interaction_at",100},
        {"foreground",true},{"enabled",true},{"busy",false},{"vocal_enabled",true}};
    auto frame=[&](double now,Json targets=Json::array()) { return Json{{"owner",context["owner"]},{"generation",context["generation"]},
        {"revision",context["revision"]},{"at",now},{"available",true},{"simulated",false},{"targets",targets}}; };
    auto hand=Json::array({{{"kind","hand"},{"confidence",.95},{"box",{.5,.3,.2,.3}}}});
    auto first=body.step(face,nullptr,100,context,frame(100,hand));assert(first["accepted"]==true&&face.followingHand(100));
    context["revision"]=1;context["interaction_at"]=100.2;face.touch(true,200,200,100.2);
    auto old=frame(100.1,hand);old["revision"]=0;auto stale=body.step(face,nullptr,100.2,context,old);
    assert(stale["accepted"]==false);assert(body.inspect()["rejected"]==1);
    face.cancelTouch(100.3);body.step(face,nullptr,100.4,context,frame(100.4,hand));assert(!face.followingHand(100.4));
    body.step(face,nullptr,100.5,context,frame(100.5));
    assert(body.step(face,nullptr,100.7,context,frame(100.7,hand))["accepted"]==true);
    body.step(face,nullptr,101.71,context);assert(!face.followingHand(101.71));
    auto simulated=frame(101.8,hand);simulated["simulated"]=true;
    body.step(face,nullptr,101.8,context,simulated);assert(body.inspect()["rejected"]==2);
    context["generation"]=2;context["started_at"]=102;
    auto previous=frame(102,hand);previous["generation"]=1;body.step(face,nullptr,102,context,previous);assert(body.inspect()["rejected"]==3);
    context["busy"]=true;body.step(face,nullptr,102.1,context,frame(102.1,hand));assert(!face.followingHand(102.1));
    context["busy"]=false;context["generation"]=3;context["started_at"]=103;
    for (int i=0;i<=21;++i) body.step(face,nullptr,103+i*.5,context,frame(103+i*.5));
    auto person=Json::array({{{"kind","face"},{"confidence",.95},{"box",{.25,.25,.2,.25}}}});
    body.step(face,nullptr,114,context,frame(114,person));body.step(face,nullptr,114.5,context,frame(114.5,person));
    auto arrival=body.step(face,nullptr,115,context,frame(115,person));assert(arrival["accepted"]==true);
    assert(arrival["offer"]["call"]=="recognition");assert(arrival["offer"]["event_id"]=="test-arrival-1");
    assert(body.step(face,nullptr,115.1,context)["offer"].is_null());
    context["foreground"]=false;body.step(face,nullptr,115.2,context);assert(!face.followingHand(115.2));
    assert(body.inspect()["eligible"]==false);assert(body.inspect()["arrival"]["armed"]==false);
    // Preparing an object then accepting visual attention freezes the visible
    // world and invalidates its earlier action receipt, without an outcome.
    pip::Independent play("visual-scene",200,[]{return .2;},[]{return .2;},{"ball"},true);play.replayStart(200);
    companion::Face other;other.idle(200);companion::ActivityBody activity(other,play);
    activity.prepare(200,{{"ok",true},{"active",true},{"visible",true},{"settings",{{"independent_enabled",true}}}},false);
    const auto receipt=activity.token();assert(receipt);activity.acknowledge(receipt,200);
    companion::VisualBody scene("scene");context["foreground"]=true;context["started_at"]=200;context["interaction_at"]=200;
    assert(scene.step(other,&activity,200,context,frame(200,hand))["accepted"]==true);
    assert(activity.status(200)["paused"]==true&&activity.layer(200)!=0);assert(activity.acknowledge(receipt,200).is_null());
    assert(play.status()["counts"]["nudges"]==0);
    std::cout<<"PASS visual body generation/revision, touch priority/rearm, stale release, physical provenance, arrival and visible play freeze\n";
}
