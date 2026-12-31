#include "render/ModelOrbit.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <sstream>

#include "assets/Vox.h"
#include "core/Path.h"

namespace log2v {

static constexpr float kEmpty = -1e9f;

bool ModelOrbit::load(const std::string& placement) {
    loaded_.clear();
    faces_.clear();
    std::ifstream in(fs_path(placement));
    Vec3 lo{1e8f, 1e8f, 1e8f}, hi{-1e8f, -1e8f, -1e8f};
    for (std::string line; std::getline(in, line);) {
        std::istringstream row(line);
        std::string path, error;
        float scale = 1, facing = 0;
        Vec3 origin;
        if (!std::getline(row, path, '\t') || !(row >> scale >> facing >> origin.x >> origin.y >> origin.z)) return false;
        VoxModel model;
        if (!load_vox(path, &model, &error) || model.size_x > 256 || model.size_y > 256 || model.size_z > 256) return false;
        std::vector<Vertex> vertices;
        preview_mesh(model, scale, facing, &vertices);
        auto corner = [&](const Vertex& v) {
            Vec3 p = Vec3{v.x, v.y, v.z} + origin;
            lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)};
            hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)};
            return Corner{p, v.shade};
        };
        // push_quad stores a b c, a c d. Keep one rectangle and its palette colour.
        for (std::size_t i = 0; i + 5 < vertices.size(); i += 6) {
            const Vertex* v = vertices.data() + i;
            faces_.push_back({corner(v[0]), corner(v[1]), corner(v[2]), corner(v[5]),
                              model.palette[static_cast<int>(v->u * 256)]});
        }
    }
    if (faces_.empty()) return false;
    std::stable_partition(faces_.begin(), faces_.end(), [](const Face& f) { return f.color >> 24 == 255; });
    center_ = (lo + hi) * 0.5f;
    radius_ = 0;
    for (const Face& face : faces_) {
        for (const Corner* c : {&face.a, &face.b, &face.c, &face.d}) {
            const Vec3 v = c->pos - center_;
            radius_ = std::max(radius_, std::sqrt(dot(v, v)));
        }
    }
    if (!(radius_ > 0) || !std::isfinite(radius_)) return false;
    loaded_ = placement;
    return true;
}

bool ModelOrbit::check(const std::string& placement) {
    constexpr int size = 128;
    std::vector<std::uint8_t> pixels;
    for (float yaw : {30.f, 155.f, 265.f}) {
        if (!draw(placement, yaw, size, pixels)) return false;
        // Test coverage independently of palette colour, even for dark objects.
        bool visible = false;
        for (std::size_t i = 0; i < shown_.size(); ++i) {
            if (!shown_[i]) continue;
            if (i < size || i >= shown_.size() - size || i % size == 0 || i % size == size - 1) return false;
            visible = true;
        }
        if (!visible) return false;
    }
    return true;
}

bool ModelOrbit::draw(const std::string& placement, float yaw, int size, std::vector<std::uint8_t>& rgba) {
    if (!std::isfinite(yaw) || size <= 0) return false;
    if (placement != loaded_ && !load(placement)) return false;
    const float angle = yaw * 0.017453293f;
    const Vec3 right{std::cos(angle), 0, -std::sin(angle)};
    const Vec3 eye{0.8660254f * std::sin(angle), 0.5f, 0.8660254f * std::cos(angle)};
    const Vec3 down = cross(right, eye);
    const float scale = 0.47f * size / radius_;
    const auto project = [&](Vec3 p) {
        return Vec3{dot(p, right) * scale, dot(p, down) * scale, dot(p, eye)};
    };
    depth_.assign(static_cast<std::size_t>(size) * size, kEmpty);
    shown_.assign(depth_.size(), 0);
    rgba.resize(depth_.size() * 4);
    for (std::size_t i = 0; i < rgba.size(); i += 4) {
        rgba[i] = 40;
        rgba[i+1] = 46;
        rgba[i+2] = 58;
        rgba[i+3] = 255;
    }
    for (const Face& f : faces_) {
        const Vec3 ab = f.b.pos - f.a.pos, ad = f.d.pos - f.a.pos;
        const Vec3 u = project(ab), v = project(ad);
        const float det = u.x * v.y - u.y * v.x;
        if (det >= -0.0001f) continue;
        const float light = 0.69f + 0.34f * std::max(0.0f, dot(normalize(cross(ab, ad)), {-0.4f, 0.78f, 0.48f}));
        const Vec3 a = project(f.a.pos - center_) + Vec3{(size-1)*0.5f, (size-1)*0.5f, 0};
        auto start = [](float p, float i, float j) {
            return std::max(0, static_cast<int>(std::ceil(p + std::min(0.f, i) + std::min(0.f, j))));
        };
        auto end = [size](float p, float i, float j) {
            return std::min(size-1, static_cast<int>(std::floor(p + std::max(0.f, i) + std::max(0.f, j))));
        };
        const int x0 = start(a.x, u.x, v.x), x1 = end(a.x, u.x, v.x);
        const int y0 = start(a.y, u.y, v.y), y1 = end(a.y, u.y, v.y);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const float s = ((x-a.x)*v.y - (y-a.y)*v.x) / det;
                const float t = ((y-a.y)*u.x - (x-a.x)*u.y) / det;
                if (s < -1e-5f || s > 1.00001f || t < -1e-5f || t > 1.00001f) continue;
                const float z = a.z + s*u.z + t*v.z;
                const std::size_t i = static_cast<std::size_t>(y) * size + x;
                if (z <= depth_[i]) continue;
                shown_[i] = 1;
                const float cover = static_cast<float>(f.color >> 24) / 255.f;  // below 1: glass
                if (cover == 1.f) depth_[i] = z;
                const float shade = light * std::lerp(std::lerp(f.a.shade, f.b.shade, s),
                                                      std::lerp(f.d.shade, f.c.shade, s), t);
                for (int k = 0; k < 3; ++k) {
                    const float value = static_cast<float>((f.color >> (8*k)) & 255) * shade;
                    const float behind = static_cast<float>(rgba[4*i+k]);
                    rgba[4*i+k] = static_cast<std::uint8_t>(std::lerp(behind, std::clamp(value, 0.f, 255.f), cover));
                }
            }
        }
    }
    return true;
}

}  // namespace log2v
