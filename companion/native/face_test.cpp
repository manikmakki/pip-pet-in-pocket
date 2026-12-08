#include "face.hpp"
#include <cassert>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace companion;
static void advance(Face &face, double from, double to) {
    for (double t = from; t < to; t += 1. / 120)
        face.update(t, 1. / 120);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    Clip clip;
    assert(clip.load(argv[1]));
    assert(clip.name == "hello");
    assert(std::abs(clip.duration - 2.2) < 1e-6);
    assert(clip.at(.18).eyes[0].height > 130);
    assert(clip.at(.09).eyes[0].height > 112 && clip.at(.09).eyes[0].height < 132);
    assert(clip.at(100).eyes[0].height == 112);
    // Learned timing only changes completed physical gentle responses. The
    // five-second style lease expires if the mind stops renewing it.
    Face shortResponse, longResponse, syntheticResponse, expiredResponse;
    for (auto* f : {&shortResponse,&longResponse,&syntheticResponse,&expiredResponse}) {
        f->socialStyle(2.8,2.8,0);
        f->touch(true,240,160,.1,false);
        f->touch(false,240,160,1.1,false);
    }
    shortResponse.touch(true,240,160,1.5,true);
    shortResponse.touch(false,240,160,2.5,true);
    longResponse.socialStyle(4.2,4.2,1.5);
    longResponse.touch(true,240,160,1.5,true);
    longResponse.touch(false,240,160,2.5,true);
    syntheticResponse.touch(true,240,160,1.5,false);
    syntheticResponse.touch(false,240,160,2.5,false);
    for(auto* f : {&shortResponse,&longResponse,&syntheticResponse}) f->update(5.5,.01);
    assert(shortResponse.currentExpression=="neutral");
    assert(longResponse.currentExpression=="content");
    assert(syntheticResponse.currentExpression=="content");
    expiredResponse.touch(true,240,160,10,true);
    expiredResponse.touch(false,240,160,11,true);
    expiredResponse.update(14,.01);
    assert(expiredResponse.currentExpression=="content");
    Face face;
    Face cancelled;
    cancelled.touch(true, 240, 160, 1);
    cancelled.takeEvents();
    cancelled.cancelTouch(2);
    assert(!cancelled.touching && cancelled.takeEvents().empty());
    cancelled.touch(true, 240, 160, 2.1);
    cancelled.touch(false, 240, 160, 2.2);
    auto afterCancel = cancelled.takeEvents();
    assert(afterCancel.size() == 2 && afterCancel.back().kind == "tap");
    face.idle(0);
    face.update(0, 0);
    face.setExpression("surprised", 0, 5);
    face.update(.01, .01);
    assert(face.pose().eyes[0].height > 112 && face.pose().eyes[0].height < 132);
    auto before = face.pose();
    face.setExpression("happy", .01, 5);
    assert(face.pose().eyes[0].height ==
           before.eyes[0].height); // Retargeting preserves the current pose.
    advance(face, .02, .5);
    assert(face.pose().eyes[0].bottom > .3);
    face.blink(.5);
    face.update(.565, .008);
    assert(face.pose().eyes[0].height < 6);
    advance(face, .57, .8);
    assert(face.pose().eyes[0].height > 95);
    face.touch(true, 450, 70, 1);
    advance(face, 1, 1.3);
    assert(face.gazeX > .6 && face.gazeY < -.4);
    face.touch(false, 450, 70, 1.3);
    assert(face.currentExpression == "happy" && face.taps == 1);
    face.touch(true, 200, 100, 2);
    face.touch(true, 330, 100, 2.2);
    assert(face.pets == 1 && face.currentExpression == "content");
    face.touch(false, 330, 100, 2.3);
    face.touch(true, 240, 160, 4);
    advance(face, 4, 5.1);
    assert(face.pets >= 2);
    face.touch(false, 240, 160, 5.1);
    face.touch(true, 240, 160, 6);
    face.touch(false, 240, 160, 6.1);
    face.touch(true, 240, 160, 6.2);
    assert(face.currentExpression == "playful");
    face.touch(false, 240, 160, 6.3);
    face.play(&clip, 7);
    face.update(7.18, .01);
    assert(face.currentExpression == "clip:hello");
    face.touch(true, 80, 80, 7.2);
    assert(face.currentExpression == "curious"); // Touch interrupts authored tracks.
    face.touch(false, 80, 80, 7.3);
    face.idle(8);
    advance(face, 8, 90);
    assert(face.currentExpression == "sleepy");
    Renderer renderer;
    std::vector<uint32_t> pixels;
    for (const auto &name : expressions()) {
        auto p = expression(name);
        assert(finite(p));
        renderer.draw(p, 1, -1, 0, pixels);
        assert(pixels.size() == Width * Height);
        size_t bright = 0;
        for (auto pixel : pixels) {
            assert((pixel & 0xff000000) == 0);
            bright += (pixel & 0xff00) > 0x6000;
        }
        assert(bright > 200 && bright < Width * Height / 2);
    }
    // Render a long deterministic interaction stream, including repeated interruptions.
    Face stress;
    stress.idle(0);
    for (int i = 0; i < 12000; i++) {
        double t = i / 120.;
        if (i % 197 == 0)
            stress.setExpression(expressions()[(i / 197) % expressions().size()], t, .8);
        if (i % 53 == 0)
            stress.touch(true, float(i % 480), float(i % 320), t);
        if (i % 53 == 22)
            stress.touch(false, 0, 0, t);
        stress.update(t, 1. / 120);
        assert(finite(stress.pose()));
        if (i % 120 == 0)
            renderer.draw(stress.pose(), stress.gazeX, stress.gazeY, t, pixels);
    }
    Face tour;
    tour.idle(10);
    tour.setShowcase(true, 10);
    tour.update(10, .01);
    assert(tour.currentExpression == "neutral");
    tour.update(16.6, .01);
    assert(tour.currentExpression == "curious");
    tour.touch(true, 240, 160, 17);
    tour.update(24, .01);
    assert(tour.currentExpression == "content"); // Holding takes priority over the tour.
    tour.touch(false, 240, 160, 24);
    tour.update(28, .01);
    assert(tour.currentExpression != "happy"); // Tour stays paused after release.
    tour.update(29.1, .01);
    assert(tour.currentExpression == "happy");
    tour.idle(30);
    assert(tour.status(30).find("\"showcase\":false") != std::string::npos);
    Face continuity;
    continuity.idle(10);
    continuity.setBaseline("content", 10);
    continuity.update(10, .01);
    assert(continuity.currentExpression == "content");
    continuity.touch(true, 120, 80, 11);
    assert(!continuity.offer("happy", 2, 0, 0, 11.1));
    auto events = continuity.takeEvents();
    assert(events.size() == 1 && events[0].kind == "contact" && events[0].physical);
    continuity.touch(true, 300, 80, 11.3);
    assert(continuity.takeEvents().empty()); // Motion is not remembered as another encounter.
    continuity.touch(false, 300, 80, 11.8);
    events = continuity.takeEvents();
    assert(events.size() == 1 && events[0].kind == "stroke" && events[0].travel >= 180);
    assert(!continuity.offerGreeting(&clip, 12));
    continuity.update(16, .01);
    const auto beforeOffer =
        continuity.status(16).substr(continuity.status(16).find("\"idle_seconds\""));
    assert(continuity.offer("curious", 2, .3, -.1, 16));
    assert(continuity.status(16).substr(continuity.status(16).find("\"idle_seconds\"")) ==
           beforeOffer);
    continuity.touch(true, 100, 100, 17, false);
    continuity.touch(false, 100, 100, 17.1, false);
    events = continuity.takeEvents();
    assert(events.size() == 2 && !events[0].physical && !events[1].physical);
    continuity.update(25, .01);
    assert(continuity.status(25).find("\"baseline\":\"auto\"") != std::string::npos);
    continuity.gaze(.4, -.1, 26, 3);
    assert(!continuity.offer("curious", 2, 0, 0, 27));
    Face visual;
    visual.idle(10);
    assert(visual.visualAttention("curious", -.7, .2, .15, 10, .7));
    advance(visual, 10, 10.3);
    assert(visual.gazeX < -.6 && visual.pose().angle > .05);
    // Moving targets can renew their own lease without fighting offer()'s cooldown.
    assert(visual.visualAttention("curious", .7, -.2, -.15, 10.3, .7));
    advance(visual, 10.3, 10.6);
    assert(visual.gazeX > .6);
    assert(visual.takeEvents().empty() && visual.pets == 0 && visual.taps == 0);
    visual.touch(true, 30, 50, 10.6);
    assert(!visual.visualAttention("neutral", 1, 1, .18, 10.7, .7));
    advance(visual, 10.6, 10.8);
    assert(visual.gazeX < -.5);
    visual.touch(false, 30, 50, 10.8);
    assert(!visual.visualAttention("neutral", 1, 1, .18, 11, .7));
    advance(visual, 11, 15);
    assert(std::abs(visual.pose().angle) < .02);
    assert(visual.visualAttention("neutral", .2, 0, .1, 15, .5));
    visual.clearVisual(15.1);
    assert(visual.status(15.1).find("\"visual_active\":false") != std::string::npos);
    visual.setExpression("focused", 16, 2);
    assert(!visual.visualAttention("curious", 0, 0, 0, 16.1, .5));
    visual.idle(20);visual.tilt(.12,20,.8);advance(visual,20,20.4);
    assert(visual.pose().angle>.08);
    visual.touch(true,240,160,20.4);advance(visual,20.4,20.8);
    assert(std::abs(visual.pose().angle-expression("curious").angle)<.025);
    Face follow;
    follow.idle(10);
    assert(follow.visualAttention("curious", .9, -.6, 0, 10, .8, true));
    advance(follow,10,10.3);
    assert(follow.gazeX>.85 && follow.gazeY<-.55); // Original quick motion restored.
    assert(follow.followingHand(10.3));
    assert(!follow.offer("happy",1,-.8,.7,10.3));
    assert(follow.visualAttention("curious", -.9, .6, 0, 10.3, .8, true));
    advance(follow,10.3,10.6);
    assert(follow.gazeX<-.8 && follow.gazeY>.5);
    follow.touch(true,240,160,10.6);
    assert(!follow.followingHand(10.6));
    assert(!follow.visualAttention("curious",1,1,0,10.7,.8,true));
    follow.touch(false,240,160,10.8);
    follow.idle(15);
    assert(follow.offer("happy",1,0,0,15)); // Ambient behavior returns after follow ends.
    assert(follow.visualAttention("curious",.8,0,0,15.1,.8,true)); // A hand preempts an old ambient offer.
    follow.setExpression("happy",16,2);
    assert(!follow.visualAttention("curious",.8,0,0,16.1,.8,true)); // Explicit expression retains priority.
    Face activity;
    activity.idle(10);
    assert(activity.activityAttention("curious",.7,-.8,10,.35));
    advance(activity,10,10.2);
    assert(activity.activityActive(10.2)&&activity.gazeX>.6);
    assert(activity.activityAttention("focused",-.6,-.9,10.2,.35));
    advance(activity,10.2,10.5);
    assert(activity.gazeX<-.5);
    assert(!activity.activityActive(10.56)); // Lost owner expires without cleanup IPC.
    assert(activity.activityAttention("curious",.5,-.8,11,.35));
    assert(activity.visualAttention("neutral",-.6,0,0,11.1,.6));
    assert(!activity.activityActive(11.1)); // Physical face attention preempts play.
    assert(!activity.activityAttention("happy",0,0,11.2,.35));
    activity.clearVisual(12);
    assert(activity.activityAttention("curious",.5,-.8,12,.35));
    assert(activity.offer("surprised",.5,0,0,12.1)); // Environmental offers also preempt.
    assert(!activity.activityActive(12.1));
    assert(!activity.activityAttention("happy",0,0,12.2,.35));
    advance(activity,12.2,13);
    assert(activity.activityAttention("curious",.5,-.8,13,.35));
    activity.touch(true,200,160,13.1);
    assert(!activity.activityActive(13.1));
    assert(!activity.activityAttention("happy",0,0,13.2,.35));
    activity.touch(false,200,160,13.3);
    activity.idle(17);
    assert(activity.activityAttention("curious",.5,-.8,17,.35));
    activity.clearActivity(17.1);
    assert(!activity.activityActive(17.1));
    assert(activity.activityAttention("curious",.5,-.8,17.2,.35));
    activity.gaze(0,0,17.3,1);
    assert(!activity.activityActive(17.3));
    // Larger firefly drawing fits its upper strip; ball/pebbles use the lower strip.
    renderer.draw(expression("neutral"),0,0,0,pixels,true);
    const auto clean=pixels;
    for(const auto& phase:{"discover","aim","miss","caught","escaped"}){
        auto frame=clean;
        renderer.drawActivity({.3f,-.8f,.3f,-.8f,.2,phase},1,frame);
        assert(frame!=clean);
        size_t visible=0;
        for(int y=0;y<Height;++y)for(int x=0;x<Width;++x){
            if(y>=120)assert(frame[y*Width+x]==clean[y*Width+x]);
            else visible+=frame[y*Width+x]!=clean[y*Width+x];
        }
        assert(visible>100);
    }
    for(const auto& family:{"pebbles","ball"})for(const auto& phase:{"discover","aim","cleared","tidied","nudged","settled"}){
        auto frame=clean;
        ActivityVisual object{.3f,.8f,.3f,.8f,.2,phase,family,{{{-.6f,.8f}},{{0,.9f}},{{.6f,.75f}}}};
        renderer.drawActivity(object,1,frame);
        assert(frame!=clean);
        size_t visible=0;
        for(int y=0;y<Height;++y)for(int x=0;x<Width;++x){
            if(y<215||y>310)assert(frame[y*Width+x]==clean[y*Width+x]);
            else visible+=frame[y*Width+x]!=clean[y*Width+x];
        }
        assert(visible>100);
    }
    Face slowStroke;
    slowStroke.touch(true, 100, 100, 1);
    for (int i = 1; i <= 150; ++i)
        slowStroke.touch(true, 100 + i, 100, 1 + i * .01);
    slowStroke.touch(false, 250, 100, 2.6);
    events = slowStroke.takeEvents();
    assert(events.size() == 2 && events[1].kind == "stroke" && events[1].travel >= 140);
    bool rejected = false;
    try {
        expression("invalid");
    } catch (const std::invalid_argument &) {
        rejected = true;
    }
    assert(rejected);
    auto bad = std::filesystem::temp_directory_path() / "companion-bad-clip.faceclip";
    {
        std::ofstream out(bad);
        out << "COMPANION_CLIP_V1\nbad\n0 nan\n";
    }
    Clip invalid;
    assert(!invalid.load(bad));
    std::filesystem::remove(bad);
    std::cout << "Face behavior, interruption, blink, gesture, clip interpolation, and render "
                 "checks passed.\n";
}
