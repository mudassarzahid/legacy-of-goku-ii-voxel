// The map he is about to enter, built before he does.
//
// The cartridge names the exits of every map and where each leads, so the map behind the one he
// walks up to can be read and built by a worker, just as update_terrain() would build it. Where
// he gets to a map otherwise (a flight pad, a story), the game's work RAM names it as soon as it
// loads: about 30 black frames before it shows it, measured on 180 crossings of recorded play.
//
// It is shown only if its terrain_content() is what the game then shows: of 177 maps entered in
// recorded play, all of equal content came out equal to the last vertex. The others differ in cells
// of the walk map that the game opens as it puts its actors there. Those are the same whenever he
// comes the same way, so they are remembered.
#include "render/Renderer.h"

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <utility>

#include "core/Env.h"
#include "core/Hash.h"
#include "core/Parallel.h"
#include "render/PropMesh.h"
#include "render/RendererCommon.h"
#include "core/StageClock.h"
#include "render/TerrainBuild.h"

namespace log2v {

struct Renderer::Foresight {
    enum class Stage : std::uint8_t { Reading, Building, Ready };

    RomMapRequest request;
    std::optional<WalkMap> walk;                    // as he found it when he last came this way, or any
    std::array<std::uint64_t, 2> kept_walks{};      // of those on disk
    std::unordered_set<std::uint32_t> rooms;
    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> known_props;
    BuildCache cache;
    int centre_x = 0, centre_y = 0;  // world tile the view centres on when he gets there
    std::unique_ptr<FieldAreaIndex> index;

    // By the stage reached: the map as read, then all that is built of it.
    std::shared_ptr<const CartridgeTiles> tiles;
    std::vector<NeighborLink> links;
    WorldMap world;
    TerrainInputs in;
    HeightModel heights;
    TreeRecorder trees{{}};
    TerrainOutputs out;
    PreparedProps props;
    std::unordered_map<std::uint64_t, CliffBuildOutput> cliffs;

    std::atomic<bool> done{false};
    std::thread thread;

    ~Foresight() {
        give_up();
        if (thread.joinable()) thread.join();
    }
    std::uint32_t map() const { return request.area.fmap_addr; }
    bool wait_for(Stage stage) {
        std::unique_lock lock(mutex_);
        reached_.wait(lock, [&] { return stage_ >= stage || failed_; });
        return !failed_;
    }
    bool at(Stage stage) {
        const std::lock_guard lock(mutex_);
        return stage_ >= stage && !failed_;
    }
    // The cliffs further off are still being built: what there is of them, and no more.
    std::unordered_map<std::uint64_t, CliffBuildOutput> take_cliffs() {
        const std::lock_guard lock(mutex_);
        given_up_ = true;
        return std::move(cliffs);
    }
    void give_up() {
        const std::lock_guard lock(mutex_);
        given_up_ = true;
    }
    void start(std::size_t with_threads) {
        threads_ = with_threads;
        thread = std::thread([this] { run(); });
    }

private:
    void run() {
        const bool read = read_map();
        if (read) {
            reach(Stage::Building);
            build();
        } else {
            const std::lock_guard lock(mutex_);
            failed_ = true;
            reached_.notify_all();
        }
        done.store(true, std::memory_order_release);
    }

