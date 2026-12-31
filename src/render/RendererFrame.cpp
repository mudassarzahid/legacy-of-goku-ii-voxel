// One voxel frame (draw_voxel): what it shows, from where and in what light. Its passes are in
// RendererPasses.cpp, the weather in RendererWeather.cpp.
#include "render/Renderer.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <unordered_map>

#include "core/Env.h"
#include "render/GlCommon.h"
#include "render/DistantVistaMesh.h"
#include "render/ModelBatches.h"
#include "render/RendererCommon.h"
#include "render/VoxelFrame.h"
#include "core/StageClock.h"

namespace log2v {
namespace {

constexpr float kFillerDepth = -0.25f;
constexpr float kFillerFade = 0.35f;
// The fixed solar hour a field in space is lit at (SpaceBackdrop).
constexpr float kSpaceHour = 10.0f;
// A lit window's spill at night reaches this much further than its pane's
// size alone gives, and this much brighter, so it lays a pool of lamplight
// on the ground in front rather than a faint tint at the wall's foot.
constexpr float kSpillReach = 1.3f;
constexpr float kSpillGain = 1.6f;
// The farthest the zoom keys and the auto camera bring the camera (App,
// AutoCamera), and the default distance: the one the edge fill is laid deep
// enough for (WorldMap::kEdgeFillReach), which a map's edge never holds the
// zoom in past.
constexpr float kFarthestDistance = 320.0f;
constexpr float kDefaultDistance = 200.0f;

// 0 at the medium render distance and below, 1 at the greatest.
float far_sight(int mesh_radius) { return std::clamp(static_cast<float>(mesh_radius - 80) / 112.0f, 0.0f, 1.0f); }

// Outdoors the fog band follows the ground the view can see. The screen's
// top edge meets the focus's ground at `visible`; the fog starts halfway
// there and closes half as far again past it, which at the default camera
// (pitch 45, distance 200) is about the fixed band (277..530 against
// 270..530). A weather overlay thickens the air by its blend weight (EVA / 16).
void outdoor_fog(const Camera& camera, const Vec3& focus, float distance, bool weather,
                 float weather_eva, int mesh_radius, float void_reach, float* fog_near,
                 float* fog_far) {
    const float half_fov = std::atan(camera.tan_half_fov);
    const float down = std::asin(std::clamp(-camera.forward.y, -1.0f, 1.0f)) - half_fov;
    const float eye_h = camera.eye.y - focus.y;
    const float visible = down > 0.01f ? std::min(eye_h / std::sin(down), 1600.0f) : 1600.0f;
    // Scale the outdoor haze band with render distance (medium 80 -> max 192):
    // at high/max, push fog onset toward the top of the screen and widen the
    // far band so distant shores and landmarks stay crisp instead of washing
    // out mid-screen, while still closing smoothly before mesh_radius and
    // void_reach.
    const float rd = far_sight(mesh_radius);
    const float near_t = 0.50f + 0.42f * rd;
    float near = std::max(distance + near_t * (visible - distance), distance + 70.0f + 130.0f * rd);
    float far = std::max((1.50f + 1.25f * rd) * visible, distance + 330.0f + 450.0f * rd);
    if (weather) {
        const float thick = 1.0f - 0.35f * std::clamp(weather_eva, 0.0f, 1.0f);
        near = distance + (near - distance) * thick;
        far = near + (far - near) * thick;
    }
    const float edge = 8.0f * static_cast<float>(mesh_radius) + 0.5f * distance;
    const float fill_edge = std::max(void_reach, distance + 200.0f);
    *fog_far = std::min({far, edge, fill_edge});
    *fog_near = std::min(near, (0.55f + 0.20f * rd) * *fog_far);
}

// The eye's distance to the nearest ground the view draws nothing on (not
// covered: past the edge fill and the stitched maps), or with `fill_too` the
// nearest it draws only the edge fill on, or `limit`. Each screen
// column's rays sweep a line over the focus's ground plane, walked a tile at
// a time from the screen's bottom edge to its top. The plane stands for the
// ground: lower ground (under a cliff) lies farther along the ray, inside the
// same fill. Render z is the art row plus `row_shift`, the focus's
// HeightModel::depth_shift_px.
float void_reach(const WorldMap& world, const Camera& cam, const Vec3& focus, float row_shift, float aspect,
                 float origin_x, float origin_z, float limit, bool fill_too = false) {
    constexpr int kCols = 16;
    constexpr float kStep = 8.0f;
    const float eye_h = cam.eye.y - focus.y;
    if (eye_h <= 0.0f) return limit;
    auto ground = [&](const Vec3& dir) { return cam.eye + dir * (-eye_h / dir.y); };
    float nearest = limit;
    for (int i = 0; i <= kCols; ++i) {
        const float sx = (2.0f * static_cast<float>(i) / kCols - 1.0f) * cam.tan_half_fov * aspect;
        const Vec3 mid = cam.forward + cam.right * sx;
        const Vec3 lo = mid - cam.up * cam.tan_half_fov;
        const Vec3 hi = mid + cam.up * cam.tan_half_fov;
        if (lo.y > -1e-4f) continue;
        const Vec3 start = ground(lo);
        // A top edge above the horizon leaves the line open: it runs until
        // the eye distance passes `nearest`.
        const bool closed = hi.y < -1e-4f;
        const float t = 0.5f * lo.y / (lo.y - hi.y);  // halfway down to the horizon
        const Vec3 toward = ground(closed ? hi : lo * (1.0f - t) + hi * t);
        Vec3 dir = toward - start;
        const float span = std::sqrt(dot(dir, dir));
        if (span < 1e-3f) continue;
        dir = dir * (1.0f / span);
        const int steps = closed ? static_cast<int>(span / kStep) : std::numeric_limits<int>::max();
        for (int k = 0; k <= steps; ++k) {
            const Vec3 p = start + dir * (kStep * static_cast<float>(k));
            const Vec3 ray = p - cam.eye;
            const float d2 = dot(ray, ray);
            if (d2 >= nearest * nearest) break;
            const int tx = floor_div(static_cast<int>(std::floor(p.x + origin_x)), 8);
            const int ty = floor_div(static_cast<int>(std::floor(p.z + origin_z - row_shift)), 8);
            if (!world.covered(tx, ty) || (fill_too && world.filler(tx, ty))) {
                nearest = std::sqrt(d2);
                break;
            }
        }
    }
    return nearest;
}

}  // namespace

bool Renderer::terrain_hides(const Vec3& point, const Vec3& eye) const {
    constexpr float kStep = 4.0f, kGraze = 1.0f;
    const TerrainMesh& t = terrain_cpu_;
    const Vec3 way = eye - point;
    const int steps = static_cast<int>(std::sqrt(way.x * way.x + way.z * way.z) / kStep);
    for (int k = 1; k < steps; ++k) {
        const Vec3 p = point + way * (static_cast<float>(k) / static_cast<float>(steps));
        const int gx = floor_div(static_cast<int>(std::floor(p.x)) - t.origin_x, 8);
        const int gz = floor_div(static_cast<int>(std::floor(p.z)) - t.origin_z, 8);
        if (gx < 0 || gz < 0 || gx >= t.grid_w || gz >= t.grid_h) return false;
        const int top = t.surface_top[static_cast<std::size_t>(gz * t.grid_w + gx)];
        if (top >= 0 && t.base_y + static_cast<float>(top) * 8.0f > p.y + kGraze) return true;
    }
    return false;
}

// Brings the camera from over the game's screen to the player, `near` of the way, and keeps it on
// this side of whatever stands behind him.
void Renderer::go_near(const ActorDraw& player, float near, float origin_x, float origin_z, Vec3* focus, CameraSettings* camera) {
    const float t = near * near * (3.0f - 2.0f * near);
    const Vec3 feet{player.x - origin_x, player.ground_y, player.z - origin_z};
    *focus = *focus + (feet - *focus) * t;
    camera->look_height += (kEyeHeight - camera->look_height) * t;
    camera->near_plane += (0.8f - camera->near_plane) * t;
    camera->fov_deg += 26.0f * t;
    camera->pitch_deg = std::max(camera->pitch_deg, ground_pitch(camera->distance));
    if (first_person(camera->distance)) {
        camera->fov_deg += 8.0f;
        camera->distance = 0.5f;  // of the eye from what it turns about
        camera->look_height = kOwnEyesHeight;
        return;
    }
    constexpr float kStep = 2.0f, kRoom = 4.0f, kLeast = 14.0f;
    const TerrainMesh& ground = terrain_cpu_;
    if (ground.surface_top.empty()) return;
    const float pitch = camera->pitch_deg * 0.01745329f, yaw = camera->yaw_deg * 0.01745329f;
    const Vec3 way{std::sin(yaw) * std::cos(pitch), std::sin(pitch), std::cos(yaw) * std::cos(pitch)};
    const Vec3 from{focus->x, focus->y + camera->look_height, focus->z};
    // The models near him that are more than a kerb; not one he stands in, a court or a hall.
    struct Box {
        Vec3 lo, hi;
        bool holds(const Vec3& p, float room) const {
            return p.x > lo.x - room && p.x < hi.x + room && p.y > lo.y && p.y < hi.y + room && p.z > lo.z - room && p.z < hi.z + room;
        }
    };
    std::vector<Box> boxes;
    const auto find_near = [&](const std::vector<PropDraw>& props, const Vec3& shift) {
        for (const PropDraw& prop : props) {
            const auto it = prop_meshes_.find(prop.key);
            if (prop.near_fade || prop.roof || it == prop_meshes_.end() || it->second.hi.y - it->second.lo.y < 16.0f) continue;
            const Vec3 at = Vec3{prop.x - origin_x, prop.y, prop.z - origin_z} + shift;
            const Box box{it->second.lo + at, it->second.hi + at};
            if (box.holds(from, camera->distance) && !box.holds({from.x, std::max(feet.y, box.lo.y) + 1.0f, from.z}, 0.0f)) boxes.push_back(box);
        }
    };
    find_near(prop_draws_, {});
    for (const ActiveNeighbor& n : active_neighbors_) {
        if (n.scene) find_near(n.scene->prop_draws, n.world_shift);
    }
    const auto blocked = [&](const Vec3& p) {
        if (std::any_of(boxes.begin(), boxes.end(), [&](const Box& b) { return b.holds(p, 2.0f); })) return true;
        const int gx = floor_div(static_cast<int>(std::floor(p.x)), 8), gz = floor_div(static_cast<int>(std::floor(p.z)), 8);
        if (gx < 0 || gz < 0 || gx >= ground.grid_w || gz >= ground.grid_h) return false;
        const int top = ground.surface_top[static_cast<std::size_t>(gz * ground.grid_w + gx)];
        return top >= 0 && ground.base_y + static_cast<float>(top) * 8.0f >= p.y + 1.0f;
    };
    float room = camera->distance;
    for (float d = kLeast; d < room; d += kStep) {
        if (blocked(from + way * d)) room = std::max(kLeast, d - kRoom);
    }
    // Quickly in, slowly out again.
    room_behind_ = terrain_async_ && room_behind_ > 0.0f ? room_behind_ + (room - room_behind_) * (room < room_behind_ ? 0.45f : 0.07f) : room;
    camera->distance = std::min(camera->distance, room_behind_);
}

bool Renderer::direction_to(float u, float v, float* dx, float* dy) const {
    if (!seen_.valid) return false;
    const Camera& c = seen_.camera;
    const Vec3 ray = c.forward + c.right * ((2.0f * u - 1.0f) * c.tan_half_fov * c.aspect) + c.up * ((1.0f - 2.0f * v) * c.tan_half_fov);
    // What he fires flies at the height of his chest.
    const float height = seen_.feet.y + 12.0f - c.eye.y;
    if (std::abs(ray.y) < 1e-4f || height / ray.y <= 0.0f) return false;
    const Vec3 at = c.eye + ray * (height / ray.y);
    const float x = at.x - seen_.feet.x, z = at.z - seen_.feet.z, far = std::hypot(x, z);
    if (far < 4.0f) return false;
    *dx = x / far;
    *dy = z / far;
    return true;
}

// Opens while most of him is hidden and closes once he is out again; captures,
// which draw one frame, take it as it ends.
Renderer::Reveal Renderer::update_reveal(const ActorDraw* player, const Vec3& eye, float origin_x, float origin_z) {
    constexpr float kRadius = 34.0f, kMiddle = 13.0f, kEase = 0.16f;
    Reveal r;
    // A cutaway supplies its own surface. Its roof and rear wall can
    // obscure the walker without contributing to the terrain height map.
    const bool cutaway = backdrop_ != PropOverride::Backdrop::Auto && backdrop_ != PropOverride::Backdrop::Ground;
    if (!player || (!cutaway && (!heights_.planned() || terrain_cpu_.surface_top.empty()))) {
        reveal_open_ = 0.0f;
        return r;
    }
    const Vec3 world_eye{eye.x + origin_x, eye.y, eye.z + origin_z};
    int hidden = 0;
    for (const float up : {5.0f, kMiddle, 22.0f}) {
        if (cutaway) break;
        hidden += terrain_hides({player->x, player->y + up, player->z - 1.0f}, world_eye);
    }
    // On his way into a cave or out of it the game does not show him either.
    const bool inside = !cutaway && heights_.way_into_cave(floor_div(static_cast<int>(std::floor(player->x)), 8), floor_div(static_cast<int>(std::floor(player->z)) - 1, 8));
    const float want = cutaway || (hidden >= 2 && !inside) ? 1.0f : 0.0f;
    reveal_open_ += (want - reveal_open_) * (terrain_async_ ? kEase : 1.0f);
    if (reveal_open_ < 0.02f) return r;
    r.center = {player->x - origin_x, player->y + kMiddle, player->z - origin_z};
    r.radius = kRadius * reveal_open_;
    r.floor_y = player->y + 5.0f;
    return r;
}

void Renderer::RevealUniforms::set(const Reveal& r) const {
    glUniform4f(hole, r.center.x, r.center.y, r.center.z, r.radius);
    glUniform1f(floor, r.floor_y);
}

bool Renderer::Reveal::cuts(const Vec3& eye, const Vec3& lo, const Vec3& hi) const {
    if (radius <= 0.0f || hi.y <= floor_y) return false;
    // The line of sight against the box grown by the hole's radius.
    const Vec3 way = center - eye;
    float t0 = 0.0f, t1 = 1.0f;
    const auto slab = [&](float from, float dir, float a, float b) {
        if (std::abs(dir) < 1e-4f) return from >= a && from <= b;
        const float u = (a - from) / dir, v = (b - from) / dir;
        t0 = std::max(t0, std::min(u, v));
        t1 = std::min(t1, std::max(u, v));
        return t0 <= t1;
    };
    return slab(eye.x, way.x, lo.x - radius, hi.x + radius) && slab(eye.y, way.y, lo.y - radius, hi.y + radius) &&
           slab(eye.z, way.z, lo.z - radius, hi.z + radius);
}

float Renderer::edge_zoom_limit(const WorldMap& world, const Vec3& focus, float aspect,
                                const CameraSettings& wanted, float origin_x, float origin_z,
                                const WeatherOverlay& weather, int mesh_radius) const {
    // Zoomed out past the default, keep the camera inside covered terrain (the
    // map, its stitched neighbours, and its edge fill) so uncovered void never
    // enters the foreground while narrow sub-areas (e.g. 30-tile canyons) can
    // still zoom out enough to frame the full GBA screen and the player.
    (void)weather;
    (void)mesh_radius;
    auto shows_void = [&](float distance) {
        CameraSettings cs = wanted;
        cs.distance = distance;
        const Camera cam = build_camera(focus, aspect, cs);
        const float reach = distance + 40.0f;
        return void_reach(world, cam, focus, heights_.depth_shift_px(focus.y), aspect, origin_x, origin_z, reach,
                          false) < reach;
    };
    // Unheld, the limit is the farthest camera: easing out to it as the
    // walker leaves an edge never lags a zoom the player asks for.
    const float open = std::max(kFarthestDistance, wanted.distance);
    if (wanted.distance <= kDefaultDistance || !shows_void(wanted.distance)) return open;
    if (shows_void(kDefaultDistance)) return kDefaultDistance;
    float lo = kDefaultDistance, hi = wanted.distance;
    for (int k = 0; k < 6; ++k) {
        const float mid = 0.5f * (lo + hi);
        (shows_void(mid) ? hi : lo) = mid;
    }
    return lo;
}

void Renderer::draw_filler_terrain(const Vec3& focus, float origin_x, float origin_z) {
    const float half = 1536.0f;
    const float x0 = focus.x - half;
    const float z0 = focus.z - half;
    const std::uint16_t e = terrain_cpu_.filler_entry;
    const float layer = static_cast<float>(e & 0x3FF) + kOpaqueLayer;
    auto uv = [&](float x, float z, float* u, float* v) {
        *u = (x + origin_x) / 8.0f;
        *v = (z + origin_z) / 8.0f;
    };
    const float fade = backdrop_ == PropOverride::Backdrop::Ground ? 1.0f : kFillerFade;
    constexpr int kGrid = 8;
    const float step = (2.0f * half) / static_cast<float>(kGrid);
    float min_base_y = terrain_cpu_.base_y;
    for (const ActiveNeighbor& an : active_neighbors_) {
        if (an.scene) min_base_y = std::min(min_base_y, an.scene->base_y + an.seam_dy);
    }
    // It goes under the foot of a stairwell, a tile further down than its last tread.
    const float fy = min_base_y + kFillerDepth - (heights_.well_depth() > 0 ? 8.0f * static_cast<float>(heights_.well_depth() + 1) : 0.0f);
    std::vector<TileVertex> quad;
    quad.reserve(kGrid * kGrid * 6);
    for (int gz = 0; gz < kGrid; ++gz) {
        const float za = z0 + gz * step, zb = za + step;
        for (int gx = 0; gx < kGrid; ++gx) {
            const float xa = x0 + gx * step, xb = xa + step;
            TileVertex a{xa, fy, za, 0, 0, layer, 0.9f, fade};
            TileVertex b{xb, fy, za, 0, 0, layer, 0.9f, fade};
            TileVertex c{xb, fy, zb, 0, 0, layer, 0.9f, fade};
            TileVertex d{xa, fy, zb, 0, 0, layer, 0.9f, fade};
            uv(xa, za, &a.u, &a.v);
            uv(xb, za, &b.u, &b.v);
            uv(xb, zb, &c.u, &c.v);
            uv(xa, zb, &d.u, &d.v);
            push_quad(quad, a, b, c, d);
        }
    }
    filler_mesh_.upload(quad);
    glUniform1f(u_terrain_dither_, 0.0f);
    filler_mesh_.draw();
}

const std::vector<Renderer::WindowLight>& Renderer::terrain_window_lights() {
    if (!terrain_lights_stale_) return terrain_window_lights_;
    terrain_lights_stale_ = false;
    terrain_window_lights_.clear();
    if (!terrain_cpu_.has_building_walls) return terrain_window_lights_;
    // Blue/cyan glass texels per BG tile (on the unfaded pixels), the panes of
    // stood buildings whose spill lights warm the ground at night.
    const std::vector<std::uint8_t>& px = tiles_.sig_pixels();
    std::vector<int> glass(kBgTiles, -1);
    auto glass_texels = [&](int tile) {
        int& n = glass[static_cast<std::size_t>(tile)];
        if (n >= 0) return n;
        n = 0;
        const std::size_t base = static_cast<std::size_t>(tile) * 64 * 4;
        if (base + 64 * 4 > px.size()) return n;
        for (int i = 0; i < 64; ++i) {
            const std::uint8_t* t = &px[base + static_cast<std::size_t>(i) * 4];
            if (t[3] == 0) continue;
            const float r = t[0] / 255.0f, g = t[1] / 255.0f, b = t[2] / 255.0f;
            const float lum = 0.299f * r + 0.587f * g + 0.114f * b;
            if (b - r > 0.17f && b - g > 0.09f && b > 0.34f && lum > 0.22f) ++n;
        }
        return n;
    };
    struct Cluster {
        Vec3 pos_sum{};
        Vec3 norm_sum{};
        float count = 0.0f;
        std::uint32_t seed = 0;
    };
    std::unordered_map<std::uint64_t, Cluster> clusters;
    const std::vector<TileVertex>& v = terrain_cpu_.vertices;
    // Cells are cut in world px, as terrain.frag cuts the panes, so each
    // spill light keeps the lamp of the glass it comes from.
    const float ox = static_cast<float>(terrain_cpu_.origin_x);
    const float oz = static_cast<float>(terrain_cpu_.origin_z);
    constexpr float kCell = window_lamp::kCellPx;
    for (std::size_t i = 0; i + 2 < v.size(); i += 3) {
        if (v[i].layer < kBuildingLayer) continue;
        const Vec3 a{v[i].x, v[i].y, v[i].z};
        const Vec3 b{v[i + 1].x, v[i + 1].y, v[i + 1].z};
        const Vec3 c{v[i + 2].x, v[i + 2].y, v[i + 2].z};
        const Vec3 n2 = cross(b - a, c - a);
        const float len2 = dot(n2, n2);
        if (len2 < 1e-4f) continue;
        Vec3 n = normalize(n2);
        if (std::fabs(n.y) > 0.3f) continue;
        const int tile = static_cast<int>(v[i].layer) & 0x3FF;
        const int g = glass_texels(tile);
        if (g == 0) continue;
        // A face's winding is not its outward side; the art faces south or
        // sideways, never into the building's north.
        if (n.z < -0.5f) n = n * -1.0f;
        // Glass texels the triangle covers (a whole tile is 64 px^2, two
        // triangles).
        const float w = static_cast<float>(g) * (std::sqrt(len2) * 0.5f / 64.0f);
        const Vec3 centre = (a + b + c) * (1.0f / 3.0f);
        const int cx = static_cast<int>(std::floor((centre.x + ox) / kCell));
        const int cy = static_cast<int>(std::floor(centre.y / kCell));
        const int cz = static_cast<int>(std::floor((centre.z + oz) / kCell));
        const auto key = (static_cast<std::uint64_t>(static_cast<std::uint32_t>(cx)) << 40) ^
                         ((static_cast<std::uint64_t>(static_cast<std::uint32_t>(cy)) & 0xFFFFFu) << 20) ^
                         (static_cast<std::uint64_t>(static_cast<std::uint32_t>(cz)) & 0xFFFFFu);
        Cluster& cl = clusters[key];
        cl.seed = window_lamp::cell_seed(cx, cy, cz);
        cl.pos_sum = cl.pos_sum + centre * w;
        cl.norm_sum = cl.norm_sum + n * w;
        cl.count += w;
    }
    // Same light size and strength per glass pixel as a .vox prop's cluster
    // of window voxels (RendererModels.cpp).
    for (const auto& [key, cl] : clusters) {
        (void)key;
        if (cl.count < 16.0f) continue;
        const Vec3 p = cl.pos_sum * (1.0f / cl.count);
        const float nlen2 = dot(cl.norm_sum, cl.norm_sum);
        const Vec3 n = nlen2 > 1e-4f ? normalize(cl.norm_sum) : Vec3{0.0f, 0.0f, 1.0f};
        const float sq = std::sqrt(cl.count);
        WindowLight wl;
        wl.pos = p + n * 7.0f;
        wl.normal = n;
        wl.radius = std::clamp(38.0f + sq * 2.1f, 40.0f, 74.0f);
        wl.strength = std::clamp(0.36f + sq * 0.024f, 0.38f, 0.68f);
        wl.seed = cl.seed;
        terrain_window_lights_.push_back(wl);
    }
    return terrain_window_lights_;
}

void Renderer::keep_relief_picture() {
    if (relief_picture_ == relief_land_->hash && relief_tex_) return;
    relief_picture_ = relief_land_->hash;
    if (!relief_tex_) glGenTextures(1, &relief_tex_);
    glBindTexture(GL_TEXTURE_2D, relief_tex_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, ParallaxLand::kSize, ParallaxLand::kSize, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, relief_land_->rgba.data());
}

void Renderer::draw_sky(const Camera& camera, const DayLighting& day, const float pal_scale[3],
                        const float pal_bias[3]) {
    sky_shader_.use();
    glUniform3f(u_sky_forward_, camera.forward.x, camera.forward.y, camera.forward.z);
    glUniform3f(u_sky_right_, camera.right.x, camera.right.y, camera.right.z);
    glUniform3f(u_sky_up_, camera.up.x, camera.up.y, camera.up.z);
    glUniform1f(u_sky_aspect_, camera.aspect);
    glUniform1f(u_sky_tan_half_fov_, camera.tan_half_fov);
    glUniform3f(u_sky_horizon_, day.fog_color.x, day.fog_color.y, day.fog_color.z);
    glUniform3f(u_sky_zenith_, day.zenith_color.x, day.zenith_color.y, day.zenith_color.z);
    glUniform3f(u_sky_sun_dir_, day.sun_dir.x, day.sun_dir.y, day.sun_dir.z);
    glUniform3f(u_sky_sun_glow_col_, day.sun_glow_color.x, day.sun_glow_color.y,
                day.sun_glow_color.z);
    glUniform1f(u_sky_sun_glow_str_, day.sun_glow_strength);
    glUniform1f(u_sky_star_str_, day.star_strength);
    // Space: the planet the backdrop shows hangs below the floating field,
    // north-west of it, where the default camera sees it past the rock.
    const bool clouds = land_->clouds || backdrop_ == PropOverride::Backdrop::Clouds || over_clouds_ || (relief_land_ && relief_shown_ < 1.0f);
    glUniform3f(u_sky_clouds_, camera.eye.x, camera.eye.z, clouds ? 1.0f : 0.0f);
    glUniform1f(u_sky_drift_, static_cast<float>(glow_frames_ % 864000u) * 0.05f);
    glUniform1f(u_sky_space_, space_.active ? 1.0f : 0.0f);
    const Vec3 planet_dir = normalize(Vec3{-0.62f, -0.42f, -0.66f});
    glUniform3f(u_sky_planet_dir_, planet_dir.x, planet_dir.y, planet_dir.z);
    const float planet = space_.planet ? 1.0f : 0.0f;
    glUniform3f(u_sky_planet_light_, space_.planet_light.x * planet, space_.planet_light.y * planet,
                space_.planet_light.z * planet);
    glUniform3f(u_sky_planet_dark_, space_.planet_dark.x * planet, space_.planet_dark.y * planet,
                space_.planet_dark.z * planet);
    glUniform3f(u_sky_lava_, space_.lava.x, space_.lava.y, space_.lava.z);
    glUniform3f(u_sky_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    glUniform3f(u_sky_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);
    glDisable(GL_DEPTH_TEST);
    glDepthMask(GL_FALSE);
    glDisable(GL_CULL_FACE);
    glDisable(GL_BLEND);
    atmo_quad_.draw();
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
}

void Renderer::upload_vista(const std::vector<Vertex>& verts, VistaMesh* to) {
    // Geometry is emitted in map order. Short runs have tight bounds
    // even at the edge of a grove or along a mountain ridge.
    to->ranges.clear();
    constexpr std::size_t batch = 256 * 4;
    for (std::size_t i = 0; i < verts.size(); i += batch) {
        const auto end = std::min(i + batch, verts.size());
        Vec3 lo{verts[i].x, verts[i].y, verts[i].z}, hi = lo;
        // A ridge or crown can peak at any corner.
        for (std::size_t j = i + 1; j < end; ++j) {
            const auto& v = verts[j];
            lo = {std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z)};
            hi = {std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z)};
        }
        to->ranges.push_back({lo, hi, static_cast<int>(end / 4 * 6)});
    }
    if (!verts.empty()) to->mesh.upload_packed_quads(verts);
}

