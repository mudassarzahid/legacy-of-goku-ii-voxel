// Asset pack: per-graphic rules and replacement assets, keyed by content
// signature (see Signature.h), read from `<dir>/pack.ini`.
//
//   # how a BG tile reads to the height model
//   tile   <signature> role=ground|wall|void|auto
//   # a baked 2D shadow tile drawn as its sunlit twin (same art, darker palette)
//   tile   <signature> lit=<signature>
//   # replace a sprite frame with a voxel (.vox) model standing on the feet
//   sprite <signature> model=<path.vox> [facing=south|north|east|west|<deg>]
//                      [scale=<world px per voxel>] [offset=<x>,<y>,<z>]
//                      [ground=<surface height px for flat ground pads>] [solid=1]
//   # replace a ROM-identified character pose directly by (cid, anim, dir, frame)
//   actor <cid>:<anim>:<dir>:<frame> model=<path.vox> [facing=...] [scale=...] [offset=...]
//   # how the attack pictures of a folder of models glow, or a hero who changes (EnergyStyle.h)
//   energy <folder>[/<prefix>] shape=<name> [glow=<r>,<g>,<b>] [core=...] [coil=...] [size=<x>] [light=<px>]
//   aura   <hero> [glow=...] [core=...] [light=<px>]
//   # replace a world structure anchored at a BG tile signature with a .vox model
//   prop   <signature> model=<path.vox> clear=<x0>,<y0>,<x1>,<y1>
//                      [alt=<sig>[,<sig>...]] [light=1] [frames=<f0.vox>,<f1.vox>,...] [ticks=<N>]
//                      [confirm=<sig>@<dx>,<dy>] [facing=south|north|east|west|<deg>]
//                      [scale=<px per voxel>] [origin=<x>,<y>,<z>] [light_z=<px>]
//                      [jet=<tile_dx>,<tile_dy>,<height_px>,<reach_px>]
//                      [clear_floor=1|all] [clear_wall=<x0>,<y0>,<x1>,<y1>] [drop_blocked=1]
//                      [foundation=<x0>,<y0>,<x1>,<y1>] [solid=1]
//                      [paving=<x0>,<y0>,<x1>,<y1>,<sample_x>,<sample_y>]
//                      [screen=<x0>,<y0>,<x1>,<y1>,<x>,<y>,<z>[;...]]   # the map's own moving picture
//                      # (px from the anchor), its lower left corner so far from the model's foot
//                      [overlay=<bgs>,<x0>,<y0>,<x1>,<y1>,<x>,<y>,<z>]  # BGs, a digit each, without sprites
//                      [glow=<r>,<g>,<b>,<reach>,<up>[,<east>,<south>]]  # a lamp's light
//                      [replace_surface=1] [backdrop=room|clouds|ground]   # ground: it goes on past the map's edges
//                      [span=<x0>,<y0>,<x1>,<y1>] [windows=<idx|lo-hi>[,...]]
//                      [plain_cliffs=<x0>,<y0>,<x1>,<y1>] [blocked=1] [exclusive=1]
//                      [open_back=<rows>] [foot=<dx>,<dy>]
//                      [ground=<surface height px for flat ground pads>]
//   # clear the clipped end of a prop drawn by the adjoining map
//   prop   <signature> fragment=north|south|west|east confirm=<sig>@<dx>,<dy> clear=<x0>,<y0>,<x1>,<y1>[;...]
//   # replace detected trees containing any listed tile signature with .vox model(s)
//   tree   <sig>[,<sig>...] model=<path.vox>[,<path2.vox>...] [scale=<px per voxel>]
//                      [origin=<x>,<y>,<z>] [rotate=1|4] [min_size=<w>,<h>] [min_cells=<n>]
//                      [clear_ground=<sig>[,<sig>...]] [clear_radius=<tiles>]
//   # replace flat 2D repeating forest canopy walls with 3D .vox trees on woodland floor
//   forest <sig@dx,dy>[;<sig@dx,dy>...] model=<path.vox>[,<path2.vox>...] [foot_dy=<tiles>]
//                      [min_votes=<n>] [scale=<px per voxel>] [origin=<x>,<y>,<z>] [rotate=1|4]
//                      [tiles=<sig>[,<sig>...]] [clear_ground=<sig>[,<sig>...]] [clear_radius=<tiles>]
//                      [crown=<x0>,<y0>,<x1>,<y1>] [foot_walk=<rows>]
//   forest_tiles <sig>[,<sig>...]   # appends canopy tile signatures to the preceding forest entry
//   # replace flat 2D cliff faces matching listed tile signatures with sculpted 3D .vox cliff kits
//   cliff  wall=<path.vox>[,<path2.vox>...] [cap_grass=<path.vox>] [cap_sand=<path.vox>]
//          [cap_cave=<path.vox>] [cave=1]
//   cliff_tiles <sig>[,<sig>...]    # appends cliff face tile signatures to the preceding cliff entry
//   # the heights of a room's cells where its picture does not tell them, boxes of art tiles from
//   # the anchor: f<level> a floor, w<top>/<foot> a wall's face, l<top>/<foot> one that hangs over
//   # an opening, s<top>/<foot> stairs up north, c<level> a wall's coping where the picture draws
//   # the room's border, x0 border that is
//   # left out, x-<level> a hole in the floor with a model in it, in which he stands so far down
//   relief <signature> [confirm=<sig>@<dx>,<dy>] cells=<x0>,<y0>,<x1>,<y1>:<f|w|l|s|c|x><level>[/<foot>][;...]
//   # read another file of entries (missing: skipped, picked up once it exists)
//   include <path.ini>
//
// Paths are relative to the file they appear in; pack.ini, includes, and loaded
// models are hot-reloaded on disk edits. Sprite models load lazily on first use
// because generated packs list thousands of frames.
#pragma once

