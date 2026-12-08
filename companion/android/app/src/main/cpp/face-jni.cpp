#include "face.hpp"
#include "activity-body.hpp"
#include "character-runtime.hpp"
#include "environment-runtime.hpp"
#include "environment-body.hpp"
#include "visual-body.hpp"
#include "acoustic-body.hpp"
#include "jni-values.hpp"
#include "attention.hpp"
#include <jni.h>
#include <algorithm>
#include <sstream>

namespace {
struct Body {
    pip::Attention* attention=nullptr; // borrowed from the main-thread director owner
    companion::AcousticBody* acoustic=nullptr;
    companion::Face face;
    companion::Renderer renderer;
    std::vector<uint32_t> pixels;
    double previous = -1;
    unsigned completed = 0, cancelled = 0;
    std::string lastGesture;
    CharacterRuntime* runtime = nullptr;
    std::unique_ptr<pip::Independent> fixturePlay;
    std::unique_ptr<companion::ActivityBody> activity;
    pip::Independent* play = nullptr;
    std::mt19937_64 fixtureRandom{43}, fixtureAudio{43 ^ 0x504950};
    std::vector<uint32_t> objectPixels;
    std::string fixture;
    std::string voiceState = "idle";
    pip::Json lastVocalOffer = nullptr;
    pip::Json pendingVocalOffer = nullptr;
    bool independentEnabled = false, settingsOpen = false, interactive = true, fixtureStarted = false, petting = false;
    double nextPolicy = 0;
    std::vector<std::pair<companion::FaceEvent, double>> pending;
    explicit Body(double now, std::string testFamily) : previous(now), fixture(std::move(testFamily)) { face.idle(now); }
    void attach(CharacterRuntime* character, double mono) {
        runtime = character;
        if (!runtime) return;
        if (fixture == "firefly" || fixture == "pebbles" || fixture == "ball") {
            fixturePlay = std::make_unique<pip::Independent>(runtime->session + "-fixture", mono,
                [this]() { return std::generate_canonical<double, 53>(fixtureRandom); },
                [this]() { return std::generate_canonical<double, 53>(fixtureAudio); }, std::vector<std::string>{fixture}, true);
            fixturePlay->development = &runtime->character->development();
            fixturePlay->replayStart(mono); play = fixturePlay.get();
        } else { runtime->resumePlay(mono); play = runtime->play.get(); }
        activity = std::make_unique<companion::ActivityBody>(face, *play);
    }
    void drain(double wall) {
        for (const auto& event : face.takeEvents()) {
            if (attention&&event.physical) attention->touch({{"source","android-touch"},{"event",event.kind}},wall);
            if (event.kind != "contact") { ++completed; lastGesture = event.kind; }
            if (runtime) runtime->interaction(event, wall);
            else if (pending.size() < 64) pending.emplace_back(event, wall);
        }
    }
    void policy(double mono, double wall, bool quiet) {
        if (!runtime || mono < nextPolicy) return;
        nextPolicy = mono + .25;
        auto& character = *runtime->character;
        character.advance(wall);
        const auto directed=attention?attention->context(wall):pip::Json::object();
        face.setBaseline(directed.value("baseline",pip::Json()).is_string()?directed.at("baseline").get<std::string>():character.baseline(wall,quiet),mono);
        const auto durations = character.development().durations();
        face.socialStyle(durations.at("stroke").get<double>(), durations.at("hold").get<double>(), mono);
        if (settingsOpen || voiceState!="idle" || !interactive || (play && play->occupied())) return;
        if (directed.value("available",false)&&!directed.value("activity",pip::Json()).is_null()) return;
        const auto intent = character.intent(wall, quiet);
        if (intent.is_null()) return;
        bool accepted = false;
        if (intent.at("kind") == "welcome") accepted = face.offerGreeting(&runtime->greeting, mono);
        else {
            std::istringstream command(intent.at("command").get<std::string>());
            std::string offer, name; double duration; float x, y;
            if (command >> offer >> name >> duration >> x >> y) accepted = face.offer(name, duration, x, y, mono);
        }
        if (accepted) character.accepted(intent, wall, quiet);
    }
};
Body* body(jlong handle) { return reinterpret_cast<Body*>(handle); }
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeFace_create(JNIEnv* env, jclass, jdouble now, jstring family) {
    const char* text = env->GetStringUTFChars(family, nullptr);
    if (!text) return 0;
    std::string fixture(text); env->ReleaseStringUTFChars(family, text);
    return reinterpret_cast<jlong>(new Body(now, fixture));
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_destroy(JNIEnv*, jclass, jlong handle) { delete body(handle); }
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_attach(JNIEnv*, jclass, jlong handle, jlong character, jdouble mono, jdouble wall) {
    auto* b = body(handle);
    if (!b || b->runtime == reinterpret_cast<CharacterRuntime*>(character)) return;
    b->attach(reinterpret_cast<CharacterRuntime*>(character), mono);
    if (b->runtime) for (const auto& [event, at] : b->pending)
        if (wall - at <= 3 && wall >= at) b->runtime->interaction(event, at);
    b->pending.clear();
    b->nextPolicy = 0;
}
extern "C" JNIEXPORT jlong JNICALL
Java_org_pipcompanion_android_NativeFace_render(JNIEnv* env, jclass, jlong handle, jdouble now, jdouble wall, jboolean quiet, jboolean interactive, jintArray output, jintArray objects) {
    auto* b = body(handle);
    if (!b || env->GetArrayLength(output) != companion::Width * companion::Height || env->GetArrayLength(objects) != companion::Width * companion::Height) return 0;
    const double dt = b->previous < 0 ? 0 : std::clamp(now - b->previous, 0., .05);
    b->previous = now;
    b->interactive = interactive;
    if (b->activity) {
        const auto facts = pip::Json::parse("{" + b->face.status(now) + "}");
        auto bodyFacts = facts;
        bodyFacts["ok"] = true; bodyFacts["active"] = b->interactive; bodyFacts["visible"] = true;
        bodyFacts["settings"] = {{"independent_enabled", b->independentEnabled}, {"open", b->settingsOpen}};
        bodyFacts["voice_state"] = b->voiceState;
        const bool effectiveQuiet = quiet || wall < b->runtime->character->state().at("quiet_until").get<double>();
        if (b->fixturePlay && !b->fixtureStarted && b->interactive && b->independentEnabled && !b->settingsOpen && !effectiveQuiet) {
            b->fixturePlay->replayStart(now); b->fixtureStarted = true;
        }
        b->activity->prepare(now, bodyFacts, effectiveQuiet);
        b->runtime->learnPlay(*b->play);
    }
    b->policy(now, wall, quiet);
    b->face.update(now, dt);
    b->renderer.draw(b->face.pose(), b->face.gazeX, b->face.gazeY, now, b->pixels, true);
    for (auto& pixel : b->pixels) pixel |= 0xff000000;
    env->SetIntArrayRegion(output, 0, b->pixels.size(), reinterpret_cast<const jint*>(b->pixels.data()));
    int layer = b->activity ? b->activity->layer(now) : 0;
    if (layer) {
        b->activity->draw(b->renderer, now, b->objectPixels);
        for (auto& pixel : b->objectPixels) pixel |= 0xff000000;
        env->SetIntArrayRegion(objects, 0, b->objectPixels.size(), reinterpret_cast<const jint*>(b->objectPixels.data()));
    }
    return ((b->activity ? b->activity->token() : 0) << 2) | layer;
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_presented(JNIEnv*, jclass, jlong handle, jlong receipt, jdouble now) {
    auto* b = body(handle);
    if (!b || !b->activity) return;
    auto offer = b->activity->acknowledge(receipt, now);
    if (!offer.is_null()) { b->lastVocalOffer = offer; b->pendingVocalOffer = std::move(offer); }
    b->runtime->learnPlay(*b->play);
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_configure(JNIEnv*, jclass, jlong handle, jboolean enabled, jboolean settings, jdouble now) {
    auto* b = body(handle);
    if (!b) return;
    if (b->activity && (b->independentEnabled != bool(enabled) || b->settingsOpen != bool(settings))) {
        b->activity->interrupt(now, !enabled ? "Independent activity is off" : settings ? "Settings or camera" : "Presentation changed", true, !enabled);
        b->runtime->learnPlay(*b->play);
    }
    b->independentEnabled = enabled; b->settingsOpen = settings;
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_voiceState(JNIEnv* env,jclass,jlong handle,jstring state,jdouble now) {
    try {
        auto* b=body(handle);if (!b) return;
        const auto next=pipjni::string(env,state,32);
        if (next!="idle"&&next!="listening"&&next!="transcribing"&&next!="thinking"&&next!="searching"&&next!="reading"&&next!="speaking"&&next!="error"&&next!="camera")
            throw std::invalid_argument("Invalid voice state");
        if (next!=b->voiceState&&next!="idle"&&b->activity) {
            b->activity->interrupt(now,"Conversation",true,false);b->runtime->learnPlay(*b->play);
        }
        b->voiceState=next;b->pendingVocalOffer=nullptr;
    } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeFace_audioFacts(JNIEnv* env, jclass, jlong handle, jdouble now, jdouble wall) {
    auto* b = body(handle);
    if (!b) return env->NewStringUTF("{}");
    auto facts = pip::Json::parse("{" + b->face.status(now) + "}");
    facts["ok"] = true;
    facts["voice_state"] = b->voiceState;
    facts["settings"] = {{"independent_enabled",b->independentEnabled},{"open",b->settingsOpen}};
    facts["quiet_until"] = b->runtime ? b->runtime->character->state().at("quiet_until") : pip::Json(0);
    facts["character_quiet"] = wall < facts["quiet_until"].get<double>();
    if (b->play && !b->play->world().is_null()) {
        const auto& w = b->play->world(); const auto shown = b->activity->status(now);
        facts["independent"] = {{"active",b->play->occupied() && b->activity->layer(now) && !shown.at("paused").get<bool>()},
            {"id",w.at("id")},{"phase",w.at("phase")},{"outcome_id",w.at("outcome_id")},{"event",w.at("event")}};
    }
    facts["offer"] = b->pendingVocalOffer; b->pendingVocalOffer = nullptr;
    return env->NewStringUTF(facts.dump(-1,' ',true).c_str());
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_bindAttention(JNIEnv* env,jclass,jlong handle,jlong attention,jlong environment,jdouble wall) {
    try {
        auto* b=body(handle);if (!b) return;auto* a=reinterpret_cast<pip::Attention*>(attention);
        if (b->attention==a) return;b->attention=a;if (!a) return;
        a->physicalSources={"android-touch"};a->episodeSources={"android.light","android.accelerometer"};a->episodeAttention=true;
        if (auto* e=reinterpret_cast<EnvironmentRuntime*>(environment)) {
            a->configurePerception(e->config,wall);
            for (const auto& reading:e->latest) {
                const double age=wall-reading.at("at").get<double>();if (age>=0&&age<=2) a->observe(reading,wall);
            }
            a->environment=e->environment.context();
        }
        a->syncTouch(b->face.touching,wall);
    } catch (const std::exception& e) { pipjni::failure(env,e); }
}
extern "C" JNIEXPORT jboolean JNICALL
Java_org_pipcompanion_android_NativeFace_directorAction(JNIEnv* env,jclass,jlong handle,jstring input,jdouble now) {
    try {
        auto* b=body(handle);if (!b||!b->interactive||b->settingsOpen) return false;
        const auto raw=pipjni::parse(pipjni::string(env,input,4096));const auto normalized=pip::normalizeDecision({{"operation","rest"},{"summary","Validate expressive action."},{"actions",pip::Json::array({raw})}},false);
        const auto& a=normalized.at("actions").at(0);
        return b->face.offer(a.at("expression").get<std::string>(),a.at("duration").get<double>(),a.at("x").get<float>(),a.at("y").get<float>(),now);
    } catch (const std::exception& e) { pipjni::failure(env,e);return false; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeFace_environment(JNIEnv* env,jclass,jlong handle,jlong model,jdouble mono,jdouble wall,
    jboolean quiet,jboolean active,jboolean blocked,jstring input) {
    try {
        auto* b=body(handle);auto* r=reinterpret_cast<EnvironmentRuntime*>(model);
        if (!b||!r) return pipjni::json(env,pip::Json::array());
        const auto frame=pipjni::parse(pipjni::string(env,input,32768));const auto readings=frame.value("observations",pip::Json::array());
        if (!readings.is_array()||readings.size()>8) throw std::invalid_argument("Invalid sensor frame");
        const bool effectiveQuiet=quiet||(b->runtime&&wall<b->runtime->character->state().at("quiet_until").get<double>());
        const bool priority=blocked||b->settingsOpen||b->voiceState!="idle"||b->face.followingHand(mono);
        r->clock(wall,mono);r->environment.controls(wall,active,priority,effectiveQuiet);
        if (frame.contains("power")) r->environment.power(frame["power"],wall);
        for (const auto& reading:readings) { r->ingest(reading);if (b->attention) b->attention->observe(reading,wall); }
        r->tick();auto offers=pip::Json::array();
        for (const auto& reaction:r->environment.takeReactions()) {
            const auto id=reaction.at("episode_id").get<std::string>();
            if (b->attention&&r->environment.episodes().contains(id)) {
                const auto& episode=r->environment.episodes().at(id);const auto kind=episode.at("kind");const bool light=kind=="darkened"||kind=="brightened";
                b->attention->reconsider("environment",wall,{{"type",light?"light.changed":"motion.changed"},{"source",light?"android.light":"android.accelerometer"},
                    {"episode_id",id},{"at",episode.at("at")},{"salience",.8}});
            }
            auto offer=companion::environmentalReaction(r->environment,reaction,b->face,b->activity.get(),wall,mono,active&&!effectiveQuiet&&!priority);
            if (!offer.is_null()) { offer["environment_session"]=r->session;offers.push_back(offer); }
        }
        if (b->attention) b->attention->environment=r->environment.context();
        if (b->runtime&&b->play) b->runtime->learnPlay(*b->play);
        return pipjni::json(env,offers);
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeFace_visual(JNIEnv* env,jclass,jlong handle,jlong model,jdouble now,jstring controls,jstring frame) {
    try {
        auto* b=body(handle);auto* visual=reinterpret_cast<companion::VisualBody*>(model);
        if (!b||!visual) return pipjni::json(env,pip::Json::object());
        auto context=pipjni::parse(pipjni::string(env,controls,4096));
        if (b->settingsOpen||b->voiceState!="idle") context["busy"]=true;
        auto result=visual->step(b->face,b->activity.get(),now,context,pipjni::parse(pipjni::string(env,frame,32768)));
        if (b->runtime&&b->play) b->runtime->learnPlay(*b->play);
        return pipjni::json(env,result);
    } catch (const std::exception& e) { pipjni::failure(env,e);return nullptr; }
}
extern "C" JNIEXPORT jboolean JNICALL
Java_org_pipcompanion_android_NativeFace_acoustic(JNIEnv* env,jclass,jlong handle,jlong reflex,jdouble now,jstring controls,jstring event) {
    try {
        auto* b=body(handle);if (!b||!reflex) return false;b->acoustic=reinterpret_cast<companion::AcousticBody*>(reflex);
        auto context=pipjni::parse(pipjni::string(env,controls,4096));if (b->settingsOpen||b->voiceState!="idle") context["busy"]=true;
        const bool accepted=b->acoustic->apply(b->face,b->activity.get(),now,context,pipjni::parse(pipjni::string(env,event,4096)));
        if (b->runtime&&b->play) b->runtime->learnPlay(*b->play);return accepted;
    } catch (const std::exception& e) { pipjni::failure(env,e);return false; }
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_background(JNIEnv*, jclass, jlong handle, jdouble now) {
    auto* b = body(handle);
    if (!b || !b->activity) return;
    b->activity->interrupt(now, "Body backgrounded", true, true);
    b->runtime->learnPlay(*b->play);
}
extern "C" JNIEXPORT jint JNICALL
Java_org_pipcompanion_android_NativeFace_touch(JNIEnv*, jclass, jlong handle, jboolean down, jfloat x, jfloat y, jdouble now, jdouble wall) {
    auto* b = body(handle);
    if (!b) return 0;
    if (down && !b->face.touching && b->activity) b->activity->interrupt(now, "Physical attention");
    const auto previous = b->face.pets;
    b->face.touch(down, x, y, now, true);
    const bool first = b->face.pets > previous && !b->petting;
    if (first) b->petting = true;
    const int feedback = b->petting ? (down ? 1 : 2) | (first ? 4 : 0) : 0;
    if (!down) b->petting = false;
    b->drain(wall);
    return feedback;
}
extern "C" JNIEXPORT void JNICALL
Java_org_pipcompanion_android_NativeFace_cancel(JNIEnv*, jclass, jlong handle, jdouble now) {
    auto* b = body(handle);
    if (!b) return;
    if (b->face.touching) ++b->cancelled;
    b->face.cancelTouch(now);
    b->petting = false;
    b->face.takeEvents();
    b->pending.clear();
    if (b->runtime) b->runtime->character->cancelTouch();
}
extern "C" JNIEXPORT jstring JNICALL
Java_org_pipcompanion_android_NativeFace_status(JNIEnv* env, jclass, jlong handle, jdouble now) {
    auto* b = body(handle);
    if (!b) return env->NewStringUTF("{}");
    std::ostringstream out;
    out << "{\"face\":{" << b->face.status(now) << "},\"completed_gestures\":" << b->completed
        << ",\"cancelled_gestures\":" << b->cancelled << ",\"last_gesture\":\"" << b->lastGesture << "\"";
    if (b->play) out << ",\"independent\":" << b->play->status(true).dump(-1, ' ', true) << ",\"object_layer\":" << b->activity->status(now).dump(-1, ' ', true);
    out << ",\"acoustic_reflex\":" << (b->acoustic?b->acoustic->inspect().dump():"{}");
    out << ",\"voice_state\":\"" << b->voiceState << "\"";
    out << ",\"simulated_activity\":" << (!b->fixture.empty() ? "true" : "false")
        << ",\"last_activity_vocal_offer\":" << b->lastVocalOffer.dump() << "}";
    return env->NewStringUTF(out.str().c_str());
}