void Renderer::draw_vista(const VistaMesh& vista, const Vec3& origin, const Camera& camera) {
    glUniform3f(u_vista_origin_, origin.x, origin.y, origin.z);
    int first = 0, end = 0;
    for (const auto& range : vista.ranges) {
        if (!aabb_visible(camera.view_proj, range.lo - origin, range.hi - origin)) {
            if (end > first) vista.mesh.draw_range(first, end - first);
            first = range.end;
        }
        end = range.end;
    }
    if (end > first) vista.mesh.draw_range(first, end - first);
}

void Renderer::draw_distant_vista(const ParallaxVista& vista, std::uint64_t of, const Vec3& at, const HeightModel& heights, std::uint64_t area,
                                  float origin_x, float origin_z, const Camera& camera, const DayLighting& day,
                                  const float pal_scale[3], const float pal_bias[3]) {
    vista_shader_.use();
    if (vista_.of != of || vista_.kind != vista.kind) {
        const auto start = std::chrono::steady_clock::now();
        std::vector<Vertex> verts;
        build_distant_vista(vista, &verts);
        upload_vista(verts, &vista_);
        glUniform2f(vista_shader_.uniform("uCenter"), (vista.map_x0 + vista.map_x1) * .5f,
                    (vista.map_z0 + vista.map_z1) * .5f);
        vista_.of = of;
        vista_.kind = vista.kind;
        std::fprintf(stderr, "[vista] kind %d, %zu vertices, built in %.2f ms\n", static_cast<int>(vista.kind), verts.size(),
                     std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count());
    }
    if (vista_core_.of != area || vista_core_.kind != vista.kind) {
        std::vector<Vertex> verts;
        if (vista.kind == VistaKind::Canyon) vista::cliff_core(heights, &verts);
        upload_vista(verts, &vista_core_);
        vista_core_.of = area;
        vista_core_.kind = vista.kind;
    }
    glUniformMatrix4fv(u_vista_proj_, 1, GL_FALSE, &camera.view_proj.m[0][0]);
    glUniform3f(u_vista_eye_, camera.eye.x, camera.eye.y, camera.eye.z);
    glUniform3f(u_vista_horizon_, day.fog_color.x, day.fog_color.y, day.fog_color.z);
    glUniform3f(u_vista_zenith_, day.zenith_color.x, day.zenith_color.y, day.zenith_color.z);
    glUniform3fv(u_vista_scale_, 1, pal_scale);
    glUniform3fv(u_vista_bias_, 1, pal_bias);
    upload_light_uniforms(vista_light_, day, {}, 0.0f);
    glUniform1f(vista_light_.window_glow, day.window_glow);
    glEnable(GL_CULL_FACE);
    glCullFace(GL_BACK);
    draw_vista(vista_, {origin_x - at.x, -at.y, origin_z - at.z}, camera);
    draw_vista(vista_core_, {origin_x, 0.0f, origin_z}, camera);
    glDisable(GL_CULL_FACE);
}

