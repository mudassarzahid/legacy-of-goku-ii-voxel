// The characters on a map, meshed before they are first drawn.
//
// Each frame of a character's animation is a model of its own, and to load and mesh one takes
// up to 6 ms: at the first step, the first punch and every new face, on the frame that shows
// it. The game's work RAM names a character as soon as it is on the map, on the screen or not,
// and the pack knows all of its frames. A worker makes them, those of the pose it is in first.
#include "render/Renderer.h"

#include <algorithm>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>
#include <tuple>
#include <utility>

namespace log2v {

struct Renderer::Cast {
    struct Frame {
        ActorFrame of;
        PropMesh mesh;
    };

    Cast() : thread_([this] { work(); }) {}
    ~Cast() {
        {
            const std::lock_guard lock(mutex_);
            stop_ = true;
        }
        wanted_some_.notify_all();
        thread_.join();
    }
    void want(std::vector<ActorFrame> frames) {
        const std::lock_guard lock(mutex_);
        for (ActorFrame& f : frames) wanted_.push_back({std::move(f), {}});
        wanted_some_.notify_all();
    }
    // Before all others that still wait.
    void want_first(std::vector<ActorFrame> frames) {
        const std::lock_guard lock(mutex_);
        for (ActorFrame& f : frames) wanted_.insert(wanted_.begin() + static_cast<std::ptrdiff_t>(std::min(urgent_++, wanted_.size())), {std::move(f), {}});
        wanted_some_.notify_all();
    }
    // A few of those made: a drawn frame has time for no more.
    std::vector<Frame> take() {
        constexpr std::size_t kAtOnce = 8;
        std::vector<Frame> some;
        const std::lock_guard lock(mutex_);
        for (; !ready_.empty() && some.size() < kAtOnce; ready_.pop_front()) some.push_back(std::move(ready_.front()));
        return some;
    }

private:
    void work() {
        std::unique_lock lock(mutex_);
        for (;;) {
            wanted_some_.wait(lock, [this] { return stop_ || !wanted_.empty(); });
            if (stop_) return;
            Frame frame = std::move(wanted_.front());
            wanted_.pop_front();
            urgent_ -= urgent_ > 0;
            lock.unlock();
            if (!frame.of.model) {
                auto loaded = std::make_shared<VoxModel>();
                if (std::string error; load_vox(frame.of.file, loaded.get(), &error)) frame.of.model = std::move(loaded);
            }
            if (frame.of.model) frame.mesh.bake(BuildCache(), *frame.of.model, frame.of.scale, frame.of.facing_deg, nullptr, false);
            lock.lock();
            if (frame.of.model) ready_.push_back(std::move(frame));
        }
    }

    std::mutex mutex_;
    std::condition_variable wanted_some_;
    std::deque<Frame> wanted_;
    std::deque<Frame> ready_;
    std::size_t urgent_ = 0;  // so many of the wanted go before the rest
    bool stop_ = false;
    std::thread thread_;  // last: it uses all of the above from its first moment
};

void Renderer::CastDeleter::operator()(Cast* cast) const { delete cast; }

void Renderer::call_cast(const FieldMemory& memory) {
    if (!assets_) return;
    // What every one of them shows now comes before what any of them may show next.
    using Rank = std::tuple<bool, bool, int, bool, int, int>;
    std::vector<std::pair<Rank, ActorFrame>> called;
    for (const FieldSprite& actor : memory.live_actors) {
        if (actor.char_id == 0 || !cast_called_.insert(actor.char_id).second) continue;
        for (ActorFrame& f : assets_->actor_frames(actor.char_id)) {
            const bool other_anim = f.anim_idx != actor.anim_idx, other_dir = f.dir != actor.dir;
            called.emplace_back(Rank{other_anim || other_dir, other_anim, f.anim_idx, other_dir, f.dir, f.frame_idx}, std::move(f));
        }
    }
    if (!called.empty()) {
        std::stable_sort(called.begin(), called.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
        std::vector<ActorFrame> frames;
        frames.reserve(called.size());
        for (auto& [rank, f] : called) frames.push_back(std::move(f));
        if (!cast_) cast_.reset(new Cast);
        cast_->want(std::move(frames));
    }
    take_in_cast();
}

// Frames made for the menu, which no map calls for (RendererMenu.cpp).
void Renderer::cast_first(std::vector<ActorFrame> frames) {
    if (!cast_) cast_.reset(new Cast);
    cast_->want_first(std::move(frames));
}

void Renderer::take_in_cast() {
    if (!cast_) return;
    constexpr std::size_t kRoom = 96 * 1024 * 1024;
    for (Cast::Frame& f : cast_->take()) {
        const std::shared_ptr<const VoxModel> model = assets_->lend_model(f.of.file, f.of.model);
        const VoxMeshKey key = vox_mesh_key({model.get(), f.of.scale, f.of.facing_deg, nullptr});
        if (prop_meshes_.contains(key) || cast_meshes_.contains(key)) continue;
        cast_bytes_ += f.mesh.vertices.size() * sizeof(Vertex);
        cast_order_.push_back(key);
        cast_meshes_.emplace(key, std::move(f.mesh));
    }
    while (cast_bytes_ > kRoom && !cast_order_.empty()) {  // those longest ago made and never drawn
        PropMesh unused;
        take_cast(cast_order_.front(), &unused);
        cast_order_.pop_front();
    }
}

bool Renderer::take_cast(const VoxMeshKey& key, PropMesh* mesh) {
    const auto it = cast_meshes_.find(key);
    if (it == cast_meshes_.end()) return false;
    *mesh = std::move(it->second);
    cast_meshes_.erase(it);
    cast_bytes_ -= mesh->vertices.size() * sizeof(Vertex);
    return true;
}

void Renderer::dismiss_cast() {
    cast_.reset();
    cast_called_.clear();
    cast_meshes_.clear();
    cast_order_.clear();
    cast_bytes_ = 0;
}

}  // namespace log2v
