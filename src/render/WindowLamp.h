#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

// The lamp behind one lit window at night: its own brightness and slow drift,
// a flame's flutter in some rooms, and now and then a room turned low for a
// while. Windows are told apart by a seed from their world position, so each
// keeps its character as the camera moves. `window_lamp()` in
// shaders/terrain.frag mirrors this for stood buildings' panes (same hash, same
// terms): a pane and the spill light it casts stay in step.
namespace log2v::window_lamp {

// Stood buildings' glass groups into world cells this big (px): one rhythm
// per cell, both for the panes (terrain.frag) and for their spill light.
constexpr float kCellPx = 24.0f;

inline std::uint32_t mix(std::uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352dU;
    x ^= x >> 15;
    x *= 0x846ca68bU;
    x ^= x >> 16;
    return x;
}

// Seed of the world cell (cx, cy, cz).
inline std::uint32_t cell_seed(int cx, int cy, int cz) {
    return mix(static_cast<std::uint32_t>(cx) * 73856093U ^
               mix(static_cast<std::uint32_t>(cy) * 19349663U ^
                   mix(static_cast<std::uint32_t>(cz) * 83492791U)));
}

// Seed of the cell holding world point (x, y, z).
inline std::uint32_t seed_at(float x, float y, float z, float cell = kCellPx) {
    return cell_seed(static_cast<int>(std::floor(x / cell)), static_cast<int>(std::floor(y / cell)),
                     static_cast<int>(std::floor(z / cell)));
}

// k-th uniform number in [0, 1) of a seed.
inline float rnd(std::uint32_t seed, std::uint32_t k) {
    return static_cast<float>(mix(seed + k * 0x9e3779b9U) >> 8) * (1.0f / 16777216.0f);
}

// Lamp level of a room (about 0.2-1.1) at `t` seconds; multiplies the night
// glow of its panes and its spill.
inline float level(std::uint32_t seed, float t) {
    constexpr float kTau = 6.2831853f;
    // Each room its own lamp: some bright, some a dim reading light.
    float v = 0.70f + 0.30f * rnd(seed, 0);
    // A slow, barely-there drift on two unrelated periods (5-27 s), never in
    // step with the next room.
    v += 0.055f * std::sin(t * kTau / (9.0f + 18.0f * rnd(seed, 1)) + kTau * rnd(seed, 2));
    v += 0.030f * std::sin(t * kTau / (5.0f + 7.0f * rnd(seed, 3)) + kTau * rnd(seed, 4));
    // A third of the rooms are lit by fire or a candle: a quick, irregular flutter.
    if (rnd(seed, 5) < 0.33f) {
        const float p = kTau * rnd(seed, 6);
        v += 0.06f * std::sin(t * (7.1f + 3.0f * rnd(seed, 7)) + p) *
                 std::sin(t * (12.3f + 4.0f * rnd(seed, 8)) + 2.0f * p) +
             0.025f * std::sin(t * (23.0f + 6.0f * rnd(seed, 9)) + 3.0f * p);
    }
    // Someone turns the lamp low for a while: each 45-110 s stretch of a room
    // is dimmed with a 1 in 8 chance, changing over half a second.
    const float period = 45.0f + 65.0f * rnd(seed, 10);
    const float x = t / period + rnd(seed, 11);
    const float slot = std::floor(x);
    auto dimmed = [&](float s) {
        return rnd(seed ^ mix(static_cast<std::uint32_t>(static_cast<std::int32_t>(s))), 12) < 0.12f
                   ? 0.22f
                   : 1.0f;
    };
    float e = std::clamp((x - slot) * period / 0.5f, 0.0f, 1.0f);
    e = e * e * (3.0f - 2.0f * e);
    const float occupancy = dimmed(slot - 1.0f) + (dimmed(slot) - dimmed(slot - 1.0f)) * e;
    return v * occupancy;
}

}  // namespace log2v::window_lamp
