// The energy attacks as light: beams, balls with their trails, bursts, waves and the flames round a
// hero who changes, composed anew for every frame of the game from what it says is there
// (assets/EnergyStyle.h says how each kind looks). Free of GL; EnergyPass draws it, the terrain and
// model shaders take its lights.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

#include "assets/EnergyStyle.h"
#include "core/Math.h"

namespace log2v {

struct EnergyVertex {
    enum Kind : std::uint8_t { Hot, Glow, Chip, Flame, Voxel };
    Vec3 at, normal;
    float along = 0, around = 0;  // of the streaks that run over it: px, turns
    float kind = 0, power = 1;    // Glow: how fast it fades towards its rim
    std::array<float, 4> rgba{};
    std::array<float, 3> core{};
    Vec3 axis;  // of a tube: how deep a look goes through it is told across that
};

// Light along a line, or of a point when both ends are one.
struct EnergyLight {
    Vec3 a, b;
    float reach = 0, strength = 0;
    EnergyStyle::Colour colour{};
};

class EnergyShow {
public:
    struct Beam {
        enum class Phase : std::uint8_t { Gathered, Fired, LetGo };
        std::uint32_t id = 0;
        const EnergyStyle* style = nullptr;
        Phase phase = Phase::Fired;
        bool stopped = false;
        int age = 0;      // frames
        Vec3 from, to;   // world px; gathered: both in his hands
    };
    struct Body {
        const EnergyStyle* style = nullptr;
        Vec3 at;           // its middle, world px
        float ground = 0;  // height of the ground under it
        float radius = 4;  // px
        float stage = -1;  // sprite frame progress 0..1 when known, else -1
        bool at_edge = false;  // of the game's picture, beyond which it draws nothing
        Vec3 ahead;            // the way it points; none when that cannot be told
    };
    struct Change {
        const EnergyStyle* style = nullptr;
        Vec3 feet;
        float tall = 28;
        bool shines = false;  // he has changed: the light he stands in is his own by now
    };

    // All there is in frame `tick` of the game, seen from `eye`: what is close before it stays
    // small. The same frame again changes nothing.
    void show(std::uint32_t tick, const Vec3& eye, const std::vector<Beam>& beams, const std::vector<Body>& bodies, const std::vector<Change>& changes);
    void reset();

    bool empty() const { return solid_.empty() && glow_.empty(); }
    const std::vector<EnergyVertex>& solid() const { return solid_; }  // opaque
    const std::vector<EnergyVertex>& glow() const { return glow_; }    // light over what is behind
    const std::vector<EnergyLight>& lights() const { return lights_; }

private:
    // One that flies or bursts, from frame to frame.
    struct Track {
        static constexpr int kPast = 10;
        Body body;
        Vec3 moves;  // px a frame
        std::array<Vec3, kPast> past{};
        int age = 0, gone = 0;  // frames it is there, frames since it went
        float last_stage = -1;
        int stage_age = 0;
        bool seen = false;
        std::uint32_t seed = 0;
    };
    struct Aura {
        Change change;
        float strength = 0;
        bool seen = false;
    };

    // `frames` of the game have passed since the last picture.
    void follow(const std::vector<Body>& bodies, int frames);
    void follow_changes(const std::vector<Change>& changes, int frames);
    void beam(const Beam& b);
    void bolt(const Beam& b);
    void gathered(const Beam& b);
    void flying(const Track& t);
    void trail(const Track& t, float radius);
    void blade(const Track& t);
    void star(const Track& t);
    void burst(const Track& t);
    void ring(const Track& t);
    void shock(const Track& t);
    void flash(const Track& t);
    void fading(const Track& t);
    void aura(const Aura& a);

    float room(const Vec3& at) const;  // the share of its size a thing there has
    void chip(const Vec3& at, float size, const EnergyStyle::Colour& colour);
    void cube(const Vec3& at, float size, const EnergyStyle::Colour& colour);
    void splash(const Vec3& at, const Vec3& way, float age, float life, int count, float speed, std::uint32_t seed, const EnergyStyle& s);

    std::uint32_t tick_ = 0;
    Vec3 eye_;
    bool started_ = false;
    std::uint32_t seeds_ = 0;
    std::vector<Track> tracks_;
    std::vector<Aura> auras_;
    std::vector<EnergyVertex> solid_, glow_;
    std::vector<EnergyLight> lights_;
};

}  // namespace log2v
