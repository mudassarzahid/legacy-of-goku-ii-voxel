// Chunked 3D cliff mesh cache: rebuilds only chunks whose columns (or 2-tile
// neighbourhood) changed, prioritizing chunks near the camera focus.
#include "render/Renderer.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <mutex>
#include <thread>
#include <utility>

#include "core/Env.h"
#include "core/Parallel.h"
#include "render/RendererCommon.h"

namespace log2v {
namespace {

constexpr int kCliffChunk = 16;
constexpr std::size_t kSpareChunks = 64;  // kept out of view for walking back

const CliffColumn* cliff_column(const CliffField& f, int ax, int az) {
    const int gx = ax - f.x0, gz = az - f.z0;
    if (f.empty() || gx < 0 || gz < 0 || gx >= f.w || gz >= f.gh) return nullptr;
    return &f.cols[static_cast<std::size_t>(gz * f.w + gx)];
}

bool same_slope(const CliffField& f, const CliffColumn& a, const CliffField& g, const CliffColumn& b) {
    if (a.slope < 0 || b.slope < 0) return a.slope < 0 && b.slope < 0;
    const RockSlopeTile& s = f.slopes[static_cast<std::size_t>(a.slope)];
    const RockSlopeTile& t = g.slopes[static_cast<std::size_t>(b.slope)];
    if ((s.vault == 0) != (t.vault == 0)) return false;
    if (s.vault != 0) {
        const VaultTile &v = f.vaults[s.vault - 1u], &u = g.vaults[t.vault - 1u];
        if (v.floor != u.floor || v.roof != u.roof || v.paint != u.paint || v.dark != u.dark) return false;
    }
    return s.top == t.top && s.paint == t.paint && s.beside == t.beside && s.along == t.along &&
           s.crest == t.crest && s.foot == t.foot && s.beside_paint == t.beside_paint &&
           s.shown == t.shown && s.turn == t.turn && s.hangs == t.hangs;
}

bool same_column(const CliffColumn* a, const CliffColumn* b) {
    if (!a || !b) return a == b;
    return a->top == b->top && a->kit == b->kit && a->side_mask == b->side_mask &&
           std::equal(a->side_lo, a->side_lo + 4, b->side_lo) && a->fade_step == b->fade_step &&
           a->grass_cap == b->grass_cap && a->keep_clear == b->keep_clear &&
           a->art_brow == b->art_brow && a->full_cap == b->full_cap &&
           a->rim_mask == b->rim_mask && a->rim_lo == b->rim_lo && a->fringe == b->fringe;
}

// Screen tiles from the focus to the nearest column that changed between two
// cliff fields among those a chunk [ax0, ax1] x [az0, az1] reads (its tiles
// and two round them; world tiles, lifted rows).
int cliff_change_distance(const CliffField& before, const CliffField& after, int ax0, int az0,
                          int ax1, int az1, int focus_x, int focus_z) {
    if (before.base_y != after.base_y || before.frontier_max != after.frontier_max) return 0;
    int best = 1 << 20;
    for (int az = az0 - 2; az <= az1 + 2; ++az) {
        for (int ax = ax0 - 2; ax <= ax1 + 2; ++ax) {
            const CliffColumn* a = cliff_column(before, ax, az);
            const CliffColumn* b = cliff_column(after, ax, az);
            if (same_column(a, b) && (!a || same_slope(before, *a, after, *b))) continue;
            const int h = std::max({0, a ? static_cast<int>(a->top) : 0, b ? static_cast<int>(b->top) : 0});
            const int dz = std::max({0, az - h - focus_z, focus_z - az});
            const int d = std::max(std::abs(ax - focus_x), dz) - 2;
            best = std::min(best, d);
        }
    }
    return best;
}

}  // namespace

// All chunks that are still to be built, nearest first. The render thread uploads them in that
// order as they come; what waits for it is bounded, as one chunk can hold 30 MB.
struct Renderer::CliffJob {
    static constexpr std::size_t kAhead = 8, kThreads = 2;

    std::shared_ptr<const CliffField> field;
    std::vector<CliffKit> kits;
    std::uint64_t kit_rev = 0;
    std::vector<CliffPending> items;
    std::vector<CliffBuildOutput> outputs;
    std::size_t uploaded = 0;
    std::atomic<bool> done{false};

