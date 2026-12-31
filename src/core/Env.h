// Environment switches, read in one place. docs/debugging.md lists them all.
#pragma once

#include <cstdlib>
#include <string_view>

namespace log2v::env {

// The variable's value, or nullptr when unset.
inline const char* text(const char* name) { return std::getenv(name); }

// Set to anything but empty or a leading '0'.
inline bool flag(const char* name) {
    const char* value = std::getenv(name);
    return value && *value && *value != '0';
}

// LOG2V_PROFILE=1: rebuild costs and periodic frame timings.
inline bool profile() {
    static const bool on = flag("LOG2V_PROFILE");
    return on;
}

// LOG2V_DEBUG_HEIGHTS=1|2|3|4: 0 when unset; any other non-empty value is 1.
inline int debug_heights() {
    static const int level = [] {
        const char* value = std::getenv("LOG2V_DEBUG_HEIGHTS");
        if (!value || !*value) return 0;
        const int n = std::atoi(value);
        return n > 0 ? n : 1;
    }();
    return level;
}

}  // namespace log2v::env
