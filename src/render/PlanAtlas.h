// The terrain plans of all outdoor maps of the cartridge, those that are stitched together
// decoded as one land (voxel/PlanLand.h).
//
// The cartridge does not change, so every land is read and decoded once: ahead of time by
// threads of its own, or when a map of it is asked for. Whoever waits for a land works on it.
#pragma once

#include <array>
#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <vector>

#include "gba/FieldAreas.h"
#include "voxel/PlanLand.h"

namespace log2v {

class PlanAtlas {
public:
    // Reads a map's cells from the cartridge. False: it stands on no plan (a room).
    // Called on several threads at once, each with an index of its own.
    using Read = std::function<bool(const AreaSpec& area, FieldAreaIndex& index, PlanMap* map)>;

    PlanAtlas(const FieldAreaIndex& index, Read read, BuildCache cache);
    ~PlanAtlas();
    PlanAtlas(const PlanAtlas&) = delete;
    PlanAtlas& operator=(const PlanAtlas&) = delete;

    // Decodes every land ahead of time, the largest first: with all cores while there is
    // nothing to see yet, with a few of them after ease(). busy() until that is done.
    void warm_up();
    void ease() { eased_ = true; }
    // The land of this area comes before the largest: he is about to stand on it.
    void prefer(int region, int sub);
    bool busy() const { return ahead_ && undone_ > 0; }

    // Whether a map stands on a plan.
    bool has(std::uint32_t fmap);

    // TerrainPlan::zero of a map on a plan, 0 of any other.
    int zero(std::uint32_t fmap);

    // Boxes (x0, y0, x1, y1) of the maps stitched beside `fmap`, in `fmap`'s walk tiles.
    std::vector<std::array<int, 4>> beside_boxes(std::uint32_t fmap) const;

    // Whether the land goes on at (x, y) of `fmap`, a place past its edge, on another map.
    bool goes_on_at(std::uint32_t fmap, int x, int y);

    // The plan of a window as the game shows it now, whose cell (0, 0) is (x0, y0) of
    // the map. Where a story has changed nothing there it is the cartridge's.
    TerrainPlan plan(std::uint32_t fmap, const PlanMap& window, int x0, int y0);

private:
    struct Map {
        const AreaSpec* area = nullptr;
        std::vector<LandMap::Beside> beside;  // by their place in `maps_`
        std::size_t land = 0;
        std::once_flag read;
        bool on_plan = false, decoded = false;
        PlanMap cells;
        TerrainPlan plan;
        std::vector<LandMap::Beside> around;  // LandPlan::around, by their place in `maps_`
    };
    enum class Step : std::uint8_t { Waits, Begun, Done };
    struct Land {
        std::vector<std::size_t> maps;
        std::size_t next = 0, unread = 0;      // the map to read next; how many are not read yet
        std::unique_ptr<LandDecoder> decoder;  // once all are
        std::vector<Step> sheets;
        std::size_t left = 0;  // sheets not done yet
        int waiting = 0;       // who asks for a map of it
        bool done = false;
    };

    void find_lands();
    void start_helpers();
    void help(bool always);
    bool work_on(Land* land, std::unique_lock<std::mutex>* lock);
    void begin(Land* land, std::unique_lock<std::mutex>* lock);
    void finish(Land* land, std::unique_lock<std::mutex>* lock);
    void keep(std::size_t map, const Land& land, LandPlan plan);
    const Map& read(std::size_t map);
    const Map& decoded(std::size_t map);

    const BuildCache cache_;
    Read read_;
    const FieldAreaIndex index_;
    std::vector<std::unique_ptr<Map>> maps_;
    std::vector<std::unique_ptr<Land>> lands_;  // the largest first
    Land* preferred_ = nullptr;
    std::unordered_map<std::uint32_t, std::size_t> by_fmap_;
    std::mutex readers_lock_;
    std::vector<std::unique_ptr<FieldAreaIndex>> readers_;  // not in use
    std::mutex lock_;                                       // of what is done and what is not, in `lands_`
    std::condition_variable changed_;
    std::vector<std::thread> helpers_;
    std::atomic<std::size_t> undone_{0};
    std::atomic<bool> ahead_{false}, eased_{false};
    bool stop_ = false;
};

}  // namespace log2v