void Renderer::draw_parallax_relief(float origin_x, float origin_z,
                                    const Vec3& focus, const Camera& camera, const DayLighting& day,
                                    const float fog_color[3], const float pal_scale[3],
                                    const float pal_bias[3]) {
    if (!relief_land_ || relief_shown_ <= 0.0f) return;
    constexpr float kTile = static_cast<float>(ParallaxLand::kSize) * kReliefScale;
    // It lies still in the world, its parallax comes from the perspective: as the game has it with
    // its camera at the corner of the overlook's map.
    const float anchor_x = relief_at_.x + 0.5f * static_cast<float>(kScreenWidth) * (1.0f - kReliefScale);
    const float anchor_z = relief_at_.z + 0.5f * static_cast<float>(kScreenHeight) * (1.0f - kReliefScale) - kReliefDepth;
    const float bottom = relief_at_.y - kReliefDepth;
    if (relief_hash_ != relief_land_->hash || !relief_tex_) {
        keep_relief_picture();
        std::vector<Vertex> verts;
        build_parallax_relief(*relief_land_, &verts);
        relief_mesh_.ensure(GpuMesh::Layout::Basic);
        relief_mesh_.upload(verts);
        relief_hash_ = relief_land_->hash;
    }

    constexpr float kFogNear = 420.0f, kFogFar = 1480.0f;
    PointLightSet no_lights;
    mesh_shader_.use();
    glUniformMatrix4fv(u_mesh_view_proj_, 1, GL_FALSE, &camera.view_proj.m[0][0]);
    glUniform3f(u_mesh_camera_, camera.eye.x, camera.eye.y, camera.eye.z);
    glUniform3f(u_mesh_eye_, camera.eye.x, camera.eye.y, camera.eye.z);
    glUniform1f(u_mesh_depth_bias_, 0.0f);
    glUniform3f(u_mesh_fog_color_, fog_color[0], fog_color[1], fog_color[2]);
    glUniform3fv(u_mesh_fog_zenith_, 1, fog_zenith_);
    glUniform1f(u_mesh_fog_density_, 1.0f);
    glUniform1f(u_mesh_fog_near_, kFogNear);
    glUniform1f(u_mesh_fog_far_, kFogFar);
    glUniform1i(u_mesh_tex_, 0);
    glUniform1i(u_mesh_shadow_map_, 1);
    glUniform1f(u_mesh_shadow_, 0.0f);
    glUniform1f(u_mesh_alpha_cutoff_, 0.0f);
    glUniform1f(u_mesh_alpha_, 1.0f);
    glUniform1f(u_mesh_fade_, relief_shown_);
    glUniform3f(u_mesh_near_fade_, 0.0f, 0.0f, 0.0f);
    glUniform3f(u_mesh_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    glUniform3f(u_mesh_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);
    glUniform1i(u_mesh_lit_mode_, 1);
    upload_light_uniforms(u_mesh_light_, day, no_lights, 0.0f);
    // The art has no glass: no copy of it may light up at night.
    if (u_mesh_light_.window_glow >= 0) glUniform1f(u_mesh_light_.window_glow, 0.0f);
    if (u_mesh_light_.win_count >= 0) glUniform1i(u_mesh_light_.win_count, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, relief_tex_);
    const float fx = focus.x + origin_x, fz = focus.z + origin_z;
    const float top = bottom + kReliefScale * *std::max_element(relief_land_->height.begin(), relief_land_->height.end());
    auto draw_row = [&](GpuMesh& mesh, float z0, float depth) {
        const float nz = std::max({z0 - fz, fz - (z0 + depth), 0.0f});
        if (nz > kFogFar) return;
        const int i0 = static_cast<int>(std::floor((fx - kFogFar - anchor_x) / kTile));
        const int i1 = static_cast<int>(std::floor((fx + kFogFar - anchor_x) / kTile));
        for (int i = i0; i <= i1; ++i) {
            const float x0 = anchor_x + static_cast<float>(i) * kTile;
            const float nx = std::clamp(fx, x0, x0 + kTile) - fx;
            if (nx * nx + nz * nz > kFogFar * kFogFar) continue;
            const Vec3 lo{x0 - origin_x, bottom, z0 - origin_z};
            if (!aabb_visible(camera.view_proj, lo, {lo.x + kTile, top, lo.z + depth})) continue;
            glUniform3f(u_mesh_offset_, lo.x, lo.y, lo.z);
            mesh.draw();
        }
    };
    const int j0 = static_cast<int>(std::floor((fz - kFogFar - anchor_z) / kTile));
    const int j1 = static_cast<int>(std::floor((fz + kFogFar - anchor_z) / kTile));
    for (int j = j0; j <= j1; ++j) draw_row(relief_mesh_, anchor_z + static_cast<float>(j) * kTile, kTile);
    glUniform1f(u_mesh_fade_, 1.0f);
}

// Damage numbers are overlay sprites like the health bar, 8 px high, but the game puts them
// over whoever was hit. They belong where that one stands in the 3D view.
void Renderer::place_numbers(const std::vector<ActorDraw>& actors, const WorldMap& world, const Camera& camera,
                             float origin_x, float origin_z, std::vector<UiDraw>* ui) const {
    // Keep any cap piece abutting a solid 8 px HUD bar (e.g. a multi-sprite
    // boss health bar) pinned to the HUD alongside it.
    bool grew = true;
    while (grew) {
        grew = false;
        for (UiDraw& a : *ui) {
            if (a.role != SpriteRole::Hud || a.h != 8 || a.hud_bar) continue;
            for (const UiDraw& b : *ui) {
                if (b.role != SpriteRole::Hud || b.h != 8 || !b.hud_bar || a.y != b.y) continue;
                if (a.x + a.w == b.x || b.x + b.w == a.x) {
                    a.hud_bar = true;
                    grew = true;
                    break;
                }
            }
        }
    }
    int vx, vy, vw, vh;
    game_rect(&vx, &vy, &vw, &vh);
    for (UiDraw& d : *ui) {
        if (d.role != SpriteRole::Hud || d.h != 8 || d.hud_bar) continue;
        const float cx = static_cast<float>(d.x) + static_cast<float>(d.w) * 0.5f, cy = static_cast<float>(d.y) + 4.0f;
        const ActorDraw* hit = nullptr;
        float nearest = 48.0f;
        for (const ActorDraw& a : actors) {
            if (a.ground_pad || a.on_prop || a.offscreen || a.fixture || cy > a.seen_y) continue;
            const float off = std::abs(cx - a.seen_x) + std::abs(cy - (a.seen_y - static_cast<float>(a.art_h)));
            if (off >= nearest) continue;
            nearest = off;
            hit = &a;
        }
        // Who was beaten is gone before the number is: it stays over the ground there.
        constexpr float kOver = 34.0f;
        const float foot = hit ? hit->seen_y : cy + kOver;
        const StandPoint ground = heights_.stand_point(static_cast<float>(world.camera_x()) + cx, static_cast<float>(world.camera_y()) + foot);
        const Vec3 at{(hit ? hit->x + cx - hit->seen_x : static_cast<float>(world.camera_x()) + cx) - origin_x,
                      (hit ? hit->y : ground.y) + foot - cy, (hit ? hit->z : ground.z) - origin_z};
        const auto& m = camera.view_proj.m;
        const auto row = [&](int r) { return m[0][r] * at.x + m[1][r] * at.y + m[2][r] * at.z + m[3][r]; };
        const float w = row(3);
        if (w <= 1.0f) continue;
        const float px = (row(0) / w * 0.5f + 0.5f) * static_cast<float>(width_), py = (0.5f - row(1) / w * 0.5f) * static_cast<float>(height_);
        d.shift_x = (px - static_cast<float>(vx)) * static_cast<float>(kScreenWidth) / static_cast<float>(vw) - cx;
        d.shift_y = (py - static_cast<float>(vy)) * static_cast<float>(kScreenHeight) / static_cast<float>(vh) - cy;
    }
}

void Renderer::draw_hud_overlay(const std::vector<UiDraw>& ui) {
    if (ui.empty()) return;
    std::vector<UiDraw> sorted = ui;
    std::sort(sorted.begin(), sorted.end(), [](const UiDraw& a, const UiDraw& b) {
        if (a.priority != b.priority) return a.priority > b.priority;
        return a.oam_index > b.oam_index;
    });
    std::vector<Vertex> quads;
    quads.reserve(sorted.size() * 6);
    for (const UiDraw& d : sorted) {
        const UvRect uv = sheet_.uv(d.rect);
        const float x0 = static_cast<float>(d.x) + d.shift_x, y0 = static_cast<float>(d.y) + d.shift_y;
        const float x1 = x0 + d.rect.w, y1 = y0 + d.rect.h;
        push_quad(quads, Vertex{x0, y0, 0, uv.u0, uv.v0, 1}, Vertex{x1, y0, 0, uv.u1, uv.v0, 1},
                  Vertex{x1, y1, 0, uv.u1, uv.v1, 1}, Vertex{x0, y1, 0, uv.u0, uv.v1, 1});
    }
    int vx, vy, vw, vh;
    game_rect(&vx, &vy, &vw, &vh);
    glViewport(vx, vy, vw, vh);
    glDisable(GL_DEPTH_TEST);
    const Mat4 ortho = Mat4::ortho(0, kScreenWidth, kScreenHeight, 0, -1, 1);
    glUniformMatrix4fv(u_mesh_view_proj_, 1, GL_FALSE, &ortho.m[0][0]);
    glUniform1i(u_mesh_lit_mode_, 0);
    glUniform1f(u_mesh_fog_density_, 0.0f);
    glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
    glUniform1f(u_mesh_depth_bias_, 0.0f);
    glUniform3f(u_mesh_pal_scale_, 1.0f, 1.0f, 1.0f);
    glUniform3f(u_mesh_pal_bias_, 0.0f, 0.0f, 0.0f);
    overlay_mesh_.upload(quads);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    for (std::size_t i = 0; i < sorted.size(); ++i) {
        glUniform1f(u_mesh_alpha_, sorted[i].alpha);
        overlay_mesh_.draw_range(static_cast<int>(i * 6), 6);
    }
    glDisable(GL_BLEND);
    glUniform1f(u_mesh_alpha_, 1.0f);
    glEnable(GL_DEPTH_TEST);
    glViewport(0, 0, width_, height_);
}

void Renderer::draw_dialogue_overlay(const DialogueLayout& dialogue,
                                     const DialogueShakeOutput& shake,
                                     const float pal_scale[3], const float pal_bias[3]) {
    if (!dialogue.active || dialogue.panels.empty()) return;

    int vx, vy, vw, vh;
    game_rect(&vx, &vy, &vw, &vh);
    glViewport(vx, vy, vw, vh);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);

    dialogue_shader_.use();
    const Mat4 ortho = Mat4::ortho(0, kScreenWidth, kScreenHeight, 0, -1, 1);
    glUniformMatrix4fv(u_dlg_view_proj_, 1, GL_FALSE, &ortho.m[0][0]);
    glUniform1i(u_dlg_content_tex_, 0);
    glUniform1i(u_dlg_watermark_tex_, 1);
    glUniform1f(u_dlg_opacity_, 0.90f);
    glUniform1f(u_dlg_shout_, shake.intensity);
    glUniform3f(u_dlg_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    glUniform3f(u_dlg_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);

    constexpr float kShadowPad = 4.0f;
    std::vector<Vertex> quad;
    quad.reserve(6);
    for (const DialoguePanel& p : dialogue.panels) {
        if (p.w <= 0 || p.h <= 0 || p.content_rgba.empty()) continue;

        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, dialogue_content_tex_);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, p.w, p.h, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                     p.content_rgba.data());

        if (p.is_text_box && !p.watermark_mask.empty()) {
            glActiveTexture(GL_TEXTURE1);
            glBindTexture(GL_TEXTURE_2D, dialogue_watermark_tex_);
            glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
            glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, p.w, p.h, 0, GL_RED, GL_UNSIGNED_BYTE,
                         p.watermark_mask.data());
            glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
        }

        glUniform2f(u_dlg_size_, static_cast<float>(p.w), static_cast<float>(p.h));
        glUniform1i(u_dlg_mode_, p.is_text_box ? 0 : 1);
        glUniform1f(u_dlg_alpha_, p.alpha);
        glUniform1f(u_dlg_shout_, p.can_shake ? shake.intensity : 0.0f);
        glUniform3f(u_dlg_fill_, p.fill_rgb[0] / 255.0f, p.fill_rgb[1] / 255.0f, p.fill_rgb[2] / 255.0f);
        glUniform3f(u_dlg_watermark_, p.watermark_rgb[0] / 255.0f, p.watermark_rgb[1] / 255.0f,
                    p.watermark_rgb[2] / 255.0f);

        const float dw = p.draw_w > 0.0f ? p.draw_w : static_cast<float>(p.w);
        const float dh = p.draw_h > 0.0f ? p.draw_h : static_cast<float>(p.h);
        const float sx = dw / static_cast<float>(p.w);
        const float sy = dh / static_cast<float>(p.h);
        const float bx = (p.draw_w > 0.0f ? p.draw_x : static_cast<float>(p.x)) +
                         (p.can_shake ? shake.box_dx : 0.0f);
        const float by = (p.draw_h > 0.0f ? p.draw_y : static_cast<float>(p.y)) +
                         (p.can_shake ? shake.box_dy : 0.0f);
        const float x0 = bx - kShadowPad * sx;
        const float y0 = by - kShadowPad * sy;
        const float x1 = bx + dw + kShadowPad * sx;
        const float y1 = by + dh + kShadowPad * sy;
        const float u0 = -kShadowPad;
        const float v0 = -kShadowPad;
        const float u1 = static_cast<float>(p.w) + kShadowPad;
        const float v1 = static_cast<float>(p.h) + kShadowPad;

        quad.clear();
        push_quad(quad, Vertex{x0, y0, 0.0f, u0, v0, 1.0f}, Vertex{x1, y0, 0.0f, u1, v0, 1.0f},
                  Vertex{x1, y1, 0.0f, u1, v1, 1.0f}, Vertex{x0, y1, 0.0f, u0, v1, 1.0f});
        overlay_mesh_.upload(quad);
        overlay_mesh_.draw();
    }

    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, sheet_.texture());
    glDisable(GL_BLEND);
    glEnable(GL_DEPTH_TEST);
    glViewport(0, 0, width_, height_);
    mesh_shader_.use();
}

