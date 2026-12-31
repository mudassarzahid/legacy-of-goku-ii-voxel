// Walks the player along any camera-relative 360-degree direction. When the
// live Player struct in EWRAM is found (ALFE & ALFP, by structure), it holds a
// steady cardinal D-pad for clean animation and double-tap running while
// steering the fixed-point position and newly spawned player projectiles to
// the exact angle; otherwise it falls back to 8-way AnalogWalk.
#pragma once

#include <cstdint>
#include <vector>

#include "input/BeamAim.h"
#include "input/CameraRelative.h"
#include "input/ThrownAim.h"

namespace log2v {

class MgbaHost;
class ReplayPlayer;
class WorldMap;
struct Scene;

// Whether the D-pad turns with the camera: voxel view, field, no dialogue.
bool camera_relative(const Scene& scene, bool voxel);

class WalkSteer {
public:
    // The keys for the next emulated frame. He walks by `intent` and looks by `aim`; where that is
    // not active, he looks where he walks. Standing, he turns on the spot, and what he fires waits
    // the frame or two until the game has him face that way.
    std::uint32_t keys(std::uint32_t keys, const MoveIntent& intent, const Scene& scene, const MoveIntent& aim = {});
    // Right before host.run_frame(): pre-adjusts the player's fixed-point
    // position so the game's own Walk/Run step lands on the exact destination.
    void pre_step(MgbaHost& host, const Scene& scene, const MoveIntent& intent, const MoveIntent& aim = {});
    // Right after the frame is decoded and the world updated: verifies the
    // step, turns newly spawned player projectiles to the continuous aim, and
    // feeds the fallback AnalogWalk tracking.
    void post_step(MgbaHost& host, const Scene& scene, const WorldMap& world, bool voxel_active);

    // He has come into a map without his keys being read: what is held now is pressed anew, and
    // makes him run at once if he `ran`.
    void arrive(bool ran);

private:
    // A thumb that rolls from one direction to another lets go for a moment: a run survives that.
    static constexpr int kRunGrace = 12;  // frames

    void keep_running(MgbaHost& host, const FieldPlayerMotion& m);
    void observe(const Scene& scene, const WorldMap& world);
    void aim_beams(MgbaHost& host, const Scene& scene, const WorldMap& world, bool active);

    AnalogWalk walk_;
    bool have_ = false;
    float x_ = 0.0f, y_ = 0.0f;

    int direct_major_ = -1;  // 0 east, 1 south, 2 west, 3 north
    int exit_ = -1;          // the way out through the exit he stands in (WorldMap::exit_at)
    bool turns_only_ = false;  // the D-pad is pressed for the way he faces, not to walk
    bool fires_ = false;       // the game saw a fire key in the last frame
    bool walks_ = false;       // and he was walking
    int tapped_ = -1, since_tap_ = 0;  // the way he last turned on the spot, and frames since
    int since_run_ = kRunGrace + 1;    // frames since he last ran
    bool runs_on_ = false;             // this press takes his run up again
    struct PendingStep {
        bool active = false;
        std::uint32_t player_addr = 0;
        std::int32_t pre_x = 0, pre_y = 0;
        std::int32_t adj_x = 0, adj_y = 0;
    } pending_;

    bool aim_valid_ = false;
    bool aim_updated_ = false;
    bool aims_ = false;  // on purpose, not just the way he walks
    float aim_x_ = 0.0f, aim_y_ = 1.0f;
    std::uint8_t aim_cardinal_ = 0;
    std::uint64_t aim_area_ = ~0ull;
    std::vector<std::uint32_t> steered_projectiles_;
    ThrownAim thrown_;
    BeamAim beams_;
};

// Re-steer playback (ReplayPlayer::set_resteer): the current WalkSteer runs
// the frames the play loop steered, from the recorded intent; `scene` is the
// caller's last decoded frame. resteer_after runs post_step after a frame.
void resteer_with(ReplayPlayer& replay, WalkSteer& steer, const Scene& scene);
void resteer_after(const ReplayPlayer& replay, WalkSteer& steer, MgbaHost& host, const Scene& scene,
                   const WorldMap& world);

}  // namespace log2v
