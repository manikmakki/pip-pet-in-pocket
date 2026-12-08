#pragma once
#include "character.hpp"
#include <jni.h>
#include <set>

namespace pipjni {
inline std::string string(JNIEnv* env,jstring value,size_t limit=524288) {
    if (!value) throw std::invalid_argument("Missing native input");
    const jchar* chars=env->GetStringChars(value,nullptr);
    if (!chars) throw std::runtime_error("Cannot read native input");
    const std::u16string text(chars,chars+env->GetStringLength(value));env->ReleaseStringChars(value,chars);
    std::string result;
    for (size_t i=0;i<text.size();++i) {
        uint32_t point=text[i];
        if (point>=0xd800&&point<=0xdbff) {
            if (++i==text.size()||text[i]<0xdc00||text[i]>0xdfff) throw std::invalid_argument("Invalid Unicode surrogate");
            point=0x10000+((point-0xd800)<<10)+(text[i]-0xdc00);
        } else if (point>=0xdc00&&point<=0xdfff) throw std::invalid_argument("Invalid Unicode surrogate");
        if (point<0x80) result+=static_cast<char>(point);
        else if (point<0x800) { result+=static_cast<char>(0xc0|(point>>6));result+=static_cast<char>(0x80|(point&0x3f)); }
        else if (point<0x10000) { result+=static_cast<char>(0xe0|(point>>12));result+=static_cast<char>(0x80|((point>>6)&0x3f));result+=static_cast<char>(0x80|(point&0x3f)); }
        else { result+=static_cast<char>(0xf0|(point>>18));result+=static_cast<char>(0x80|((point>>12)&0x3f));result+=static_cast<char>(0x80|((point>>6)&0x3f));result+=static_cast<char>(0x80|(point&0x3f)); }
    }
    if (result.size()>limit) throw std::invalid_argument("Native input exceeds size limit");
    return result;
}
inline pip::Json parse(const std::string& input) {
    std::vector<std::set<std::string>> objects;
    return pip::Json::parse(input,[&](int depth,pip::Json::parse_event_t event,pip::Json& value) {
        if (depth>32) throw std::invalid_argument("Native JSON nesting exceeds limit");
        if (event==pip::Json::parse_event_t::object_start) objects.emplace_back();
        else if (event==pip::Json::parse_event_t::key&&!objects.back().insert(value.get<std::string>()).second) throw std::invalid_argument("Duplicate native JSON key");
        else if (event==pip::Json::parse_event_t::object_end) objects.pop_back();
        return true;
    });
}
inline void failure(JNIEnv* env,const std::exception& error) { env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),error.what()); }
inline jstring json(JNIEnv* env,const pip::Json& value) { return env->NewStringUTF(value.dump(-1,' ',true).c_str()); }
}