#include <bitset>
#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "assets/EnergyStyle.h"
#include "assets/Vox.h"
#include "voxel/HeightModel.h"

namespace log2v {

struct SpriteOverride {
    // Loaded lazily on first use from model_file:
    std::shared_ptr<const VoxModel> model;
    std::string model_file;
    std::string menu_file;  // inventory pose when the field model lies flat
    std::string energy_name;  // optional energy=<name> binding without a .vox model
    float facing_deg = 0.0f;  // 0: the model's front faces south (the art's viewer)
    float scale = 1.0f;       // world px per voxel
    float offset[3] = {0, 0, 0};
    // > 0: flat ground pad (e.g. Save Point): drawn with depth_bias=0 and no fake
    // walker blob shadow; walkers stepping inside its footprint lift onto this height.
    float ground_height = 0.0f;
    // A solid body (a boulder): the game's collision box is narrower than the
    // model, so walkers whose model would cut into its footprint are pushed out.
    bool solid = false;
    const EnergyStyle* energy = nullptr;  // of its model's folder, or of the hero's change
};

// One frame of a character of the ROM, as AssetPack::actor() finds it.
struct ActorFrame {
    std::uint8_t anim_idx = 0, dir = 0, frame_idx = 0;
    std::string file;
    std::shared_ptr<const VoxModel> model;  // null: not loaded yet
    float scale = 1.0f, facing_deg = 0.0f;
};

// A world structure (house, landmark) matched by an anchor BG tile signature
// (and an optional second tile at a relative tile offset so it cannot match
// elsewhere). Its non-ground art in `clear` (one or more `;`-separated boxes)
// is hidden so the real ground shows underneath while the .vox model stands on
// that floor.
struct PropOverride {
    struct ClearBox {
        int x0 = 0, y0 = 0, x1 = 0, y1 = 0;  // inclusive tiles from anchor
    };
    std::uint64_t anchor = 0;
    std::vector<std::uint64_t> extra_anchors;
    std::uint64_t confirm = 0;
    int confirm_dx = 0, confirm_dy = 0;
    std::shared_ptr<const VoxModel> model;
    std::vector<std::shared_ptr<const VoxModel>> anim_frames;
    int anim_ticks = 10;
    bool match_light = false;  // match anchor on alpha-blended light layers; hide 2D light quad; draw unlit
    enum class Fragment { None, North, South, West, East };
    Fragment fragment = Fragment::None;  // clear only when the box meets this map edge
    int clear_x0 = 0, clear_y0 = 0, clear_x1 = 0, clear_y1 = 0;  // bounding box of clears
    std::vector<ClearBox> clears;
    bool has_foundation = false;
    ClearBox light_clear{0, 0, -1, -1};
    ClearBox foundation{};  // blocked ground that shares the level of the foot
    ClearBox paving{0, 0, -1, -1};
    int sample_x = 0, sample_y = 0;  // exposed 2x2 paving, relative to the foot
    struct Screen {
        int x0 = 0, y0 = 0, x1 = 0, y1 = 0;  // px from the foot tile's corner, the last ones not in it
        float x = 0, y = 0, z = 0;           // of its lower left corner from the model's foot
        int layers = 0;  // bits of the layers it shows; 0: the whole picture with sprites
    };
    std::vector<Screen> screens;  // render/PropScreens.h
    float facing_deg = 0.0f;
    float scale = 1.0f;
    float origin[3] = {0, 0, 0};  // world px from anchor tile's north-west corner (y above floor)
    // A lamp: it lights what stands round it, instead of the pool of light painted there.
    struct Glow {
        float r = 0, g = 0, b = 0;  // 0..1, how much it adds
        float reach = 0, up = 0;    // px, from so high over its foot; reach 0: none
        float east = 0, south = 0;  // px off its middle
    };
    Glow glow;
    bool has_light_z = false;
    float light_z = 0.0f;         // world px south of anchor north edge for vertical light plane
    // South-facing water jet: source art relative to the foot, outlet above the floor.
    int jet_dx = 0, jet_dy = 0;
    float jet_height = 0, jet_reach = 0;
    bool clear_floor = false;     // replace blocked/empty BG3 tiles inside clear with surrounding open floor
    bool clear_floor_all = false; // also replace open BG3 tiles inside clear (e.g. baked roots/shadows)
    // Cells inside `clear` the walk map blocks are air the model spans (beside
    // a bridge deck over a parallax valley): no terrain, not even ground art.
    bool replace_surface = false;  // the model supplies the entire floor, even on open cells
    bool drop_blocked = false;
    bool roof = false;             // over his head: drawn while the camera is below it
    int verge_x = -1, verge_z = -1;  // px from the anchor tile's corner: a fence line there parts two grounds; -1 none
    bool under = false;            // stands also where the picture covers its anchor: a fence behind a roof
    bool on_top = false;           // on the model whose top the picture shows at its foot: smoke of a chimney
    bool shaded = true;            // shadow=0: the art paints it bright where the floor above it takes the sun
    enum class Backdrop { Auto, Room, Clouds, Ground };
    Backdrop backdrop = Backdrop::Auto;
    bool solid = false;           // keep walker meshes clear of this rectangular footprint
    bool has_clear_wall = false;  // hide/replace standing room wall tiles behind a wall-backed prop
    int clear_wall_x0 = 0, clear_wall_y0 = 0, clear_wall_x1 = 0, clear_wall_y1 = 0;
    bool has_span = false;        // elevated bridge span: walkers stay on deck while terrain drops to lower water/valley
    int span_x0 = 0, span_y0 = 0, span_x1 = 0, span_y1 = 0;  // inclusive tiles from anchor
    // Cliffs in this box keep flat 2D face art with no sculpted kit or carved brow.
    bool has_plain_cliffs = false;
    int plain_x0 = 0, plain_y0 = 0, plain_x1 = 0, plain_y1 = 0;  // inclusive tiles from anchor
    bool has_windows = false;     // true when palette indices in window_colors glow at night
    std::bitset<256> window_colors;
    bool require_blocked = false; // foot cell must be walk-blocked (e.g. modular wall vs overhang)
    bool exclusive = false;       // skip if foot cell is already inside an earlier prop's clear box
    bool exclusive_anchor = false;  // exclusive=2: if the tile it is known by is, whatever stands before its foot
    int open_back = 0;            // > 0: cell (0, -open_back) from the foot must be walk-open (freestanding wall)
    // The prop is found at the anchor but stands at anchor + foot: clear, origin,
    // floor and the blocked/open_back/exclusive tests all read from that cell
    // (a wall slice recognised by its coping when trees hide its foot row).
    int foot_dx = 0, foot_dy = 0;
    float ground_height = 0.0f;  // > 0: a flat pad, on which walkers stand so high over the floor (kDeck)
};

// Replaces a detected TreeProp (HeightModel::trees()) when any claimed tile
// matches `match`. `clear_ground` tiles within `clear_radius` of the trunk are
// replaced with plain ground so 3D roots sit cleanly on grass.
struct TreeOverride {
    std::vector<std::uint64_t> match;
    std::vector<std::shared_ptr<const VoxModel>> models;
    std::vector<std::uint64_t> clear_ground;
    int clear_radius = 3;
    int min_w = 0, min_h = 0;     // minimum TreeProp bounding box in tiles (0: no limit)
    int min_cells = 0;            // minimum TreeProp claimed cells (0: no limit)
    float scale = 1.0f;
    float origin[3] = {0, 0, 0};  // world px from (trunk_x, floor_y, foot_z)
    bool rotate_variants = false; // deterministic 0/90/180/270 deg yaw per tree
};

// Replaces continuous 2D forest canopy walls with 3D .vox trees. Anchors vote
// for crown centres; crowns with >= `min_votes` stand at `foot_dy` (or below
// the first walk-blocked trunk run within `foot_walk` rows, choosing the best-
// fitting model height), hide `tiles`, and yield inside a stronger crown's box.
struct ForestOverride {
    struct Anchor {
        std::uint64_t sig = 0;
        int dx = 0, dy = 0;
    };
    std::vector<Anchor> anchors;
    std::vector<std::uint64_t> tiles;  // sorted unique canopy signatures to hide
    std::vector<std::shared_ptr<const VoxModel>> models;
    std::vector<std::uint64_t> clear_ground;
    int clear_radius = 3;
    int foot_dy = 7;
    int min_votes = 2;
    int foot_walk = 0;            // > 0: rows searched below the centre for the trunk's blocked foot
    int crown[4] = {0, 0, 0, 0};  // x0, y0, x1, y1 round the centre
    float scale = 1.0f;
    float origin[3] = {0, 0, 0};
    bool rotate_variants = false;
};

// Replaces flat 2D cliff faces (whose tiles match any listed signature) with a
// seamless greedy-meshed 3D voxel cliff assembled from modular .vox pieces.
struct CliffOverride {
    std::vector<std::shared_ptr<const VoxModel>> walls;
    std::shared_ptr<const VoxModel> cap_grass;
    std::shared_ptr<const VoxModel> cap_sand;
    std::shared_ptr<const VoxModel> cap_cave;
    bool cave = false;
    std::vector<std::uint64_t> tiles;  // sorted unique cliff face tile signatures
};

// The heights of a room (ReliefBox), its boxes from the tile it is known by.
struct ReliefOverride {
    std::uint64_t anchor = 0, confirm = 0;
    int confirm_dx = 0, confirm_dy = 0;
    std::vector<ReliefBox> boxes;
};

// Replaces a circular/elliptical 2D interior dome wall (matched by wall tile
// signatures) with a smooth curved 3D dome wall and rim fitted to the perimeter.
struct DomeOverride {
    std::vector<std::uint64_t> wall_tiles;  // sorted unique dome wall tile signatures
    std::uint8_t wall_rgb[3] = {123, 32, 230};
    std::uint8_t rim_rgb[3] = {230, 164, 65};
};

class AssetPack {
public:
    // Loads `<dir>/pack.ini` (missing file: an empty pack). Errors per line
    // go to `log` and do not stop the rest from loading.
    bool load(const std::string& dir, std::string* log);
    // Re-reads the pack if pack.ini, an include, or a watched model changed on disk.
    bool reload_if_changed(std::string* log);

