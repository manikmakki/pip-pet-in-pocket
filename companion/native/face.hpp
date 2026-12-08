#pragma once
#include <array>
#include <cstdint>
#include <random>
#include <string>
#include <vector>

namespace companion {
constexpr int Width = 480, Height = 320;
struct Eye {
    float x = 0, y = 0, width = 93, height = 112, angle = 0, radius = 21;
    float top = 0, bottom = 0, slope = 0, curve = 0;
};
struct Pose {
    std::array<Eye, 2> eyes;
    float x = 0, y = 0, angle = 0, scale = 1, glow = .18f;
};
struct Keyframe {
    double time = 0;
    Pose pose;
};
struct Clip {
    std::string name;
    std::vector<Keyframe> keys;
    double duration = 0;
    bool load(const std::string &path);
    Pose at(double time) const;
};
struct FaceEvent {
    std::string kind;
    double duration = 0;
    float x = 0, y = 0, travel = 0;
    bool physical = true;
};
Pose expression(const std::string &name);
std::vector<std::string> expressions();
Pose mix(const Pose &a, const Pose &b, float t);
bool finite(const Pose &pose);

class Face {
  public:
    explicit Face(uint32_t seed = 8);
    void update(double now, double dt);
    void setExpression(const std::string &name, double now, double duration = 5);
    void gaze(float x, float y, double now, double duration = 3);
    void blink(double now, bool wink = false);
    void touch(bool down, float x, float y, double now, bool physical = true);
    void cancelTouch(double now);
    void pet(double now);
    void socialStyle(double stroke, double hold, double now);
    void idle(double now);
    void play(const Clip *clip, double now);
    void setShowcase(bool enabled, double now);
    void setBaseline(const std::string &name, double now);
    bool offer(const std::string &name, double duration, float x, float y, double now);
    bool offerGreeting(const Clip *clip, double now);
    bool visualAttention(const std::string &name, float x, float y, float tilt, double now, double duration, bool hand=false);
    bool followingHand(double now) const;
    void clearVisual(double now);
    bool activityAttention(const std::string &name, float x, float y, double now, double duration);
    bool activityActive(double now) const;
    void clearActivity(double now);
    void tilt(float angle, double now, double duration);
    std::vector<FaceEvent> takeEvents();
    Pose pose() const;
    std::string status(double now) const;
    std::string currentExpression = "neutral";
    float gazeX = 0, gazeY = 0;
    bool touching = false;
    unsigned taps = 0, pets = 0;

  private:
    Pose current_, target_;
    std::mt19937 rng_;
    double socialStroke_ = 3.5, socialHold_ = 3.5, socialUntil_ = 0;
    double now_ = 0, nextLook_ = 1, nextBlink_ = 2.7, blinkStart_ = -10;
    double lastInteraction_ = 0, expressionUntil_ = 0, gazeUntil_ = 0, lastTouch_ = 0,
           touchStart_ = 0;
    double nextShowcase_ = 0, clipStart_ = 0, clipUntil_ = 0, lastPet_ = -10, lastTap_ = -10;
    float targetX_ = 0, targetY_ = 0, velocityX_ = 0, velocityY_ = 0;
    float touchX_ = 240, touchY_ = 160, travel_ = 0, affection_ = 0;
    bool wink_ = false, showcase_ = false, stroke_ = false;
    unsigned showcaseIndex_ = 0;
    const Clip *clip_ = nullptr;
    std::string baseline_;
    double baselineUntil_ = 0;
    double visualUntil_ = 0;
    float visualX_ = 0, visualY_ = 0, visualTilt_ = 0, headTilt_ = 0;
    std::string visualExpression_ = "neutral";
    bool visualHand_ = false;
    bool ambientOffer_ = false;
    double activityUntil_ = 0;
    float activityX_ = 0, activityY_ = 0;
    std::string activityExpression_ = "neutral";
    double tiltUntil_ = 0;
    float expressiveTilt_ = 0;
    std::vector<FaceEvent> events_;
    float totalTravel_ = 0, travelX_ = 0, travelY_ = 0;
    bool gesturePhysical_ = true, doubleTap_ = false;
    bool available(double now) const;
    float random(float lo, float hi);
};

struct ActivityVisual {
    float x=0, y=-.8f, aimX=0, aimY=-.8f;
    double phaseAge=0;
    std::string phase;
    std::string family="firefly";
    std::vector<std::array<float,2>> objects{};
};

class Renderer {
  public:
    Renderer();
    void draw(const Pose &pose, float gazeX, float gazeY, double time,
              std::vector<uint32_t> &pixels, bool phoneStyle=false, float gloss=0) const;
    static void savePPM(const std::string &path, const std::vector<uint32_t> &pixels);
    void drawActivity(const ActivityVisual &object, double time, std::vector<uint32_t> &pixels) const;

  private:
    std::array<float, 2048> glow_{};
};
} // namespace companion
