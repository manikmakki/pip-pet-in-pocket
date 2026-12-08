#pragma once
#include "environment.hpp"
#include "perception.hpp"
#include <cmath>

// Application-owned environmental state; main-thread confined after loading.
// Its body-local calibration is never serialized into a character checkpoint.
struct EnvironmentRuntime {
    pip::Json policy,config;
    pip::Environment environment;
    pip::Perception perception;
    std::string session;
    bool isolated;
    uint64_t observations=0,rejected=0,clockResets=0;
    double wall=0,mono=-1;
    pip::Json recentEvents=pip::Json::array(),trace=pip::Json::array(),latest=pip::Json::object();
    std::string error;
    EnvironmentRuntime(const pip::Json& restored,const pip::Json& options,const pip::Json& attention,std::string id,bool simulation)
        :policy(pip::environmentPolicy(options)),config(attention),environment(restored,policy,"android.light","android.accelerometer"),
         perception(attention),session(std::move(id)),isolated(simulation) {}
    void clock(double at,double monotonic) {
        if (!std::isfinite(at)||!std::isfinite(monotonic)) throw std::invalid_argument("Invalid environmental clock");
        if (!isolated&&mono>=0&&(std::abs((at-wall)-(monotonic-mono))>1 || monotonic-mono>5)) {
            environment=pip::Environment(environment.persistent(),policy,"android.light","android.accelerometer");
            perception=pip::Perception(config);latest.clear();recentEvents.clear();++clockResets;
        }
        wall=at;mono=monotonic;
    }
    void ingest(const pip::Json& value) {
        ++observations;
        try {
            if (!value.is_object()||!value.contains("simulated")||!value["simulated"].is_boolean()||(!isolated&&value["simulated"].get<bool>()))
                throw std::invalid_argument("Simulated observations require an isolated environment");
            auto events=perception.ingest(value,wall);for (const auto& e:events) recentEvents.push_back(e);
            environment.observe(value,wall);
            const auto source=value.value("source",std::string());
            if (source=="android.light"||source=="android.accelerometer") latest[source]=value;
        } catch (const std::exception& e) { ++rejected;error=e.what(); }
    }
    void tick() {
        for (const auto& e:perception.tick(wall)) recentEvents.push_back(e);
        for (const auto& e:perception.drainTrace()) trace.push_back(e);
        while (recentEvents.size()>32) recentEvents.erase(recentEvents.begin());
        while (trace.size()>128) trace.erase(trace.begin());
        environment.tick(wall);
    }
    pip::Json inspect(double now) const {
        return {{"context",environment.context()},{"observations",perception.snapshot(now)},{"latest",latest},{"events",recentEvents},
            {"trace",environment.trace()},{"perception_trace",trace},{"observations_seen",observations},{"rejected",rejected},
            {"clock_resets",clockResets},{"error",error},{"session",session},{"simulated",isolated}};
    }
};