    bool read_map() {
        for (const std::uint64_t key : kept_walks) {
            std::vector<std::byte> kept;
            if (walk || !cache.read(key, kWalkBytes, &kept) || kept.size() != kWalkBytes) continue;
            std::memcpy(walk.emplace().data(), kept.data(), kWalkBytes);
        }
        request.view.walk = walk ? &*walk : nullptr;
        if (!read_rom_map(request, *index, &world, &in, nullptr) || !whole_map_window(world, centre_x, centre_y, &in)) return false;
        auto own = std::make_shared<CartridgeTiles>();
        own->palette = request.palette;
        own->pack = request.pack_revision;
        own->pixels = in.sig_pixels;
        own->sigs = in.tile_sigs;
        own->roles = in.tile_roles;
        own->animated = in.animated;
        tiles = std::move(own);
        links = index->neighbors(request.area, request.view.came_from);
        in.stitched_rects = seam_boxes(links, world, *index, rooms, !in.overlook && in.plans && in.plans->has(world.rom_map()));
        out.content = terrain_content(world, in);
        return true;
    }
    void build() {
        compute_terrain(world, heights, in, &trees, &out);
        props = bake_props(out, cache, std::move(known_props), threads_);
        // What is taken over goes on changing hands: the last chunks are built of a copy.
        const std::shared_ptr<const CliffField> field = out.cliff_field;
        const std::vector<CliffKit> kits = out.cliff_kits;
        std::vector<CliffPending> chunks = cliff_regions(*field, in.pack_revision, in.lod_x, in.lod_y + (field->z0 - in.ry));
        std::sort(chunks.begin(), chunks.end(), [](const CliffPending& a, const CliffPending& b) { return a.distance < b.distance; });
        const auto near = static_cast<std::size_t>(std::count_if(chunks.begin(), chunks.end(), [](const CliffPending& p) {
            return p.distance <= kCliffNearTiles + kTerrainSnap;
        }));
        const auto mesh = [&](const CliffPending& p) {
            {
                const std::lock_guard lock(mutex_);
                if (given_up_) return;
            }
            CliffBuildOutput chunk;
            build_cliff_chunk(*field, kits, in.pack_revision, p.region, &chunk);
            const std::lock_guard lock(mutex_);
            if (!given_up_) cliffs.emplace(p.hash, std::move(chunk));
        };
        parallel_for(near, threads_, [&](std::size_t i) { mesh(chunks[i]); });
        reach(Stage::Ready);
        for (std::size_t i = near; i < chunks.size(); ++i) mesh(chunks[i]);
    }
    void reach(Stage stage) {
        const std::lock_guard lock(mutex_);
        stage_ = stage;
        reached_.notify_all();
    }

