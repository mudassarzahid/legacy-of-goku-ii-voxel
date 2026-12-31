// Over a stitched seam without a stop: he strides on (SeamCrossing) while the game plays its fade,
// its load and its steps into the next map unseen, a few frames behind each picture.
#include <algorithm>
#include <chrono>

#include "app/AppSession.h"
#include "core/Env.h"

namespace log2v {
namespace {

bool has_dialogue(const Scene& scene) {
    return std::any_of(scene.sprites.begin(), scene.sprites.end(), [](const Sprite& s) { return s.role == SpriteRole::Dialogue; });
}

}  // namespace

// The game has just taken him at an exit, and it leads onto a map stitched to this one.
bool AppSession::begin_crossing() {
    static const bool off = env::flag("LOG2V_NO_SEAMLESS_TRANSITION");
    if (off || !stitch_maps_ || !voxel_enabled_ || !scene_.field) return false;
    crossing_.watch(host_.snapshot(), scene_);
    const FieldPlayerMotion& m = scene_.memory.motion;
    if (!m.valid || m.state_exit == 0 || m.state != m.state_exit || has_dialogue(scene_)) return false;
    const NeighborLink* link = renderer_.stitched_exit(scene_);
    const AreaSpec* next = link ? renderer_.areas().find(link->neighbor_fmap) : nullptr;
    WalkMap walk;
    if (!next || !renderer_.areas().decode_walk_map(*next, &walk)) return false;
    if (!crossing_.begin(host_.snapshot(), scene_, *link, walk, next->map_w, next->map_h)) return false;
    unseen_ = {};
    unseen_.area = world_.area();
    unseen_.next_map = next->fmap_addr;
    host_.draw_frames(false);
    audio_.hold(true);
    return true;
}

void AppSession::cross_seam(int frames, std::uint32_t gba_keys, const AimOutput& intent) {
    using Clock = std::chrono::steady_clock;
    // Of a picture's 16 ms. Ten pictures at a run are enough for all of the game's frames.
    constexpr auto kSlice = std::chrono::milliseconds(8);
    constexpr int kLongest = 300;  // frames: a story scene has come between
    crossing_.stride(frames);
    scene_ = crossing_.scene();
    const auto began = Clock::now();
    while (!unseen_.through && unseen_.frames < kLongest && (crossing_.arrived() || Clock::now() - began < kSlice)) play_unseen();
    profile_->mark(FrameProfile::kLoad);
    if ((unseen_.through && crossing_.arrived()) || unseen_.frames >= kLongest) enter_next_map(gba_keys, intent);
}

// One frame of the game nobody sees, no key held.
void AppSession::play_unseen() {
    constexpr std::uint32_t kState = 0x18;  // FieldPlayerMotion::state in his object
    ++game_frames_;
    recorder_.intent({0u, input_yaw_, walk_relative_, voxel_enabled_});
    host_.set_keys(0);
    host_.run_frame();
    if (audio_enabled_) audio_.queue_frames(host_);
    else drain_audio(host_);
    ++unseen_.frames;
    if (!unseen_.dark && !host_.dark() && !crossing_.knows_his_stride()) {
        host_.capture_snapshot();
        crossing_.learn(host_.snapshot(), decode_frame(host_));
    }
    if (host_.dark()) {
        unseen_.dark = true;
    } else if (unseen_.player != 0) {
        unseen_.through = host_.read_ram32(unseen_.player + kState) != crossing_.scene().memory.motion.state_exit;
    } else if (unseen_.dark) {
        host_.capture_snapshot();
        const Scene lit = decode_frame(host_);
        if (lit.field && lit.memory.motion.valid) unseen_.player = lit.memory.motion.addr;
        else if (has_dialogue(lit)) unseen_.through = true;
    }
}

// He is on his own feet on the next map: put where the stitched maps have him, and off at once if he
// goes on. The game takes one frame to have him walk or run and moves him in the second.
void AppSession::enter_next_map(std::uint32_t gba_keys, const AimOutput& intent) {
    constexpr std::uint32_t kLegs = 0x10, kPlaceX = 0x158, kPlaceY = 0x15C;  // in his object, as FieldPlayerMotion has them
    host_.draw_frames(true);
    audio_.hold(false);
    host_.capture_snapshot();
    scene_ = decode_frame(host_);
    steer_.arrive(crossing_.ran());
    const FieldPlayerMotion there = scene_.memory.motion;
    const AreaSpec* map = scene_.field ? renderer_.areas().identify(scene_.memory) : nullptr;
    const bool his = map && map->fmap_addr == unseen_.next_map && there.valid && there.state == there.state_stand;
    const auto put = [&](std::int32_t x, std::int32_t y) {
        recorder_.steering(true);
        host_.write_ram32(there.addr + kPlaceX, static_cast<std::uint32_t>(x));
        host_.write_ram32(there.addr + kPlaceY, static_cast<std::uint32_t>(y));
        recorder_.steering(false);
        host_.capture_snapshot();
        scene_ = decode_frame(host_);
    };
    if (his) {
        const MapPlace at = crossing_.landing();
        put(static_cast<std::int32_t>(at.x * 256.0f), static_cast<std::int32_t>(at.y * 256.0f));
    }
    play_frame(gba_keys, intent);
    const FieldPlayerMotion& m = scene_.memory.motion;
    if (his && intent.walk.active && m.valid) {
        if (m.state == m.state_walk || m.state == m.state_run) {
            // His legs go on where they were.
            recorder_.steering(true);
            host_.write_ram32(m.addr + kLegs, (host_.read_ram32(m.addr + kLegs) & 0xFFFFu) | static_cast<std::uint32_t>(crossing_.legs()) << 16);
            recorder_.steering(false);
        } else if (m.state == m.state_stand) {
            put(there.pos_x, there.pos_y);  // a story scene has him: it counts on its own place
        }
    }
    play_frame(gba_keys, intent);
    render_options_.unseen_frames += host_.snapshot().frame - crossing_.snapshot().frame - 1u;
    crossing_.end();
}

}  // namespace log2v