// Glass goes over everything solid, the farthest first, and hides nothing itself.
// Expects the opaque mesh shader bound for the frame.
void Renderer::draw_glass(const Vec3& eye, std::vector<GlassDraw>* glass) {
    auto away = [&](const GlassDraw& g) { return dot(g.at - eye, g.at - eye); };
    std::sort(glass->begin(), glass->end(), [&](const GlassDraw& a, const GlassDraw& b) { return away(a) > away(b); });
    glEnable(GL_CULL_FACE);
    glCullFace(GL_BACK);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);
    for (const GlassDraw& g : *glass) {
        glBindTexture(GL_TEXTURE_2D, g.palette_tex);
        glUniform3f(u_omesh_offset_, g.at.x, g.at.y, g.at.z);
        set_turn(u_omesh_turn_, g.turn_deg);
        g.mesh->draw_glass();
    }
    set_turn(u_omesh_turn_, 0.0f);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
}

// Tiles, terrain, neighbours and trees as this frame needs them.
void Renderer::prepare_world(VoxelFrame& f) {
    static const bool profile = env::profile();
    const auto t0 = std::chrono::steady_clock::now();
    f.pal = palette_resolver_.resolve(f.snapshot);
    last_palette_faded_ = f.pal.bg_faded || f.pal.obj_faded;
    // Suppress a dark palette ramp across a stitched outdoor seam so the
    // walker crosses in unbroken daylight. White flashes
    // (bias > 0.05) and non-ROM palettes fade normally.
    const bool dark_fade =
        f.pal.from_rom &&
        f.pal.bg_bias[0] <= 0.05f && f.pal.bg_bias[1] <= 0.05f && f.pal.bg_bias[2] <= 0.05f &&
        f.pal.obj_bias[0] <= 0.05f && f.pal.obj_bias[1] <= 0.05f && f.pal.obj_bias[2] <= 0.05f;
    f.mask_fade = f.options.suppress_fade && dark_fade && (f.pal.bg_faded || f.pal.obj_faded);
    if (f.mask_fade) {
        f.pal.bg_faded = false;
        f.pal.obj_faded = false;
        for (int c = 0; c < 3; ++c) {
            f.pal.bg_scale[c] = 1.0f;
            f.pal.bg_bias[c] = 0.0f;
            f.pal.obj_scale[c] = 1.0f;
            f.pal.obj_bias[c] = 0.0f;
        }
    }
    const std::uint64_t tiles_before = tiles_.version();
    update_tiles(f.snapshot, f.scene, f.world, f.pal.bg_faded ? f.pal.master.data() : nullptr,
                 f.mask_fade ? f.pal.master.data() : nullptr);
    f.stages.mark("tiles");
    const auto t1 = std::chrono::steady_clock::now();
    // Identify a new area's stitched seams and camera handoff before building
    // its terrain so edges toward stitched maps never dither, without paying
    // for neighbour mesh builds up front.
    if (f.world.area() != terrain_area_) prepare_neighbor_links(f.snapshot, f.scene, f.world, f.options);
    f.stages.mark("links");
    space_ = detect_space_backdrop(f.scene, f.snapshot, f.world);
    // Read before the terrain, whose rim it changes (HeightModel::solve).
    look_below(f.snapshot, f.scene, f.world, f.pal);
    f.stages.mark("backdrop");
    refresh_materials(f.snapshot, f.world, f.pal);
    f.stages.mark("materials");
    refresh_plans(f.pal.from_rom ? f.pal.master.data() : f.snapshot.palette.data());
    f.stages.mark("plans");
    update_terrain(f.world, f.options);
    f.stages.mark("terrain");
    if (f.mask_fade && heights_.indoors()) {
        f.mask_fade = false;
        f.pal = palette_resolver_.resolve(f.snapshot);
        update_tiles(f.snapshot, f.scene, f.world, f.pal.bg_faded ? f.pal.master.data() : nullptr, nullptr);
    }
    update_neighbors(f.snapshot, f.scene, f.world, f.pal, f.options, last_rebuild_ms_ > 0.0);
    update_neighbor_animations(f.snapshot);
    f.stages.mark("neighbours");
    if (!terrain_async_ && !stitched_rects_.empty()) {
        // Captures render once: refresh the active area's seam frontier now that
        // stitched neighbor edges are known.
        update_terrain(f.world, f.options);
    }
    if (tree_models_.collect(!tree_models_.async())) upload_tree_models();
    f.stages.mark("trees");
    const auto t2 = std::chrono::steady_clock::now();
    if (profile && (tiles_.version() != tiles_before || last_rebuild_ms_ > 0.0)) {
        std::fprintf(stderr, "[profile] tiles %.2f ms%s, terrain %.2f ms (%zu verts)\n",
                     std::chrono::duration<double, std::milli>(t1 - t0).count(),
                     tiles_.version() != tiles_before ? " (rebuilt)" : "",
                     std::chrono::duration<double, std::milli>(t2 - t1).count(),
                     terrain_cpu_.vertices.size());
    }
}