    std::size_t threads_ = 1;
    std::mutex mutex_;
    std::condition_variable reached_;
    Stage stage_ = Stage::Reading;
    bool failed_ = false, given_up_ = false;
};

void Renderer::ForesightDeleter::operator()(Foresight* f) const { delete f; }

void Renderer::forget_foresight() {
    for (auto& f : foresights_) {
        f->give_up();
        retire(&f);
    }
    foresights_.clear();
}

bool Renderer::foreseeing() const {
    return std::any_of(foresights_.begin(), foresights_.end(), [](const auto& f) { return !f->done.load(std::memory_order_acquire); });
}

Renderer::Foresight* Renderer::foreseen(std::uint32_t map) const {
    const auto it = std::find_if(foresights_.begin(), foresights_.end(), [map](const auto& f) { return f->map() == map; });
    return it == foresights_.end() ? nullptr : it->get();
}

bool Renderer::foreseen_tiles(std::uint32_t map, const std::function<bool(const CartridgeTiles&)>& fit,
                              std::shared_ptr<const CartridgeTiles>* tiles, std::shared_ptr<const TileMaterials>* materials) const {
    Foresight* f = foreseen(map);
    if (!f || !f->wait_for(Foresight::Stage::Building) || !fit(*f->tiles)) return false;
    *tiles = f->tiles;
    *materials = f->in.materials;
    return true;
}

std::optional<Renderer::Ahead> Renderer::prepared_ahead() const {
    if (foresights_.empty() || !foresights_.back()->at(Foresight::Stage::Ready)) return std::nullopt;
    return Ahead{&foresights_.back()->world, &foresights_.back()->links};
}

const WorldMap* Renderer::map_ahead(const FieldMemory& memory) const {
    if (foresights_.empty() || !memory.found) return nullptr;
    const AreaSpec* on = area_index_.identify(memory);
    Foresight* f = on ? foreseen(on->fmap_addr) : nullptr;
    return f && f->wait_for(Foresight::Stage::Building) ? &f->world : nullptr;
}

std::vector<NeighborLink> Renderer::links_of(const AreaSpec& area, std::uint32_t came_from) const {
    if (Foresight* f = foreseen(area.fmap_addr); f && f->request.view.came_from == came_from && f->wait_for(Foresight::Stage::Building)) {
        return f->links;
    }
    return area_index_.neighbors(area, came_from);
}

// For the profile: the parts of terrain_content() in which a map came out otherwise than foreseen.
static std::string what_differs(const WorldMap& was, const TerrainInputs& a, const WorldMap& now, const TerrainInputs& b) {
    std::string out;
    const auto note = [&out](const char* what, bool differs) {
        if (differs) out += std::string(out.empty() ? "" : ", ") + what;
    };
    note("window", a.rx != b.rx || a.ry != b.ry || a.span != b.span);
    note("clouds or space", a.floating != b.floating || a.overlook != b.overlook || a.ground_beyond != b.ground_beyond ||
                                a.cfg.in_the_open != b.cfg.in_the_open || a.cfg.over_clouds != b.cfg.over_clouds);
    note("source", a.clip_filler != b.clip_filler || a.from_cartridge != b.from_cartridge || a.pack_revision != b.pack_revision ||
                       a.cfg.mesh_radius != b.cfg.mesh_radius || a.cfg.relief_radius != b.cfg.relief_radius);
    note("seams", a.stitched_rects != b.stitched_rects);
    note("pixels", !std::equal(a.sig_pixels.begin(), a.sig_pixels.end(), b.sig_pixels.begin(), b.sig_pixels.end()));
    note("animated tiles", a.animated != b.animated);
    note("walk map", was.live_walk() != now.live_walk());
    int cells = 0;
    for (int y = b.ry; y < b.ry + b.span; ++y) {
        for (int x = b.rx; x < b.rx + b.span; ++x) {
            const WorldCell *p = was.cell(x, y), *q = now.cell(x, y);
            cells += !p != !q || (p && (p->entry != q->entry || p->filler != q->filler));
        }
    }
    note((std::to_string(cells) + " cells").c_str(), cells > 0);
    return out.empty() ? "layers" : out;
}

// Takes the prepared terrain of the map now shown, if this is what it would be built as.
bool Renderer::enter_foreseen(const WorldMap& world, const TerrainInputs& in, std::uint64_t content) {
    if (!terrain_async_) return false;
    const auto at = std::find_if(foresights_.begin(), foresights_.end(), [&](const auto& f) { return f->map() == world.rom_map(); });
    if (at == foresights_.end()) return false;
    const std::unique_ptr<Foresight, ForesightDeleter>& f = *at;
    const bool same = f->wait_for(Foresight::Stage::Building) && f->out.content == content;
    if (env::profile()) {
        const std::string how = !same ? "foreseen otherwise: " + what_differs(f->world, f->in, world, in)
                                      : f->at(Foresight::Stage::Ready) ? "foreseen" : "foreseen, not ready";
        std::fprintf(stderr, "[profile] map %d/%d %s\n", f->request.area.region, f->request.area.sub, how.c_str());
    }
    if (same) {
        f->wait_for(Foresight::Stage::Ready);
        prepared_cliffs_ = f->take_cliffs();
        prepared_props_ = std::move(f->props);
        heights_ = std::move(f->heights);
        f->trees.replay(tree_models_, f->in.sig_pixels.data());
        // It has the place of what was to be built, with the detail where he was expected.
        TerrainInputs entered = in;
        entered.lod_x = f->in.lod_x;
        entered.lod_y = f->in.lod_y;
        f->out.clears_area = in.area;
        apply_terrain(entered, f->out);
    }
    f->give_up();
    retire(&*at);
    foresights_.erase(at);
    return same;
}

// The nearest exit he may take, and where the map behind it receives him.
const AreaSpec* Renderer::exit_ahead(const AreaSpec& on, const FieldMemory& memory, int* at_x, int* at_y) const {
    constexpr int kReach = 200;  // px: over a second at a run, for over a stitched seam he is there at once
    const int px = memory.walk_x + memory.player.x + memory.player.w / 2;
    const int py = memory.walk_y + memory.player.y + memory.player.h - 4;
    const AreaExit* nearest = nullptr;
    int best = kReach + 1;
    for (const AreaExit& e : on.exits) {
        const int away = std::max({e.x0 - px, px - e.x1, e.y0 - py, py - e.y1, 0});
        if (away >= best) continue;
        best = away;
        nearest = &e;
    }
    if (!nearest) return nullptr;
    *at_x = nearest->dest_x;
    *at_y = nearest->dest_y;
    return area_index_.find(nearest->dest_region, nearest->dest_sub, on.variant);
}

std::uint64_t Renderer::walk_key(std::uint32_t map, std::uint32_t came_from) {
    const std::array<std::uint64_t, 2> of{ground_tiles()->cache_key(), static_cast<std::uint64_t>(map) << 32 | came_from};
    return hash_bytes(of.data(), sizeof of, 0x57414C4B00000001ull);
}

void Renderer::remember_walk(const WorldMap& world) {
    if (!terrain_async_ || world.rom_map() == 0) return;
    for (const std::uint32_t from : {world.came_from(), 0u}) {
        const std::uint64_t key = walk_key(world.rom_map(), from);
        const auto [it, fresh] = entry_walks_.try_emplace(key, world.live_walk());
        if (!fresh && it->second == world.live_walk()) continue;
        it->second = world.live_walk();
        const auto* bytes = reinterpret_cast<const std::byte*>(it->second.data());
        build_cache_.write(key, {bytes, bytes + it->second.size()});
    }
}

void Renderer::foresee(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const RenderOptions& options) {
    if (!terrain_async_ || !options.voxel || !scene.memory.found) return;
    StageClock stages("foresight", 2.0);
    if (!options.stitch_maps || !plans_ || !terrain_valid_) return;
    const AreaSpec* on = area_index_.identify(scene.memory);
    if (!on) return;
    const std::uint32_t shown = world.rom_map();

    // The map the game loads is certain; an exit he walks up to only likely.
    const AreaSpec* next = nullptr;
    int x = 0, y = 0;
    const bool loading = on->fmap_addr != shown;
    if (loading) {
        next = on;
        x = scene.memory.walk_x + kScreenWidth / 2;
        y = scene.memory.walk_y + kScreenHeight / 2;
    } else if (scene.field && scene.memory.has_player) {
        next = exit_ahead(*on, scene.memory, &x, &y);
    }
    if (!next || next->fmap_addr == shown) return;
    if (const Foresight* f = foreseen(next->fmap_addr); f && f->request.view.came_from == shown) return;
    if (foreseeing() && !loading) return;
    const auto drop = [this](std::size_t i) {
        foresights_[i]->give_up();
        retire(&foresights_[i]);
        foresights_.erase(foresights_.begin() + static_cast<std::ptrdiff_t>(i));
    };
    for (std::size_t i = foresights_.size(); i-- > 0;) {  // come to from elsewhere, it is stitched otherwise
        if (foresights_[i]->map() == next->fmap_addr) drop(i);
    }
    while (foresights_.size() >= kForesights) drop(0);

    if (begin_foresight(*next, shown, x, y, nullptr, snapshot, options)) foresights_.back()->start(3);  // he plays on
    stages.mark("start");
}

void Renderer::foresee_resumed(const FrameSnapshot& snapshot, const Scene& scene, const RenderOptions& options) {
    if (!terrain_async_ || !options.voxel || !scene.memory.found) return;
    neighbor_pack_rev_ = assets_ ? assets_->revision() : 0;  // nothing older to forget
    call_cast(scene.memory);
    const AreaSpec* on = area_index_.identify(scene.memory);
    WalkMap walk;
    if (!on || !options.stitch_maps || !plans_ || !area_index_.decode_walk_map(*on, &walk)) return;
    for (std::size_t i = 0; i < walk.size(); ++i) walk[i] |= scene.memory.walk[i];  // as WorldMap::still_walk
    if (!begin_foresight(*on, 0, scene.memory.walk_x + kScreenWidth / 2, scene.memory.walk_y + kScreenHeight / 2, &walk, snapshot, options)) return;
    foresights_.back()->start(std::max(3u, std::thread::hardware_concurrency()));
}

// What it takes to build a map come to from `came_from`, where he will stand at (x, y), as the last
// of foresights_. Its walk map is `walk` where that is known already, else the one he found there last.
bool Renderer::begin_foresight(const AreaSpec& next, std::uint32_t came_from, int x, int y, const WalkMap* walk,
                               const FrameSnapshot& snapshot, const RenderOptions& options) {
    const ResolvedPalette& palette = palette_resolver_.resolve(snapshot);
    if (!palette.from_rom) return false;
    std::unique_ptr<Foresight, ForesightDeleter> f(new Foresight);
    const auto mask = observed_bg_mask_.find(next.fmap_addr);
    f->request = rom_request(next, palette.master.data(), options.terrain,
                             {.bg_mask = mask == observed_bg_mask_.end() ? std::uint8_t{0xFF} : mask->second, .whole_layers = true, .came_from = came_from});
    f->request.overlook = overlook_from(next, links_of(next, came_from), palette.master.data()) != 0;
    if (walk) f->walk = *walk;
    f->kept_walks = {walk_key(next.fmap_addr, came_from), walk_key(next.fmap_addr, 0)};
    for (const std::uint64_t key : f->kept_walks) {
        if (const auto kept = entry_walks_.find(key); !f->walk && kept != entry_walks_.end()) f->walk = kept->second;
    }
    f->rooms = rooms_;
    f->known_props = uploaded_props();
    f->cache = build_cache_;
    const auto centre = [](int at, int screen, int map) { return std::clamp(at, screen / 2, std::max(screen / 2, map - screen / 2)); };
    f->centre_x = centre(x, kScreenWidth, next.map_w) / 8;
    f->centre_y = centre(y, kScreenHeight, next.map_h) / 8;
    f->index = take_index();
    foresights_.push_back(std::move(f));
    return true;
}

}  // namespace log2v
