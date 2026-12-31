// Trees as voxel models.
//
// A tree the height model found (TreeProp: a trunk the walker cannot pass
// under a crown he goes behind) is rebuilt from its own picture as a solid of
// 1 px voxels that is round from every side: a trunk of the art's width per
// row, and a crown that is a clump of leaf balls (a canopy) or a tiered cone
// (a crown widest in its lowest third: a pine), as wide as the art.
//
// Colours are the art's. Every voxel face the default camera (yaw 0, pitch
// 45) sees through a pixel of the tree's picture shows that pixel, so the
// front is the picture where the model covers it. The rest (the sides, the
// back, what the 3D crown covers beyond the art) takes the colours of its
// part of the picture (crown or trunk), picked by how it faces the sun, its
// hollows, and leaf-sized noise: the art's own palette in the art's own light.
#pragma once

#include <atomic>
#include <cstdint>
#include <memory>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "core/Math.h"
#include "render/Mesh.h"

namespace log2v {

// Towards the sun (world axes: x east, y up, z south). The art is lit from
// the upper left: the crowns' highlights are on their north-west, their dark
// side and the shadows drawn on the ground south-east of them (a pine
// has a green west half, a dark east half, dark grass east of it). 63
// degrees up: a tree's shadow is about half as long as it is tall.
inline Vec3 sun_direction() { return normalize(Vec3{-0.45f, 1.0f, -0.25f}); }

// One pixel of a tree's picture: texel (tex_x, tex_y) of the picture, drawn
// by tilemap entry `entry` (0: nothing there).
struct TreePixel {
    std::uint16_t entry = 0;
    std::uint16_t tex_x = 0, tex_y = 0;
    bool stem = false;  // in a cell of the trunk (ArtCell::tree_stem)
};

// A tree's picture and where it stands. Picture row y is drawn on the plane
// z = foot_z (world px) at height floor_y + (h - y): row h is the foot.
struct TreePicture {
    int w = 0, h = 0;
    std::vector<TreePixel> px;  // w * h, row-major
    float x0 = 0.0f;            // world px of column 0
    float floor_y = 0.0f;       // world px: the ground at its foot
    float foot_z = 0.0f;        // world px: the plane of the trunk's foot
    float fade = 1.0f;          // frontier fade (TileVertex::fade)
};

// The model, in world px. `tile_rgba`: kBgTiles x 64 RGBA texels.
void build_tree_model(const TreePicture& picture, const std::uint8_t* tile_rgba,
                      std::vector<TileVertex>* out);

// A tree model's key: a hash of everything its picture is made of (the
// tree's cells, their tiles' pixels, where it stands). The caller makes it
// from the inputs, so a tree already modelled costs no picture (building and
// hashing every tree's picture took 2-4 ms of each terrain build).
struct TreeKey {
    std::uint64_t h = 1469598103934665603ull;  // FNV-1a
    void bytes(const void* data, std::size_t n) {
        const auto* b = static_cast<const std::uint8_t*>(data);
        for (std::size_t i = 0; i < n; ++i) {
            h ^= b[i];
            h *= 1099511628211ull;
        }
    }
    template <class T>
    void add(const T& v) { bytes(&v, sizeof v); }
};

// What a terrain build asks of the tree models: TreeModels itself, or a
// TreeRecorder when the build runs off the render thread.
class TreeSink {
public:
    virtual ~TreeSink() = default;
    virtual void begin() = 0;
    // Shows the model of `key` with `fade`; false if there is none (add it).
    virtual bool use(std::uint64_t key, float fade) = 0;
    virtual void add(std::uint64_t key, const TreePicture& picture, const std::uint8_t* tile_rgba) = 0;
    virtual void end() = 0;
};

// Built models, kept across terrain builds: the terrain is rebuilt every few
// frames while the map scrolls, and a model takes a few milliseconds. Each
// model is its own vertex list, built opaque (fade 1): the frontier fade is
// given per draw, so a model's vertices never change once built and the
// renderer uploads each once: joined into one list, a forest's 0.9 M
// vertices took 4-10 ms on every rebuild.
class TreeModels final : public TreeSink {
public:
    // A model shown, with its frontier fade (not part of the model: the fade
    // moves with the explored map, the tree does not).
    struct Use {
        std::uint64_t key = 0;
        float fade = 1.0f;
        bool operator==(const Use& o) const { return key == o.key && fade == o.fade; }
    };