    ~CliffJob() {
        stop();
        for (std::thread& t : threads_) t.join();
    }
    void start() {
        outputs.resize(items.size());
        built_.assign(items.size(), false);
        running_ = std::min(kThreads, items.size());
        for (std::size_t i = 0; i < running_; ++i) threads_.emplace_back([this] { work(); });
    }
    void stop() {
        const std::lock_guard lock(mutex_);
        stop_ = true;
        room_.notify_all();
    }
    bool next_built() {
        const std::lock_guard lock(mutex_);
        return uploaded < items.size() && built_[uploaded];
    }
    void release() {
        outputs[uploaded] = {};
        const std::lock_guard lock(mutex_);
        ++uploaded;
        room_.notify_all();
    }

private:
    void work() {
        std::unique_lock lock(mutex_);
        for (;;) {
            room_.wait(lock, [this] { return stop_ || next_ == items.size() || next_ < uploaded + kAhead; });
            if (stop_ || next_ == items.size()) break;
            const std::size_t i = next_++;
            lock.unlock();
            build_cliff_chunk(*field, kits, kit_rev, items[i].region, &outputs[i]);
            lock.lock();
            built_[i] = true;
        }
        if (--running_ == 0) done.store(true, std::memory_order_release);
    }

    std::mutex mutex_;
    std::condition_variable room_;
    std::vector<bool> built_;
    std::size_t next_ = 0, running_ = 0;
    bool stop_ = false;
    std::vector<std::thread> threads_;
};

void Renderer::CliffJobDeleter::operator()(CliffJob* job) const { delete job; }

void Renderer::drop_cliff_job() {
    if (cliff_job_) cliff_job_->stop();
    retire(&cliff_job_);
}

void Renderer::build_cliff_chunk(const CliffField& field, const std::vector<CliffKit>& kits, std::uint64_t kit_revision,
                                 const CliffRegion& region, CliffBuildOutput* out) {
    build_cliff_mesh(field, kits, out, kit_revision, &region);
    for (CliffBucket& b : out->buckets) b.vertices = GpuMesh::pack_quads(b.vertices);
}

std::vector<Renderer::CliffPending> Renderer::cliff_regions(const CliffField& field, std::uint64_t kit_revision,
                                                            int focus_x, int focus_z) {
    std::vector<CliffPending> regions;
    if (field.empty()) return regions;
    for (int cz = floor_div(field.z0, kCliffChunk); cz <= floor_div(field.z0 + field.gh - 1, kCliffChunk); ++cz) {
        for (int cx = floor_div(field.x0, kCliffChunk); cx <= floor_div(field.x0 + field.w - 1, kCliffChunk); ++cx) {
            CliffPending p;
            p.region = {std::max(0, cx * kCliffChunk - field.x0), std::max(0, cz * kCliffChunk - field.z0),
                        std::min(field.w, (cx + 1) * kCliffChunk - field.x0), std::min(field.gh, (cz + 1) * kCliffChunk - field.z0)};
            p.hash = cliff_region_hash(field, p.region, kit_revision);
            p.key = (static_cast<std::uint64_t>(static_cast<std::uint32_t>(cx)) << 32) | static_cast<std::uint32_t>(cz);
            const int ax0 = field.x0 + p.region.gx0, ax1 = field.x0 + p.region.gx1 - 1;
            const int az0 = field.z0 + p.region.gz0, az1 = field.z0 + p.region.gz1 - 1;
            p.distance = std::max({0, ax0 - focus_x, focus_x - ax1, az0 - focus_z, focus_z - az1});
            regions.push_back(p);
        }
    }
    return regions;
}

void Renderer::clear_cliff_chunks() {
    drop_cliff_job();
    cliff_chunks_.clear();
    cliff_window_.clear();
    cliff_pending_.clear();
    cliff_field_.reset();
    cliff_kits_.clear();
    cliff_draw_.clear();
    cliff_palette_tex_ = 0;
    cliff_has_bounds_ = false;
    cliff_standin_fmap_ = 0;
    ++shadow_scene_gen_;
}

void Renderer::build_cliff_batch(const std::vector<CliffPending>& items) {
    // Limit temporary vertex storage even on whole-map captures. Packing
    // stays with the mesh worker. Only the GL thread publishes the result.
    constexpr std::size_t batch = 12;
    for (std::size_t first = 0; first < items.size(); first += batch) {
        std::vector<CliffBuildOutput> outputs(std::min(batch, items.size() - first));
        parallel_for(outputs.size(), 4, [&](std::size_t i) {
            build_cliff_chunk(*cliff_field_, cliff_kits_, cliff_kit_rev_, items[first + i].region, &outputs[i]);
        });
        for (std::size_t i = 0; i < outputs.size(); ++i) upload_cliff_chunk(items[first + i], outputs[i]);
    }
}

void Renderer::upload_cliff_chunk(const CliffPending& p, const CliffBuildOutput& out) {
    CliffChunk& chunk = cliff_chunks_[p.key];
    chunk.buckets.clear();
    chunk.buckets.reserve(out.buckets.size());
    for (const CliffBucket& b : out.buckets) {
        if (b.vertices.empty()) continue;
        CliffGpuBucket gb;
        gb.fade = b.fade;
        gb.lo = out.lo;
        gb.hi = out.hi;
        gb.has_bounds = out.has_bounds;
        gb.mesh = std::make_unique<GpuMesh>();
        gb.mesh->ensure(GpuMesh::Layout::Basic);
        gb.mesh->upload_packed_quads(b.vertices);
        chunk.buckets.push_back(std::move(gb));
    }
    chunk.lo = out.lo;
    chunk.hi = out.hi;
    chunk.has_bounds = out.has_bounds && !chunk.buckets.empty();
    chunk.hash = p.hash;
    chunk.built = true;
    ++shadow_scene_gen_;
}

void Renderer::launch_cliff_job() {
    if (cliff_job_ || cliff_pending_.empty() || !cliff_field_) return;
    auto job = std::make_unique<CliffJob>();
    job->field = cliff_field_;
    job->kits = cliff_kits_;
    job->kit_rev = cliff_kit_rev_;
    job->items = std::move(cliff_pending_);
    cliff_pending_.clear();
    job->start();
    cliff_job_.reset(job.release());
}

void Renderer::collect_cliff_draws() {
    cliff_draw_.clear();
    cliff_has_bounds_ = false;
    for (const std::uint64_t key : cliff_window_) {
        const auto it = cliff_chunks_.find(key);
        if (it == cliff_chunks_.end()) continue;
        const CliffChunk& chunk = it->second;
        for (const CliffGpuBucket& b : chunk.buckets) cliff_draw_.push_back(&b);
        if (!chunk.has_bounds) continue;
        if (!cliff_has_bounds_) {
            cliff_lo_ = chunk.lo;
            cliff_hi_ = chunk.hi;
            cliff_has_bounds_ = true;
        } else {
            cliff_lo_ = {std::min(cliff_lo_.x, chunk.lo.x), std::min(cliff_lo_.y, chunk.lo.y),
                         std::min(cliff_lo_.z, chunk.lo.z)};
            cliff_hi_ = {std::max(cliff_hi_.x, chunk.hi.x), std::max(cliff_hi_.y, chunk.hi.y),
                         std::max(cliff_hi_.z, chunk.hi.z)};
        }
    }
}

bool Renderer::pump_cliff_chunks(double budget_ms) {
    if (cliff_async_ && budget_ms >= 0.0) {
        launch_cliff_job();
        if (!cliff_job_ || !cliff_job_->next_built()) return false;
        const auto start = std::chrono::steady_clock::now();
        do {
            upload_cliff_chunk(cliff_job_->items[cliff_job_->uploaded], cliff_job_->outputs[cliff_job_->uploaded]);
            cliff_job_->release();
        } while (cliff_job_->next_built() &&
                 std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() < budget_ms);
        if (cliff_job_->uploaded == cliff_job_->items.size()) {
            cliff_job_.reset();
            cliff_standin_fmap_ = 0;
        }
        collect_cliff_draws();
        return true;
    }
    if (cliff_job_) {  // captures build here what the window's worker has not yet
        cliff_pending_.assign(cliff_job_->items.begin() + static_cast<std::ptrdiff_t>(cliff_job_->uploaded), cliff_job_->items.end());
        drop_cliff_job();
    }
    if (cliff_pending_.empty()) return false;
    static const bool profile = env::profile();
    const auto t0 = std::chrono::steady_clock::now();
    std::size_t done = 0;
    while (done < cliff_pending_.size()) {
        build_cliff_batch({cliff_pending_[done++]});
        if (budget_ms < 0.0) continue;
        const double ms =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        if (ms >= budget_ms) break;
    }
    cliff_pending_.erase(cliff_pending_.begin(), cliff_pending_.begin() + static_cast<std::ptrdiff_t>(done));
    collect_cliff_draws();
    if (profile) {
        const double ms =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        std::fprintf(stderr, "[profile] cliff chunks: %zu far built, %zu left, %.2f ms\n", done,
                     cliff_pending_.size(), ms);
    }
    return true;
}

void Renderer::update_cliff_chunks(std::shared_ptr<const CliffField> field, std::vector<CliffKit>&& kits,
                                   std::uint64_t kit_revision, int focus_x, int focus_z,
                                   std::uint32_t standin_fmap, Vec3 standin_shift) {
    drop_cliff_job();
    cliff_pending_.clear();
    cliff_window_.clear();
    const std::shared_ptr<const CliffField> previous = std::move(cliff_field_);
    cliff_field_ = std::move(field);
    cliff_kits_ = std::move(kits);
    cliff_kit_rev_ = kit_revision;
    if (cliff_async_ && standin_fmap != 0) {
        const auto sit = neighbor_cache_.find(standin_fmap);
        if (sit != neighbor_cache_.end() && sit->second->valid && !sit->second->indoors &&
            !sit->second->cliff_buckets.empty() && sit->second->cliff_palette_tex != 0) {
            cliff_standin_fmap_ = standin_fmap;
            cliff_standin_shift_ = standin_shift;
        }
    }
    if (cliff_standin_fmap_ != 0) {
        const auto sit = neighbor_cache_.find(cliff_standin_fmap_);
        if (!cliff_async_ || sit == neighbor_cache_.end() || !sit->second->valid ||
            sit->second->cliff_buckets.empty() || !sit->second->cliff_palette_tex) {
            cliff_standin_fmap_ = 0;
        }
    }
    std::array<std::uint32_t, 256> palette{};
    if (cliff_field_->empty() || !build_cliff_palette(*cliff_field_, cliff_kits_, &palette)) {
        cliff_standin_fmap_ = 0;
        collect_cliff_draws();
        return;
    }
    cliff_palette_tex_ = ensure_palette_tex(palette);

    static const bool profile = env::profile();
    const auto t0 = std::chrono::steady_clock::now();
    ++cliff_serial_;
    std::vector<CliffPending> immediate;
    std::size_t foreseen = 0;
    for (CliffPending& p : cliff_regions(*cliff_field_, kit_revision, focus_x, focus_z)) {
        CliffChunk& chunk = cliff_chunks_[p.key];
        chunk.used = cliff_serial_;
        cliff_window_.push_back(p.key);
        if (chunk.built && chunk.hash == p.hash) continue;
        if (const auto it = prepared_cliffs_.find(p.hash); it != prepared_cliffs_.end()) {
            upload_cliff_chunk(p, it->second);
            ++foreseen;
            continue;
        }
        if (chunk.built && previous && !previous->empty()) {
            const CliffField& f = *cliff_field_;
            p.distance = std::max(0, cliff_change_distance(*previous, f, f.x0 + p.region.gx0, f.z0 + p.region.gz0, f.x0 + p.region.gx1 - 1,
                                                           f.z0 + p.region.gz1 - 1, focus_x, focus_z));
        }
        const bool later = cliff_async_ && (p.distance > kCliffNearTiles || cliff_standin_fmap_ != 0);
        (later ? cliff_pending_ : immediate).push_back(p);
    }
    build_cliff_batch(immediate);
    std::sort(cliff_pending_.begin(), cliff_pending_.end(),
              [](const CliffPending& a, const CliffPending& b) { return a.distance < b.distance; });
    if (cliff_pending_.empty()) cliff_standin_fmap_ = 0;
    const std::size_t later = cliff_pending_.size();
    if (cliff_chunks_.size() > cliff_window_.size() + kSpareChunks) {
        std::vector<std::pair<std::uint64_t, std::uint64_t>> by_age;
        by_age.reserve(cliff_chunks_.size());
        for (const auto& [k, c] : cliff_chunks_) {
            if (c.used != cliff_serial_) by_age.emplace_back(c.used, k);
        }
        std::sort(by_age.begin(), by_age.end());
        const std::size_t drop = cliff_chunks_.size() - cliff_window_.size() - kSpareChunks;
        for (std::size_t i = 0; i < drop && i < by_age.size(); ++i) cliff_chunks_.erase(by_age[i].second);
    }
    collect_cliff_draws();
    if (cliff_async_) launch_cliff_job();
    if (profile) {
        const double ms =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        std::fprintf(stderr, "[profile] cliff chunks: %zu of %zu rebuilt, %zu foreseen, %zu pending%s, %.2f ms\n",
                     immediate.size(), cliff_window_.size(), foreseen, later, cliff_standin_fmap_ ? " (stand-in)" : "", ms);
    }
}

}  // namespace log2v
