// Whole-tile and wrapping arithmetic of the world map.
#pragma once

namespace log2v {

inline int floor_div(int a, int b) {
    int q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) --q;
    return q;
}

inline int floor_mod(int a, int b) { return a - floor_div(a, b) * b; }

// Shortest signed step between two readings of a register that wraps at
// `period` (BGxHOFS/VOFS are 9 bits).
inline int wrap_delta(int now, int before, int period) {
    int d = floor_mod(now - before, period);
    if (d >= period / 2) d -= period;
    return d;
}

}  // namespace log2v
