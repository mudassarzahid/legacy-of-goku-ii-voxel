// How he is shown on his way over a stitched seam.
//
// At an exit the game takes him off the player's hands: 32 frames of small steps out while the
// picture fades, about 30 black ones, 32 of small steps in (77 to 97 together, on either
// cartridge). Between the trigger and the first place he can stand beyond it lie about 24 px, on
// all 370 stitched ways of the game. So he strides on over them at the pace he came with, shown on
// the map he leaves, while the app has the game play those frames unseen; then he is put where
// the stitched maps have him, not where the game would, which at some exits is always one place.
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <vector>

#include "gba/Decode.h"
#include "gba/FieldAreas.h"
#include "gba/FrameSnapshot.h"

namespace log2v {

struct MapPlace {
    float x = 0, y = 0;  // walk-map px of the player's box, as FieldPlayerMotion has it
};

// Where he enters the map behind `link`, in that map's px, coming from `at` and drifting `aside` px
// along the seam for each px over it: the first place on the way he can stand, no further aside than
// a few steps. None: the maps do not meet there.
std::optional<MapPlace> seam_landing(const NeighborLink& link, const WalkMap& next, int map_w, int map_h, MapPlace at,
                                     int box_w, int box_h, float aside);

class SeamCrossing {
public:
    // Each frame that shows the field, for the pace he comes with and the pictures of his stride.
    void watch(const FrameSnapshot& snapshot, const Scene& scene);
    // Who stood at the edge has not been seen walking there: the game's own steps out, which
    // nobody sees, have the pictures.
    void learn(const FrameSnapshot& snapshot, const Scene& scene) { note_look(snapshot, scene); }
    bool knows_his_stride() const {
        return std::all_of(looks_.begin(), looks_.end(), [](const Look& look) { return look.known; });
    }

    // The game has just taken him: he goes over `link` onto that map. False where he cannot, or where
    // he was not on his own feet before.
    bool begin(const FrameSnapshot& snapshot, const Scene& scene, const NeighborLink& link, const WalkMap& next, int map_w, int map_h);
    void end() { active_ = false; }
    bool active() const { return active_; }

    void stride(int frames);
    // He is where he can stand, less the step the game takes him first.
    bool arrived() const { return gone_ >= way_ + step_; }
    int frames() const { return shown_; }          // since he began
    bool ran() const { return ran_; }
    std::uint16_t legs() const { return static_cast<std::uint16_t>(legs_ + shown_); }  // FieldPlayerMotion::stride
    // On the next map: where the step before this one had him.
    MapPlace landing() const;

    // The picture meanwhile: the map he leaves, with him on his way.
    const FrameSnapshot& snapshot() const { return snapshot_; }
    const Scene& scene() const { return scene_; }

private:
    // His picture in one phase of his stride, placed from his box.
    struct Look {
        bool known = false;
        Sprite sprite;
        FieldSprite figure;
        std::vector<std::uint8_t> tiles;
    };
    static constexpr int kLegFrames = 8;
    static std::size_t phase_of(int legs) { return static_cast<std::size_t>(legs / kLegFrames) % 4; }
    void note_look(const FrameSnapshot& snapshot, const Scene& scene);
    void place_him();

    bool active_ = false, ran_ = false;
    // As he last went on his own.
    bool walked_ = false, stood_ = false;
    std::uint32_t state_ = 0;
    std::uint8_t facing_ = 0;
    MapPlace was_, pace_;
    float walk_pace_ = 0;
    int legs_ = 0;
    std::array<Look, 4> looks_;

    MapPlace from_, over_, next_;  // where he began, one px over the seam and how far aside with it; his place beyond
    float way_ = 0, gone_ = 0, step_ = 1;
    int shown_ = 0;
    std::uint32_t frame_ = 0;
    FrameSnapshot snapshot_;
    Scene scene_;
};

}  // namespace log2v
