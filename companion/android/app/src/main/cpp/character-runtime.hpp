#pragma once
#include "character.hpp"
#include "face.hpp"
#include "independent.hpp"
#include <memory>
#include <random>

// Owned by the Application's CharacterSession, independently of Activity bodies.
// Constructed on its storage worker, then handed to the main thread exactly once.
struct CharacterRuntime {
    std::mt19937_64 rng;
    std::unique_ptr<pip::Character> character;
    std::mt19937_64 playRandom, audioRandom;
    std::unique_ptr<pip::Independent> play;
    companion::Clip greeting;
    std::string session;
    uint64_t sequence = 0;
    CharacterRuntime(pip::Json profile, pip::Json state, double now, bool quiet,
                     uint64_t seed, std::string sessionId, const std::string& clip)
        : rng(seed), playRandom(seed ^ 0x494e444550ULL), audioRandom(seed ^ 0x504950ULL), session(std::move(sessionId)) {
        character = std::make_unique<pip::Character>(std::move(profile), std::move(state), now, quiet,
            [this]() { return std::generate_canonical<double, 53>(rng); });
        if (!greeting.load(clip)) throw std::invalid_argument("Cannot load the approved hello clip");
    }
    void resumePlay(double mono) {
        if (!play) {
            play = std::make_unique<pip::Independent>(session, mono,
                [this]() { return std::generate_canonical<double, 53>(playRandom); },
                [this]() { return std::generate_canonical<double, 53>(audioRandom); });
            play->development = &character->development();
        } else play->pause(mono, "Foreground resumed", true);
    }
    void learnPlay(pip::Independent& activities) {
        while (!activities.experiences.empty()) {
            if (character->development().bout(activities.experiences.front())) character->dirty = true;
            activities.experiences.pop_front();
        }
    }
    void interaction(const companion::FaceEvent& event, double wall) {
        if (!event.physical) return;
        pip::Json input = {{"source", "android-touch"}, {"event", event.kind}, {"duration", event.duration},
            {"x", event.x}, {"y", event.y}, {"travel", event.travel}, {"event_id", session + "-" + std::to_string(++sequence)}};
        character->interaction(input, wall, pip::Origin::Physical);
    }
};