// Takes the text box and its portrait out of the interface; they are drawn anew.
DialogueLayout Renderer::take_dialogue(std::vector<UiDraw>* ui) {
    DialogueLayout dialogue;
    std::vector<DialogueSpriteInput> dlg_in;
    std::vector<std::size_t> dlg_ui_idx;
    for (std::size_t i = 0; i < ui->size(); ++i) {
        if (!(*ui)[i].rgba.empty()) {
            dlg_in.push_back({(*ui)[i].x, (*ui)[i].y, (*ui)[i].w, (*ui)[i].h, (*ui)[i].scale_x, (*ui)[i].scale_y,
                              (*ui)[i].oam_index, (*ui)[i].alpha, (*ui)[i].rgba.data()});
            dlg_ui_idx.push_back(i);
        }
    }
    if (!dlg_in.empty()) {
        dialogue = analyze_dialogue(dlg_in);
        if (dialogue.active) {
            std::vector<bool> drop(ui->size(), false);
            for (std::size_t k = 0; k < dlg_ui_idx.size(); ++k) {
                if (dialogue.consumed[k]) drop[dlg_ui_idx[k]] = true;
            }
            std::vector<UiDraw> kept;
            kept.reserve(ui->size());
            for (std::size_t i = 0; i < ui->size(); ++i) {
                if (!drop[i]) kept.push_back(std::move((*ui)[i]));
            }
            *ui = std::move(kept);
        }
    }
    return dialogue;
}

