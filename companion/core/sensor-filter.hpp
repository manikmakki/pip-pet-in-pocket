#pragma once
#include "character.hpp"
#include <optional>

namespace pip {
// Hardware-free conditioning from the Fairphone Sensors bridge. Acceleration is
// in m/s²; host clocks are monotonic seconds and epoch observation seconds.
class SensorFilter {
public:
    SensorFilter(std::string lightSource="fp4.light",std::string motionSource="fp4.accelerometer");
    Json acceleration(double x,double y,double z,double mono,double epoch,bool ownVibration);
    Json light(double lux,double mono,double epoch);
    Json health(double mono,double epoch,bool lightConnected);
    Json disconnected(double epoch) const;
    Json status() const;
private:
    std::string lightSource_,motionSource_;
    double lastMotion_=0,lastLight_=0,lastSample_=0,peak_=0,jerk_=0,previousStrength_=0;
    double gx_=0,gy_=0,gz_=0;
    bool gravityReady_=false,hapticWindow_=false;
    std::optional<double> lux_;
    uint64_t accelerationSamples_=0,lightSamples_=0,rejected_=0;
    Json reading(const std::string& source,const std::string& kind,const Json& value,double epoch,bool connected=true,Json features=Json::object(),bool cached=false) const;
};
}
