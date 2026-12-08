#include "acoustic-body.hpp"
#include <cassert>
#include <iostream>
using pip::Json;
int main() {
    companion::Face face;face.idle(100);companion::AcousticBody body;
    Json context={{"owner","body"},{"generation",1},{"revision",0},{"interaction_at",100},{"enabled",true},{"foreground",true},
        {"source_active",true},{"source_at",100},{"busy",false},{"own_sound",false}};
    auto event=[&](double now,uint64_t sequence) { context["source_at"]=now;return Json{{"owner",context["owner"]},{"generation",context["generation"]},
        {"revision",context["revision"]},{"at",now},{"captured_at",now-.05},{"strength",.7},{"sequence",sequence},{"simulated",false}}; };
    auto first=event(100.1,1);assert(body.apply(face,nullptr,100.1,context,first));
    assert(face.currentExpression=="curious");assert(!body.apply(face,nullptr,100.1,context,first));
    auto held=event(102,2);assert(!body.apply(face,nullptr,102,context,held));
    // New transient face/capture still retains the Application's local interval.
    companion::Face resumed;resumed.idle(103);context["owner"]="new-body";context["generation"]=2;
    assert(!body.apply(resumed,nullptr,103,context,event(103,3)));
    assert(body.apply(resumed,nullptr,103.2,context,event(103.2,4)));
    resumed.touch(true,200,200,107);context["revision"]=1;context["interaction_at"]=107;
    assert(!body.apply(resumed,nullptr,107.1,context,event(107.1,5)));resumed.cancelTouch(107.2);
    auto old=event(111,6);old["revision"]=0;assert(!body.apply(resumed,nullptr,111,context,old));
    auto fake=event(112,7);fake["simulated"]=true;assert(!body.apply(resumed,nullptr,112,context,fake));
    auto stale=event(112,8);context["source_at"]=114;assert(!body.apply(resumed,nullptr,114,context,stale));
    auto delayed=event(114.1,8);delayed["captured_at"]=113.75;context["source_at"]=114.4;
    assert(!body.apply(resumed,nullptr,114.4,context,delayed)); // fresh receipt, expired physical capture
    context["own_sound"]=true;assert(!body.apply(resumed,nullptr,115,context,event(115,9)));context["own_sound"]=false;
    context["busy"]=true;assert(!body.apply(resumed,nullptr,116,context,event(116,10)));context["busy"]=false;
    assert(body.apply(resumed,nullptr,117,context,event(117,11)));
    context["source_active"]=false;assert(!body.apply(resumed,nullptr,121,context,event(121,12)));context["source_active"]=true;
    // Hearing does not invent a direction or displace the existing gaze.
    resumed.gazeX=.3f;resumed.gazeY=-.2f;assert(body.apply(resumed,nullptr,122,context,event(122,13)));
    // An accepted local reflex freezes visible play and revokes its receipt.
    companion::Face playing;playing.idle(200);pip::Independent play("acoustic-scene",200,[]{return .2;},[]{return .2;},{"ball"},true);play.replayStart(200);
    companion::ActivityBody activity(playing,play);activity.prepare(200,{{"ok",true},{"active",true},{"visible",true},{"settings",{{"independent_enabled",true}}}},false);
    const auto receipt=activity.token();assert(receipt);activity.acknowledge(receipt,200);context["interaction_at"]=199;
    assert(body.apply(playing,&activity,200,context,event(200,14)));assert(activity.layer(200)!=0&&activity.status(200)["paused"]==true);
    assert(activity.acknowledge(receipt,200).is_null());assert(play.status()["counts"]["nudges"]==0);
    std::cout<<"PASS native acoustic freshness/provenance, body interval, touch/output priority and visible play freeze\n";
}