// Where the game's own view is.
void Renderer::place_view(VoxelFrame& f) {
    float follow_dx = 0.0f, follow_dy = 0.0f;
    // Across a stitched seam the view goes on from where it was, if it was drawn just now.
    constexpr std::uint32_t kLoads = 90;  // frames a map takes to come at the most
    const std::uint32_t seen_frame = f.snapshot.frame - f.options.unseen_frames;
    f.since = seen_frame - drawn_frame_;
    f.handoff = handoff_.valid && handoff_.area == f.world.area() && f.since <= kLoads;
    if (f.options.stitch_maps) stitched_follow_shift(f.scene, f.handoff, static_cast<int>(std::min(f.since, kLoads)), &follow_dx, &follow_dy);
    place_below(f.world);
    ease_relief(f.since);
    drawn_frame_ = seen_frame;
    f.screen_cx =
        static_cast<float>(f.world.camera_x()) + static_cast<float>(kScreenWidth) * 0.5f + follow_dx;
    f.screen_cy =
        static_cast<float>(f.world.camera_y()) + static_cast<float>(kScreenHeight) * 0.5f + follow_dy;
    view_x_ = f.screen_cx;
    view_y_ = f.screen_cy;
    f.screen_lift = stand_on_land(f.world, f.screen_cx, f.screen_cy).y / 8.0f;
}

Renderer::ActorDraw* Renderer::find_player(std::vector<ActorDraw>& actors) {
    ActorDraw* player = nullptr;
    for (ActorDraw& a : actors) {
        // A solid prop (a boulder) can sit nearer the screen centre than the
        // walker while the game's camera lags him; it is never the player,
        // nor is an attack.
        if (a.ground_pad || a.offscreen || a.energy || (a.model && a.model->solid)) continue;
        if (!player || a.screen_dist < player->screen_dist) player = &a;
    }
    // The game's walker object outranks "nearest the centre": the game's
    // camera stops at room edges, so an NPC can stand nearer the centre.
    // What he gathers in his hands lies over him and passes for him too.
    for (ActorDraw& a : actors) {
        if (a.player && !a.ground_pad && !a.energy && !(a.model && a.model->solid)) {
            return &a;
        }
    }
    return player;
}

