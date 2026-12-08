#pragma once
#include "character.hpp"

namespace pip {
// Pure contract from activity.py/llm.py. No network, renderer, clocks, storage
// or action authority. The caller owns request generations and factual context.
Json normalizeDecision(const Json& value, bool simulated);
Json directorSchema(const Json& base, const Json& request);
Json validateModelDecision(const Json& value, const Json& request);
Json scriptedDecision(const Json& request);
Json directorFallback(const Json& request);
Json modelResponse(const std::string& raw,const Json& request);
}
