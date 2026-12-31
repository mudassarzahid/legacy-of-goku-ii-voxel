#include "render/TitleFight.h"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <span>

namespace log2v {
namespace {

using Fight = TitleFight;
constexpr float kPi = std::numbers::pi_v<float>;
constexpr float kTwoPi = 2.0f * kPi;
constexpr float kFocal = 340.0f;

// How a fighter moves from one key to the next. Over the stone floor he moves only on his legs;
// through the sky he flies, hovers, leaps or is knocked back.
enum class Move { Stay, Hover, Run, Walk, Fly, Leap, Thrown, Gone };
using enum Move;

struct Key {
    int tick;
    float x, y, z;             // world px: feet (y = 0 on the stone floor, +y up, +z toward front)
    Move move = Stay;
    const char* pose = "idle";
    float rise = 0;            // extra vertical arc px (Fly, Leap, Thrown)
    float curve = 0;           // lateral curve px perpendicular to flight path (Fly)
    float face_x = 0;          // facing direction when stationary (0,0 = keep previous)
    float face_z = 0;
    const char* folder = nullptr;  // optional character folder override (Piccolo cape <-> nocape)
};

constexpr const char* kPicCape = "playable/piccolo_cape";
constexpr const char* kPicBare = "playable/piccolo_nocape";

// Piccolo: begins in the front-left foreground with weighted turban & cape -> exchanges opening
// blows with 17 -> dramatically whips off his turban & cape -> fights in unweighted battle mode
// (sky dogfight, 3D Special Beam Cannon, diving pursuit, high aerial chase) -> lands cleanly in
// the front-left and sweeps his cape & turban back on before tick 720.
constexpr Key kPiccolo[]{
    {0, -88, 0, 26, Run, "idle", 0, 0, 1, 0, kPicCape},
    {12, -74, 0, 26, Stay, "idle", 0, 0, 1, 0, kPicCape},
    {44, -74, 0, 26, Leap, "kick_1", 18, 0, 1, 0, kPicCape},
    {62, -46, 0, 26, Stay, "idle", 0, 0, 1, 0, kPicCape},
    {72, -46, 0, 26, Thrown, "hurt_2", 14, 0, 1, 0, kPicCape},
    {86, -94, 0, 32, Stay, "hurt_3", 0, 0, 0.68f, 0.73f, kPicCape},
    // Turban & weighted cape removal sequence (unobstructed front-left hero close-up).
    {90, -94, 0, 32, Stay, "transform_0", 0, 0, 0.58f, 0.81f, kPicCape},
    {101, -94, 0, 32, Stay, "transform_1", 0, 0, 0.58f, 0.81f, kPicCape},
    {112, -94, 0, 32, Stay, "transform_2", 0, 0, 0.58f, 0.81f, kPicCape},
    {123, -94, 0, 32, Stay, "transform_3", 0, 0, 0.68f, 0.73f, kPicBare},
    // Rockets into the sky for an unweighted aerial dogfight with 17.
    {142, -94, 0, 32, Fly, "fly", 18, -18, 1, 0, kPicBare},
    {180, -46, 42, -24, Hover, "idle", 0, 0, 1, 0, kPicBare},
    {230, -46, 42, -24, Leap, "spin", 14, 0, 1, 0, kPicBare},
    {256, -6, 46, -28, Fly, "fly", 10, -14, -1, 0, kPicBare},
    // Mid-air Special Beam Cannon high in the back sky.
    {290, -86, 40, -40, Hover, "solar_flare", 0, 0, 1, 0, kPicBare},
    {330, -86, 40, -40, Hover, "ki_blast_1", 0, 0, 1, 0, kPicBare},
    {336, -86, 40, -40, Hover, "ki_blast_2", 0, 0, 1, 0, kPicBare},
    {376, -86, 40, -40, Hover, "idle", 0, 0, 1, 0, kPicBare},
    // Diving curved flight across the arena into East-Front melee.
    {380, -86, 40, -40, Fly, "fly", 20, 28, 1, 0, kPicBare},
    {434, 70, 0, 24, Stay, "idle", 0, 0, 1, 0, kPicBare},
    {512, 70, 0, 24, Leap, "spin", 22, 0, 1, 0, kPicBare},
    // Second sweeping sky pursuit back to front-left starting mark.
    {538, 106, 20, 12, Fly, "fly", 34, 24, -1, 0, kPicBare},
    {628, -88, 0, 26, Stay, "idle", 0, 0, 0.58f, 0.81f, kPicBare},
    // Smoothly sweeps his weighted cape & turban back on for seamless looping.
    {636, -88, 0, 26, Stay, "cape_on_0", 0, 0, 0.58f, 0.81f, kPicCape},
    {650, -88, 0, 26, Stay, "cape_on_1", 0, 0, 0.58f, 0.81f, kPicCape},
    {664, -88, 0, 26, Stay, "cape_on_2", 0, 0, 0.68f, 0.73f, kPicCape},
    {682, -88, 0, 26, Stay, "idle", 0, 0, 1, 0, kPicCape},
    {720, -88, 0, 26, Stay, "idle", 0, 0, 1, 0, kPicCape},
};

constexpr Key kSeventeen[]{
    {0, -56, 0, 26, Stay, "idle", 0, 0, -1, 0},
    {40, -56, 0, 26, Thrown, "fall_0", 14, 0, -1, 0},
    {58, -26, 0, 26, Stay, "idle", 0, 0, -1, 0},
    {94, -26, 0, 26, Fly, "fly", 16, 18, -1, 0},
    {140, -24, 42, -24, Hover, "idle", 0, 0, -1, 0},
    {234, -24, 42, -24, Thrown, "fall_1", 16, 0, -1, 0},
    {270, 58, 40, -42, Hover, "hurt_3", 0, 0, -1, 0},
    {280, 58, 40, -42, Hover, "idle", 0, 0, -1, 0},
    {372, 58, 40, -42, Thrown, "fall_0", 14, 0, -1, 0},
    {406, 92, 0, 24, Stay, "hurt_3", 0, 0, -1, 0},
    {416, 92, 0, 24, Stay, "idle", 0, 0, -1, 0},
    {544, 92, 0, 24, Thrown, "fall_0", 16, 0, -1, 0},
    {570, 48, 36, 14, Fly, "fly", 24, -24, -1, 0},
    {636, -56, 0, 26, Stay, "idle", 0, 0, -1, 0},
    {720, -56, 0, 26, Stay, "idle", 0, 0, -1, 0},
};

constexpr Key kVegeta[]{
    {0, -92, 0, -24, Stay, "idle", 0, 0, 1, 0},
    {74, -92, 0, -24, Stay, "bigbang_0", 0, 0, 1, 0},
    {90, -92, 0, -24, Stay, "bigbang_1", 0, 0, 1, 0},
    {106, -92, 0, -24, Stay, "bigbang_2", 0, 0, 1, 0},
    {122, -92, 0, -24, Stay, "bigbang_3", 0, 0, 1, 0},
    // Explodes into high-speed curved flight chasing 18 across the sky.
    {146, -92, 0, -24, Fly, "fly", 26, 24, 1, 0},
    {202, 52, 36, 34, Hover, "idle", 0, 0, 1, 0},
    {240, 52, 36, 34, Thrown, "hurt_1", 14, 0, 1, 0},
    {272, 8, 28, 46, Hover, "hurt_3", 0, 0, -1, 0},
    {278, 8, 28, 46, Fly, "fly", 16, 20, -1, 0},
    {336, -72, 46, 34, Hover, "idle", 0, 0, 1, 0},
    {412, -72, 46, 34, Fly, "fly", 8, -16, 1, 0},
    {456, -90, 0, -24, Run, "idle", 0, 0, 1, 0},
    {474, -74, 0, -24, Stay, "idle", 0, 0, 1, 0},
    {514, -74, 0, -24, Thrown, "hurt_1", 12, 0, 1, 0},
    {536, -94, 0, -24, Stay, "hurt_3", 0, 0, 1, 0},
    {544, -94, 0, -24, Stay, "exert_1", 0, 0, 1, 0},
    // Sweeping aerial loop over the North rim before landing for final combo.
    {560, -94, 0, -24, Fly, "fly", 14, -12, 1, 0},
    {600, -22, 30, -48, Fly, "fly", 12, 14, -1, 0},
    {644, -92, 0, -24, Stay, "idle", 0, 0, 1, 0},
    {720, -92, 0, -24, Stay, "idle", 0, 0, 1, 0},
};

constexpr Key kEighteen[]{
    {0, -68, 0, -24, Stay, "idle", 0, 0, -1, 0},
    {36, -68, 0, -24, Stay, "idle", 0, 0, 1, 0},
    {56, -68, 0, -24, Stay, "idle", 0, 0, -1, 0},
    {62, -68, 0, -24, Thrown, "hurt_1", 16, 0, -1, 0},
    {82, -28, 0, -26, Stay, "idle", 0, 0, -1, 0},
    {112, -28, 0, -26, Stay, "alert_0", 0, 0, -1, 0},
    {138, -28, 0, -26, Thrown, "hurt_2", 34, 0, -1, 0},
    {190, 76, 36, 34, Hover, "hurt_3", 0, 0, -1, 0},
    {198, 76, 36, 34, Hover, "idle", 0, 0, -1, 0},
    // High-speed sky dash across to West-Front sky.
    {260, 76, 36, 34, Fly, "fly", 18, -24, -1, 0},
    {326, -44, 46, 34, Hover, "idle", 0, 0, -1, 0},
    {382, -44, 46, 34, Fly, "fly", 10, 16, -1, 0},
    {424, -52, 0, -24, Stay, "idle", 0, 0, -1, 0},
    {554, -52, 0, -24, Fly, "fly", 16, 12, 1, 0},
    {596, 14, 34, -44, Fly, "fly", 12, -14, -1, 0},
    {644, -68, 0, -24, Stay, "idle", 0, 0, -1, 0},
    {720, -68, 0, -24, Stay, "idle", 0, 0, -1, 0},
};

constexpr Key kTrunks[]{
    {0, -18, 28, 8, Hover, "idle", 0, 0, -1, 0},
    {4, -18, 28, 8, Fly, "fly", 6, -8, -1, 0},
    {30, -48, 0, -22, Stay, "idle", 0, 0, -1, 0},
    {50, -48, 0, -22, Thrown, "hurt_1", 16, 0, -1, 0},
    {74, -6, 20, -6, Hover, "hurt_3", 0, 0, -1, 0},
    {80, -6, 20, -6, Hover, "idle", 0, 0, -1, 0},
    // Sweeps high across the sky for an aerial sword raid on 18.
    {122, -6, 20, -6, Fly, "fly", 26, -24, 1, 0},
    {182, 62, 36, 16, Hover, "idle", 0, 0, 0.55f, 0.83f},
    {246, 62, 36, 16, Thrown, "hurt_1", 14, 0, 1, 0},
    {270, 36, 26, 28, Fly, "fly", 6, 14, 1, 0},
    {324, 88, 0, 42, Stay, "idle", 0, 0, -1, 0},
    {328, 88, 0, 42, Run, "idle", 0, 0, -1, 0},
    {372, 18, 0, 46, Fly, "fly", 24, -22, -1, 0},
    {444, -26, 38, 12, Hover, "idle", 0, 0, -0.55f, -0.83f},
    {468, -26, 38, 12, Fly, "fly", 16, 24, 1, 0},
    {516, 72, 0, 24, Stay, "idle", 0, 0, 1, 0},
    // Grand sky circle back to starting hover point.
    {556, 72, 0, 24, Fly, "fly", 18, 22, -1, 0},
    {622, 22, 54, -30, Fly, "fly", 14, -26, -1, 0},
    {688, -18, 28, 8, Hover, "idle", 0, 0, -1, 0},
    {720, -18, 28, 8, Hover, "idle", 0, 0, -1, 0},
};

constexpr Key kGoku[]{
    {0, 58, 0, -14, Stay, "idle", 0, 0, 1, 0},
    {46, 58, 0, -14, Thrown, "hurt_1", 16, 0, 1, 0},
    {66, 18, 12, -24, Hover, "it_warp", 0, 0, 1, 0},
    {78, 18, 12, -24, Gone, "idle", 0, 0, 1, 0},
    // Warps into mid-air behind Cell, kicks him skyward, then rockets after him!
    {90, 96, 20, -22, Hover, "idle", 0, 0, -1, 0},
    {114, 96, 20, -22, Fly, "fly", 26, -26, -1, 0},
    {184, -78, 38, 16, Hover, "idle", 0, 0, 1, 0},
    {282, -78, 38, 16, Fly, "fly", 8, -16, 1, 0},
    // Hovering Father-Son Kamehameha across the 3D stage.
    {334, -74, 20, -10, Hover, "idle", 0, 0, 1, 0},
    {348, -74, 20, -10, Hover, "kame_charge", 0, 0, 1, 0},
    {418, -74, 20, -10, Hover, "ki_blast_1", 0, 0, 1, 0},
    {426, -74, 20, -10, Hover, "ki_blast_2", 0, 0, 1, 0},
    {526, -74, 20, -10, Hover, "idle", 0, 0, 1, 0},
    // Triumphant sweeping flight across the whole arena back home.
    {542, -74, 20, -10, Fly, "fly", 36, 26, 1, 0},
    {646, 58, 0, -14, Stay, "idle", 0, 0, 1, 0},
    {720, 58, 0, -14, Stay, "idle", 0, 0, 1, 0},
};

constexpr Key kGohan[]{
    {0, 104, 0, 6, Stay, "crouch_0", 0, 0, -1, 0},
    {10, 104, 0, 6, Leap, "jump_kick", 22, 0, -1, 0},
    {28, 96, 0, -10, Stay, "idle", 0, 0, -1, 0},
    {78, 96, 0, -10, Thrown, "hurt_1", 12, 0, -1, 0},
    {96, 110, 0, 8, Stay, "hurt_3", 0, 0, -1, 0},
    {108, 110, 0, 8, Run, "idle", 0, 0, -1, 0},
    // Soaring aerial leaps up into the 3-way sky brawl with Goku & Cell!
    {122, 90, 0, 10, Leap, "jump_kick", 22, 0, -1, 0},
    {154, 26, 36, 18, Leap, "jump_kick", 16, 0, -1, 0},
    {186, -34, 38, 18, Hover, "idle", 0, 0, -1, 0},
    {284, -34, 38, 18, Leap, "jump_kick", 12, 0, -1, 0},
    // Mid-air hover beside Goku for the Father-Son Kamehameha.
    {332, -90, 16, -4, Hover, "idle", 0, 0, 1, 0},
    {356, -90, 16, -4, Hover, "masenko_charge", 0, 0, 1, 0},
    {428, -90, 16, -4, Hover, "ki_blast_1", 0, 0, 1, 0},
    {436, -90, 16, -4, Hover, "ki_blast_2", 0, 0, 1, 0},
    {526, -90, 16, -4, Hover, "idle", 0, 0, 1, 0},
    {546, -90, 16, -4, Leap, "jump_kick", 24, 0, 1, 0},
    {604, 10, 26, 12, Leap, "jump_kick", 16, 0, 1, 0},
    {656, 78, 0, 8, Run, "idle", 0, 0, 1, 0},
    {688, 104, 0, 6, Stay, "crouch_0", 0, 0, -1, 0},
    {720, 104, 0, 6, Stay, "crouch_0", 0, 0, -1, 0},
};

constexpr Key kCell[]{
    {0, 80, 0, -14, Stay, "idle", 0, 0, -1, 0},
    {50, 80, 0, -14, Stay, "idle", 0, 0, 1, 0},
    {98, 80, 0, -14, Thrown, "hurt_1", 22, 0, 1, 0},
    {134, 6, 44, -18, Hover, "hurt_3", 0, 0, -1, 0},
    {144, 6, 44, -18, Fly, "fly", 12, 18, -1, 0},
    {186, -56, 38, 16, Hover, "idle", 0, 0, -1, 0},
    {230, -56, 38, 16, Hover, "idle", 0, 0, 1, 0},
    {256, -56, 38, 16, Hover, "idle", 0, 0, -1, 0},
    {272, -56, 38, 16, Thrown, "hurt_1", 26, 0, -1, 0},
    {334, 86, 22, -12, Hover, "hurt_3", 0, 0, -1, 0},
    {346, 86, 22, -12, Hover, "kame_0", 0, 0, -1, 0},
    {412, 86, 22, -12, Hover, "kame_1", 0, 0, -1, 0},
    {420, 86, 22, -12, Hover, "kame_2", 0, 0, -1, 0},
    {526, 86, 22, -12, Thrown, "hurt_1", 16, 0, -1, 0},
    {564, 104, 0, -20, Stay, "hurt_3", 0, 0, -1, 0},
    {584, 104, 0, -20, Fly, "fly", 26, -18, -1, 0},
    {652, 80, 0, -14, Stay, "idle", 0, 0, -1, 0},
    {720, 80, 0, -14, Stay, "idle", 0, 0, -1, 0},
};

struct Track {
    const char* folder;
    float size;
    int wings;  // fly_0..N clips
    std::span<const Key> keys;
};
constexpr Track kTracks[]{
    {kPicCape, 1.14f, 4, kPiccolo},
    {"npcs/android_17", 1.14f, 4, kSeventeen},
    {"playable/vegeta_ssj", 1.13f, 4, kVegeta},
    {"npcs/android_18", 1.15f, 4, kEighteen},
    {"playable/trunks_jacket_ssj", 1.10f, 3, kTrunks},
    {"playable/goku_ssj", 1.20f, 4, kGoku},
    {"playable/gohan_armor_ssj2", 1.12f, 0, kGohan},
    {"npcs/cell_perfect", 0.95f, 4, kCell},
};
static_assert(std::size(kTracks) == Fight::Count);

struct Blow {
    int at;  // tick when the strike lands
    Fight::Role striker, victim;
    const char* pose;
};
constexpr Blow kBlows[]{
    // Piccolo vs 17 (front-left ground -> high aerial dogfight -> East-Front melee)
    {16, Fight::Piccolo, Fight::Seventeen, "punch_l"},
    {26, Fight::Piccolo, Fight::Seventeen, "punch_r"},
    {38, Fight::Piccolo, Fight::Seventeen, "kick"},
    {64, Fight::Piccolo, Fight::Seventeen, "punch_l"},
    {72, Fight::Seventeen, Fight::Piccolo, "kick_side"},
    {184, Fight::Piccolo, Fight::Seventeen, "punch_l"},
    {194, Fight::Seventeen, Fight::Piccolo, "hook"},
    {204, Fight::Piccolo, Fight::Seventeen, "punch_r"},
    {214, Fight::Piccolo, Fight::Seventeen, "kick"},
    {222, Fight::Seventeen, Fight::Piccolo, "kick_high"},
    {234, Fight::Piccolo, Fight::Seventeen, "kick"},
    {440, Fight::Piccolo, Fight::Seventeen, "punch_l"},
    {452, Fight::Seventeen, Fight::Piccolo, "hook"},
    {464, Fight::Piccolo, Fight::Seventeen, "punch_r"},
    {476, Fight::Seventeen, Fight::Piccolo, "kick_high"},
    {488, Fight::Piccolo, Fight::Seventeen, "kick"},
    {502, Fight::Piccolo, Fight::Seventeen, "punch_r"},

    // Vegeta vs 18 (back-west ground -> mid-air boxing -> back-west finale)
    {10, Fight::Eighteen, Fight::Vegeta, "jab"},
    {22, Fight::Vegeta, Fight::Eighteen, "punch_l"},
    {62, Fight::Vegeta, Fight::Eighteen, "kick"},
    {208, Fight::Vegeta, Fight::Eighteen, "punch_l"},
    {218, Fight::Vegeta, Fight::Eighteen, "punch_r"},
    {228, Fight::Vegeta, Fight::Eighteen, "kick"},
    {240, Fight::Eighteen, Fight::Vegeta, "high_kick"},
    {480, Fight::Vegeta, Fight::Eighteen, "punch_l"},
    {490, Fight::Vegeta, Fight::Eighteen, "punch_r"},
    {500, Fight::Vegeta, Fight::Eighteen, "kick"},
    {514, Fight::Eighteen, Fight::Vegeta, "roundhouse"},
    {654, Fight::Vegeta, Fight::Eighteen, "punch_l"},
    {666, Fight::Eighteen, Fight::Vegeta, "cross"},
    {680, Fight::Vegeta, Fight::Eighteen, "kick"},
    {692, Fight::Eighteen, Fight::Vegeta, "jab"},

    // Trunks's aerial & diving sword raids
    {36, Fight::Trunks, Fight::Eighteen, "overhead"},
    {50, Fight::Eighteen, Fight::Trunks, "roundhouse"},
    {204, Fight::Trunks, Fight::Eighteen, "overhead"},
    {222, Fight::Trunks, Fight::Eighteen, "kick"},
    {246, Fight::Eighteen, Fight::Trunks, "jab"},
    {520, Fight::Trunks, Fight::Seventeen, "overhead"},
    {532, Fight::Trunks, Fight::Seventeen, "punch_r"},
    {544, Fight::Trunks, Fight::Seventeen, "overhead"},

    // Goku & Gohan vs Cell (ground -> Instant Transmission ambush -> 3-way mid-air brawl)
    {10, Fight::Goku, Fight::Cell, "punch_l"},
    {20, Fight::Goku, Fight::Cell, "punch_r"},
    {28, Fight::Gohan, Fight::Cell, "jump_kick"},
    {36, Fight::Goku, Fight::Cell, "kick"},
    {46, Fight::Cell, Fight::Goku, "roundhouse"},
    {56, Fight::Gohan, Fight::Cell, "punch_l"},
    {66, Fight::Gohan, Fight::Cell, "kick"},
    {78, Fight::Cell, Fight::Gohan, "punch_side_r"},
    {98, Fight::Goku, Fight::Cell, "kick"},
    {192, Fight::Goku, Fight::Cell, "punch_l"},
    {202, Fight::Goku, Fight::Cell, "punch_r"},
    {212, Fight::Gohan, Fight::Cell, "kick"},
    {224, Fight::Cell, Fight::Goku, "kick"},
    {236, Fight::Gohan, Fight::Cell, "punch_l"},
    {248, Fight::Cell, Fight::Gohan, "punch_side_r"},
    {260, Fight::Goku, Fight::Cell, "kick"},
    {272, Fight::Goku, Fight::Cell, "punch_l"},
    {272, Fight::Gohan, Fight::Cell, "kick"},
};

struct Shot {
    int start, span;
    Fight::Role from, to;
    float up;  // px over victim's feet where it strikes
};
constexpr Shot kShots[]{
    {84, 11, Fight::Trunks, Fight::Eighteen, 18},
    {96, 11, Fight::Trunks, Fight::Eighteen, 14},
    {108, 11, Fight::Trunks, Fight::Eighteen, 20},
    {126, 12, Fight::Vegeta, Fight::Eighteen, 17},
    {148, 13, Fight::Seventeen, Fight::Piccolo, 17},
    {344, 10, Fight::Vegeta, Fight::Eighteen, 20},
    {356, 10, Fight::Vegeta, Fight::Eighteen, 14},
    {368, 11, Fight::Vegeta, Fight::Eighteen, 18},
    {374, 11, Fight::Eighteen, Fight::Vegeta, 16},
    {448, 12, Fight::Trunks, Fight::Eighteen, 18},
    {460, 12, Fight::Trunks, Fight::Eighteen, 15},
    {590, 11, Fight::Vegeta, Fight::Eighteen, 17},
    {602, 11, Fight::Eighteen, Fight::Vegeta, 16},
};

float ease(float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

float smoother(float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    return t * t * t * (t * (t * 6.0f - 15.0f) + 10.0f);
}

struct Place {
    float x = 0, y = 0, z = 0;
    float vx = 0, vy = 0, vz = 0;
    float bank = 0;
    std::string pose;
    const char* folder = nullptr;
    bool visible = true, free = true;
};

const Key& key_at(const Track& track, int tick) {
    return std::ranges::upper_bound(track.keys, tick, {}, &Key::tick)[-1];
}

void flight_point(const Key& k, const Key& next, float t, float* x, float* y, float* z) {
    const float u = ease(t);
    const float dx = next.x - k.x, dz = next.z - k.z;
    const float len = std::hypot(dx, dz);
    const float px = len > 1e-4f ? -dz / len : 0.0f;
    const float pz = len > 1e-4f ? dx / len : 1.0f;
    const float arc = std::sin(kPi * u);
    *x = std::lerp(k.x, next.x, u) + px * k.curve * arc;
    *y = std::max(0.0f, std::lerp(k.y, next.y, u) + k.rise * arc);
    *z = std::lerp(k.z, next.z, u) + pz * k.curve * arc;
}

// Evaluates a fighter's path at `tick`. Feet step proportionally to ground distance; flight follows
// smooth curved 3D arcs with tangent velocity for climbing, diving and banking.
Place on_his_way(std::size_t who, int tick) {
    constexpr float kStride = 6.2f, kStep = 4.6f;
    const Track& track = kTracks[who];
    const Key& k = key_at(track, tick);
    const Key& next = (&k)[&k + 1 < track.keys.data() + track.keys.size() ? 1 : 0];
    const float span = static_cast<float>(std::max(1, next.tick - k.tick));
    const float t = next.tick > k.tick ? static_cast<float>(tick - k.tick) / span : 0.0f;
    Place p{std::lerp(k.x, next.x, t), std::lerp(k.y, next.y, t), std::lerp(k.z, next.z, t),
            0, 0, 0, 0, k.pose, k.folder ? k.folder : track.folder, true, true};
    const auto picture = [](const char* name, int n) { return std::string(name) + "_" + std::to_string(n); };
    const float bob = 1.45f * std::sin(static_cast<float>(tick) * (kTwoPi * 12.0f / kTitleLength) + 1.1f * static_cast<float>(who));
    switch (k.move) {
        case Stay:
            p.x = k.x;
            p.y = k.y;
            p.z = k.z;
            if (p.pose == "idle") p.pose = picture("idle", tick / 18 % 2);
            p.free = p.pose.starts_with("idle") || p.pose.starts_with("hurt") || p.pose.starts_with("crouch");
            break;
        case Hover:
            p.x = k.x;
            p.y = std::max(0.0f, k.y + bob);
            p.z = k.z;
            if (p.pose == "idle") p.pose = picture("idle", tick / 18 % 2);
            p.free = p.pose.starts_with("idle") || p.pose.starts_with("hurt");
            break;
        case Run:
        case Walk: {
            const float gone = t * std::hypot(next.x - k.x, next.z - k.z);
            const float stride = k.move == Run ? kStride : kStep;
            p.pose = picture(k.move == Run ? "run" : "walk", static_cast<int>(gone / stride) % 4);
            p.vx = (next.x - k.x) / span;
            p.vz = (next.z - k.z) / span;
            p.free = false;
            break;
        }
        case Fly: {
            flight_point(k, next, t, &p.x, &p.y, &p.z);
            float x0, y0, z0, x1, y1, z1;
            const float dt = 0.03f;
            const float t0 = std::max(0.0f, t - dt), t1 = std::min(1.0f, t + dt);
            flight_point(k, next, t0, &x0, &y0, &z0);
            flight_point(k, next, t1, &x1, &y1, &z1);
            const float inv = 1.0f / (std::max(1e-4f, t1 - t0) * span);
            p.vx = (x1 - x0) * inv;
            p.vy = (y1 - y0) * inv;
            p.vz = (z1 - z0) * inv;
            const float speed = std::hypot(p.vx, p.vz);
            p.bank = speed > 0.25f ? std::clamp(k.curve / 62.0f, -0.45f, 0.45f) * std::sin(kPi * t) : 0.0f;
            p.pose = picture("fly", tick / 5 % std::max(1, track.wings));
            p.free = false;
            break;
        }
        case Leap:
        case Thrown:
            p.y = std::max(0.0f, std::lerp(k.y, next.y, t) + 4.0f * k.rise * t * (1.0f - t));
            p.vx = (next.x - k.x) / span;
            p.vz = (next.z - k.z) / span;
            if (p.pose == "spin") p.pose = picture("spin", 1 + (tick / 4 % 4));
            else if (p.pose == "jump_kick") p.pose = picture("jump_kick", t < 0.42f ? 0 : 1);
            p.free = false;
            break;
        case Gone:
            p.visible = false;
            p.free = false;
            break;
    }
    return p;
}

// Instantaneous facing angle (yaw in radians, 0 faces +Z, +pi/2 faces +X).
float looks(std::size_t who, int tick) {
    const Track& track = kTracks[who];
    const Key* k = &key_at(track, tick);
    const Key* const now = k;
    for (;; --k) {
        const Key& next = (&k[0])[k + 1 < track.keys.data() + track.keys.size() ? 1 : 0];
        if (k->move == Fly && k == now) {
            const Place p = on_his_way(who, tick);
            if (std::hypot(p.vx, p.vz) > 0.08f) return std::atan2(p.vx, p.vz);
        }
        const float dx = next.x - k->x, dz = next.z - k->z;
        if ((k->move == Run || k->move == Walk || k->move == Fly || k->move == Leap) && std::hypot(dx, dz) > 0.5f) {
            return std::atan2(dx, dz);
        }
        if (k->move == Thrown && std::hypot(dx, dz) > 0.5f) {
            return std::atan2(-dx, -dz);
        }
        if (k->face_x != 0.0f || k->face_z != 0.0f || k == track.keys.data()) {
            return std::atan2(k->face_x, k->face_z);
        }
    }
}

float turned(std::size_t who, int tick) {
    constexpr int kTurn = 7;
    float s = 0.0f, c = 0.0f;
    for (int i = 0; i < kTurn; ++i) {
        const float a = looks(who, (tick - i + kTitleLength) % kTitleLength);
        s += std::sin(a);
        c += std::cos(a);
    }
    return std::atan2(s, c);
}

int blow_picture(std::string_view pose, int off) {
    static constexpr int kSword[]{-13, -10, -8, -5, -2, 0, 4, 10};
    static constexpr int kFist[]{-6, -3, 0, 5, 9};
    static constexpr int kLeap[]{-8, -2, 8};
    const std::span<const int> begins = pose == "overhead" ? std::span<const int>(kSword)
                                      : pose == "jump_kick" ? std::span<const int>(kLeap)
                                                            : std::span<const int>(kFist);
    if (off < begins.front() || off >= begins.back()) return -1;
    return static_cast<int>(std::ranges::upper_bound(begins, off) - begins.begin()) - 1;
}

Fight::Fighter sample(std::size_t who, int tick) {
    const Track& track = kTracks[who];
    Place p = on_his_way(who, tick);
    for (const Blow& b : kBlows) {
        const int off = tick - b.at;
        if (off < -13 || off >= 10) continue;
        const Place sa = on_his_way(b.striker, b.at);
        const Place sv = on_his_way(b.victim, b.at);
        float dx = sv.x - sa.x, dz = sv.z - sa.z;
        const float len = std::hypot(dx, dz);
        if (len > 1e-3f) {
            dx /= len;
            dz /= len;
        } else {
            dx = 1.0f;
            dz = 0.0f;
        }
        if (b.striker == static_cast<Fight::Role>(who) && p.free) {
            const int n = blow_picture(b.pose, off);
            if (n < 0) continue;
            p.pose = std::string(b.pose) + "_" + std::to_string(n);
            const float lunge = 3.0f * std::max(0.0f, 1.0f - std::abs(static_cast<float>(off) - 1.0f) / 7.0f);
            p.x += dx * lunge;
            p.z += dz * lunge;
        } else if (b.victim == static_cast<Fight::Role>(who) && p.free && off >= 0 && off < 10) {
            p.pose = "hurt_" + std::to_string(std::min(off / 3, 3));
            const float pushed = std::sin(kPi * static_cast<float>(off) / 10.0f);
            p.x += dx * 3.2f * pushed * pushed;
            p.z += dz * 3.2f * pushed * pushed;
        }
    }
    for (const Shot& s : kShots) {
        const int off = tick - s.start;
        if (s.from == static_cast<Fight::Role>(who) && p.free && off >= -6 && off < 7) {
            p.pose = off < 0 ? "ki_blast_0" : (s.start % 2 ? "ki_blast_1" : "ki_blast_2");
        } else if (s.to == static_cast<Fight::Role>(who) && p.free && off >= s.span && off < s.span + 8) {
            p.pose = "hurt_" + std::to_string(std::min((off - s.span) / 3, 3));
        }
    }
    float pitch = 0.0f, roll = 0.0f;
    if (key_at(track, tick).move == Fly) {
        const float horiz = std::hypot(p.vx, p.vz);
        if (horiz > 0.15f) {
            // Flare level near the stone floor so takeoffs and landings never dip nose-first into tiles.
            const float aloft = std::clamp(p.y / 14.0f, 0.0f, 1.0f);
            pitch = std::clamp(std::atan2(p.vy, horiz) * 0.65f, -0.45f, 0.48f) * aloft;
        }
        roll = p.bank;
    }
    const float sway = p.pose.starts_with("idle")
                           ? 0.075f * std::sin(static_cast<float>(tick) * (kTwoPi * 10.0f / kTitleLength) + 0.9f * static_cast<float>(who))
                           : 0.0f;
    return {p.visible ? std::string(p.folder) + "/" + p.pose + ".vox" : "",
            p.x, p.y, p.z, track.size, turned(who, tick) + sway, pitch, roll, p.visible};
}

void impacts(Fight& f, int tick) {
    for (const Blow& b : kBlows) {
        if (tick < b.at || tick >= b.at + 9) continue;
        const auto& a = f.cast[b.striker];
        const auto& v = f.cast[b.victim];
        f.lights.push_back({std::string_view(b.pose) == "overhead" ? Fight::Cut : Fight::Hit,
                            b.striker,
                            std::lerp(a.x, v.x, 0.62f),
                            0.5f * (a.y + v.y) + 18.0f,
                            std::lerp(a.z, v.z, 0.62f),
                            0, 0, 0,
                            static_cast<float>(tick - b.at) / 9.0f});
    }
    for (std::size_t who = 0; who < Fight::Count; ++who) {
        const auto& p = f.cast[who];
        const auto keys = kTracks[who].keys;
        for (std::size_t i = 1; i < keys.size(); ++i) {
            const Move came = keys[i - 1].move;
            const int off = tick - keys[i].tick;
            const bool landed = keys[i].y == 0.0f && (came == Leap || came == Thrown || came == Fly);
            if (landed && off >= 0 && off < 14) {
                f.lights.push_back({Fight::Dust, static_cast<Fight::Role>(who), p.x, 0.0f, p.z, 0, 0, 0,
                                    static_cast<float>(off) / 14.0f});
            }
            if ((came == Gone || keys[i].move == Gone) && off >= -5 && off < 5) {
                f.lights.push_back({Fight::Warp, static_cast<Fight::Role>(who), p.x, p.y + 18.0f, p.z, 0, 0, 0,
                                    static_cast<float>(off + 5) / 10.0f});
            }
        }
    }
    // Heavy dust shockwave on the stone floor when Piccolo drops his weighted turban & cape, and
    // a crisp settle ring when he sweeps them back on.
    const auto& pic = f.cast[Fight::Piccolo];
    if (tick >= 121 && tick < 141) {
        f.lights.push_back({Fight::Dust, Fight::Piccolo, pic.x - 4.0f, 0.0f, pic.z + 4.0f, 0, 0, 0,
                            static_cast<float>(tick - 121) / 20.0f});
    }
    if (tick >= 664 && tick < 680) {
        f.lights.push_back({Fight::Dust, Fight::Piccolo, pic.x, 0.0f, pic.z, 0, 0, 0,
                            static_cast<float>(tick - 664) / 16.0f});
    }
}

void attacks(Fight& f, int tick) {
    for (const Shot& s : kShots) {
        if (tick < s.start || tick >= s.start + s.span + 6) continue;
        const auto& a = f.cast[s.from];
        const auto& b = f.cast[s.to];
        const float u = static_cast<float>(tick - s.start) / static_cast<float>(s.span);
        float dx = b.x - a.x, dz = b.z - a.z;
        const float dlen = std::max(1.0f, std::hypot(dx, dz));
        dx /= dlen;
        dz /= dlen;
        const float sx = a.x + dx * 11.0f, sy = a.y + 17.0f, sz = a.z + dz * 11.0f;
        const float ex = b.x - dx * 6.0f, ey = b.y + s.up, ez = b.z - dz * 6.0f;
        const float x = std::lerp(sx, ex, u), y = std::lerp(sy, ey, u), z = std::lerp(sz, ez, u);
        if (u < 1.0f) {
            f.lights.push_back({Fight::Shot, s.from, x, y, z, x - dx * 12.0f, y - (ey - sy) * 0.18f, z - dz * 12.0f, u});
        } else {
            f.lights.push_back({Fight::Hit, s.from, ex, ey, ez, 0, 0, 0,
                                static_cast<float>(tick - s.start - s.span) / 6.0f});
        }
    }
    const auto during = [&](Fight::Effect kind, Fight::Role role, int start, int end, float dx, float dy, float dz) {
        if (tick < start || tick >= end) return;
        const auto& p = f.cast[role];
        f.lights.push_back({kind, role, p.x + dx, p.y + dy, p.z + dz, 0, 0, 0,
                            static_cast<float>(tick - start) / static_cast<float>(end - start)});
    };
    // Vegeta's Big Bang Attack charge & explosion.
    during(Fight::Charge, Fight::Vegeta, 78, 126, 11, 18, 0);
    during(Fight::Clash, Fight::Vegeta, 138, 162, 64, 18, -2);
    // Piccolo's aerial Special Beam Cannon vs Android 17's barrier.
    during(Fight::Charge, Fight::Piccolo, 290, 330, 8, 24, 0);
    during(Fight::Shield, Fight::Seventeen, 316, 374, 0, 17, 0);
    if (tick >= 330 && tick < 374) {
        const auto& p = f.cast[Fight::Piccolo];
        const auto& target = f.cast[Fight::Seventeen];
        f.lights.push_back({Fight::Cannon, Fight::Piccolo,
                            p.x + 10.0f, p.y + 17.0f, p.z,
                            target.x - (tick < 366 ? 16.0f : 4.0f), target.y + 18.0f, target.z,
                            static_cast<float>(tick - 330) / 44.0f});
    }
    // Mid-air Father-Son Kamehameha vs Perfect Cell Kamehameha.
    during(Fight::Charge, Fight::Cell, 350, 412, -13, 28, 0);
    during(Fight::Charge, Fight::Goku, 348, 418, 8, 16, 0);
    during(Fight::Charge, Fight::Gohan, 356, 428, 8, 17, 0);
    constexpr int kFires = 412, kMeet = 428, kWon = 526;
    if (tick < kFires || tick >= kWon + 30) return;
    const auto& cell = f.cast[Fight::Cell];
    const auto& goku = f.cast[Fight::Goku];
    const float from_x = goku.x + 11.0f, to_x = cell.x - 14.0f;
    const float yields = ease(static_cast<float>(tick - kMeet) / 28.0f);
    const float wins = ease(static_cast<float>(tick - 472) / 54.0f);
    const float cx = std::lerp(std::lerp(std::lerp(from_x, to_x, 0.56f), std::lerp(from_x, to_x, 0.24f), yields),
                               to_x + 4.0f, wins) + 1.5f * std::sin(static_cast<float>(tick) * 0.9f);
    const float cy = std::lerp(goku.y + 17.0f, cell.y + 24.0f, 0.5f);
    const float cz = std::lerp(goku.z, cell.z, 0.5f);
    const auto wave = [&](Fight::Role role, int start, float dx, float dy) {
        if (tick < start || tick >= kWon) return;
        const auto& p = f.cast[role];
        f.lights.push_back({Fight::Wave, role, p.x + dx, p.y + dy, p.z, cx, cy, cz,
                            std::min(1.0f, static_cast<float>(tick - start) / 12.0f)});
    };
    wave(Fight::Cell, kFires, -15.0f, 26.0f);
    wave(Fight::Goku, 418, 11.0f, 17.0f);
    wave(Fight::Gohan, 428, 11.0f, 17.0f);
    if (tick >= kMeet) {
        f.lights.push_back({Fight::Clash, Fight::Cell, cx, cy, cz, 0, 0, 0,
                            static_cast<float>(tick - kMeet) / static_cast<float>(kWon + 30 - kMeet)});
    }
}

// ---------------------------------------------------------------------------
// Multi-loop orbiting camera: each loop zooms and orbits around a different
// battle, framing focal duels cleanly in the open flanks beside or sky above
// the title UI, and meets the exact same establishing seam at 0 / kTitleLength.
// ---------------------------------------------------------------------------
struct CamKey {
    int tick;
    int focus_a;  // -1 = world point (fx, fy, fz); >=0 = Fight::Role
    int focus_b;  // -1 = single focus; >=0 = midpoint of focus_a and focus_b
    float fx, fy, fz;
    float yaw, pitch, dist;
    float want_sx, want_sy;  // screen px where the focus projects (open left/right/sky windows)
};

constexpr float kSeamPitch = 0.27f, kSeamDist = 355.0f, kSeamScreenY = 108.0f;

// Loop 0: Piccolo's front-left turban removal close-up -> sky dogfight -> 3D Special Beam Cannon.
constexpr CamKey kCamLoop0[]{
    {0, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
    {74, Fight::Piccolo, -1, 0, 16, 0, -0.30f, 0.16f, 206, 44, 112},
    {138, Fight::Piccolo, -1, 0, 17, 0, 0.24f, 0.14f, 192, 46, 110},
    {205, Fight::Piccolo, Fight::Seventeen, 0, 16, 0, 0.68f, 0.22f, 248, 52, 92},
    {275, Fight::Piccolo, Fight::Seventeen, 0, 16, 0, 0.30f, 0.24f, 286, 120, 82},
    {360, Fight::Piccolo, Fight::Seventeen, 0, 18, 0, -0.44f, 0.15f, 270, 120, 82},
    {460, -1, -1, 0, 16, 0, 0.42f, 0.34f, 340, 120, 106},
    {595, -1, -1, 0, 22, 0, 0.56f, 0.20f, 348, 120, 106},
    {720, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
};

// Loop 1: Vegeta vs Android 18 (Big Bang -> sky chase & aerial boxing) + Trunks's diving raids.
constexpr CamKey kCamLoop1[]{
    {0, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
    {68, Fight::Vegeta, -1, 0, 15, 0, -0.62f, 0.22f, 224, 46, 108},
    {138, Fight::Vegeta, -1, 0, 16, 0, -0.18f, 0.18f, 218, 48, 108},
    {220, Fight::Vegeta, Fight::Eighteen, 0, 16, 0, -0.88f, 0.20f, 246, 192, 92},
    {310, Fight::Vegeta, Fight::Eighteen, 0, 16, 0, -0.35f, 0.16f, 256, 52, 88},
    {400, Fight::Trunks, -1, 0, 15, 0, 0.58f, 0.28f, 262, 192, 94},
    {515, Fight::Vegeta, Fight::Eighteen, 0, 14, 0, 0.72f, 0.22f, 255, 50, 108},
    {615, -1, -1, 0, 20, 0, 0.32f, 0.32f, 342, 120, 106},
    {720, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
};

// Loop 2: Goku & SSJ2 Gohan vs Perfect Cell (warp ambush -> 3-way sky brawl -> Father-Son Kamehameha).
constexpr CamKey kCamLoop2[]{
    {0, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
    {64, Fight::Goku, Fight::Cell, 0, 16, 0, -0.46f, 0.18f, 236, 192, 108},
    {150, Fight::Goku, Fight::Cell, 0, 16, 0, 0.28f, 0.14f, 262, 188, 86},
    {232, Fight::Goku, Fight::Cell, 0, 17, 0, 0.96f, 0.21f, 236, 50, 90},
    {365, Fight::Goku, Fight::Gohan, 0, 16, 0, 0.36f, 0.16f, 214, 48, 102},
    {455, Fight::Goku, Fight::Cell, 0, 20, 0, -0.48f, 0.20f, 286, 120, 82},
    {532, Fight::Goku, Fight::Cell, 0, 20, 0, 0.34f, 0.16f, 272, 120, 84},
    {628, -1, -1, 0, 22, 0, 0.42f, 0.35f, 344, 120, 106},
    {720, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
};

// Loop 3: Full 360-degree grand cinematic orbit around the floating arena -> unobstructed close-up
// on Piccolo landing & putting his weighted cape and turban back on.
constexpr CamKey kCamLoop3[]{
    {0, -1, -1, 0, 14, 0, 0.00f, kSeamPitch, kSeamDist, 120, kSeamScreenY},
    {135, -1, -1, 0, 20, 0, 0.50f * kPi, 0.20f, 322, 120, 104},
    {280, -1, -1, 0, 22, 0, 1.00f * kPi, 0.36f, 330, 120, 104},
    {435, -1, -1, 0, 20, 0, 1.50f * kPi, 0.20f, 316, 120, 104},
    {565, -1, -1, 0, 18, 0, 1.86f * kPi, 0.24f, 294, 96, 106},
    {632, Fight::Piccolo, -1, 0, 16, 0, 1.93f * kPi, 0.16f, 204, 46, 112},
    {674, Fight::Piccolo, -1, 0, 16, 0, 2.07f * kPi, 0.16f, 206, 46, 112},
    {720, -1, -1, 0, 14, 0, kTwoPi, kSeamPitch, kSeamDist, 120, kSeamScreenY},
};

constexpr std::span<const CamKey> kCamLoops[]{kCamLoop0, kCamLoop1, kCamLoop2, kCamLoop3};
static_assert(std::size(kCamLoops) == kTitleLoops);

// Low-pass filtered fighter position so camera tracking glides smoothly across sudden knockbacks
// and Instant Transmission warps (Gone still carries the interpolated path between warp points).
void smooth_role_pos(int role, int tick, float* x, float* y, float* z) {
    constexpr int kHalf = 12;
    float sx = 0.0f, sy = 0.0f, sz = 0.0f, wsum = 0.0f;
    for (int d = -kHalf; d <= kHalf; ++d) {
        const Place p = on_his_way(static_cast<std::size_t>(role), (tick + d + kTitleLength) % kTitleLength);
        const float w = 1.0f - std::abs(static_cast<float>(d)) / static_cast<float>(kHalf + 1);
        sx += p.x * w;
        sy += p.y * w;
        sz += p.z * w;
        wsum += w;
    }
    *x = sx / wsum;
    *y = sy / wsum;
    *z = sz / wsum;
}

void eval_focus(const CamKey& k, int tick, float* x, float* y, float* z) {
    if (k.focus_a < 0) {
        *x = k.fx;
        *y = k.fy;
        *z = k.fz;
        return;
    }
    smooth_role_pos(k.focus_a, tick, x, y, z);
    if (k.focus_b >= 0) {
        float bx = 0, by = 0, bz = 0;
        smooth_role_pos(k.focus_b, tick, &bx, &by, &bz);
        *x = 0.5f * (*x + bx);
        *y = 0.5f * (*y + by);
        *z = 0.5f * (*z + bz);
    }
    *x += k.fx;
    *y += k.fy;
    *z += k.fz;
}

}  // namespace

TitleFight::Camera title_camera(unsigned tick) {
    const unsigned cycle = tick % static_cast<unsigned>(kTitleLength * kTitleLoops);
    const unsigned loop = cycle / static_cast<unsigned>(kTitleLength);
    const int t = static_cast<int>(cycle % static_cast<unsigned>(kTitleLength));
    const auto keys = kCamLoops[loop];
    const auto it = std::ranges::upper_bound(keys, t, {}, &CamKey::tick);
    const CamKey& a = it[-1];
    const CamKey& b = it < keys.end() ? *it : a;
    const float u = b.tick > a.tick ? smoother(static_cast<float>(t - a.tick) / static_cast<float>(b.tick - a.tick)) : 0.0f;

    float ax = 0, ay = 0, az = 0, bx = 0, by = 0, bz = 0;
    eval_focus(a, t, &ax, &ay, &az);
    eval_focus(b, t, &bx, &by, &bz);
    const float fx = std::lerp(ax, bx, u);
    const float fy = std::lerp(ay, by, u);
    const float fz = std::lerp(az, bz, u);
    const float yaw = std::lerp(a.yaw, b.yaw, u);
    const float pitch = std::lerp(a.pitch, b.pitch, u);
    const float dist = std::lerp(a.dist, b.dist, u);
    const float want_sx = std::lerp(a.want_sx, b.want_sx, u);
    const float want_sy = std::lerp(a.want_sy, b.want_sy, u);

    // Offset look-at target along camera right/up so the focused fight sits cleanly in the open
    // left/right/sky framing windows beside the title logo and START/OPTIONS card.
    const float inv_scale = dist / kFocal;
    const float shift_r = (120.0f - want_sx) * inv_scale;
    const float shift_u = (want_sy - kSeamScreenY) * inv_scale;
    const float sy = std::sin(yaw), cy = std::cos(yaw);
    const float sp = std::sin(pitch), cp = std::cos(pitch);
    const float rx = cy, rz = -sy;
    const float ux = -sp * sy, uy = cp, uz = -sp * cy;

    return {fx + rx * shift_r + ux * shift_u,
            fy + uy * shift_u,
            fz + rz * shift_r + uz * shift_u,
            yaw, pitch, dist, kSeamScreenY};
}

TitleFight title_fight(unsigned tick) {
    const int t = static_cast<int>(tick % static_cast<unsigned>(kTitleLength));
    Fight f;
    for (std::size_t i = 0; i < f.cast.size(); ++i) f.cast[i] = sample(i, t);
    impacts(f, t);
    attacks(f, t);
    f.camera = title_camera(tick);
    return f;
}

std::vector<std::string> title_clips() {
    std::vector<std::string> files;
    for (int tick = 0; tick < kTitleLength; ++tick) {
        for (std::size_t i = 0; i < Fight::Count; ++i) {
            std::string clip = sample(i, tick).clip;
            if (!clip.empty() && std::ranges::find(files, clip) == files.end()) files.push_back(std::move(clip));
        }
    }
    return files;
}

}  // namespace log2v