    // Bumps on every (re)load: caches keyed on the pack check it.
    std::uint64_t terrain_key() const { return terrain_key_; }
    std::uint64_t revision() const { return revision_; }
    const std::string& dir() const { return dir_; }

    TileRole tile_role(std::uint64_t signature) const {
        const auto it = tile_roles_.find(signature);
        return it == tile_roles_.end() ? TileRole::Auto : it->second;
    }
    bool has_tile_rules() const { return !tile_roles_.empty(); }
    // The sunlit twin of a baked-shadow ground tile; 0 when none.
    std::uint64_t lit_twin(std::uint64_t signature) const {
        const auto it = lit_twins_.find(signature);
        return it == lit_twins_.end() ? 0 : it->second;
    }
    bool has_lit_twins() const { return !lit_twins_.empty(); }
    // The frame's replacement, its model loaded; null when none (or its
    // model does not load: logged once).
    const SpriteOverride* sprite(std::uint64_t signature) const;
    // Direct ROM CharacterDef replacement keyed by (char_id, anim_idx, dir, frame_idx).
    const SpriteOverride* actor(std::uint16_t char_id, std::uint8_t anim_idx,
                                std::uint8_t dir, std::uint8_t frame_idx) const;
    // All frames of a character, loading none.
    std::vector<ActorFrame> actor_frames(std::uint16_t char_id) const;
    const EnergyStyle* energy(const std::string& name) const;
    const std::string* menu_file(std::uint64_t signature) const {
        const auto it = sprites_.find(signature);
        if (it == sprites_.end() || it->second.model_file.empty()) return nullptr;
        return it->second.menu_file.empty() ? &it->second.model_file : &it->second.menu_file;
    }
    // A model that was read already; null when it was not.
    std::shared_ptr<const VoxModel> lent_model(const std::string& file) const {
        const auto it = lazy_models_.find(file);
        return it == lazy_models_.end() ? nullptr : it->second;
    }
    // A model by its file, read when it was not yet; null when there is none.
    std::shared_ptr<const VoxModel> model(const std::string& file) const;
    // Takes in the model a worker read from `file`; returns the pack's own where it has one.
    std::shared_ptr<const VoxModel> lend_model(const std::string& file, std::shared_ptr<const VoxModel> model) const;
    const std::vector<PropOverride>& props() const { return props_; }
    const std::vector<std::size_t>* prop_rules(std::uint64_t sig) const {
        const auto it = prop_rules_.find(sig);
        return it == prop_rules_.end() ? nullptr : &it->second;
    }
    const std::vector<PropOverride>& pictures() const { return pictures_; }
    bool has_props() const { return !props_.empty(); }
    const std::vector<TreeOverride>& trees() const { return trees_; }
    bool has_trees() const { return !trees_.empty(); }
    const std::vector<ForestOverride>& forests() const { return forests_; }
    bool has_forests() const { return !forests_.empty(); }
    const std::vector<CliffOverride>& cliffs() const { return cliffs_; }
    bool has_cliffs() const { return !cliffs_.empty(); }
    const std::vector<ReliefOverride>& reliefs() const { return reliefs_; }
    const std::vector<DomeOverride>& domes() const { return domes_; }
    bool has_domes() const { return !domes_.empty(); }

private:
    friend class PackParser;
    void parse(const std::string& path, std::string* log);  // PackParser.cpp
    const EnergyStyle* energy_of(const std::string& model_file) const;
    const SpriteOverride* ensure_sprite_loaded(SpriteOverride* entry) const;