AutoCameraOutput Renderer::follow_player(VoxelFrame& f) {
    bool in_dialogue = false;
    for (const Sprite& s : f.scene.sprites) {
        if (s.role == SpriteRole::Dialogue) {
            in_dialogue = true;
            break;
        }
    }

    AutoCameraInput ac_in;
    ac_in.enabled = f.options.auto_camera && !first_person(f.options.camera.distance);
    ac_in.follow_player = f.options.follow_player;
    ac_in.indoors = !f.outdoors;
    ac_in.in_dialogue = in_dialogue;
    ac_in.paused = f.options.paused;
    ac_in.manual_yaw = f.options.manual_yaw;
    ac_in.area = f.world.area();
    ac_in.has_player = f.player != nullptr;
    if (f.player) {
        ac_in.player_art_x = f.player->x;
        ac_in.player_art_y = f.player->z - heights_.depth_shift_px(f.player->ground_y);
        ac_in.player_lift = f.player->ground_y / 8.0f;
    }
    ac_in.screen_art_x = f.screen_cx;
    ac_in.screen_art_y = f.screen_cy;
    ac_in.screen_lift = f.screen_lift;
    ac_in.base = f.options.camera;

    std::vector<AutoCameraObstacleBox> prop_boxes;
    if (f.options.auto_camera && f.world.valid() && !prop_draws_.empty()) {
        prop_boxes.reserve(prop_draws_.size());
        for (const PropDraw& p : prop_draws_) {
            if (p.near_fade || p.roof || p.fade < 0.5f) continue;
            const auto it = prop_meshes_.find(p.key);
            if (it == prop_meshes_.end()) continue;
            if (it->second.hi.y - it->second.lo.y < 16.0f) continue;
            const Vec3 pos{p.x, p.y, p.z};
            prop_boxes.push_back({it->second.lo + pos, it->second.hi + pos});
        }
    }
    AutoCameraWorld ac_world;
    ac_world.on_plan = heights_.planned();
    if (f.world.valid() && !terrain_cpu_.surface_top.empty()) {
        ac_world.origin_x = terrain_cpu_.origin_x;
        ac_world.origin_z = terrain_cpu_.origin_z;
        ac_world.base_y = terrain_cpu_.base_y;
        ac_world.grid_w = terrain_cpu_.grid_w;
        ac_world.grid_h = terrain_cpu_.grid_h;
        ac_world.surface_top = terrain_cpu_.surface_top.data();
    }
    ac_world.props = prop_boxes.empty() ? nullptr : prop_boxes.data();
    ac_world.prop_count = prop_boxes.size();

    if (f.handoff) auto_camera_.carry(handoff_.art_x, handoff_.art_y, f.world.area());
    handoff_.valid = false;
    AutoCameraOutput ac_out = auto_camera_.update(ac_in, ac_world);
    if (f.options.camera.distance < kShoulder) {  // it follows, but go_near() keeps the walls out of the way
        ac_out.camera.distance = f.options.camera.distance;
        ac_out.camera.pitch_deg = f.options.camera.pitch_deg;
    }
    return ac_out;
}

void Renderer::aim_camera(VoxelFrame& f, const AutoCameraOutput& ac_out) {
    // The view state and the replay keep the distance asked for; the edge
    // clamp below only changes the one drawn from.
    active_camera_ = ac_out.camera;
    f.cam_settings = ac_out.camera;

    f.origin_x = static_cast<float>(terrain_cpu_.origin_x);
    f.origin_z = static_cast<float>(terrain_cpu_.origin_z);
    const float lift_px = ac_out.lift * 8.0f;
    f.focus = {ac_out.art_x - f.origin_x, lift_px, ac_out.art_y + heights_.depth_shift_px(lift_px) - f.origin_z};
    // Onto a deck it goes along the line of sight of the picture: nothing jumps.
    const float deck = deck_at(ac_out.art_x, ac_out.art_y);
    deck_lift_ = deck_area_ == f.world.area() ? deck_lift_ + (deck - deck_lift_) * 0.12f : deck;
    deck_area_ = f.world.area();
    f.focus.y += deck_lift_;
    f.focus.z += deck_lift_;
    f.focus.x += f.options.shift_x;
    f.focus.z += f.options.shift_z;
    if (f.player && closeness(f.cam_settings.distance) > 0.0f) go_near(*f.player, closeness(f.cam_settings.distance), f.origin_x, f.origin_z, &f.focus, &f.cam_settings);
    const float aspect = static_cast<float>(width_) / static_cast<float>(height_);
    f.weather = detect_weather(f.scene, f.world);
    // Zooming out by a map's edge stops where the view would show its edge
    // fill, though never nearer than the default: the limit eases in and
    // out as the walker nears and leaves the edge, and is taken whole on a
    // new area unless walked into across a seam.
    if (!heights_.indoors() && f.world.edge_filled()) {
        const float limit = edge_zoom_limit(f.world, f.focus, aspect, ac_out.camera, f.origin_x, f.origin_z,
                                            f.weather, f.options.terrain.mesh_radius);
        if ((zoom_limit_area_ != f.world.area() && !f.handoff) || zoom_limit_ <= 0.0f) {
            zoom_limit_ = limit;
        } else {
            zoom_limit_ += (limit - zoom_limit_) * (limit < zoom_limit_ ? 0.25f : 0.08f);
        }
        zoom_limit_area_ = f.world.area();
        f.cam_settings.distance = std::min(f.cam_settings.distance, zoom_limit_);
    } else {
        zoom_limit_ = 0.0f;
    }
    f.camera = build_camera(f.focus, aspect, f.cam_settings);
    if (f.dialogue_shake.cam_dx != 0.0f || f.dialogue_shake.cam_dy != 0.0f) {
        const Vec3 shaken_focus =
            f.focus + f.camera.right * f.dialogue_shake.cam_dx + f.camera.up * f.dialogue_shake.cam_dy;
        f.camera = build_camera(shaken_focus, aspect, f.cam_settings);
    }
}

// Fog, sun and sky.
void Renderer::set_light(VoxelFrame& f) {
    // Rooms keep a fixed band: their dark fog frames the unexplored void
    // around a small floor, which the ground-extent band would push away. It
    // lies as far off as over the default view however near the camera is (out
    // of his own eyes a hall was dark from its middle on), and further with the
    // render distance.
    const float sight = far_sight(f.options.terrain.mesh_radius);
    const float from = std::max(f.cam_settings.distance, kDefaultDistance);
    f.fog_near = from + 70.0f + 130.0f * sight;
    f.fog_far = from + 330.0f + 450.0f * sight;
    if (f.vista.active()) {
        f.fog_near = f.cam_settings.distance + 280.0f;
        f.fog_far = f.cam_settings.distance + 950.0f;
    } else if (f.outdoors) {
        const float reach = f.world.edge_filled()
                                ? void_reach(f.world, f.camera, f.focus, heights_.depth_shift_px(f.focus.y), f.camera.aspect,
                                             f.origin_x, f.origin_z, 4000.0f)
                                : 4000.0f;
        outdoor_fog(f.camera, f.focus, f.cam_settings.distance, f.weather.hazy(), f.weather.eva,
                    f.options.terrain.mesh_radius, reach, &f.fog_near, &f.fog_far);
    }
    // Space has no day: a fixed mid-morning sun lights the rock from the
    // east (long enough shadows to read its relief) against a black void.
    f.day = compute_day_lighting(f.outdoors, space_.active ? kSpaceHour : f.options.time_of_day,
                                           f.weather.hazy(), f.weather.eva);
    if (space_.active && f.day.outdoors) {
        f.day.fog_color = {0.012f, 0.012f, 0.03f};
        f.day.zenith_color = f.day.fog_color;
        f.day.star_strength = 1.0f;
        f.day.sun_glow_color = {1.0f, 0.96f, 0.88f};
        f.day.sun_glow_strength = 0.9f;
        f.day.window_glow = 0.0f;
    }
    f.fog_color[0] = f.day.fog_color.x;
    f.fog_color[1] = f.day.fog_color.y;
    f.fog_color[2] = f.day.fog_color.z;
    // Above eye level the sky behind far art rises to its zenith colour
    // (sky.frag); fog there takes the sky's colour along the view ray, else
    // a far crown seen against blue sky fogs into a pale horizon-coloured
    // ghost. Indoors the zenith is the fog colour.
    const Vec3 zenith = f.day.outdoors ? f.day.zenith_color : f.day.fog_color;
    fog_zenith_[0] = zenith.x;
    fog_zenith_[1] = zenith.y;
    fog_zenith_[2] = zenith.z;
    if (f.pal.bg_faded) {
        for (int c = 0; c < 3; ++c) {
            f.fog_color[c] = std::clamp(f.fog_color[c] * f.pal.bg_scale[c] + f.pal.bg_bias[c], 0.0f, 1.0f);
            fog_zenith_[c] = std::clamp(fog_zenith_[c] * f.pal.bg_scale[c] + f.pal.bg_bias[c], 0.0f, 1.0f);
        }
    }
}

