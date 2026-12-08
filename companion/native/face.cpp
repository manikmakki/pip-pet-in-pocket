#include "face.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>

namespace companion {
static float clamp(float x, float lo = 0, float hi = 1) {
    return std::max(lo, std::min(hi, x));
}
static float lerp(float a, float b, float t) {
    return a + (b - a) * t;
}
static float smooth(float x) {
    x = clamp(x);
    return x * x * (3 - 2 * x);
}
static Eye blendEye(const Eye &a, const Eye &b, float t) {
    Eye e;
    e.x = lerp(a.x, b.x, t);
    e.y = lerp(a.y, b.y, t);
    e.width = lerp(a.width, b.width, t);
    e.height = lerp(a.height, b.height, t);
    e.angle = lerp(a.angle, b.angle, t);
    e.radius = lerp(a.radius, b.radius, t);
    e.top = lerp(a.top, b.top, t);
    e.bottom = lerp(a.bottom, b.bottom, t);
    e.slope = lerp(a.slope, b.slope, t);
    e.curve = lerp(a.curve, b.curve, t);
    return e;
}
Pose mix(const Pose &a, const Pose &b, float t) {
    Pose p;
    p.eyes[0] = blendEye(a.eyes[0], b.eyes[0], t);
    p.eyes[1] = blendEye(a.eyes[1], b.eyes[1], t);
    p.x = lerp(a.x, b.x, t);
    p.y = lerp(a.y, b.y, t);
    p.angle = lerp(a.angle, b.angle, t);
    p.scale = lerp(a.scale, b.scale, t);
    p.glow = lerp(a.glow, b.glow, t);
    return p;
}
std::vector<std::string> expressions() {
    return {"neutral", "curious", "happy", "content", "surprised",
            "focused", "sleepy",  "sad",   "playful"};
}
Pose expression(const std::string &name) {
    Pose p;
    p.eyes[0].x = -85;
    p.eyes[1].x = 85;
    if (name == "neutral")
        return p;
    if (name == "curious") {
        p.angle = -.055f;
        p.eyes[0].height = 96;
        p.eyes[1].height = 125;
        p.eyes[0].top = .13f;
        p.eyes[1].width = 101;
    } else if (name == "happy") {
        for (auto &e : p.eyes) {
            e.width = 103;
            e.height = 105;
            e.bottom = .35f;
            e.curve = 20;
            e.radius = 25;
        }
        p.y = -5;
    } else if (name == "content") {
        for (auto &e : p.eyes) {
            e.width = 104;
            e.height = 86;
            e.top = .32f;
            e.bottom = .19f;
            e.curve = 10;
            e.radius = 24;
        }
        p.y = 3;
    } else if (name == "surprised") {
        for (auto &e : p.eyes) {
            e.width = 91;
            e.height = 132;
            e.radius = 35;
        }
        p.y = -8;
        p.scale = 1.04f;
        p.glow = .25f;
    } else if (name == "focused") {
        for (int i = 0; i < 2; i++) {
            auto &e = p.eyes[i];
            e.height = 99;
            e.top = .32f;
            e.slope = i == 0 ? .24f : -.24f;
            e.radius = 15;
        }
        p.y = 3;
    } else if (name == "sleepy") {
        for (auto &e : p.eyes) {
            e.height = 85;
            e.top = .64f;
            e.bottom = .06f;
            e.radius = 20;
        }
        p.y = 12;
        p.glow = .09f;
    } else if (name == "sad") {
        for (int i = 0; i < 2; i++) {
            auto &e = p.eyes[i];
            e.height = 98;
            e.top = .24f;
            e.slope = i == 0 ? -.23f : .23f;
            e.bottom = .07f;
        }
        p.y = 10;
    } else if (name == "playful") {
        p.eyes[0].height = 98;
        p.eyes[0].bottom = .3f;
        p.eyes[0].curve = 17;
        p.eyes[1].height = 118;
        p.angle = .075f;
        p.y = -4;
    } else
        throw std::invalid_argument("Unknown expression: " + name);
    return p;
}
bool finite(const Pose &p) {
    for (const auto &e : p.eyes)
        for (float v :
             {e.x, e.y, e.width, e.height, e.angle, e.radius, e.top, e.bottom, e.slope, e.curve})
            if (!std::isfinite(v))
                return false;
    for (float v : {p.x, p.y, p.angle, p.scale, p.glow})
        if (!std::isfinite(v))
            return false;
    return true;
}
bool Clip::load(const std::string &path) {
    std::ifstream f(path);
    std::string header;
    if (!std::getline(f, header) || header != "COMPANION_CLIP_V1")
        return false;
    if (!std::getline(f, name))
        return false;
    if (name.empty() || name.find_first_not_of(
                            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_") !=
                            std::string::npos)
        return false;
    keys.clear();
    std::string line;
    while (std::getline(f, line)) {
        if (line.empty() || line[0] == '#')
            continue;
        std::istringstream s(line);
        Keyframe k;
        if (!(s >> k.time >> k.pose.x >> k.pose.y >> k.pose.angle >> k.pose.scale))
            return false;
        for (auto &e : k.pose.eyes)
            if (!(s >> e.x >> e.y >> e.width >> e.height >> e.angle >> e.radius >> e.top >>
                  e.bottom >> e.slope >> e.curve))
                return false;
        if (!std::isfinite(k.time) || k.time < 0 || !finite(k.pose) || k.pose.scale < .1f ||
            k.pose.scale > 3 || std::abs(k.pose.x) > 600 || std::abs(k.pose.y) > 600 ||
            std::abs(k.pose.angle) > 6.284f)
            return false;
        for (const auto &e : k.pose.eyes)
            if (e.width < 1 || e.width > 400 || e.height < 1 || e.height > 400 ||
                std::abs(e.x) > 600 || std::abs(e.y) > 600 || std::abs(e.angle) > 6.284f ||
                e.radius < 0 || e.radius > 200 || e.top < 0 || e.top > 1 || e.bottom < 0 ||
                e.bottom > 1 || std::abs(e.slope) > 2 || std::abs(e.curve) > 200)
                return false;
        if (!keys.empty() && k.time <= keys.back().time)
            return false;
        keys.push_back(k);
    }
    if (keys.size() < 2)
        return false;
    duration = keys.back().time;
    return duration > 0;
}
Pose Clip::at(double t) const {
    if (keys.empty())
        return expression("neutral");
    if (t <= keys.front().time)
        return keys.front().pose;
    if (t >= keys.back().time)
        return keys.back().pose;
    auto next = std::upper_bound(keys.begin(), keys.end(), t,
                                 [](double v, const Keyframe &k) { return v < k.time; });
    const auto &prev = *(next - 1);
    return mix(prev.pose, next->pose, float((t - prev.time) / (next->time - prev.time)));
}
Face::Face(uint32_t seed) : rng_(seed) {
    current_ = target_ = expression("neutral");
}
float Face::random(float lo, float hi) {
    return std::uniform_real_distribution<float>(lo, hi)(rng_);
}
void Face::setExpression(const std::string &name, double now, double duration) {
    clearActivity(now);
    ambientOffer_ = false;
    clearVisual(now);
    tiltUntil_ = 0;
    target_ = expression(name);
    currentExpression = name;
    expressionUntil_ = now + std::max(.1, duration);
    lastInteraction_ = now;
    clip_ = nullptr;
}
void Face::gaze(float x, float y, double now, double duration) {
    clearActivity(now);
    ambientOffer_ = false;
    clearVisual(now);
    tiltUntil_ = 0;
    targetX_ = clamp(x, -1, 1);
    targetY_ = clamp(y, -1, 1);
    gazeUntil_ = now + duration;
}
void Face::blink(double now, bool wink) {
    blinkStart_ = now;
    wink_ = wink;
    nextBlink_ = now + random(2.5f, 5.8f);
}
void Face::pet(double now) {
    affection_ = clamp(affection_ + .35f);
    ++pets;
    lastPet_ = now;
    lastInteraction_ = now;
    setExpression("content", now, 4.5);
    blink(now);
}
void Face::socialStyle(double stroke, double hold, double now) {
    if (!std::isfinite(stroke) || !std::isfinite(hold) || stroke<2.8 || stroke>4.2 || hold<2.8 || hold>4.2) return;
    socialStroke_=stroke; socialHold_=hold; socialUntil_=now+5;
}
void Face::touch(bool down, float x, float y, double now, bool physical) {
    x = clamp(x, 0, Width - 1);
    y = clamp(y, 0, Height - 1);
    if (down) {
        if (!touching) {
            touchStart_ = now;
            travel_ = 0;
            stroke_ = false;
            totalTravel_ = 0;
            travelX_ = x;
            travelY_ = y;
            gesturePhysical_ = physical;
            doubleTap_ = now - lastTap_ < .38;
            if (events_.size() < 64)
                events_.push_back({"contact", 0, x, y, 0, physical});
            ++taps;
            if (now - lastTap_ < .38) {
                setExpression("playful", now, 3);
                blink(now, true);
            } else
                setExpression("curious", now, 2.5);
            lastTap_ = now;
        } else {
            float distance = std::hypot(x - travelX_, y - travelY_);
            if (distance > 2) {
                travel_ += distance;
                totalTravel_ += distance;
                travelX_ = x;
                travelY_ = y;
            }
        }
        if (travel_ > 100 && now - lastPet_ > .65) {
            pet(now);
            travel_ = 0;
            stroke_ = true;
        }
        touchX_ = x;
        touchY_ = y;
        lastTouch_ = now;
        lastInteraction_ = now;
        gaze((x - Width * .5f) / (Width * .5f), (y - Height * .5f) / (Height * .5f), now, 2.2);
    } else if (touching) {
        if (now - touchStart_ < .55 && !stroke_)
            setExpression("happy", now, 2.5);
        if (now - touchStart_ >= .7)
            setExpression("content", now, physical && gesturePhysical_ && now<socialUntil_ ?
                          (stroke_ ? socialStroke_ : socialHold_) : 3.5);
        lastTouch_ = now;
        lastInteraction_ = now;
        const double duration = std::max(0., now - touchStart_);
        std::string kind = totalTravel_ >= 100 ? "stroke"
                           : duration >= .7    ? "hold"
                           : doubleTap_        ? "double_tap"
                                               : "tap";
        if (events_.size() < 64)
            events_.push_back({kind, duration, touchX_, touchY_, totalTravel_, gesturePhysical_});
    }
    touching = down;
}
void Face::cancelTouch(double now) {
    if (!touching) return;
    touching = false;
    travel_ = totalTravel_ = 0;
    stroke_ = doubleTap_ = false;
    lastTap_ = -10;
    lastTouch_ = lastInteraction_ = now;
    // No completed event: lifecycle loss and ACTION_CANCEL cannot teach.
    idle(now);
}
void Face::idle(double now) {
    clearActivity(now);
    ambientOffer_ = false;
    clearVisual(now);
    tiltUntil_ = 0;
    clip_ = nullptr;
    showcase_ = false;
    expressionUntil_ = 0;
    gazeUntil_ = 0;
    lastInteraction_ = now;
}
void Face::play(const Clip *c, double now) {
    clearActivity(now);
    ambientOffer_ = false;
    clearVisual(now);
    tiltUntil_ = 0;
    clip_ = c;
    clipStart_ = now;
    clipUntil_ = now + c->duration;
    lastInteraction_ = now;
    currentExpression = "clip:" + c->name;
}
void Face::setShowcase(bool value, double now) {
    clearActivity(now);
    showcase_ = value;
    nextShowcase_ = now;
    showcaseIndex_ = 0;
}
void Face::setBaseline(const std::string &name, double now) {
    if (name != "auto")
        expression(name);
    baseline_ = name == "auto" ? "" : name;
    baselineUntil_ = now + 7;
}
bool Face::available(double now) const {
    return !touching && !followingHand(now) && !showcase_ && !clip_ && now >= expressionUntil_ && now >= gazeUntil_ &&
           now >= blinkStart_ + .2 && now - lastTouch_ >= 3;
}
bool Face::offer(const std::string &name, double duration, float x, float y, double now) {
    expression(name);
    if (!available(now))
        return false;
    double last = lastInteraction_;
    setExpression(name, now, duration);
    lastInteraction_ = last;
    gaze(x, y, now, duration);
    ambientOffer_ = true;
    if (name == "playful")
        blink(now, true);
    return true;
}
bool Face::offerGreeting(const Clip *clip, double now) {
    if (!available(now))
        return false;
    double last = lastInteraction_;
    play(clip, now);
    ambientOffer_ = true;
    lastInteraction_ = last;
    return true;
}
bool Face::visualAttention(const std::string &name, float x, float y, float tilt, double now, double duration, bool hand) {
    expression(name);
    if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(tilt) || !std::isfinite(duration) ||
        duration <= 0 || touching || showcase_ || now-lastTouch_<.35)
        return false;
    if(hand && ambientOffer_){
        expressionUntil_=gazeUntil_=tiltUntil_=0;clip_=nullptr;ambientOffer_=false;
    }
    if(clip_ || now<expressionUntil_ || now<gazeUntil_)
        return false;
    clearActivity(now);
    visualExpression_ = name;
    visualX_ = clamp(x, -1, 1);
    visualY_ = clamp(y, -1, 1);
    visualTilt_ = clamp(tilt, -.18, .18);
    visualUntil_ = now + std::min(duration, .8);
    visualHand_ = hand;
    return true;
}
bool Face::followingHand(double now) const {return visualHand_ && now < visualUntil_ && !touching;}
void Face::clearVisual(double now) {
    if (visualUntil_ > 0) nextLook_ = std::max(nextLook_, now + 1.);
    visualUntil_ = 0;
    visualHand_ = false;
}
bool Face::activityAttention(const std::string &name, float x, float y, double now, double duration) {
    expression(name);
    if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(duration) || duration<=0 ||
        touching || showcase_ || clip_ || now<expressionUntil_ || now<gazeUntil_ ||
        now<visualUntil_ || now-lastTouch_<3)
        return false;
    activityExpression_=name;activityX_=clamp(x,-1,1);activityY_=clamp(y,-1,1);
    activityUntil_=now+std::min(duration,.35);
    return true;
}
bool Face::activityActive(double now) const {return now<activityUntil_ && !touching;}
void Face::clearActivity(double now) {
    if(activityUntil_>0)nextLook_=std::max(nextLook_,now+.5);
    activityUntil_=0;
}
void Face::tilt(float angle, double now, double duration) {
    if (!std::isfinite(angle) || !std::isfinite(duration) || touching) return;
    expressiveTilt_ = clamp(angle, -.18, .18);
    tiltUntil_ = now + std::clamp(duration, .1, 2.);
}
std::vector<FaceEvent> Face::takeEvents() {
    std::vector<FaceEvent> out;
    out.swap(events_);
    return out;
}
void Face::update(double now, double dt) {
    now_ = now;
    if (!baseline_.empty() && now > baselineUntil_)
        baseline_.clear();
    dt = std::clamp(dt, 0., .05);
    affection_ = std::max(0.f, affection_ - float(dt) * .006f);
    if (touching && now - touchStart_ > .7 && now - lastPet_ > 1.5) {
        pet(now);
        stroke_ = true;
    }
    if (showcase_ && !touching && now >= nextShowcase_ && now - lastTouch_ > 5) {
        const auto names = expressions();
        setExpression(names[showcaseIndex_++ % names.size()], now, 5);
        nextShowcase_ = now + 6.5;
    }
    if (clip_) {
        if (now < clipUntil_)
            target_ = clip_->at(now - clipStart_);
        else {
            clip_ = nullptr;
            expressionUntil_ = 0;
        }
    }
    bool visualActive = now < visualUntil_ && !touching;
    bool localActive = activityActive(now) && !visualActive;
    if (!clip_ && now >= expressionUntil_) {
        currentExpression = visualActive ? visualExpression_ : localActive ? activityExpression_ : baseline_.empty() ? ((now - lastInteraction_ > 75)
                                                     ? "sleepy"
                                                     : (affection_ > .35 ? "content" : "neutral"))
                                              : baseline_;
        target_ = expression(currentExpression);
    }
    if (visualActive) { targetX_ = visualX_; targetY_ = visualY_; }
    else if (localActive) { targetX_=activityX_;targetY_=activityY_; }
    float tilt = !touching && now < tiltUntil_ ? expressiveTilt_ : visualActive ? visualTilt_ : 0;
    headTilt_ += (tilt - headTilt_) * (1 - std::exp(-float(dt) * 7.f));
    // Restore the original quick, critically damped gaze. Attention policy
    // controls how often targets change; motion itself should remain responsive.
    if (!visualActive && !localActive && now >= gazeUntil_ && now >= nextLook_ && !touching) {
        targetX_ = random(-.75, .75);
        targetY_ = random(-.38, .35);
        nextLook_ = now + random(1.8, 4.8);
    }
    if (now >= nextBlink_ && !touching)
        blink(now);
    current_ = mix(current_, target_, 1 - std::exp(-float(dt) * (clip_ ? 24.f : 10.f)));
    const float omega = 20.f, t = float(dt), decay = std::exp(-omega * t);
    for (auto values : {std::array<float *, 3>{&gazeX, &velocityX_, &targetX_},
                        std::array<float *, 3>{&gazeY, &velocityY_, &targetY_}}) {
        float delta = *values[0] - *values[2], temp = (*values[1] + omega * delta) * t;
        *values[0] = *values[2] + (delta + temp) * decay;
        *values[1] = (*values[1] - omega * temp) * decay;
    }
}
Pose Face::pose() const {
    Pose p = current_;
    p.angle += headTilt_;
    float age = float(now_ - blinkStart_);
    float closure = 0;
    if (age >= 0 && age < .19f) {
        closure = age < .065f ? smooth(age / .065f) : 1 - smooth((age - .065f) / .125f);
    }
    for (int i = 0; i < 2; i++) {
        if (!wink_ || i == 0) {
            p.eyes[i].height = std::max(4.f, p.eyes[i].height * (1 - .96f * closure));
        }
        p.eyes[i].x += gazeX * 20;
        p.eyes[i].y += gazeY * 13;
    }
    p.y += std::sin(now_ * 2.0) * 1.2f;
    if (touching && now_ - touchStart_ > .7) {
        p.angle += std::sin(now_ * 2.4) * .022f;
        p.y -= 2;
    }
    return p;
}
std::string Face::status(double now) const {
    std::ostringstream s;
    s << std::fixed << std::setprecision(4);
    s << "\"expression\":\"" << currentExpression << "\",\"gaze\":[" << gazeX << ',' << gazeY
      << "],\"touching\":" << (touching ? "true" : "false") << ",\"taps\":" << taps
      << ",\"pets\":" << pets << ",\"affection\":" << affection_
      << ",\"showcase\":" << (showcase_ ? "true" : "false") << ",\"baseline\":\""
      << (baseline_.empty() ? "auto" : baseline_) << "\"" << ",\"baseline_seconds_remaining\":"
      << (baseline_.empty() ? 0 : std::max(0., baselineUntil_ - now))
      << ",\"idle_seconds\":" << std::max(0., now - lastInteraction_);
    s << ",\"visual_active\":" << (now < visualUntil_ && !touching ? "true" : "false")
      << ",\"following_hand\":" << (followingHand(now) ? "true" : "false")
      << ",\"head_tilt\":" << headTilt_;
    s << ",\"activity_active\":" << (activityActive(now) ? "true" : "false");
    return s.str();
}

