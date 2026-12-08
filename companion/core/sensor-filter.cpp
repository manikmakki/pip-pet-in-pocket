#include "sensor-filter.hpp"
#include <algorithm>
#include <cmath>

namespace pip {
namespace { constexpr double gravity=9.80665; }
SensorFilter::SensorFilter(std::string lightSource,std::string motionSource):lightSource_(std::move(lightSource)),motionSource_(std::move(motionSource)) {}
Json SensorFilter::reading(const std::string& source,const std::string& kind,const Json& value,double epoch,bool connected,Json features,bool cached) const {
    return {{"source",source},{"kind",kind},{"at",epoch},{"confidence",.8},{"value",value},{"simulated",false},{"connected",connected},
        {"features",features},{"cached",cached},{"delivery",kind=="light"?"on_change":"periodic"}};
}
Json SensorFilter::acceleration(double x,double y,double z,double mono,double epoch,bool own) {
    if (!std::isfinite(x)||!std::isfinite(y)||!std::isfinite(z)||!std::isfinite(mono)||!std::isfinite(epoch)||
        std::max({std::abs(x),std::abs(y),std::abs(z)})>1000 || (gravityReady_&&mono<=lastSample_)) { ++rejected_;return nullptr; }
    ++accelerationSamples_;hapticWindow_=hapticWindow_||own;
    if (!gravityReady_) { gx_=x;gy_=y;gz_=z;gravityReady_=true; }
    const double dt=lastSample_?std::clamp(mono-lastSample_,.01,.5):.05;lastSample_=mono;
    gx_+=.08*(x-gx_);gy_+=.08*(y-gy_);gz_+=.08*(z-gz_);
    const double strength=std::max(std::abs(std::sqrt(x*x+y*y+z*z)-gravity),std::sqrt((x-gx_)*(x-gx_)+(y-gy_)*(y-gy_)+(z-gz_)*(z-gz_)))/gravity;
    peak_=std::max(peak_,strength);jerk_=std::max(jerk_,std::abs(strength-previousStrength_)/dt);previousStrength_=strength;
    if (mono-lastMotion_<.2) return nullptr;
    lastMotion_=mono;
    auto result=reading(motionSource_,"motion",{{"x",std::clamp(gx_/gravity,-1.,1.)},{"y",std::clamp(gy_/gravity,-1.,1.)},{"strength",std::clamp(strength,0.,1.)}},epoch,true,
        {{"peak",std::clamp(peak_,0.,4.)},{"jerk",std::clamp(jerk_,0.,100.)},{"self_haptic",hapticWindow_}});
    peak_=jerk_=0;hapticWindow_=false;return result;
}
Json SensorFilter::light(double lux,double mono,double epoch) {
    if (!std::isfinite(lux)||!std::isfinite(mono)||!std::isfinite(epoch)) { ++rejected_;return nullptr; }
    ++lightSamples_;lux_=std::max(0.,lux);
    if (mono-lastLight_<.2) return nullptr;
    lastLight_=mono;return reading(lightSource_,"light",std::clamp(std::log1p(*lux_)/std::log1p(1000.),0.,1.),epoch);
}
Json SensorFilter::health(double mono,double epoch,bool lightConnected) {
    auto result=Json::array();
    if (lux_) result.push_back(reading(lightSource_,"light",std::clamp(std::log1p(*lux_)/std::log1p(1000.),0.,1.),epoch,lightConnected,Json::object(),true));
    if (mono-lastSample_>3) result.push_back(reading(motionSource_,"motion",nullptr,epoch,false));
    return result;
}
Json SensorFilter::disconnected(double epoch) const {
    return Json::array({reading(motionSource_,"motion",nullptr,epoch,false),reading(lightSource_,"light",nullptr,epoch,false)});
}
Json SensorFilter::status() const {
    return {{"accelerometer_samples",accelerationSamples_},{"light_samples",lightSamples_},{"rejected",rejected_},
        {"light_lux",lux_?Json(*lux_):Json()},{"gravity_ready",gravityReady_},{"gravity",{gx_,gy_,gz_}},{"last_sample",lastSample_}};
}
}
