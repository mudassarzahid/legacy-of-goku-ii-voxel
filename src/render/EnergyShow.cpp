#include "render/EnergyShow.h"

#include <algorithm>
#include <cmath>

namespace log2v {
namespace {

using Colour = EnergyStyle::Colour;
using Kind = EnergyVertex::Kind;
using Shape = EnergyStyle::Shape;

constexpr float kTau = 6.2831853f;
constexpr int kFade = 9;           // frames a thing goes on after the game has dropped it
constexpr float kLeap = 14.0f;     // px a frame: farther than anything flies

float rnd(std::uint32_t seed, std::uint32_t k) {
    std::uint32_t x = seed * 0x9E3779B1u ^ (k + 1u) * 0x85EBCA77u;
    x = (x ^ x >> 15) * 0x2C1B3C6Du;
    x = (x ^ x >> 12) * 0x297A2D39u;
    return static_cast<float>((x ^ x >> 15) & 0xFFFFFFu) / 16777216.0f;
}

float share(float v, float from, float to) { return std::clamp((v - from) / (to - from), 0.0f, 1.0f); }
float wrap(float v) { return v - std::floor(v); }

// Two directions across `along`.
struct Frame {
    Vec3 along, u, v;
    explicit Frame(const Vec3& way) : along(normalize(way)) {
        const Vec3 up = std::abs(along.y) > 0.9f ? Vec3{1, 0, 0} : Vec3{0, 1, 0};
        u = normalize(cross(along, up));
        v = cross(u, along);
    }
    Vec3 round(float turns) const { return u * std::cos(turns * kTau) + v * std::sin(turns * kTau); }
};

struct Paint {
    Kind kind = Kind::Hot;
    Colour colour{}, core{1, 1, 1};
    float alpha = 1, power = 1;
};

EnergyVertex vertex(const Vec3& at, const Vec3& normal, float along, float around, const Paint& p) {
    return {at, normal, along, around, static_cast<float>(p.kind), p.power, {p.colour[0], p.colour[1], p.colour[2], p.alpha}, p.core, {}};
}

void quad(std::vector<EnergyVertex>* out, const EnergyVertex& a, const EnergyVertex& b, const EnergyVertex& c, const EnergyVertex& d) {
    out->insert(out->end(), {a, b, c, a, c, d});
}

// A tube along the points of `middle(share)`, as thick as `radius(share)`.
template <typename Middle, typename Radius>
void tube(std::vector<EnergyVertex>* out, const Middle& middle, const Radius& radius, float length, int steps, int sides, const Paint& paint) {
    std::vector<EnergyVertex> last, now;
    for (int i = 0; i <= steps; ++i) {
        const float t = static_cast<float>(i) / static_cast<float>(steps), e = 0.5f / static_cast<float>(steps);
        const Frame f(middle(std::min(1.0f, t + e)) - middle(std::max(0.0f, t - e)));
        const Vec3 at = middle(t);
        const float r = radius(t);
        now.clear();
        for (int k = 0; k <= sides; ++k) {
            const float a = static_cast<float>(k) / static_cast<float>(sides);
            const Vec3 n = f.round(a);
            now.push_back(vertex(at + n * r, n, t * length, a, paint));
            now.back().axis = f.along;
        }
        for (std::size_t k = 0; i > 0 && k + 1 < now.size(); ++k) quad(out, last[k], now[k], now[k + 1], last[k + 1]);
        last.swap(now);
    }
}

// A ball, drawn out along `way` by `stretch`.
void ball(std::vector<EnergyVertex>* out, const Vec3& at, float radius, const Paint& paint, const Vec3& way = {0, 1, 0}, float stretch = 1.0f) {
    if (radius <= 0.05f) return;
    constexpr int kRings = 9, kSides = 14;
    const Frame f(way);
    const auto point = [&](int i, int k) {
        const float down = static_cast<float>(i) / kRings, a = static_cast<float>(k) / kSides;
        const float s = std::sin(down * kTau * 0.5f), c = std::cos(down * kTau * 0.5f);
        return vertex(at + (f.along * (c * stretch) + f.round(a) * s) * radius, normalize(f.along * (c / stretch) + f.round(a) * s), down * radius * 3.0f, a, paint);
    };
    for (int i = 0; i < kRings; ++i)
        for (int k = 0; k < kSides; ++k) quad(out, point(i, k), point(i + 1, k), point(i + 1, k + 1), point(i, k + 1));
}

void hoop(std::vector<EnergyVertex>* out, const Vec3& at, const Vec3& axis, float radius, float thick, const Paint& paint) {
    const Frame f(axis);
    constexpr int kSteps = 28;
    tube(out, [&](float t) { return at + f.round(t) * radius; }, [&](float) { return thick; }, radius * kTau, kSteps, 6, paint);
}

Paint hot(const EnergyStyle& s) { return {Kind::Hot, s.glow, s.core, 1, 1}; }
Paint sheen(const EnergyStyle& s, float alpha, float power) { return {Kind::Glow, s.glow, s.core, alpha, power}; }

Colour mix_colour(const Colour& a, const Colour& b, float t) {
    return {a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t};
}

// A watertight jagged chain of cylinders and corner joints along `pts`, never pinching or twisting
// at sharp lightning bends.
void jagged_bolt(std::vector<EnergyVertex>* out, const std::vector<Vec3>& pts, float radius, int sides, const Paint& paint) {
    if (pts.size() < 2 || radius <= 0.04f) return;
    float along = 0.0f;
    std::vector<EnergyVertex> a_ring, b_ring;
    a_ring.reserve(static_cast<std::size_t>(sides + 1));
    b_ring.reserve(static_cast<std::size_t>(sides + 1));
    for (std::size_t i = 0; i + 1 < pts.size(); ++i) {
        const Vec3 d = pts[i + 1] - pts[i];
        const float seg = std::sqrt(dot(d, d));
        if (seg < 0.05f) continue;
        const Frame f(d);
        a_ring.clear();
        b_ring.clear();
        for (int k = 0; k <= sides; ++k) {
            const float a = static_cast<float>(k) / static_cast<float>(sides);
            const Vec3 n = f.round(a);
            a_ring.push_back(vertex(pts[i] + n * radius, n, along, a, paint));
            a_ring.back().axis = f.along;
            b_ring.push_back(vertex(pts[i + 1] + n * radius, n, along + seg, a, paint));
            b_ring.back().axis = f.along;
        }
        for (int k = 0; k < sides; ++k) {
            const auto u = static_cast<std::size_t>(k);
            quad(out, a_ring[u], b_ring[u], b_ring[u + 1], a_ring[u + 1]);
        }
        if (i + 2 < pts.size()) {
            // Compact corner ball joins neighbouring segments without gaps at sharp bends.
            constexpr int kRings = 4, kCols = 6;
            const auto pt = [&](int r, int c) {
                const float th = static_cast<float>(r) / kRings * 3.14159265f;
                const float ph = static_cast<float>(c) / kCols;
                const Vec3 n = f.along * std::cos(th) + f.round(ph) * std::sin(th);
                return vertex(pts[i + 1] + n * radius, n, along + seg, ph, paint);
            };
            for (int r = 0; r < kRings; ++r)
                for (int c = 0; c < kCols; ++c) quad(out, pt(r, c), pt(r + 1, c), pt(r + 1, c + 1), pt(r, c + 1));
        }
        along += seg;
    }
}

// One exposed face of a 1-px voxel cube at grid corner (x, y, z).
void voxel_face(std::vector<EnergyVertex>* out, float x, float y, float z, float step, int axis, float sign, const Colour& colour) {
    const Paint p{Kind::Voxel, colour, colour, 1, 1};
    const Vec3 n{axis == 0 ? sign : 0.0f, axis == 1 ? sign : 0.0f, axis == 2 ? sign : 0.0f};
    const float h = step * 0.5f;
    const Vec3 c{x + h + n.x * h, y + h + n.y * h, z + h + n.z * h};
    const Vec3 u = axis == 0 ? Vec3{0, h, 0} : Vec3{h, 0, 0};
    const Vec3 v = axis == 2 ? Vec3{0, h, 0} : Vec3{0, 0, h};
    quad(out, vertex(c - u - v, n, 0, 0, p), vertex(c + u - v, n, 0, 0, p),
         vertex(c + u + v, n, 0, 0, p), vertex(c - u + v, n, 0, 0, p));
}

// The core of a ball with its shell and the light round it.
void orb(std::vector<EnergyVertex>* solid, std::vector<EnergyVertex>* light, const Vec3& at, float radius, const EnergyStyle& s, float alpha = 1.0f) {
    ball(solid, at, radius * 0.86f, hot(s));
    ball(light, at, radius * 1.25f, sheen(s, 0.36f * alpha, 0.7f));
    ball(light, at, radius * 2.3f, sheen(s, 0.55f * alpha, 2.6f));
}

}  // namespace

float EnergyShow::room(const Vec3& at) const {
    const Vec3 off = at - eye_;
    return share(std::sqrt(dot(off, off)), 6, 44);
}

void EnergyShow::chip(const Vec3& at, float size, const Colour& colour) {
    const Paint p{Kind::Chip, colour, colour, 1, 1};
    const float h = size * room(at) * 0.5f;
    if (h < 0.05f) return;
    for (int axis = 0; axis < 3; ++axis) {
        for (const float side : {-1.0f, 1.0f}) {
            const Vec3 n{axis == 0 ? side : 0, axis == 1 ? side : 0, axis == 2 ? side : 0};
            const Vec3 u = axis == 0 ? Vec3{0, h, 0} : Vec3{h, 0, 0}, v = axis == 2 ? Vec3{0, h, 0} : Vec3{0, 0, h};
            const Vec3 c = at + n * h;
            quad(&solid_, vertex(c - u - v, n, 0, 0, p), vertex(c + u - v, n, 0, 0, p), vertex(c + u + v, n, 0, 0, p), vertex(c - u + v, n, 0, 0, p));
        }
    }
}

void EnergyShow::cube(const Vec3& at, float size, const Colour& colour) {
    const Paint p{Kind::Voxel, colour, colour, 1, 1};
    const float h = size * (0.35f + 0.65f * room(at)) * 0.5f;
    if (h < 0.08f) return;
    for (int axis = 0; axis < 3; ++axis) {
        for (const float side : {-1.0f, 1.0f}) {
            const Vec3 n{axis == 0 ? side : 0, axis == 1 ? side : 0, axis == 2 ? side : 0};
            const Vec3 u = axis == 0 ? Vec3{0, h, 0} : Vec3{h, 0, 0}, v = axis == 2 ? Vec3{0, h, 0} : Vec3{0, 0, h};
            const Vec3 c = at + n * h;
            quad(&solid_, vertex(c - u - v, n, 0, 0, p), vertex(c + u - v, n, 0, 0, p), vertex(c + u + v, n, 0, 0, p), vertex(c - u + v, n, 0, 0, p));
        }
    }
}

// Chips thrown out from a point and falling.
void EnergyShow::splash(const Vec3& at, const Vec3& way, float age, float life, int count, float speed, std::uint32_t seed, const EnergyStyle& s) {
    const float t = age / life;
    if (t < 0 || t >= 1) return;
    const Frame f(way);
    for (int i = 0; i < count; ++i) {
        const auto k = static_cast<std::uint32_t>(i) * 4u;
        const float open = 0.25f + 0.75f * rnd(seed, k), fast = speed * (0.5f + 0.8f * rnd(seed, k + 1u));
        const Vec3 go = f.along * (1.1f - open) + f.round(rnd(seed, k + 2u)) * open;
        const Vec3 p = at + go * (fast * age) + Vec3{0, -0.035f * age * age, 0};
        chip(p, (1.0f - t) * (0.9f + 1.1f * rnd(seed, k + 3u)), i % 3 == 0 ? s.core : (i % 3 == 1 ? s.glow : s.coil));
    }
}

void EnergyShow::reset() {
    tracks_.clear();
    auras_.clear();
    solid_.clear();
    glow_.clear();
    lights_.clear();
    started_ = false;
}

void EnergyShow::show(std::uint32_t tick, const Vec3& eye, const std::vector<Beam>& beams, const std::vector<Body>& bodies, const std::vector<Change>& changes) {
    constexpr std::uint32_t kGap = 12;  // frames without a picture after which it starts anew
    if (started_ && (tick < tick_ || tick > tick_ + kGap)) tracks_.clear();
    const int frames = started_ && tick >= tick_ ? static_cast<int>(std::min(tick - tick_, kGap)) : 1;
    started_ = true;
    tick_ = tick;
    eye_ = eye;
    follow(bodies, frames);
    follow_changes(changes, frames);
    solid_.clear();
    glow_.clear();
    lights_.clear();
    for (const Beam& b : beams) {
        if (b.style && b.style->shape == Shape::Bolt) bolt(b);
        else if (b.phase == Beam::Phase::Gathered) gathered(b);
        else beam(b);
    }
    for (const Track& t : tracks_) {
        switch (t.body.style->shape) {
            case Shape::Burst: burst(t); break;
            case Shape::Ring: ring(t); break;
            case Shape::Shock: shock(t); break;
            case Shape::Spark: flash(t); break;
            case Shape::Blade: blade(t); break;
            case Shape::Star: star(t); break;
            default: t.gone > 0 ? fading(t) : flying(t);
        }
    }
    for (const Aura& a : auras_) aura(a);
}

void EnergyShow::follow(const std::vector<Body>& bodies, int frames) {
    constexpr float kSpeed = 4.0f;  // px a frame, of one just let go
    const auto passed = static_cast<float>(frames);
    for (Track& t : tracks_) t.seen = false;
    for (const Body& b : bodies) {
        Track* same = nullptr;
        float nearest = kLeap * std::max(1.0f, passed);
        for (Track& t : tracks_) {
            if (t.seen || t.gone > 0 || t.body.style->shape != b.style->shape || t.body.style->glow != b.style->glow) continue;
            const Vec3 off = b.at - (t.body.at + t.moves * passed);
            const float d = std::sqrt(dot(off, off));
            if (d < nearest) {
                nearest = d;
                same = &t;
            }
        }
        if (!same) {
            Track t;
            t.seed = ++seeds_;
            t.body = b;
            t.last_stage = b.stage;
            t.seen = true;
            t.past.fill(b.at);
            if (b.style->shape == Shape::Dart || b.style->shape == Shape::Blade) t.moves = b.ahead * kSpeed;
            for (std::size_t i = 0; i < t.past.size(); ++i) t.past[i] = b.at - t.moves * std::min(3.0f, static_cast<float>(i + 1));
            tracks_.push_back(t);
            continue;
        }
        same->seen = true;
        if (frames > 0) {
            const Vec3 was = same->body.at;
            same->moves = (b.at - was) * (1.0f / passed);
            for (int i = 0; i < frames; ++i) {
                std::rotate(same->past.rbegin(), same->past.rbegin() + 1, same->past.rend());
                same->past[0] = was + same->moves * static_cast<float>(i);
            }
            same->age += frames;
            if (b.stage >= 0.0f && std::abs(b.stage - same->last_stage) > 0.01f) {
                same->last_stage = b.stage;
                same->stage_age = 0;
            } else {
                same->stage_age += frames;
            }
        }
        same->body = b;
    }
    if (frames == 0) return;
    for (Track& t : tracks_) {
        if (t.seen) continue;
        t.gone += frames;
        t.age += frames;
        if (t.body.at_edge) t.body.at = t.body.at + t.moves * passed;  // the game only stops drawing it there
    }
    tracks_.erase(std::remove_if(tracks_.begin(), tracks_.end(), [](const Track& t) { return t.gone > kFade; }), tracks_.end());
}

void EnergyShow::follow_changes(const std::vector<Change>& changes, int frames) {
    constexpr float kRise = 1.0f / 14, kFall = 1.0f / 100, kSame = 24.0f;
    const auto passed = static_cast<float>(frames);
    for (Aura& a : auras_) a.seen = false;
    for (const Change& c : changes) {
        const auto it = std::find_if(auras_.begin(), auras_.end(), [&](const Aura& a) {
            const Vec3 off = a.change.feet - c.feet;
            return !a.seen && dot(off, off) < kSame * kSame;
        });
        if (it == auras_.end()) {
            if (!c.shines) auras_.push_back({c, kRise * passed, true});
            continue;
        }
        it->seen = true;
        const EnergyStyle* style = c.style ? c.style : it->change.style;
        it->change = c;
        it->change.style = style;
        it->strength = c.shines ? it->strength - kFall * passed : std::min(1.0f, it->strength + kRise * passed);
    }
    for (Aura& a : auras_) {
        if (!a.seen) a.strength -= 4 * kFall * passed;
    }
    auras_.erase(std::remove_if(auras_.begin(), auras_.end(), [](const Aura& a) { return a.strength <= 0; }), auras_.end());
}

void EnergyShow::beam(const Beam& b) {
    const EnergyStyle& s = *b.style;
    const Vec3 line = b.to - b.from;
    const float length = std::sqrt(dot(line, line)), t = static_cast<float>(tick_ % 7200u);
    if (length < 0.5f) return;
    const Frame f(line);
    const bool fired = b.phase == Beam::Phase::Fired, coil = s.shape == Shape::Coil;
    const float thick = s.size * (1.0f + 0.07f * std::sin(t * 0.9f) + 0.05f * std::sin(t * 2.3f));
    const auto middle = [&](float u) { return b.from + line * u; };
    // It swells in waves that run outwards; let go, its tail thins to a point.
    const auto body = [&](float times) {
        return [&, times](float u) {
            const float at = u * length;
            const float start = fired ? (0.55f + 0.45f * share(at, 0, 9)) * (0.3f + 0.7f * room(middle(u))) : share(at, 0, 22);
            return thick * times * start * (1.0f + 0.09f * std::sin(at * 0.33f - t * 0.62f));
        };
    };
    const int steps = std::clamp(static_cast<int>(length / 4), 2, 80);
    tube(&solid_, middle, body(0.84f), length, steps, 12, hot(s));
    tube(&glow_, middle, body(1.3f), length, steps, 12, sheen(s, 0.36f, 0.7f));
    tube(&glow_, middle, body(3.3f), length, steps, 14, sheen(s, 0.50f, 2.6f));

    // What winds round it: a thick screw, or two thin threads of chips.
    const int threads = coil ? 1 : 2;
    const float every = coil ? 0.7f : 3.2f, turn = coil ? 0.085f : 0.034f;
    for (int k = 0; k < threads; ++k) {
        const int count = std::min(420, static_cast<int>(length / every));
        for (int i = 0; i < count; ++i) {
            const float at = (static_cast<float>(i) + 0.5f) * every;
            const Vec3 out = f.round(at * turn - t * 0.045f + static_cast<float>(k) * 0.5f);
            const float open = fired ? share(at, 0, 12) : share(at, 0, 24);
            chip(middle(at / length) + out * (thick * 1.7f * open), (coil ? 1.7f : 0.95f) * open, i % 2 || coil ? s.coil : s.core);
        }
    }
    for (int i = 0; i < static_cast<int>(length / 9); ++i) {
        const auto k = static_cast<std::uint32_t>(i);
        const float life = wrap(t / 21.0f + rnd(b.id, 3 * k)), at = std::min(length, rnd(b.id, 3 * k + 1) * length + 15 * life);
        const Vec3 out = f.round(rnd(b.id, 3 * k + 2) + 0.15f * life);
        chip(middle(at / length) + out * (thick * (1.2f + 2.6f * life)), 1.3f * (1.0f - life), i % 2 ? s.glow : s.core);
    }

    if (fired) {
        const float near = thick * room(b.from);
        orb(&solid_, &glow_, b.from, near * 1.55f, s);
        for (int k = 0; k < 2; ++k) {
            const float life = wrap(t / 18.0f + 0.5f * static_cast<float>(k));
            hoop(&glow_, b.from + f.along * (10 * life), f.along, near * (1.2f + 2.4f * life), 0.9f * room(b.from), sheen(s, 0.9f * (1 - life), 0.7f));
        }
    }
    const float beat = 1.0f + 0.12f * std::sin(t * 1.3f);
    if (b.stopped) {
        orb(&solid_, &glow_, b.to, thick * 2.1f * beat, s);
        ball(&glow_, b.to, thick * 7.5f * beat, sheen(s, 0.45f, 2.8f));
        for (int k = 0; k < 3; ++k) {
            const float life = wrap(t / 24.0f + static_cast<float>(k) / 3.0f);
            hoop(&glow_, b.to - f.along * (2 + 4 * life), f.along, thick * (1.5f + 5.0f * life), 1.1f, sheen(s, 1.0f * (1 - life), 0.7f));
        }
        for (std::uint32_t k = 0; k < 4; ++k) {
            const float age = std::fmod(t + 5.0f * static_cast<float>(k), 20.0f);
            splash(b.to, f.along * -1.0f, age, 20, 6, 1.5f, b.id + k + 5u * static_cast<std::uint32_t>((t + 5.0f * static_cast<float>(k)) / 20.0f), s);
        }
        lights_.push_back({b.to, b.to, s.light * 1.7f, 1.2f * beat, s.glow});
    } else if (coil) {
        ball(&solid_, b.to, thick * 0.95f, hot(s), f.along, 2.6f);
        ball(&glow_, b.to, thick * 3.2f, sheen(s, 0.6f, 2.2f), f.along, 1.6f);
    } else {
        ball(&solid_, b.to, thick * 1.45f, hot(s), f.along, 1.25f);
        ball(&glow_, b.to + f.along * thick * 0.5f, thick * 2.1f, sheen(s, 0.45f, 0.8f), f.along, 1.3f);
        ball(&glow_, b.to, thick * 4.6f, sheen(s, 0.55f, 2.6f));
    }
    lights_.push_back({b.from, b.to, s.light, 0.85f, s.glow});
}

// A continuous crackling electric bolt: one sharp jagged line with an almost-white-blue core
// framed by vivid electric blue, a tight blue glow sheath, a small crackle fork and voxel sparks.
// Two strands a pixel wide, a deep blue one and a pale one, that cross every few pixels and leap to
// another shape every other frame, as the game draws it.
void EnergyShow::bolt(const Beam& b) {
    constexpr float kBend = 4.0f, kSwing = 3.4f, kThin = 0.62f;  // px from bend to bend, to either side, and across
    constexpr std::uint32_t kShape = 2;                          // frames it keeps one shape
    const EnergyStyle& s = *b.style;
    const Vec3 line = b.to - b.from;
    const float length = std::sqrt(dot(line, line));
    if (length < 0.5f) return;
    const Frame f(line);
    const int steps = std::clamp(static_cast<int>(std::ceil(length / kBend)), 2, 40);
    const std::uint32_t shape = b.id ^ ((tick_ / kShape) * 2654435761u);
    const float r = kThin * s.size * (0.55f + 0.45f * room((b.from + b.to) * 0.5f));
    const auto run = [&](std::uint32_t strand) {
        std::vector<Vec3> points;
        // It drifts from one side to the other over a few bends, the other strand the opposite way.
        const float turn = kTau * (rnd(shape, 7) + 0.5f * static_cast<float>(strand)), wind = kTau / (4.0f + 3.0f * rnd(shape, 8 + strand));
        for (int i = 0; i <= steps; ++i) {
            const auto k = 20 + static_cast<std::uint32_t>(i) * 4 + strand * 400;
            const float u = static_cast<float>(i) / static_cast<float>(steps);
            const float loose = std::min({1.0f, u * length / 5.0f, 0.4f + (1 - u) * length / 8.0f});  // together where it starts
            const float across = std::sin(turn + wind * static_cast<float>(i)) * 0.62f + (2 * rnd(shape, k) - 1) * 0.55f;
            const float up = std::cos(turn + wind * static_cast<float>(i)) * 0.30f + (2 * rnd(shape, k + 1) - 1) * 0.30f;
            points.push_back(b.from + line * u + (f.u * across + f.v * up) * (kSwing * loose));
        }
        return points;
    };
    const std::vector<Vec3> deep = run(0), pale = run(1);
    jagged_bolt(&solid_, deep, r, 6, {Kind::Hot, s.glow, s.glow, 1.0f, 1.0f});
    jagged_bolt(&solid_, pale, r * 0.92f, 6, {Kind::Hot, s.coil, s.core, 1.0f, 1.0f});
    jagged_bolt(&glow_, deep, r * 2.6f, 8, sheen(s, 0.30f, 1.6f));
    // Sparks that snap off the bends.
    const int sparks = std::clamp(steps / 3, 2, 7);
    for (int i = 0; i < sparks; ++i) {
        const auto k = static_cast<std::uint32_t>(i) * 3u + 900u;
        const std::vector<Vec3>& of = i % 2 ? pale : deep;
        const std::size_t at = std::min(of.size() - 1, static_cast<std::size_t>(1.0f + rnd(shape, k) * static_cast<float>(steps - 1)));
        cube(of[at] + f.round(rnd(shape, k + 1u)) * (1.5f + 2.2f * rnd(shape, k + 2u)), 0.8f, i % 2 ? s.core : s.glow);
    }
    lights_.push_back({b.from, b.to, s.light, 0.45f + 0.2f * rnd(shape, 3), s.glow});
}

void EnergyShow::gathered(const Beam& b) {
    const EnergyStyle& s = *b.style;
    const float t = static_cast<float>(tick_ % 7200u), full = share(static_cast<float>(b.age), 0, 24);
    const float radius = s.size * (0.5f + 1.15f * full) * (1.0f + 0.10f * std::sin(t * 1.1f)) * (0.35f + 0.65f * room(b.from));
    orb(&solid_, &glow_, b.from, radius, s);
    ball(&glow_, b.from, radius * 4.2f, sheen(s, 0.25f + 0.25f * full, 2.8f));
    // Light streams into it from all sides.
    for (std::uint32_t k = 0; k < 16; ++k) {
        const float life = wrap(t / 15.0f + rnd(b.id, 2 * k)), a = rnd(b.id, 2 * k + 1), h = 2 * rnd(b.id, 40 + k) - 1;
        const float across = std::sqrt(1 - h * h), far = radius + 17.0f * (1 - life) * (1 - life);
        const Vec3 out{std::cos(a * kTau) * across, h, std::sin(a * kTau) * across};
        chip(b.from + out * far, 1.4f * share(life, 0, 0.3f) * (0.4f + 0.6f * full), k % 2 ? s.glow : s.core);
    }
    hoop(&glow_, b.from, {0.3f, 1.0f, std::sin(t * 0.09f)}, radius * 1.7f, 0.6f, sheen(s, 0.7f * full, 0.8f));
    lights_.push_back({b.from, b.from, s.light * (0.5f + 0.5f * full), 0.5f + 0.4f * full, s.glow});
}

// Its way so far, thinning out behind it, with a hot heart.
void EnergyShow::trail(const Track& t, float radius) {
    const EnergyStyle& s = *t.body.style;
    const auto point = [&](float frames) {
        const float i = std::min(frames, static_cast<float>(Track::kPast));
        const int k = std::clamp(static_cast<int>(i), 0, Track::kPast - 1);
        const Vec3 from = k == 0 ? t.body.at : t.past[static_cast<std::size_t>(k - 1)];
        return from + (t.past[static_cast<std::size_t>(k)] - from) * (i - static_cast<float>(k));
    };
    const Vec3 back = t.body.at - t.past.back();
    const float length = std::sqrt(dot(back, back));
    if (length < 1) return;
    const auto thins = [radius](float times) { return [=](float u) { return radius * times * std::pow(1 - u, 0.8f) + 0.03f; }; };
    tube(&solid_, [&](float u) { return point(u * 4.5f); }, thins(0.62f), -length * 0.45f, 8, 10, hot(s));
    tube(&glow_, [&](float u) { return point(u * 7.5f); }, thins(1.15f), -length * 0.75f, 10, 10, sheen(s, 0.50f, 0.8f));
    tube(&glow_, [&](float u) { return point(u * Track::kPast); }, thins(2.3f), -length, 12, 10, sheen(s, 0.42f, 2.2f));
}

void EnergyShow::flying(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const Vec3 at = t.body.at;
    const float beat = static_cast<float>(t.age), r = t.body.radius * s.size * (1.0f + 0.06f * std::sin(beat * 0.8f)) * (0.3f + 0.7f * room(at));
    const float speed = std::sqrt(dot(t.moves, t.moves));
    const bool dart = s.shape == Shape::Dart, moves = speed > 0.3f;
    const Vec3 way = moves ? t.moves : Vec3{0, 1, 0};
    if (dart && moves) {
        ball(&solid_, at, r * 0.86f, hot(s), way, 1.35f);
        ball(&glow_, at, r * 1.35f, sheen(s, 0.45f, 0.7f), way, 1.4f);
        ball(&glow_, at, r * 3.2f, sheen(s, 0.55f, 2.6f), way, 1.2f);
    } else {
        orb(&solid_, &glow_, at, r, s);
    }
    if (moves) {
        trail(t, r);
        for (std::uint32_t k = 0; k < 8; ++k) {
            const float life = wrap(beat / 13.0f + rnd(t.seed, 2 * k));
            const Vec3 out = Frame(way).round(rnd(t.seed, 2 * k + 1));
            chip(at - t.moves * (life * 7.0f) + out * (r * (0.5f + 0.8f * life)), 1.6f * (1 - life), k % 2 ? s.coil : s.glow);
        }
    }
    if (!dart) {
        // Bright grains circle it on two tilted rings.
        for (int k = 0; k < 2; ++k) {
            const Vec3 axis{k ? 0.7f : -0.6f, 1.0f, 0.5f * std::sin(beat * 0.05f)};
            hoop(&glow_, at, axis, r * 1.5f, std::max(0.5f, r * 0.07f), sheen(s, 0.6f, 0.8f));
            const Frame f(axis);
            for (int i = 0; i < 4; ++i) chip(at + f.round(static_cast<float>(i) * 0.25f + beat * (k ? 0.021f : -0.027f)) * (r * 1.5f), std::clamp(r * 0.2f, 0.9f, 2.4f), s.coil);
        }
    }
    lights_.push_back({at, at, s.light + 2.5f * r, 0.9f, s.glow});
}

// A crescent lying over the ground, its middle ahead, with two fainter ones after it.
void EnergyShow::blade(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const float left = 1.0f - static_cast<float>(t.gone) / (kFade + 1), speed = std::sqrt(dot(t.moves, t.moves));
    const Vec3 way = speed > 0.3f ? normalize(Vec3{t.moves.x, 0, t.moves.z}) : (dot(t.body.ahead, t.body.ahead) > 0 ? t.body.ahead : Vec3{0, 0, 1});
    const Vec3 side{way.z, 0, -way.x};
    const float r = t.body.radius * s.size * 1.15f, tilt = 0.16f * std::sin(static_cast<float>(t.age) * 0.35f);
    for (int k = 0; k < 3; ++k) {
        const float fades = left * (1.0f - 0.33f * static_cast<float>(k));
        const Vec3 at = t.body.at - way * (static_cast<float>(k) * r * 0.42f);
        const auto edge = [&](float u) {
            const float a = (u - 0.5f) * 2.5f;
            return at + way * ((std::cos(a) - 0.55f) * r) + side * (std::sin(a) * r) + Vec3{0, std::sin(a) * r * tilt, 0};
        };
        const auto thick = [&](float times) { return [=](float u) { return r * times * std::sin(3.1416f * std::clamp(u, 0.01f, 0.99f)); }; };
        if (k == 0 && t.gone == 0) tube(&solid_, edge, thick(0.15f), r * 2.5f, 20, 8, hot(s));
        tube(&glow_, edge, thick(0.24f), r * 2.5f, 20, 8, sheen(s, 0.6f * fades, 0.7f));
        if (k < 2) tube(&glow_, edge, thick(0.55f), r * 2.5f, 20, 10, sheen(s, 0.45f * fades, 2.2f));
    }
    for (std::uint32_t k = 0; k < 10 && t.gone == 0; ++k) {
        const float life = wrap(static_cast<float>(t.age) / 12.0f + rnd(t.seed, 2 * k)), a = (rnd(t.seed, 2 * k + 1) - 0.5f) * 2.5f;
        chip(t.body.at + way * ((std::cos(a) - 0.55f) * r - life * 14) + side * (std::sin(a) * r), 1.5f * (1 - life), k % 2 ? s.core : s.glow);
    }
    lights_.push_back({t.body.at - side * r, t.body.at + side * r, s.light, 0.9f * left, s.glow});
}

// A ball that throws long rays: Trunks' shot, and the flash where a blow lands.
void EnergyShow::star(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const float left = 1.0f - static_cast<float>(t.gone) / (kFade + 1), beat = static_cast<float>(t.age);
    const float r = t.body.radius * s.size * (1.0f + 0.12f * std::sin(beat * 0.9f)) * left;
    const Vec3 at = t.body.at;
    const float speed = std::sqrt(dot(t.moves, t.moves));
    orb(&solid_, &glow_, at, r * 0.42f, s, left);
    ball(&glow_, at, r * 1.5f, sheen(s, 0.45f * left, 2.4f));
    constexpr std::uint32_t kRays = 12;
    for (std::uint32_t k = 0; k < kRays; ++k) {
        // Spread evenly over a ball, and turning.
        const float h = 1.0f - 2.0f * (static_cast<float>(k) + 0.5f) / kRays, across = std::sqrt(1.0f - h * h);
        const float a = static_cast<float>(k) * 2.39996f + beat * 0.07f;
        const Vec3 out{std::cos(a) * across, h, std::sin(a) * across};
        const float reach = r * (k % 2 ? 0.8f : 1.12f) * (0.85f + 0.3f * rnd(t.seed + static_cast<std::uint32_t>(t.age / 3), k));
        tube(&solid_, [&](float u) { return at + out * (r * 0.25f + (reach - r * 0.25f) * u); }, [&](float u) { return r * 0.11f * (1 - u) + 0.05f; }, reach, 2, 6, hot(s));
    }
    if (speed > 0.8f && t.gone == 0) trail(t, r * 0.45f);
    splash(at, {0, 1, 0}, beat, 16, 8, 1.1f, t.seed, s);
    lights_.push_back({at, at, s.light, 0.8f * left, s.glow});
}

void EnergyShow::fading(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const float life = static_cast<float>(t.gone) / (kFade + 1);
    const float r = t.body.radius * s.size;
    if (t.body.at_edge) {
        orb(&solid_, &glow_, t.body.at, r * (1 - life), s, 1 - life);
        return;
    }
    if (t.age - t.gone < 3 || t.gone > 6) return;
    const float p = static_cast<float>(t.gone) / 6.0f;
    const Vec3 at = t.body.at;
    // Crisp small voxel pop when a flying shot strikes: 1-px cubes scattering in its own colours.
    for (std::uint32_t i = 0; i < 12; ++i) {
        const auto k = i * 4u;
        const float a = rnd(t.seed, k) * kTau;
        const float h = rnd(t.seed, k + 1u) * 2.0f - 1.0f;
        const float across = std::sqrt(std::max(0.0f, 1.0f - h * h));
        const Vec3 out{std::cos(a) * across, h, std::sin(a) * across};
        const float dist = (1.5f + r * 1.4f * p) * (0.6f + 0.8f * rnd(t.seed, k + 2u));
        const Vec3 pos = at + out * dist + Vec3{0, -0.05f * static_cast<float>(t.gone * t.gone), 0};
        const Colour& c = p < 0.45f ? (i % 2 ? s.core : s.coil) : (i % 2 ? s.glow : s.coil);
        cube({std::floor(pos.x) + 0.5f, std::max(t.body.ground + 0.5f, std::floor(pos.y) + 0.5f), std::floor(pos.z) + 0.5f},
             1.0f * (1.0f - 0.35f * p), c);
    }
    lights_.push_back({at, at, s.light * 0.85f, 0.55f * (1.0f - p), s.glow});
}

// Voxel explosion on a 1 game-px cube grid: flat sprite colours from white and yellow over orange
// to brown smoke, bursting, hollowing into chunks and thinning out over the sprite's own lifetime.
void EnergyShow::burst(const Track& t) {
    if (t.gone > 2) return;
    const EnergyStyle& s = *t.body.style;
    float p = t.body.stage >= 0.0f
                  ? std::clamp(t.body.stage + std::min(static_cast<float>(t.stage_age), 7.0f) * 0.025f, 0.0f, 1.0f)
                  : share(static_cast<float>(t.age), 0.0f, 22.0f);
    if (t.gone > 0) p = std::clamp(std::max(p, 0.85f + 0.07f * static_cast<float>(t.gone)), 0.0f, 1.0f);

    const float sc = std::clamp(t.body.radius * s.size / 14.0f, 0.45f, 1.25f) * (0.48f + 0.52f * room(t.body.at));
    const Vec3 at = t.body.at;

    // Five flat sprite colours from hottest white-yellow core through yellow and orange to brown smoke.
    const std::array<Colour, 6> pal{{
        {},
        s.core,
        s.coil,
        s.glow,
        mix_colour(s.glow, s.smoke, 0.48f),
        s.smoke,
    }};

    constexpr int kW = 36, kH = 30, kHalf = kW / 2;
    std::array<std::uint8_t, kW * kH * kW> grid{};
    const auto cell_idx = [](int x, int y, int z) { return static_cast<std::size_t>((y * kW + z) * kW + x); };

    const float gx0 = std::floor(at.x) - static_cast<float>(kHalf);
    const float gz0 = std::floor(at.z) - static_cast<float>(kHalf);
    const float gy0 = std::floor(t.body.ground);
    const float base_y = std::clamp(at.y - gy0, 5.0f * sc, 13.0f);
    // Unified rising centre so the bright core sits inside the burst and hollowing opens the middle.
    const float mid_y = std::clamp(base_y + sc * (3.0f + 3.4f * p), 5.0f * sc, static_cast<float>(kH - 6));

    auto paint_cell = [&](int ix, int iy, int iz, std::uint8_t c) {
        if (ix < 0 || ix >= kW || iy < 0 || iy >= kH || iz < 0 || iz >= kW) return;
        std::uint8_t& slot = grid[cell_idx(ix, iy, iz)];
        if (slot == 0 || c < slot) slot = c;  // hotter colours win inside overlaps
    };

    const float erode = 0.70f * share(p, 0.58f, 1.0f);
    const float hollow = sc * 6.8f * share(p, 0.42f, 0.74f);
    const float burst_span = std::max(5.0f, sc * 11.0f);

    // Paint each voxel puff with top-lit, centre-hot flat colour bands so the outer shell shows
    // white and yellow in the burst, orange as it expands, and brown smoke only as it breaks up.
    auto paint_puff = [&](float cx, float cy, float cz, float rad, float base_cool) {
        if (rad < 0.75f) return;
        const int x0 = std::max(0, static_cast<int>(std::floor(cx - rad)));
        const int x1 = std::min(kW - 1, static_cast<int>(std::ceil(cx + rad)));
        const int y0 = std::max(0, static_cast<int>(std::floor(cy - rad)));
        const int y1 = std::min(kH - 1, static_cast<int>(std::ceil(cy + rad)));
        const int z0 = std::max(0, static_cast<int>(std::floor(cz - rad)));
        const int z1 = std::min(kW - 1, static_cast<int>(std::ceil(cz + rad)));
        for (int y = y0; y <= y1; ++y) {
            const float dy = static_cast<float>(y) + 0.5f - cy;
            const float top_lit = std::clamp(0.5f - 0.5f * (dy / rad), 0.0f, 1.0f);
            for (int z = z0; z <= z1; ++z) {
                const float dz = static_cast<float>(z) + 0.5f - cz;
                for (int x = x0; x <= x1; ++x) {
                    const float dx = static_cast<float>(x) + 0.5f - cx;
                    const float d = std::sqrt(dx * dx + dy * dy + dz * dz) / rad;
                    if (d > 1.0f) continue;
                    const float hx = static_cast<float>(x) + 0.5f - static_cast<float>(kHalf);
                    const float hy = static_cast<float>(y) + 0.5f - mid_y;
                    const float hz = static_cast<float>(z) + 0.5f - static_cast<float>(kHalf);
                    const float hr = std::sqrt(hx * hx + hy * hy + hz * hz);
                    if (hollow > 0.5f && hr < hollow) continue;
                    const auto ch = static_cast<std::uint32_t>(x + y * 37 + z * 1369);
                    const float n = rnd(t.seed, ch);
                    if (d > 0.78f && n < 0.25f) continue;  // jagged pixel-art silhouette
                    if (erode > 0.0f && n < erode * (0.45f + 0.55f * d)) continue;
                    const float outward = std::clamp(hr / burst_span, 0.0f, 1.0f);
                    const float heat = base_cool + 0.25f * outward + 0.22f * top_lit + 0.12f * (n - 0.5f);
                    const int tier = std::clamp(1 + static_cast<int>(std::floor(heat * 4.6f)), 1, 5);
                    paint_cell(x, y, z, static_cast<std::uint8_t>(tier));
                }
            }
        }
    };

    // Blazing white-yellow central fireball during early/peak burst, hollowing as the ring forms.
    if (p < 0.50f) {
        const float core_r = sc * 5.6f * (1.0f - share(p, 0.28f, 0.50f)) * (0.82f + 0.28f * share(p, 0.0f, 0.20f));
        paint_puff(static_cast<float>(kHalf), mid_y, static_cast<float>(kHalf), core_r, -0.24f + 0.40f * p);
    }

    // Clustered voxel puffs bursting radially in 3D, hollowing into a ring and breaking into smoke clumps.
    constexpr std::uint32_t kPuffs = 9;
    const float phase_cool = -0.14f + 0.96f * std::pow(p, 1.32f);
    for (std::uint32_t k = 0; k < kPuffs; ++k) {
        const float a = (static_cast<float>(k) + 0.45f * rnd(t.seed, 4 * k)) / static_cast<float>(kPuffs) * kTau;
        const float elev = -0.28f + 1.08f * rnd(t.seed, 4 * k + 1u);
        const float own = 0.80f + 0.36f * rnd(t.seed, 4 * k + 2u);
        // Late frames thin down to 5..6 surviving clumps, matching the 2D sprite's final pieces.
        if (p > 0.70f && k >= 6 && rnd(t.seed, 4 * k + 3u) < share(p, 0.70f, 0.88f)) continue;
        const float horiz = std::cos(elev), vert = std::sin(elev);
        const float dist = sc * (2.6f + 9.2f * std::pow(p, 0.62f)) * own;
        const float grow = 0.72f + 0.40f * std::sin(std::min(1.0f, p * 2.2f) * 3.14159f * 0.5f);
        const float shrink = 1.0f - 0.66f * share(p, 0.40f, 1.0f);
        const float pr = sc * 4.4f * grow * shrink * (0.82f + 0.30f * rnd(t.seed, 4 * k + 3u));
        const float cx = static_cast<float>(kHalf) + std::cos(a) * horiz * dist;
        const float cz = static_cast<float>(kHalf) + std::sin(a) * horiz * dist;
        const float cy = std::max(pr * 0.55f, mid_y + vert * dist * 0.82f);
        const float cool = phase_cool + 0.14f * (own - 0.95f);
        paint_puff(cx, cy, cz, pr, cool);
    }

    // Short stepped voxel spikes during the early/peak burst, echoing the spiky 2D silhouette.
    if (p < 0.50f) {
        const float spike_life = 1.0f - share(p, 0.28f, 0.50f);
        for (std::uint32_t k = 0; k < 8; ++k) {
            const float a = (static_cast<float>(k) + 0.55f * rnd(t.seed, 60u + 3 * k)) / 8.0f * kTau;
            const float elev = -0.15f + 0.90f * rnd(t.seed, 61u + 3 * k);
            const float reach = sc * (7.5f + 5.5f * rnd(t.seed, 62u + 3 * k)) * spike_life;
            const Vec3 dir{std::cos(a) * std::cos(elev), std::sin(elev), std::sin(a) * std::cos(elev)};
            for (float s_at = sc * 3.2f; s_at <= reach; s_at += 0.85f) {
                const int ix = static_cast<int>(std::floor(static_cast<float>(kHalf) + dir.x * s_at));
                const int iy = static_cast<int>(std::floor(mid_y + dir.y * s_at));
                const int iz = static_cast<int>(std::floor(static_cast<float>(kHalf) + dir.z * s_at));
                const std::uint8_t tier = s_at < reach * 0.45f ? 1u : (s_at < reach * 0.78f ? 2u : 3u);
                paint_cell(ix, iy, iz, tier);
            }
        }
    }

    // Emit only exposed faces of the 1-px voxel grid (no interior or overlapping faces).
    for (int y = 0; y < kH; ++y) {
        for (int z = 0; z < kW; ++z) {
            for (int x = 0; x < kW; ++x) {
                const std::uint8_t c = grid[cell_idx(x, y, z)];
                if (c == 0) continue;
                const Colour& col = pal[c];
                const float wx = gx0 + static_cast<float>(x);
                const float wy = gy0 + static_cast<float>(y);
                const float wz = gz0 + static_cast<float>(z);
                if (x == 0 || grid[cell_idx(x - 1, y, z)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 0, -1.0f, col);
                if (x + 1 == kW || grid[cell_idx(x + 1, y, z)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 0, 1.0f, col);
                if (y == 0 || grid[cell_idx(x, y - 1, z)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 1, -1.0f, col);
                if (y + 1 == kH || grid[cell_idx(x, y + 1, z)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 1, 1.0f, col);
                if (z == 0 || grid[cell_idx(x, y, z - 1)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 2, -1.0f, col);
                if (z + 1 == kW || grid[cell_idx(x, y, z + 1)] == 0) voxel_face(&solid_, wx, wy, wz, 1.0f, 2, 1.0f, col);
            }
        }
    }

    // Scattered 1-px voxel sparks bursting outward from white/yellow to orange embers.
    const int sparks = static_cast<int>(std::lround(18.0f * (1.0f - 0.70f * p)));
    for (int i = 0; i < sparks; ++i) {
        const auto k = 120u + static_cast<std::uint32_t>(i) * 4u;
        const float a = rnd(t.seed, k) * kTau;
        const float up = 0.22f + 0.78f * rnd(t.seed, k + 1u);
        const float fast = (8.5f + 13.0f * rnd(t.seed, k + 2u)) * sc;
        const float travel = (0.18f + 0.82f * p) * fast;
        const float sx = at.x + std::cos(a) * travel;
        const float sz = at.z + std::sin(a) * travel;
        const float sy = std::max(t.body.ground + 0.5f, gy0 + base_y + up * travel * 0.9f - 4.2f * p * p * sc);
        const int tier = std::clamp(1 + static_cast<int>(p * 2.8f + rnd(t.seed, k + 3u) * 1.2f), 1, 4);
        cube({std::floor(sx) + 0.5f, std::floor(sy) + 0.5f, std::floor(sz) + 0.5f}, 1.0f, pal[static_cast<std::size_t>(tier)]);
    }

    // Modest warm ground light only during the bright part of the burst (no big haze, no white disc).
    const float lit = (1.0f - p) * (1.0f - p) * (t.gone == 0 ? 1.0f : 0.25f);
    if (lit > 0.04f) {
        const Vec3 lp{at.x, t.body.ground + 6.0f, at.z};
        lights_.push_back({lp, lp, s.light * (0.65f + 0.35f * (1.0f - p)), 0.48f * lit, s.glow});
    }
}

void EnergyShow::ring(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const float leaving = 1.0f - static_cast<float>(t.gone) / (kFade + 1), r = t.body.radius * s.size;
    const Vec3 at{t.body.at.x, t.body.ground + 1.2f, t.body.at.z};
    for (int k = 0; k < 3; ++k) {
        const float life = wrap(static_cast<float>(t.age) / 20.0f + static_cast<float>(k) / 3.0f);
        hoop(&glow_, at + Vec3{0, 2.5f * life, 0}, {0, 1, 0}, r * (0.35f + 0.9f * life), 1.1f, sheen(s, 1.1f * (1 - life) * leaving, 0.7f));
    }
    lights_.push_back({at, at, s.light, 0.7f * leaving, s.glow});
}

// Crisp expanding voxel spark ring for impact shockwaves (no flat glowing white disc on the ground).
void EnergyShow::shock(const Track& t) {
    if (t.gone > 0) return;
    const EnergyStyle& s = *t.body.style;
    const float p = t.body.stage >= 0.0f
                        ? std::clamp(t.body.stage + std::min(static_cast<float>(t.stage_age), 4.0f) * 0.05f, 0.0f, 1.0f)
                        : share(static_cast<float>(t.age), 0.0f, 10.0f);
    const float r = t.body.radius * s.size * (0.36f + 0.72f * p) * (0.5f + 0.5f * room(t.body.at));
    const float cy = std::max(t.body.ground + 5.5f, t.body.at.y);
    // Compact crisp voxel flash in the centre during the early/mid shockwave frames.
    if (p < 0.70f) {
        const int half = p < 0.35f ? 1 : 0;
        const float cx = std::floor(t.body.at.x) + 0.5f;
        const float cz = std::floor(t.body.at.z) + 0.5f;
        const float y0 = std::floor(cy) + 0.5f;
        for (int dy = -half; dy <= half; ++dy) {
            for (int dz = -half; dz <= half; ++dz) {
                for (int dx = -half; dx <= half; ++dx) {
                    if (std::abs(dx) + std::abs(dy) + std::abs(dz) > half + 1) continue;
                    cube({cx + static_cast<float>(dx), y0 + static_cast<float>(dy), cz + static_cast<float>(dz)}, 1.0f, s.core);
                }
            }
        }
    }
    // Crisp 1-px voxel sparks around the expanding perimeter, thinning out on the final frame.
    const int count = p < 0.55f ? 18 : 12;
    for (int i = 0; i < count; ++i) {
        const float a = (static_cast<float>(i) + 0.2f * rnd(t.seed, static_cast<std::uint32_t>(i))) / static_cast<float>(count) * kTau;
        const float x = t.body.at.x + std::cos(a) * r;
        const float z = t.body.at.z + std::sin(a) * r;
        const float y = cy + (rnd(t.seed, 80u + static_cast<std::uint32_t>(i)) - 0.5f) * 1.2f;
        cube({std::floor(x) + 0.5f, std::floor(y) + 0.5f, std::floor(z) + 0.5f}, 1.0f, i % 3 == 0 ? s.glow : s.core);
    }
    if (p < 0.75f) {
        const Vec3 lp{t.body.at.x, cy, t.body.at.z};
        lights_.push_back({lp, lp, s.light, 0.22f * (1.0f - p), s.core});
    }
}

void EnergyShow::flash(const Track& t) {
    const EnergyStyle& s = *t.body.style;
    const float left = t.gone > 0 ? 1.0f - static_cast<float>(t.gone) / (kFade + 1) : 1.0f, r = t.body.radius * s.size;
    ball(&glow_, t.body.at, r * 1.5f, sheen(s, 0.45f * left, 2.4f));
    splash(t.body.at, {0, 1, 0}, static_cast<float>(t.age), 16, 7, 1.0f, t.seed, s);
    lights_.push_back({t.body.at, t.body.at, s.light, 0.7f * left, s.glow});
}

void EnergyShow::aura(const Aura& a) {
    const EnergyStyle& s = *a.change.style;
    const float t = static_cast<float>(tick_ % 7200u), on = std::clamp(a.strength, 0.0f, 1.0f);
    if (on <= 0) return;
    const float tall = a.change.tall * (1.05f + 0.40f * on), wide = a.change.tall * (0.27f + 0.12f * on);
    const auto rise = [&](float u) { return a.change.feet + Vec3{0, u * tall, 0}; };
    // A thin mantle, widest at his hips, and round it single tongues that lick upwards and in.
    tube(&glow_, rise, [&](float u) { return wide * (0.70f + 1.1f * u) * std::pow(std::max(0.0f, 1.0f - u), 0.55f) + 0.1f; }, tall, 18, 24,
         {Kind::Flame, s.glow, s.core, 0.40f * on, 1.0f});
    constexpr std::uint32_t kTongues = 30;
    for (std::uint32_t k = 0; k < kTongues; ++k) {
        const float beat = t / (17.0f + 9.0f * rnd(11, 4 * k)) + rnd(11, 4 * k + 1), life = wrap(beat);
        const auto turnover = static_cast<std::uint32_t>(beat);  // each comes back somewhere else
        const float turn = (static_cast<float>(k) + 0.8f * rnd(turnover, 4 * k + 2)) / kTongues * 2.0f;
        const float size = 0.65f + 0.7f * rnd(turnover, 4 * k + 3), from = tall * (0.75f * life - 0.12f), length = tall * 0.42f * size;
        const auto lick = [&](float u) {
            const float up = std::max(0.3f, from + u * length), high = up / tall;
            const float out = wide * (1.02f + 0.32f * high - 0.85f * high * high) + 1.2f * std::sin(up * 0.22f - t * 0.21f + static_cast<float>(k));
            const float at = turn + 0.018f * std::sin(up * 0.16f + t * 0.13f);
            return a.change.feet + Vec3{std::cos(at * kTau) * out, up, std::sin(at * kTau) * out};
        };
        const float shows = std::sin(3.1416f * life) * on;
        const auto thick = [&](float times) { return [=](float u) { return times * size * std::pow(std::sin(3.1416f * std::pow(std::clamp(u, 0.01f, 0.99f), 0.6f)), 0.9f) + 0.02f; }; };
        tube(&glow_, lick, thick(2.0f), length, 9, 7, {Kind::Glow, k % 3 ? s.glow : s.core, s.core, 0.55f * shows, 0.9f});
        tube(&glow_, lick, thick(4.2f), length, 9, 7, sheen(s, 0.24f * shows, 1.8f));
    }
    for (std::uint32_t k = 0; k < 18; ++k) {
        const float life = wrap(t / 26.0f + rnd(7, 2 * k)), turn = rnd(7, 2 * k + 1) + 0.12f * life;
        const float out = wide * (1.25f - 0.35f * life);
        chip(a.change.feet + Vec3{std::cos(turn * kTau) * out, 1 + life * tall * 1.1f, std::sin(turn * kTau) * out}, 1.6f * (1 - life) * on, k % 3 ? s.glow : s.core);
    }
    for (int k = 0; k < 2; ++k) {
        const float life = wrap(t / 30.0f + 0.5f * static_cast<float>(k));
        hoop(&glow_, a.change.feet + Vec3{0, 1.2f, 0}, {0, 1, 0}, wide * (1.0f + 2.0f * life), 1.0f, sheen(s, 0.8f * on * (1 - life), 0.7f));
    }
    const Vec3 middle = rise(0.4f);
    lights_.push_back({middle, middle, s.light, 0.7f * on * (1.0f + 0.12f * std::sin(t * 1.1f)), s.glow});
}

}  // namespace log2v