    TreeModels() = default;
    ~TreeModels() override;  // waits for the builds in flight
    TreeModels(const TreeModels&) = delete;
    TreeModels& operator=(const TreeModels&) = delete;

    // Async: end() returns at once and the models come in collect(), a few
    // frames on (a model takes 10-20 ms, an area's trees 50-110 ms on
    // entering it: built on the render thread, each new tree cost the
    // frame that brought it). Off, end() waits: captures show every tree.
    void set_async(bool async) { async_ = async; }
    bool async() const { return async_; }

    void begin() override;
    // Shows the model of `key` with `fade`; false if there is none (add it).
    bool use(std::uint64_t key, float fade) override;
    // A new model for `key`, from its picture: built from end() on, shown
    // once built.
    void add(std::uint64_t key, const TreePicture& picture, const std::uint8_t* tile_rgba) override;
    void end() override;
    // Takes in the models built since; true when any came (upload them).
    // wait: until every build in flight is done.
    bool collect(bool wait);

    // The models added since begin().
    const std::vector<Use>& used() const { return used_; }
    // A kept model's vertices, world px (null: evicted, never added, or
    // still being built).
    const std::vector<TileVertex>* model(std::uint64_t key) const;
    // Kept (false: evicted or never added), built or not.
    bool kept(std::uint64_t key) const { return models_.count(key) != 0; }
    std::unordered_set<std::uint64_t> kept_keys() const;
    // Vertices of the built models in used().
    std::size_t used_vertices() const { return used_vertices_; }
    // World px box round the built models in used() (false: none).
    bool bounds(Vec3* lo, Vec3* hi) const;

private:
    struct Model {
        std::vector<TileVertex> vertices;
        Vec3 lo, hi;
        std::uint64_t last_used = 0;
        bool built = false;
    };
    struct Pending {
        std::uint64_t key = 0;
        TreePicture picture;
    };
    // A batch end() started: its own pictures, results and copy of the tile
    // pixels (the tile array changes under it while it builds).
    struct Job {
        std::vector<Pending> pending;
        std::vector<Model> built;
        std::vector<std::uint8_t> tiles;
        std::thread thread;
        std::atomic<bool> done{false};
    };
    static void build(Job* job);
    void measure_used();

    std::unordered_map<std::uint64_t, Model> models_;
    std::vector<Pending> pending_;  // added, started in end()
    const std::uint8_t* pending_tiles_ = nullptr;
    std::vector<std::unique_ptr<Job>> jobs_;
    bool async_ = false;
    std::vector<Use> used_;
    std::size_t used_vertices_ = 0;
    std::uint64_t build_ = 0;
    bool any_ = false;
    Vec3 lo_, hi_;
};

// A terrain build's tree calls, taken on a worker against the models kept
// when it started and played into TreeModels on the render thread. use()
// and add() never change the terrain mesh, so the replay shows the same trees.
class TreeRecorder final : public TreeSink {
public:
    explicit TreeRecorder(std::unordered_set<std::uint64_t> kept) : kept_(std::move(kept)) {}
    void begin() override { calls_.clear(); }
    bool use(std::uint64_t key, float fade) override;
    void add(std::uint64_t key, const TreePicture& picture, const std::uint8_t* tile_rgba) override;
    void end() override {}
    // `tile_rgba`: the pixels the recorded pictures were read from.
    void replay(TreeModels& models, const std::uint8_t* tile_rgba) const;

private:
    struct Call {
        std::uint64_t key = 0;
        float fade = 1.0f;
        bool added = false;
        TreePicture picture;
    };
    std::unordered_set<std::uint64_t> kept_;
    std::vector<Call> calls_;
};

}  // namespace log2v
