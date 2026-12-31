// Copies of one model drawn together: a field of corn is thousands of them.
#pragma once

#include <algorithm>
#include <cstddef>
#include <functional>
#include <unordered_map>
#include <vector>

#include "core/Math.h"
#include "render/Mesh.h"

namespace log2v {

class ModelBatches {
public:
    // In the order the models first come up, so that every run draws alike. `far`: from the eye, px;
    // batches go out by how far they are, as what stands behind others is most of a forest.
    void add(const GpuMesh* mesh, unsigned palette, const Vec3& at, float far = 0.0f) {
        const int ring = static_cast<int>(far / kRing);
        const auto [it, fresh] = of_.try_emplace(Key{mesh, ring}, batches_.size());
        if (fresh) batches_.push_back({mesh, palette, ring, {}});
        batches_[it->second].at.push_back(at);
    }
    void sort() {
        of_.clear();
        std::stable_sort(batches_.begin(), batches_.end(), [](const Batch& l, const Batch& r) { return l.ring < r.ring; });
    }
    // `u_offset` and `u_many` are uOffset and uMany of the bound shader; `palette` binds a texture.
    template <class Bind>
    void draw(int u_offset, int u_many, Bind palette) const {
        for (const Batch& b : batches_) {
            palette(b.palette);
            if (b.at.size() == 1) set(u_offset, b.at.data(), 1);
            else set(u_offset, &kNone, 1);
            for (std::size_t from = 0; b.at.size() > 1 && from < b.at.size(); from += kMost) {
                const int n = static_cast<int>(std::min(b.at.size() - from, kMost));
                set(u_many, &b.at[from], n);
                b.mesh->draw_many(n);
            }
            if (b.at.size() > 1) set(u_many, &kNone, 1);
            else b.mesh->draw();
        }
    }

private:
    static constexpr std::size_t kMost = 128;  // of uMany in mesh.vert and shadow.vert
    static constexpr Vec3 kNone{};
    static constexpr float kRing = 48.0f;
    struct Key {
        const GpuMesh* mesh;
        int ring;
        bool operator==(const Key&) const = default;
    };
    struct Hash {
        std::size_t operator()(const Key& k) const { return std::hash<const void*>()(k.mesh) ^ static_cast<std::size_t>(k.ring) * 0x9E3779B97F4A7C15ull; }
    };
    struct Batch {
        const GpuMesh* mesh;
        unsigned palette;
        int ring;
        std::vector<Vec3> at;
    };
    static void set(int uniform, const Vec3* at, int n);

    std::vector<Batch> batches_;
    std::unordered_map<Key, std::size_t, Hash> of_;
};

}  // namespace log2v
