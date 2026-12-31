// WalkSteer: the 360-degree camera-relative walk and projectile aim.
#include "app/WalkSteer.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <optional>
#include <utility>
#include <vector>

#include "gba/Decode.h"
#include "host/mgba/MgbaHost.h"
#include "input/GbaKeys.h"
#include "replay/ReplayPlayer.h"
#include "scene/WorldMap.h"

namespace log2v {

bool camera_relative(const Scene& scene, bool voxel) {
    if (!voxel || !scene.field) return false;
    for (const Sprite& sprite : scene.sprites) {
        if (sprite.role == SpriteRole::Dialogue) return false;
    }
    return true;
}

namespace {

constexpr float kSteerPi = 3.14159265358979f;
constexpr float kSteerHysteresisDeg = 5.0f;
constexpr float kSteerRunKeepDeg = 55.0f;
// Two taps of a direction that begin up to 18 frames apart make him run, 20 do not (measured on ALFE).
constexpr int kDoubleTap = 24;
// AnalogWalk major axis: 0 east, 1 south, 2 west, 3 north.
constexpr int kMajorDx[4] = {1, 0, -1, 0};
constexpr int kMajorDy[4] = {0, 1, 0, -1};
// GBA Player/Projectile facing: 0 south, 1 north, 2 west, 3 east.
constexpr int kFacingDx[4] = {0, 0, -1, 1};
constexpr int kFacingDy[4] = {1, -1, 0, 0};
constexpr int kFacingToMajor[4] = {1, 3, 2, 0};
constexpr int kMajorToFacing[4] = {3, 0, 2, 1};

std::uint32_t major_bit(int major) {
    switch (major) {
        case 0: return kKeyRight;
        case 1: return kKeyDown;
        case 2: return kKeyLeft;
        default: return kKeyUp;
    }
}

bool walk_can_stand(const FieldMemory& mem, std::int32_t fx, std::int32_t fy,
                    std::uint8_t size_w, std::uint8_t size_h) {
    const int x0 = fx >> 8;
    const int y0 = fy >> 8;
    const int x1 = x0 + static_cast<int>(size_w);
    const int y1 = y0 + static_cast<int>(size_h);
    if (x0 < 0 || y0 < 0 || x1 > 2048 || y1 > 2048) return false;
    const int cx0 = x0 >> 3;
    const int cy0 = y0 >> 3;
    const int cx1 = (x1 + 7) >> 3;
    const int cy1 = (y1 + 7) >> 3;
    for (int cy = cy0; cy < cy1; ++cy) {
        for (int cx = cx0; cx < cx1; ++cx) {
            if (!mem.open(cx, cy)) return false;
        }
    }
    return true;
}

}  // namespace

std::uint32_t WalkSteer::keys(std::uint32_t keys, const MoveIntent& intent, const Scene& scene, const MoveIntent& aim) {
    turns_only_ = runs_on_ = false;
    const bool starts = intent.active && !walks_;
    walks_ = intent.active;
    since_tap_ = std::min(since_tap_ + 1, kDoubleTap);
    if (!scene.memory.found || !scene.memory.motion.valid) {
        direct_major_ = -1;
        return walk_.keys(keys, intent, kDpad);
    }
    const std::uint32_t dpad = kKeyUp | kKeyDown | kKeyLeft | kKeyRight;
    const MoveIntent& look = aim.active ? aim : intent;
    if (!look.active) {
        direct_major_ = -1;
        fires_ = (keys & (kKeyA | kKeyB)) != 0;
        walk_.reset();
        return keys;
    }
    const FieldPlayerMotion& m = scene.memory.motion;
    const float angle = std::atan2(look.y, look.x) * 180.0f / kSteerPi;  // 0 east, 90 south
    int major = static_cast<int>(std::lround(angle / 90.0f));
    major = ((major % 4) + 4) % 4;
    if (m.state == m.state_run && m.facing < 4u) {
        const int run_major = kFacingToMajor[m.facing];
        if (std::fabs(std::remainder(angle - 90.0f * static_cast<float>(run_major), 360.0f)) <=
            kSteerRunKeepDeg) {
            major = run_major;
        }
    } else if (direct_major_ >= 0 &&
               std::fabs(std::remainder(angle - 90.0f * static_cast<float>(direct_major_), 360.0f)) <=
                   45.0f + kSteerHysteresisDeg) {
        major = direct_major_;
    }
    // An exit opens to one who faces its way. Gliding into it along a wall, his face to that, he
    // went past its trigger and stood behind it.
    if (exit_ >= 0 && !aim.active && intent.x * static_cast<float>(kFacingDx[exit_]) + intent.y * static_cast<float>(kFacingDy[exit_]) > 0.2f) {
        major = kFacingToMajor[exit_];
    }
    direct_major_ = major;
    const bool faces = m.facing < 4u && kFacingToMajor[m.facing] == major;
    if (aim.active) {
        // What he fires leaves him the way the game has him face: it waits for that, unless it is
        // being held already.
        if (!faces && !fires_) keys &= ~(kKeyA | kKeyB);
        fires_ = (keys & (kKeyA | kKeyB)) != 0;
        if (!intent.active) {
            keys &= ~dpad;
            if (faces) return keys;
            turns_only_ = true;
            tapped_ = major;
            since_tap_ = 0;
            return keys | major_bit(major);
        }
    }
    fires_ = (keys & (kKeyA | kKeyB)) != 0;
    keys = (keys & ~dpad) | major_bit(major);
    runs_on_ = starts && since_run_ <= kRunGrace && m.last_key != 0 && m.state == m.state_stand;
    if (runs_on_) return keys;
    // Turning on the spot was a tap to the game, and a step the same way right after would be the
    // second. Begun on a diagonal it is none.
    if (starts && major == tapped_ && since_tap_ < kDoubleTap) keys |= major_bit((major + 1) % 4);
    return keys;
}

void WalkSteer::arrive(bool ran) {
    walks_ = false;
    direct_major_ = -1;
    tapped_ = -1;
    since_run_ = ran ? 0 : kRunGrace + 1;
}

// The game ends a run with the key that began it, so another direction would have to be pressed
// twice again. It tests that key and runs the way he faces: both are turned with him. Taking a run
// up again, the press now becomes the second of the same key.
void WalkSteer::keep_running(MgbaHost& host, const FieldPlayerMotion& m) {
    if (m.last_key == 0) return;
    const auto write_half = [&host](std::uint32_t at, std::uint32_t value, std::uint32_t mask) {
        host.write_ram32(at, (host.read_ram32(at) & ~mask) | value);
    };
    write_half(m.last_key, major_bit(direct_major_), 0xFFFFu);
    if (runs_on_) host.write_ram32(m.last_key + FieldPlayerMotion::kPressedAt, m.clock);
    else write_half(m.addr + 0x10u, static_cast<std::uint32_t>(kMajorToFacing[direct_major_]), 0xFFu);
}

void WalkSteer::pre_step(MgbaHost& host, const Scene& scene, const MoveIntent& intent, const MoveIntent& aim) {
    pending_.active = false;
    aims_ = aim.active;
    if (const MoveIntent& look = aim.active ? aim : intent; look.active) {
        aim_x_ = look.x;
        aim_y_ = look.y;
        aim_valid_ = true;
        aim_updated_ = true;
    }
    if ((!intent.active && !turns_only_) || !scene.memory.found || !scene.memory.motion.valid || direct_major_ < 0) {
        return;
    }
    const FieldPlayerMotion& m = scene.memory.motion;
    const bool in_walk = m.state == m.state_walk;
    const bool in_run = m.state == m.state_run;
    const bool turns_running = in_run && m.facing < 4u && kFacingToMajor[m.facing] != direct_major_;
    if (runs_on_ || (turns_running && !turns_only_)) keep_running(host, m);
    if (!in_walk && !in_run) return;
    if (in_run && (m.facing >= 4u || (turns_running && (turns_only_ || m.last_key == 0)))) return;

    const std::int32_t speed = in_run ? m.run_speed : m.walk_speed;
    const auto part = [&](float share) { return turns_only_ ? 0 : static_cast<std::int32_t>(std::lround(static_cast<float>(speed) * share)); };
    const std::int32_t dx = part(intent.x), dy = part(intent.y);
    const std::int32_t card_x = kMajorDx[direct_major_] * speed;
    const std::int32_t card_y = kMajorDy[direct_major_] * speed;
    if (dx == card_x && dy == card_y) return;  // already exact cardinal

    // Resolve walk-map collision using the game's exact hitbox test, sliding
    // along either axis when the diagonal step hits a wall.
    std::int32_t dest_x = m.pos_x;
    std::int32_t dest_y = m.pos_y;
    if (walk_can_stand(scene.memory, m.pos_x + dx, m.pos_y + dy, m.size_w, m.size_h)) {
        dest_x = m.pos_x + dx;
        dest_y = m.pos_y + dy;
    } else if (std::abs(dx) >= std::abs(dy)) {
        if (dx != 0 && walk_can_stand(scene.memory, m.pos_x + dx, m.pos_y, m.size_w, m.size_h)) {
            dest_x = m.pos_x + dx;
        } else if (dy != 0 && walk_can_stand(scene.memory, m.pos_x, m.pos_y + dy, m.size_w, m.size_h)) {
            dest_y = m.pos_y + dy;
        }
    } else {
        if (dy != 0 && walk_can_stand(scene.memory, m.pos_x, m.pos_y + dy, m.size_w, m.size_h)) {
            dest_y = m.pos_y + dy;
        } else if (dx != 0 && walk_can_stand(scene.memory, m.pos_x + dx, m.pos_y, m.size_w, m.size_h)) {
            dest_x = m.pos_x + dx;
        }
    }
    if (dest_x == m.pos_x && dest_y == m.pos_y && !turns_only_) return;  // blocked: let GBA corner-nudge/bonk run

    const std::int32_t adj_x = dest_x - card_x;
    const std::int32_t adj_y = dest_y - card_y;
    pending_.active = true;
    pending_.player_addr = m.addr;
    pending_.pre_x = m.pos_x;
    pending_.pre_y = m.pos_y;
    pending_.adj_x = adj_x;
    pending_.adj_y = adj_y;
    host.write_ram32(m.addr + 0x158u, static_cast<std::uint32_t>(adj_x));
    host.write_ram32(m.addr + 0x15Cu, static_cast<std::uint32_t>(adj_y));
}

void WalkSteer::post_step(MgbaHost& host, const Scene& scene, const WorldMap& world,
                          bool voxel_active) {
    const FieldPlayerMotion& m = scene.memory.motion;
    if (pending_.active) {
        if (m.valid && m.addr == pending_.player_addr &&
            std::abs(m.pos_x - pending_.adj_x) <= 0x10 &&
            std::abs(m.pos_y - pending_.adj_y) <= 0x10) {
            // Walk/Run was interrupted mid-frame (dialogue, hit, or dynamic
            // blocker): restore the pre-step position so nothing snaps.
            host.write_ram32(pending_.player_addr + 0x158u,
                               static_cast<std::uint32_t>(pending_.pre_x));
            host.write_ram32(pending_.player_addr + 0x15Cu,
                               static_cast<std::uint32_t>(pending_.pre_y));
        }
        pending_.active = false;
    }

    since_run_ = m.valid && m.state == m.state_run ? 0 : std::min(since_run_ + 1, kRunGrace + 1);
    exit_ = m.valid ? world.exit_at(m.pos_x >> 8, m.pos_y >> 8, m.size_w, m.size_h) : -1;

    if (aim_updated_) {
        aim_updated_ = false;
        if (m.valid) aim_cardinal_ = m.facing;
        aim_area_ = world.area();
    } else if (aim_valid_) {
        if (!voxel_active || !scene.field || world.area() != aim_area_ || !m.valid ||
            m.facing != aim_cardinal_) {
            aim_valid_ = false;
        }
    }

    // Prune steered projectile addresses that are no longer newly spawned.
    steered_projectiles_.erase(
        std::remove_if(steered_projectiles_.begin(), steered_projectiles_.end(),
                       [&](std::uint32_t addr) {
                           for (const FieldProjectile& p : scene.memory.projectiles) {
                               if (p.addr == addr) return false;
                           }
                           return true;
                       }),
        steered_projectiles_.end());

    // Rotate newly spawned player velocity projectiles (KiBlast, scatter/energy
    // balls) from their cardinal facing to the continuous 360-degree aim.
    if (voxel_active && scene.field && aim_valid_ && m.valid) {
        const float aim_ang = std::atan2(aim_y_, aim_x_);
        for (const FieldProjectile& p : scene.memory.projectiles) {
            if (std::find(steered_projectiles_.begin(), steered_projectiles_.end(), p.addr) !=
                steered_projectiles_.end()) {
                continue;
            }
            steered_projectiles_.push_back(p.addr);
            if (p.dir >= 4u) continue;
            const float card_ang = std::atan2(static_cast<float>(kFacingDy[p.dir]),
                                              static_cast<float>(kFacingDx[p.dir]));
            const float delta = std::remainder(aim_ang - card_ang, 2.0f * kSteerPi);
            if (std::fabs(delta) <= 0.01f || std::fabs(delta) > 1.25f) continue;
            const float c = std::cos(delta), s = std::sin(delta);
            const auto nvx = static_cast<std::int32_t>(
                std::lround(static_cast<float>(p.vx) * c - static_cast<float>(p.vy) * s));
            const auto nvy = static_cast<std::int32_t>(
                std::lround(static_cast<float>(p.vx) * s + static_cast<float>(p.vy) * c));
            host.write_ram32(p.addr + 0x40u, static_cast<std::uint32_t>(nvx));
            host.write_ram32(p.addr + 0x44u, static_cast<std::uint32_t>(nvy));
        }
    }

    // A charged attack is not new when it flies: he has held it since the key went down.
    std::vector<ThrownAim::Attack> attacks;
    if (voxel_active && scene.field && m.valid) {
        for (const FieldAttack& a : scene.memory.attacks) attacks.push_back({a.addr, a.vtable, kFacingDx[a.dir], kFacingDy[a.dir], a.pos_x, a.pos_y, a.words});
    }
    const std::vector<std::optional<ThrownAim::Turn>> turns = thrown_.follow(attacks, aim_valid_ ? std::optional<float>(std::atan2(aim_y_, aim_x_)) : std::nullopt);
    for (std::size_t i = 0; i < turns.size(); ++i) {
        if (!turns[i]) continue;
        const std::uint32_t at = attacks[i].id, velocity = at + 0x40u + 4u * static_cast<std::uint32_t>(turns[i]->word);
        host.write_ram32(at + 0x20u, static_cast<std::uint32_t>(turns[i]->x));
        host.write_ram32(at + 0x24u, static_cast<std::uint32_t>(turns[i]->y));
        host.write_ram32(velocity, static_cast<std::uint32_t>(turns[i]->vx));
        host.write_ram32(velocity + 4u, static_cast<std::uint32_t>(turns[i]->vy));
    }

    aim_beams(host, scene, world, voxel_active && scene.field);
    observe(scene, world);
}

void WalkSteer::aim_beams(MgbaHost& host, const Scene& scene, const WorldMap& world, bool active) {
    std::vector<BeamAim::Turn> turns;
    if (active) {
        std::vector<FieldBeam> his;
        for (const FieldBeam& b : scene.memory.beams) {
            if (scene.memory.motion.valid && b.owner == scene.memory.motion.addr) his.push_back(b);
        }
        std::vector<BeamAim::Fighter> others;
        for (const FieldSprite& a : scene.memory.live_actors) {
            const float half = static_cast<float>(a.w) * 0.5f;
            others.push_back({static_cast<float>(scene.memory.walk_x + a.x) + half, static_cast<float>(scene.memory.walk_y + a.y + a.h), half});
        }
        // By the game's own map for shots; where it has none, by the one for his feet.
        const int to_world_x = (world.camera_x() - scene.memory.walk_x) / 8, to_world_y = (world.camera_y() - scene.memory.walk_y) / 8;
        const auto room = [&](float x, float y, float angle, float most) {
            constexpr float kStep = 3.0f;  // px, as the beam grows
            for (float at = kStep; at <= most; at += kStep) {
                const int cx = static_cast<int>(std::floor((x + std::cos(angle) * at) / 8.0f)), cy = static_cast<int>(std::floor((y + std::sin(angle) * at) / 8.0f));
                const Walk shots = world.blast(cx + to_world_x, cy + to_world_y);
                if (shots == Walk::Blocked || (shots == Walk::Unknown && !scene.memory.open(cx, cy))) return at - kStep;
            }
            return most;
        };
        turns = beams_.follow(his, others, aim_valid_ ? std::optional<float>(std::atan2(aim_y_, aim_x_)) : std::nullopt, aims_, room);
    } else {
        turns = beams_.undo();
    }
    for (const BeamAim::Turn& t : turns) {
        const std::array<std::pair<std::uint32_t, std::uint32_t>, 7> words{{{0x08u, t.kind_word}, {0x10u, t.phase_word},
            {0x1Cu, static_cast<std::uint32_t>(t.x)}, {0x20u, static_cast<std::uint32_t>(t.y)},
            {0x2Cu, static_cast<std::uint32_t>(t.step_x)}, {0x30u, static_cast<std::uint32_t>(t.step_y)}, {0x34u, static_cast<std::uint32_t>(t.length)}}};
        for (const auto& [at, value] : words) host.write_ram32(t.addr + at, value);
    }
}

void resteer_with(ReplayPlayer& replay, WalkSteer& steer, const Scene& scene) {
    replay.set_resteer([&steer, &scene](MgbaHost& host, const IntentRecord& in) {
        const MoveIntent intent =
            in.walk_relative ? camera_relative_intent(in.keys, in.input_yaw, kDpad) : MoveIntent{};
        const std::uint32_t keys = steer.keys(in.keys, intent, scene);
        steer.pre_step(host, scene, intent);
        return keys;
    });
}

void resteer_after(const ReplayPlayer& replay, WalkSteer& steer, MgbaHost& host, const Scene& scene,
                   const WorldMap& world) {
    if (replay.resteering() && replay.last_frame_steered()) {
        steer.post_step(host, scene, world, camera_relative(scene, replay.last_intent().voxel));
    }
}

void WalkSteer::observe(const Scene& scene, const WorldMap& world) {
    constexpr float kSamePiece = 16.0f;  // px a tracked sprite may move between frames
    const float cam_x = static_cast<float>(world.camera_x());
    const float cam_y = static_cast<float>(world.camera_y());
    bool found = false;
    float best = 0.0f, best_x = 0.0f, best_y = 0.0f;
    for (const Sprite& s : scene.sprites) {
        if (s.role != SpriteRole::Actor) continue;
        if (scene.memory.has_player && !is_game_player(scene.memory, s.x, s.y, s.w, s.h)) continue;
        const float sx = static_cast<float>(s.x) + static_cast<float>(s.w) * 0.5f;
        const float sy = static_cast<float>(s.y + s.h);
        const float d = have_ ? std::hypot(cam_x + sx - x_, cam_y + sy - y_)
                              : std::hypot(sx - static_cast<float>(kScreenWidth) * 0.5f,
                                           static_cast<float>(s.y) + static_cast<float>(s.h) * 0.5f -
                                               static_cast<float>(kScreenHeight) * 0.5f);
        if (!found || d < best) {
            found = true;
            best = d;
            best_x = cam_x + sx;
            best_y = cam_y + sy;
        }
    }
    if (found && have_ && best > kSamePiece) found = false;
    if (!scene.field) found = false;
    walk_.observe(found, best_x, best_y);
    have_ = found;
    x_ = best_x;
    y_ = best_y;
}

}  // namespace log2v
