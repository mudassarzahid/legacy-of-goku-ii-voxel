#include "render/PlanAtlas.h"

#include <algorithm>
#include <utility>

namespace log2v {
namespace {

int cells(int px) { return px >= 0 ? px / 8 : -((7 - px) / 8); }

}  // namespace

PlanAtlas::PlanAtlas(const FieldAreaIndex& index, Read read, BuildCache cache)
    : cache_(std::move(cache)), read_(std::move(read)), index_(index) {
    for (const AreaSpec& area : index_.areas()) {
        by_fmap_.emplace(area.fmap_addr, maps_.size());
        maps_.push_back(std::make_unique<Map>());
        maps_.back()->area = &area;
    }
    for (const std::unique_ptr<Map>& map : maps_) {
        for (const NeighborLink& link : index_.neighbors(*map->area)) {
            const auto it = by_fmap_.find(link.neighbor_fmap);
            if (it != by_fmap_.end()) map->beside.push_back({it->second, cells(link.off_x_px), cells(link.off_y_px)});
        }
    }
    find_lands();
}

PlanAtlas::~PlanAtlas() {
    {
        const std::lock_guard<std::mutex> lock(lock_);
        stop_ = true;
    }
    changed_.notify_all();
    for (std::thread& t : helpers_) t.join();
}

// All that one is stitched to, or that is stitched to it, and so on.
void PlanAtlas::find_lands() {
    std::vector<std::vector<std::size_t>> joined(maps_.size());
    for (std::size_t m = 0; m < maps_.size(); ++m) {
        for (const LandMap::Beside& b : maps_[m]->beside) {
            joined[m].push_back(b.map);
            joined[b.map].push_back(m);
        }
    }
    std::vector<std::uint8_t> seen(maps_.size(), 0);
    for (std::size_t start = 0; start < maps_.size(); ++start) {
        if (seen[start] != 0) continue;
        auto land = std::make_unique<Land>();
        land->maps.push_back(start);
        seen[start] = 1;
        for (std::size_t head = 0; head < land->maps.size(); ++head) {
            for (const std::size_t next : joined[land->maps[head]]) {
                if (seen[next] != 0) continue;
                seen[next] = 1;
                land->maps.push_back(next);
            }
        }
        std::sort(land->maps.begin(), land->maps.end());
        land->unread = land->maps.size();
        lands_.push_back(std::move(land));
    }
    const auto size = [&](const Land& land) {
        int px = 0;
        for (const std::size_t m : land.maps) px += maps_[m]->area->map_w / 8 * (maps_[m]->area->map_h / 8);
        return px;
    };
    std::stable_sort(lands_.begin(), lands_.end(), [&](const auto& a, const auto& b) { return size(*a) > size(*b); });
    for (std::size_t l = 0; l < lands_.size(); ++l) {
        for (const std::size_t m : lands_[l]->maps) maps_[m]->land = l;
    }
    undone_ = lands_.size();
}

void PlanAtlas::warm_up() {
    const std::lock_guard<std::mutex> lock(lock_);
    ahead_ = true;
    start_helpers();
    changed_.notify_all();
}

void PlanAtlas::prefer(int region, int sub) {
    const std::lock_guard<std::mutex> lock(lock_);
    const auto map = std::find_if(maps_.begin(), maps_.end(), [&](const std::unique_ptr<Map>& m) { return m->area->region == region && m->area->sub == sub; });
    if (map != maps_.end()) preferred_ = lands_[(*map)->land].get();
}

void PlanAtlas::start_helpers() {
    if (!helpers_.empty()) return;
    const unsigned cores = std::thread::hardware_concurrency();
    const unsigned few = std::clamp(cores / 3, 1u, 3u), all = std::max(few, cores / 2 - std::min(1u, cores / 2));
    for (unsigned k = 0; k < all; ++k) helpers_.emplace_back([this, always = k < few] { help(always); });
}

// `always`: it goes on ahead of time while he plays.
void PlanAtlas::help(bool always) {
    std::unique_lock<std::mutex> lock(lock_);
    const auto find_work = [&](bool waited_for) {
        if (!waited_for && preferred_ && !preferred_->done && work_on(preferred_, &lock)) return true;
        return std::any_of(lands_.begin(), lands_.end(), [&](const std::unique_ptr<Land>& land) {
            return !land->done && (!waited_for || land->waiting > 0) && work_on(land.get(), &lock);
        });
    };
    while (!stop_) {
        if (find_work(true) || (ahead_ && (always || !eased_) && find_work(false))) continue;
        changed_.wait(lock);
    }
}

// Does the next thing there is to do for a land, the lock let go. False: there is nothing
// just now, others are at it.
bool PlanAtlas::work_on(Land* land, std::unique_lock<std::mutex>* lock) {
    if (stop_) return false;
    if (land->next < land->maps.size()) {
        const std::size_t map = land->maps[land->next++];
        lock->unlock();
        read(map);
        lock->lock();
        if (--land->unread == 0) begin(land, lock);
        return true;
    }
    for (std::size_t s = 0; s < land->sheets.size(); ++s) {
        if (land->sheets[s] != Step::Waits) continue;
        const std::vector<std::size_t>& needs = land->decoder->needs(s);
        if (!std::all_of(needs.begin(), needs.end(), [&](std::size_t n) { return land->sheets[n] == Step::Done; })) continue;
        land->sheets[s] = Step::Begun;
        lock->unlock();
        land->decoder->decode(s, cache_);
        lock->lock();
        land->sheets[s] = Step::Done;
        if (--land->left == 0) finish(land, lock);
        changed_.notify_all();
        return true;
    }
    return false;
}

void PlanAtlas::begin(Land* land, std::unique_lock<std::mutex>* lock) {
    lock->unlock();
    std::vector<LandMap> maps;
    for (const std::size_t m : land->maps) {
        maps.push_back({maps_[m]->on_plan ? &maps_[m]->cells : nullptr, maps_[m]->beside});
        for (LandMap::Beside& b : maps.back().beside) {
            b.map = static_cast<std::size_t>(std::lower_bound(land->maps.begin(), land->maps.end(), b.map) - land->maps.begin());
        }
    }
    auto decoder = std::make_unique<LandDecoder>(std::move(maps));
    lock->lock();
    land->decoder = std::move(decoder);
    land->left = land->decoder->sheets();
    land->sheets.assign(land->left, Step::Waits);
    if (land->left == 0) finish(land, lock);
    changed_.notify_all();
}

void PlanAtlas::finish(Land* land, std::unique_lock<std::mutex>* lock) {
    const std::unique_ptr<LandDecoder> decoder = std::move(land->decoder);  // no one asks it any more
    lock->unlock();
    std::vector<LandPlan> plans = decoder->take();
    lock->lock();
    for (std::size_t k = 0; k < plans.size(); ++k) keep(land->maps[k], *land, std::move(plans[k]));
    land->sheets.clear();
    land->done = true;
    --undone_;
}

// One that was given out before stays as it is: whoever asked may be reading it.
void PlanAtlas::keep(std::size_t at, const Land& land, LandPlan plan) {
    Map& map = *maps_[at];
    if (map.decoded) return;
    map.decoded = true;
    for (LandMap::Beside& b : plan.around) b.map = land.maps[b.map];
    map.plan = std::move(plan.plan);
    map.around = std::move(plan.around);
}

// Waits for what the map lies on and beside. The rest of its land goes on without him.
const PlanAtlas::Map& PlanAtlas::decoded(std::size_t at) {
    Land& land = *lands_[maps_[at]->land];
    const auto own = static_cast<std::size_t>(std::lower_bound(land.maps.begin(), land.maps.end(), at) - land.maps.begin());
    std::unique_lock<std::mutex> lock(lock_);
    const auto ready = [&] {
        if (!land.decoder) return false;
        const std::vector<std::size_t>& needs = land.decoder->needs_of(own);
        return std::all_of(needs.begin(), needs.end(), [&](std::size_t sheet) { return land.sheets[sheet] == Step::Done; });
    };
    ++land.waiting;
    while (!maps_[at]->decoded) {
        if (ready()) {
            keep(at, land, land.decoder->plan_of(own));
            break;
        }
        start_helpers();
        changed_.notify_all();
        if (!work_on(&land, &lock)) changed_.wait(lock);
    }
    --land.waiting;
    return *maps_[at];
}

const PlanAtlas::Map& PlanAtlas::read(std::size_t at) {
    Map& map = *maps_[at];
    std::call_once(map.read, [&] {
        std::unique_ptr<FieldAreaIndex> reader;
        {
            const std::lock_guard<std::mutex> lock(readers_lock_);
            if (!readers_.empty()) {
                reader = std::move(readers_.back());
                readers_.pop_back();
            }
        }
        if (!reader) reader = std::make_unique<FieldAreaIndex>(index_);
        const AreaSpec* area = reader->find(map.area->fmap_addr);
        map.on_plan = area && read_(*area, *reader, &map.cells);
        const std::lock_guard<std::mutex> lock(readers_lock_);
        readers_.push_back(std::move(reader));
    });
    return map;
}

bool PlanAtlas::has(std::uint32_t fmap) {
    const auto it = by_fmap_.find(fmap);
    return it != by_fmap_.end() && read(it->second).on_plan;
}

int PlanAtlas::zero(std::uint32_t fmap) {
    const auto it = by_fmap_.find(fmap);
    return it != by_fmap_.end() && read(it->second).on_plan ? decoded(it->second).plan.zero : 0;
}

std::vector<std::array<int, 4>> PlanAtlas::beside_boxes(std::uint32_t fmap) const {
    std::vector<std::array<int, 4>> boxes;
    const auto it = by_fmap_.find(fmap);
    if (it == by_fmap_.end()) return boxes;
    for (const LandMap::Beside& b : maps_[it->second]->beside) {
        const AreaSpec& a = *maps_[b.map]->area;
        boxes.push_back({b.x, b.y, b.x + a.map_w / 8, b.y + a.map_h / 8});
    }
    return boxes;
}

bool PlanAtlas::goes_on_at(std::uint32_t fmap, int x, int y) {
    constexpr std::size_t kNear = 12;  // maps: those beside it, and the ones round the corner
    const auto it = by_fmap_.find(fmap);
    if (it == by_fmap_.end() || !read(it->second).on_plan) return false;
    struct Place {
        std::size_t map;
        int x, y;
    };
    std::vector<Place> near{{it->second, 0, 0}};
    for (std::size_t head = 0; head < near.size() && near.size() < kNear; ++head) {
        const Place at = near[head];
        for (const LandMap::Beside& b : maps_[at.map]->beside) {
            if (std::any_of(near.begin(), near.end(), [&](const Place& p) { return p.map == b.map; })) continue;
            near.push_back({b.map, at.x + b.x, at.y + b.y});
        }
    }
    return std::any_of(near.begin() + 1, near.end(), [&](const Place& p) {
        const AreaSpec& area = *maps_[p.map]->area;
        if (x < p.x || y < p.y || x >= p.x + area.map_w / 8 || y >= p.y + area.map_h / 8) return false;
        const PlanMap& cells = read(p.map).cells;
        return cells.inside(x - p.x, y - p.y) && cells.cells[cells.at(x - p.x, y - p.y)] != PlanMap::Cell::Blank;
    });
}

TerrainPlan PlanAtlas::plan(std::uint32_t fmap, const PlanMap& window, int x0, int y0) {
    const auto it = by_fmap_.find(fmap);
    if (it == by_fmap_.end() || !read(it->second).on_plan) {
        TerrainPlan alone = decode_terrain_plan(window);
        alone.land_x = x0;
        alone.land_y = y0;
        return alone;
    }
    const Map& map = decoded(it->second);
    PlanMap shown = crop_plan(window, -x0, -y0, map.cells.w, map.cells.h);
    const bool changed = keep_changes(map.cells, &shown);
    TerrainPlan now;
    if (changed) {
        std::vector<KnownMap> around;
        for (const LandMap::Beside& b : map.around) around.push_back({&maps_[b.map]->cells, &decoded(b.map).plan, b.x, b.y});
        now = decode_changed(map.cells, map.plan, shown, around);
    }
    const TerrainPlan& plan = changed ? now : map.plan;
    // Past the map's edge lies what fills it: more of its border.
    TerrainPlan out;
    out.w = window.w;
    out.h = window.h;
    out.land_x = map.plan.land_x + x0;
    out.land_y = map.plan.land_y + y0;
    out.zero = plan.zero;
    out.cells.assign(window.cells.size(), PlanCell{});
    out.past = plan.past;
    out.past.x = -x0;
    out.past.y = -y0;
    for (int y = 0; y < window.h; ++y) {
        for (int x = 0; x < window.w; ++x) {
            if (window.cells[window.at(x, y)] == PlanMap::Cell::Blank) continue;
            out.cells[window.at(x, y)] = plan.at(std::clamp(x + x0, 0, plan.w - 1), std::clamp(y + y0, 0, plan.h - 1));
        }
    }
    return out;
}

}  // namespace log2v