    std::string dir_;
    long long mtime_ = -1;
    // Files whose change reloads the pack; lazily loaded models join it.
    mutable std::vector<std::pair<std::string, long long>> watched_;
    std::size_t next_watched_ = 0;
    mutable std::unordered_map<std::string, std::shared_ptr<const VoxModel>> lazy_models_;
    // Shared by the entries of one load (props and trees load eagerly).
    std::unordered_map<std::string, std::shared_ptr<const VoxModel>> models_;
    std::uint64_t revision_ = 0;
    std::uint64_t terrain_key_ = 0;
    std::unordered_map<std::uint64_t, TileRole> tile_roles_;
    std::unordered_map<std::uint64_t, std::uint64_t> lit_twins_;
    mutable std::unordered_map<std::uint64_t, SpriteOverride> sprites_;
    mutable std::unordered_map<std::uint64_t, SpriteOverride> actors_;
    std::map<std::string, EnergyStyle> energies_;  // by folder, or by hero
    std::vector<PropOverride> props_, pictures_;
    std::unordered_map<std::uint64_t, std::vector<std::size_t>> prop_rules_;
    std::vector<TreeOverride> trees_;
    std::vector<ForestOverride> forests_;
    std::vector<CliffOverride> cliffs_;
    std::vector<DomeOverride> domes_;
    std::vector<ReliefOverride> reliefs_;
};

}  // namespace log2v