// Collect warm local spill lights from nearby glowing building windows.
// Each window has a lamp of its own (WindowLamp.h): its pane and its
// spill follow it, out of step with every other window. The clock wraps
// after four hours, before single floats lose the flutter's precision.
void Renderer::light_windows(VoxelFrame& f) {
    ++glow_frames_;
    f.glow_time = static_cast<float>(glow_frames_ % (60u * 60u * 60u * 4u)) / 60.0f;
    f.window_glow = f.day.window_glow;
    f.point_lights.glow_time = f.glow_time;
    f.point_lights.origin_x = f.origin_x;
    f.point_lights.origin_z = f.origin_z;
    const bool glow_on = f.day.outdoors && f.day.window_glow > 0.01f && f.world.valid();
    if (glow_on && terrain_cpu_.has_building_walls) f.point_lights.glass_glow = f.window_glow;
    const bool terrain_lights = glow_on && terrain_cpu_.has_building_walls;
    if (glow_on && (!prop_draws_.empty() || terrain_lights)) {
        struct CandLight {
            float dist2 = 0.0f;
            Vec3 pos{};
            Vec3 normal{};
            float radius = 0.0f;
            float strength = 0.0f;
        };
        std::vector<CandLight> cands;
        for (const PropDraw& p : prop_draws_) {
            if (!p.has_windows || p.fade < 0.2f) continue;
            const auto it = prop_meshes_.find(p.key);
            if (it == prop_meshes_.end() || it->second.window_lights.empty()) continue;
            const Vec3 off{p.x - f.origin_x, p.y, p.z - f.origin_z};
            for (const WindowLight& wl : it->second.window_lights) {
                const Vec3 wp = wl.pos + off;
                const Vec3 d = wp - f.focus;
                const float d2 = dot(d, d);
                if (d2 > 360.0f * 360.0f) continue;
                const float lamp = window_lamp::level(prop_window_seed(p, wl), f.glow_time);
                cands.push_back({d2, wp, wl.normal, wl.radius * kSpillReach,
                                 wl.strength * kSpillGain * lamp * f.window_glow * p.fade});
            }
        }
        if (terrain_lights) {
            for (const WindowLight& wl : terrain_window_lights()) {
                const Vec3 d = wl.pos - f.focus;
                const float d2 = dot(d, d);
                if (d2 > 360.0f * 360.0f) continue;
                const float lamp = window_lamp::level(wl.seed, f.glow_time);
                cands.push_back({d2, wl.pos, wl.normal, wl.radius * kSpillReach,
                                 wl.strength * kSpillGain * lamp * f.window_glow});
            }
        }
        std::sort(cands.begin(), cands.end(),
                  [](const CandLight& a, const CandLight& b) { return a.dist2 < b.dist2; });
        const int take = std::min<int>(static_cast<int>(cands.size()), PointLightSet::kMax);
        // The shader takes the kMax lights nearest the focus. A light that
        // joins or leaves that set as the player walks fades through zero
        // (by its distance short of the first light left out, or of the
        // 360 px reach) instead of popping, so the lit patch stays put on
        // its windows rather than following the player.
        const float cut = static_cast<int>(cands.size()) > take
                              ? std::sqrt(cands[static_cast<std::size_t>(take)].dist2)
                              : 360.0f;
        for (int i = 0; i < take; ++i) {
            CandLight& c = cands[static_cast<std::size_t>(i)];
            c.strength *= std::clamp((cut - std::sqrt(c.dist2)) / 72.0f, 0.0f, 1.0f);
        }
        f.point_lights.count = take;
        for (int i = 0; i < take; ++i) {
            f.point_lights.pos[i * 4 + 0] = cands[static_cast<std::size_t>(i)].pos.x;
            f.point_lights.pos[i * 4 + 1] = cands[static_cast<std::size_t>(i)].pos.y;
            f.point_lights.pos[i * 4 + 2] = cands[static_cast<std::size_t>(i)].pos.z;
            f.point_lights.pos[i * 4 + 3] = cands[static_cast<std::size_t>(i)].radius;
            f.point_lights.dir[i * 4 + 0] = cands[static_cast<std::size_t>(i)].normal.x;
            f.point_lights.dir[i * 4 + 1] = cands[static_cast<std::size_t>(i)].normal.y;
            f.point_lights.dir[i * 4 + 2] = cands[static_cast<std::size_t>(i)].normal.z;
            f.point_lights.dir[i * 4 + 3] = cands[static_cast<std::size_t>(i)].strength;
        }
    }
}

// The actors, what they fire and what shadows all of it casts.
void Renderer::prepare_actors(VoxelFrame& f) {
    if (f.player) seen_ = {true, f.camera, {f.player->x - f.origin_x, f.player->ground_y, f.player->z - f.origin_z}};
    show_energy(f.snapshot, f.scene, f.world, f.pal, f.camera.eye + Vec3{f.origin_x, 0, f.origin_z}, f.player && first_person(f.cam_settings.distance), &f.actors);
    light_energy(f.origin_x, f.origin_z, f.focus, f.day.outdoors ? f.day.day_brightness : 0.5f, &f.point_lights);
    if (f.player && first_person(f.cam_settings.distance)) f.player->unseen = true;  // these are his eyes
    build_actor_batches(f.actors, f.camera, f.origin_x, f.origin_z, &f.batches);
    if (!f.pal.bg_faded) note_standing(f.actors, f.world);
    draw_left_standing(f.origin_x, f.origin_z, &f.batches);

    const bool shadows_on =
        f.world.valid() && f.day.shadow_strength > 0.005f &&
        draw_tree_shadows(f.origin_x, f.origin_z, f.focus.x + f.origin_x, f.focus.z + f.origin_z,
                          f.day.light_dir, f.batches, &f.shadow_matrix, &f.actors_casting);
    f.shadow = shadows_on ? f.day.shadow_strength : 0.0f;
}

void Renderer::draw_voxel(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const RenderOptions& options) {
    VoxelFrame f{snapshot, scene, world, options};
    prepare_world(f);
    collect_actors_and_ui(snapshot, scene, world, f.pal, f.mask_fade, options.hero_cid, &f.actors, &f.ui);
    f.stages.mark("actors");
    f.dialogue = take_dialogue(&f.ui);
    f.dialogue_shake = dialogue_shaker_.update(f.dialogue, options.paused);

    place_view(f);
    f.player = find_player(f.actors);
    update_player_turn(f.player, world, options);
    if (land_->vista != VistaKind::None) f.vista = below_of_ ? lands_below_.at(below_of_)->vista : make_vista(land_->vista, f.world);
    else if (heights_.indoors() && !space_.active) {
        f.vista = detect_parallax_vista(f.scene, f.snapshot, f.world, f.pal.bg_faded ? f.pal.master.data() : nullptr);
    }
    f.outdoors = (!heights_.indoors() && backdrop_ != PropOverride::Backdrop::Room) ||
                          f.vista.active() || backdrop_ == PropOverride::Backdrop::Clouds;
    aim_camera(f, follow_player(f));
    set_light(f);
    light_windows(f);
    f.stages.mark("camera");
    prepare_actors(f);
    f.stages.mark("shadows");

    draw_backdrop(f);
    f.stages.mark("sky");
    draw_ground(f);
    f.stages.mark("ground");
    gather_props(f);
    gather_cliffs(f);
    draw_solid(f);
    // After all that is solid and may stand before it: most of its picture is covered.
    if (f.vista.active()) {
        const bool shared = below_of_ != 0 && land_->vista != VistaKind::None;
        draw_distant_vista(f.vista, shared ? below_of_ : f.world.area(), shared ? below_at_ : Vec3{}, heights_, f.world.area(), f.origin_x, f.origin_z, f.camera, f.day,
                           f.pal.bg_scale, f.pal.bg_bias);
    }
    draw_faded(f);
    draw_actors(f);
    draw_see_through(f);
    f.stages.mark("models");

    draw_light_layers(f);
    draw_weather(f.weather, f.day, f.camera, f.focus, f.origin_x, f.origin_z, f.fog_near, f.fog_far);
    if (!f.options.hide_hud) {
        place_numbers(f.actors, f.world, f.camera, f.origin_x, f.origin_z, &f.ui);
        draw_hud_overlay(f.ui);
        if (f.dialogue.active) {
            draw_dialogue_overlay(f.dialogue, f.dialogue_shake, f.pal.obj_scale, f.pal.obj_bias);
        }
        draw_aim(f.snapshot, f.options, active_camera_.distance);
    }
    gl_check("draw_voxel");
    f.stages.mark("overlays");
}

}  // namespace log2v
