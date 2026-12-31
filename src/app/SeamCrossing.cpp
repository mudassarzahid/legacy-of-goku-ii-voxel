#include "app/SeamCrossing.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace log2v {
namespace {

constexpr int kObjTiles = 0x10000, kObjTileBytes = 32;
constexpr int kLongestWay = 64, kFurthestAside = 24;  // px
constexpr std::array<MapPlace, 4> kOver{{{0, 1}, {0, -1}, {-1, 0}, {1, 0}}};  // NeighborLink::dir: S, N, W, E

float place(std::int32_t fixed) { return static_cast<float>(fixed) / 256.0f; }

bool can_stand(const WalkMap& walk, int map_w, int map_h, int x, int y, int w, int h) {
    if (x < 0 || y < 0 || x + w > map_w || y + h > map_h) return false;
    for (int cy = y >> 3; cy < (y + h + 7) >> 3; ++cy) {
        for (int cx = x >> 3; cx < (x + w + 7) >> 3; ++cx) {
            if (((walk[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1) == 0) return false;
        }
    }
    return true;
}

// His sprite, scene.sprites.end() where he has none.
template <class S>
auto find_him(S& scene) {
    return std::find_if(scene.sprites.begin(), scene.sprites.end(), [&scene](const Sprite& s) {
        return s.role == SpriteRole::Actor && is_game_player(scene.memory, s.x, s.y, s.w, s.h);
    });
}

}  // namespace

std::optional<MapPlace> seam_landing(const NeighborLink& link, const WalkMap& next, int map_w, int map_h, MapPlace at,
                                     int box_w, int box_h, float aside) {
    const MapPlace over = kOver[static_cast<std::size_t>(link.dir & 3)];
    for (int way = 0; way <= kLongestWay; ++way) {
        const float go = static_cast<float>(way), drift = go * aside;
        const float x = at.x - static_cast<float>(link.off_x_px) + over.x * go + (over.x == 0 ? drift : 0);
        const float y = at.y - static_cast<float>(link.off_y_px) + over.y * go + (over.y == 0 ? drift : 0);
        for (int off = 0; off <= kFurthestAside; ++off) {
            for (const float side : {static_cast<float>(off), static_cast<float>(-off)}) {
                const MapPlace p{over.x == 0 ? x + side : x, over.y == 0 ? y + side : y};
                if (can_stand(next, map_w, map_h, static_cast<int>(std::floor(p.x)), static_cast<int>(std::floor(p.y)), box_w, box_h)) return p;
            }
        }
    }
    return std::nullopt;
}

void SeamCrossing::watch(const FrameSnapshot& snapshot, const Scene& scene) {
    const FieldPlayerMotion& m = scene.memory.motion;
    if (!scene.field || !m.valid || (m.state != m.state_walk && m.state != m.state_run)) {
        // The frame that has him taken still moves him the last step of his own.
        if (!m.valid || m.state != m.state_exit) {
            walked_ = false;
            stood_ = scene.field && m.valid;
        }
        return;
    }
    const MapPlace now{place(m.pos_x), place(m.pos_y)};
    if (walked_) pace_ = {now.x - was_.x, now.y - was_.y};
    else pace_ = {};
    if (!walked_ || state_ != m.state || facing_ != m.facing) looks_ = {};
    walked_ = true;
    was_ = now;
    state_ = m.state;
    facing_ = m.facing;
    legs_ = m.stride;
    ran_ = m.state == m.state_run;
    walk_pace_ = place(ran_ ? m.run_speed : m.walk_speed);
    note_look(snapshot, scene);
}

void SeamCrossing::note_look(const FrameSnapshot& snapshot, const Scene& scene) {
    const FieldPlayerMotion& m = scene.memory.motion;
    const auto him = find_him(scene);
    if (!m.valid || him == scene.sprites.end()) return;
    Look& look = looks_[phase_of(m.stride)];
    const std::size_t at = static_cast<std::size_t>(kObjTiles + him->tile * kObjTileBytes);
    const std::size_t bytes = static_cast<std::size_t>(him->art_w * him->art_h / (him->color256 ? 1 : 2));
    if (at + bytes > snapshot.vram.size()) return;
    look.known = true;
    look.sprite = *him;
    look.sprite.x += scene.memory.walk_x - (m.pos_x >> 8);
    look.sprite.y += scene.memory.walk_y - (m.pos_y >> 8);
    look.figure = scene.memory.player;
    look.figure.x += scene.memory.walk_x - (m.pos_x >> 8);
    look.figure.y += scene.memory.walk_y - (m.pos_y >> 8);
    look.tiles.assign(snapshot.vram.begin() + static_cast<std::ptrdiff_t>(at), snapshot.vram.begin() + static_cast<std::ptrdiff_t>(at + bytes));
}

bool SeamCrossing::begin(const FrameSnapshot& snapshot, const Scene& scene, const NeighborLink& link, const WalkMap& next, int map_w, int map_h) {
    const FieldPlayerMotion& m = scene.memory.motion;
    if (!m.valid || (!walked_ && !stood_)) return false;
    const MapPlace over = kOver[static_cast<std::size_t>(link.dir & 3)];
    if (walked_) {
        // Sliding along a wall into the exit he is hardly going its way.
        step_ = std::max(pace_.x * over.x + pace_.y * over.y, walk_pace_ * 0.6f);
    } else {  // his first step had him over the trigger
        pace_ = {};
        ran_ = false;
        legs_ = 0;
        looks_ = {};
        step_ = place(m.walk_speed);
        note_look(snapshot, scene);
    }
    if (step_ <= 0.0f) return false;
    const float aside = (over.x == 0 ? pace_.x : pace_.y) / step_;
    from_ = {place(m.pos_x), place(m.pos_y)};
    const std::optional<MapPlace> to = seam_landing(link, next, map_w, map_h, from_, m.size_w, m.size_h, aside);
    if (!to) return false;
    next_ = *to;
    const MapPlace all{next_.x + static_cast<float>(link.off_x_px) - from_.x, next_.y + static_cast<float>(link.off_y_px) - from_.y};
    way_ = all.x * over.x + all.y * over.y;
    const float side = way_ > 0 ? (over.x == 0 ? all.x : all.y) / way_ : 0.0f;
    over_ = {over.x == 0 ? side : over.x, over.y == 0 ? side : over.y};
    gone_ = 0;
    shown_ = 0;
    snapshot_ = snapshot;
    scene_ = scene;
    frame_ = snapshot.frame;
    active_ = true;
    return true;
}

void SeamCrossing::stride(int frames) {
    shown_ += frames;
    // The game may take longer than he does: he waits a step past the edge.
    gone_ = std::min(gone_ + step_ * static_cast<float>(frames), way_ + 2.0f * step_);
    snapshot_.frame = frame_ + static_cast<std::uint32_t>(shown_);
    place_him();
}

MapPlace SeamCrossing::landing() const {
    const float past = std::max(gone_ - step_ - way_, 0.0f);
    return {next_.x + over_.x * past, next_.y + over_.y * past};
}

void SeamCrossing::place_him() {
    FieldMemory& mem = scene_.memory;
    const float x = from_.x + over_.x * gone_, y = from_.y + over_.y * gone_;
    mem.motion.pos_x = static_cast<std::int32_t>(std::lround(x * 256.0f));
    mem.motion.pos_y = static_cast<std::int32_t>(std::lround(y * 256.0f));
    const int screen_x = (mem.motion.pos_x >> 8) - mem.walk_x, screen_y = (mem.motion.pos_y >> 8) - mem.walk_y;

    const auto him = find_him(scene_);
    const auto same = [&](const FieldSprite& a) { return a.x == mem.player.x && a.y == mem.player.y && a.char_id == mem.player.char_id; };
    const auto live = std::find_if(mem.live_actors.begin(), mem.live_actors.end(), same);
    const Look* look = &looks_[phase_of(legs())];
    for (std::size_t back = 1; !look->known && back < looks_.size(); ++back) look = &looks_[(phase_of(legs()) + looks_.size() - back) % looks_.size()];
    if (him == scene_.sprites.end() || !look->known) return;

    const int oam = him->oam_index;
    const std::uint16_t tile = him->tile;
    *him = look->sprite;
    him->oam_index = oam;
    him->tile = tile;
    him->x += screen_x;
    him->y += screen_y;
    std::copy(look->tiles.begin(), look->tiles.end(), snapshot_.vram.begin() + kObjTiles + tile * kObjTileBytes);
    mem.player = look->figure;
    mem.player.x += screen_x;
    mem.player.y += screen_y;
    if (live != mem.live_actors.end()) *live = mem.player;
}

}  // namespace log2v