Renderer::Renderer() {
    for (size_t i = 0; i < glow_.size(); i++) {
        float d = i / 64.f;
        glow_[i] = std::exp(-d * d / 26.f);
    }
}
void Renderer::drawActivity(const ActivityVisual &o, double time, std::vector<uint32_t> &pixels) const {
    if(pixels.size()!=Width*Height)return;
    const bool lower=o.family=="pebbles"||o.family=="ball";
    const int firstRow=lower?215:0, lastRow=lower?310:119;
    const float x=240+o.x*175, y=156+o.y*120;
    const float aimX=240+o.aimX*175, aimY=156+o.aimY*120;
    const bool caught=o.phase=="caught", escaped=o.phase=="escaped"||o.phase=="settled";
    const float fade=escaped?float(std::max(0.,1-o.phaseAge)):1.f;
    auto dot=[&](float cx,float cy,float radius,float gain,int red,int green,int blue){
        for(int py=std::max(firstRow,int(cy-radius));py<=std::min(lastRow,int(cy+radius));++py)
            for(int px=std::max(0,int(cx-radius));px<=std::min(Width-1,int(cx+radius));++px){
                float d=std::hypot(px+.5f-cx,py+.5f-cy);
                float a=std::max(0.f,1-d/radius);a=a*a*gain;
                auto& pixel=pixels[py*Width+px];
                int r=std::min(255,int((pixel>>16)&255)+int(red*a));
                int g=std::min(255,int((pixel>>8)&255)+int(green*a));
                int b=std::min(255,int(pixel&255)+int(blue*a));
                pixel=uint32_t((r<<16)|(g<<8)|b);
            }
    };
    auto stone=[&](float cx,float cy,float rx,float ry,int red,int green,int blue,float opacity){
        for(int py=std::max(firstRow,int(cy-ry-1));py<=std::min(lastRow,int(cy+ry+1));++py)
            for(int px=std::max(0,int(cx-rx-1));px<=std::min(Width-1,int(cx+rx+1));++px){
                float dx=(px+.5f-cx)/rx,dy=(py+.5f-cy)/ry;
                float a=std::clamp((1-std::hypot(dx,dy))*std::min(rx,ry),0.f,1.f)*opacity;
                float shade=std::clamp(.85f-.15f*dy-.1f*dx,.6f,1.f);
                auto& pixel=pixels[py*Width+px];
                int r=int(((pixel>>16)&255)*(1-a)+red*shade*a);
                int g=int(((pixel>>8)&255)*(1-a)+green*shade*a);
                int b=int((pixel&255)*(1-a)+blue*shade*a);
                pixel=uint32_t((r<<16)|(g<<8)|b);
            }
    };
    if(o.phase=="aim" || o.phase=="miss" || o.phase=="cleared" || o.phase=="nudged"){
        float radius=o.phase=="aim"?float(std::max(6.,20-o.phaseAge*22)):float(8+o.phaseAge*15);
        float gain=o.phase=="aim"?.34f:float(std::max(0.,.35-o.phaseAge*.5));
        for(int i=0;i<32;++i){float angle=i*6.2831853f/32;
            dot(aimX+std::cos(angle)*radius,aimY+std::sin(angle)*radius,1.7f,gain,95,190,170);}
    }
    if(o.family=="pebbles"){
        for(const auto& p:o.objects)stone(240+p[0]*175,156+p[1]*120,10,7,155,190,182,fade);
        if(o.phase=="tidied")for(int i=0;i<3;++i)dot(x+(i-1)*9,y-3,3,float(std::max(0.,1-o.phaseAge)),130,210,175);
    }else if(o.family=="ball"){
        dot(x,y,17,.25f*fade,70,170,170);
        stone(x,y,12,12,130,222,210,fade);
        dot(x-3.6f,y-4,4.4f,.7f*fade,210,255,250);
    }else if(caught){
        for(int i=0;i<5;++i){float angle=i*6.2831853f/5;
            float radius=float(4+o.phaseAge*18),gain=float(std::max(0.,1-o.phaseAge));
            dot(x+std::cos(angle)*radius,y+std::sin(angle)*radius,6,gain,230,245,130);}
    }else{
        float pulse=float(.78+.18*std::sin(time*7));
        dot(x,y,24,pulse*fade*.45f,140,190,55);
        dot(x,y,8.4f,fade,255,255,165);
        dot(x,y,3.6f,fade,255,255,235);
    }
}
void Renderer::draw(const Pose &p, float gazeX, float gazeY, double time,
                    std::vector<uint32_t> &pixels, bool phoneStyle, float gloss) const {
    pixels.assign(Width * Height, 0x00030508);
    const float faceCos = std::cos(p.angle), faceSin = std::sin(p.angle);
    for (const auto &e : p.eyes) {
        const float angle = p.angle + e.angle, cs = std::cos(angle), sn = std::sin(angle);
        float cx = Width * .5f + p.x + (e.x * faceCos - e.y * faceSin) * p.scale;
        float cy = Height * .49f + p.y + (e.x * faceSin + e.y * faceCos) * p.scale;
        if(phoneStyle){cx+=gazeX*5*p.scale;cy+=gazeY*3.25f*p.scale;}
        const float hw = std::max(2.f, e.width * p.scale * .5f),
                    hh = std::max(2.f, e.height * p.scale * .5f);
        const float radius = std::min(std::min(hw, hh), std::max(2.f, e.radius * p.scale));
        const int reach = int(std::hypot(hw, hh)) + 13;
        const int x0 = std::max(0, int(cx) - reach), x1 = std::min(Width - 1, int(cx) + reach);
        const int y0 = std::max(0, int(cy) - reach), y1 = std::min(Height - 1, int(cy) + reach);
        for (int y = y0; y <= y1; y++)
            for (int x = x0; x <= x1; x++) {
                float dx = x + .5f - cx, dy = y + .5f - cy;
                float u = dx * cs + dy * sn, v = -dx * sn + dy * cs;
                float qx = std::abs(u) - hw + radius, qy = std::abs(v) - hh + radius;
                float outsideX = std::max(qx, 0.f), outsideY = std::max(qy, 0.f);
                float d = std::sqrt(outsideX * outsideX + outsideY * outsideY) +
                          std::min(std::max(qx, qy), 0.f) - radius;
                // Independent lids turn the same outline into a squint, smile, or frown.
                float top = -hh + 2 * hh * e.top + e.slope * u;
                float bottom = hh - 2 * hh * e.bottom - e.curve * (1 - clamp(u * u / (hw * hw)));
                d = std::max(d, std::max(top - v, v - bottom));
                if (d > 11)
                    continue;
                float coverage = clamp(.5f - d);
                float glow = glow_[std::min(2047, int(std::max(d, 0.f) * 64))] * p.glow;
                float hx = u / hw - gazeX * .4f, hy = v / hh - gazeY * .4f;
                float highlight = .72f + .28f / (1 + hx * hx * 2 + hy * hy * 1.3f);
                // A restrained gradient and edge glow preserve the eye silhouette on the LCD.
                float intensity = coverage * highlight + glow * (1 - coverage);
                float scan = 1 - .025f * ((y & 1) != 0);
                int r = int(3 + intensity * (79 + 24 * coverage) * scan);
                int g = int(5 + intensity * 238 * scan), b = int(8 + intensity * 241 * scan);
                uint32_t color =
                    (std::min(r, 255) << 16) | (std::min(g, 255) << 8) | std::min(b, 255);
                if(phoneStyle&&coverage>.95f){
                    float fx=(u/hw-gazeX*.55f)/(.25f+gloss*.05f);
                    float fy=(v/hh-gazeY*.48f+.08f)/(.35f+gloss*.06f);
                    float radius=std::sqrt(fx*fx+fy*fy);
                    float core=clamp((1.02f-radius)*5)*coverage;
                    if(core>0){
                        float rr=(color>>16)&255,gg=(color>>8)&255,bb=color&255;
                        float sheen=clamp(1-radius*radius);
                        rr=rr*(1-core)+(207+42*sheen)*core;
                        gg=gg*(1-core)+(243+12*sheen)*core;
                        bb=bb*(1-core)+(233+20*sheen)*core;
                        color=(std::max(int(rr),int((color>>16)&255))<<16)|
                              (std::max(int(gg),int((color>>8)&255))<<8)|std::max(int(bb),int(color&255));
                    }
                }
                auto &dest = pixels[y * Width + x];
                dest = std::max(dest, color);
            }
    }
    (void)time;
}
void Renderer::savePPM(const std::string &path, const std::vector<uint32_t> &pixels) {
    std::ofstream out(path, std::ios::binary);
    if (!out)
        throw std::runtime_error("Cannot save " + path);
    out << "P6\n" << Width << ' ' << Height << "\n255\n";
    for (auto c : pixels) {
        char rgb[3] = {char(c >> 16), char(c >> 8), char(c)};
        out.write(rgb, 3);
    }
    if (!out)
        throw std::runtime_error("Failed writing " + path);
}
} // namespace companion
