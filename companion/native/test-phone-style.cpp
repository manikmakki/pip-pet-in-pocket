#include "face.hpp"
#include <cassert>
#include <iostream>
using namespace companion;
static unsigned highlights(const std::vector<uint32_t>& pixels){unsigned count=0;for(auto pixel:pixels)if(((pixel>>16)&255)>200&&((pixel>>8)&255)>220)++count;return count;}
int main(){
    Renderer renderer;auto pose=expression("neutral");std::vector<uint32_t> legacy,phone;
    renderer.draw(pose,0,0,0,legacy);renderer.draw(pose,0,0,0,phone,true);
    assert(highlights(legacy)==0);assert(highlights(phone)>500);
    // The phone focus marks brighten the cyan eyes without a dark outline.
    auto light=[](uint32_t c){return 54*((c>>16)&255)+183*((c>>8)&255)+19*(c&255);};
    for(size_t i=0;i<phone.size();++i)assert(light(phone[i])>=light(legacy[i]));
    for(size_t i=0;i<phone.size();++i)if(((phone[i]>>16)&255)>200)assert(((legacy[i]>>8)&255)>150);
    for(auto& eye:pose.eyes)eye.height=4;
    renderer.draw(pose,1,1,0,phone,true);assert(highlights(phone)<100);
    for(const auto& name:expressions())for(float gaze:{-1.f,0.f,1.f}){
        renderer.draw(expression(name),gaze,gaze,0,phone,true,1);
        assert(phone.size()==size_t(Width*Height));
    }
    std::cout<<"Phone contrast, eyelid clipping, and legacy appearance checks passed\n";
}
