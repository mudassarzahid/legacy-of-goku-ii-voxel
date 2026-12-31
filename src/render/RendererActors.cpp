// Actor composition, shadow splitting, off-screen EWRAM synthesis, 8-way player
// facing, and voxel-volume / billboard geometry assembly.
#include "render/Renderer.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "assets/Signature.h"
#include "core/Env.h"
#include "render/RendererCommon.h"

namespace log2v {
namespace {

constexpr int kBlobW = 16;
constexpr int kBlobH = 8;
constexpr int kMaxHalfDepth = 5;
constexpr float kActorBackShade = 0.80f;

// How far a walker's model reaches from its pivot along world direction
// (dir_x, dir_z), counting only the parts below `below_y` above its feet: what
// can touch a solid body that height. Voxel centres are rotated by the facing
// the same way the mesh builders do.
float model_reach(const SpriteOverride* m, float facing_deg, int art_w, float dir_x, float dir_z,
                  float below_y) {
    const float phi = facing_deg * 3.14159265f / 180.0f;
    const float cs = std::cos(phi), sn = std::sin(phi);
    auto along = [&](float lx, float lz) {
        return (lx * cs + lz * sn) * dir_x + (-lx * sn + lz * cs) * dir_z;
    };
    float reach = 0.0f;
    if (m && m->model) {
        const VoxModel& vm = *m->model;
        for (const VoxModel::Voxel& v : vm.voxels) {
            if (v.z * m->scale >= below_y) continue;
            const float lx = (v.x + 0.5f - vm.size_x * 0.5f) * m->scale;
            const float lz = -(v.y + 0.5f - vm.size_y * 0.5f) * m->scale;
            reach = std::max(reach, along(lx, lz) + 0.5f * m->scale);
        }
    } else {
        reach = std::abs(dir_x) * art_w * 0.5f + std::abs(dir_z) * static_cast<float>(kMaxHalfDepth);
    }
    return reach;
}

// Where a composed actor stands: the feet are the middle of the black contact
// ellipse, which is split off and laid flat on the ground while the body stands.
struct ActorShape {
    int bottom = -1;
    int feet = 0;
    bool shadow = false;
};

ActorShape split_actor(const std::vector<std::uint8_t>& rgba,
                       const std::vector<std::uint8_t>& ref_rgba, int w, int h,
                       std::vector<std::uint8_t>* body, std::vector<std::uint8_t>* shadow) {
    ActorShape shape;
    *body = rgba;
    shadow->assign(rgba.size(), 0);
    for (int y = h - 1; y >= 0 && shape.bottom < 0; --y) {
        for (int x = 0; x < w; ++x) {
            if (ref_rgba[(static_cast<std::size_t>(y) * w + x) * 4 + 3]) {
                shape.bottom = y;
                break;
            }
        }
    }
    if (shape.bottom < 0) return shape;
    auto dark = [&](int x, int y) {
        const std::uint8_t* p = &ref_rgba[(static_cast<std::size_t>(y) * w + x) * 4];
        return p[3] != 0 && p[0] + p[1] + p[2] < 100;
    };
    int band_top = shape.bottom + 1;
    int dark_total = 0;
    for (int y = shape.bottom; y >= std::max(0, shape.bottom - 6); --y) {
        int count = 0;
        for (int x = 0; x < w; ++x) count += dark(x, y) ? 1 : 0;
        if (count < 2) break;
        band_top = y;
        dark_total += count;
    }
    if (shape.bottom - band_top + 1 >= 2 && dark_total >= 8) {
        shape.shadow = true;
        shape.feet = (band_top + shape.bottom + 1) / 2;
        for (int y = band_top; y <= shape.bottom; ++y) {
            for (int x = 0; x < w; ++x) {
                if (!dark(x, y)) continue;
                const std::size_t i = (static_cast<std::size_t>(y) * w + x) * 4;
                std::memcpy(shadow->data() + i, rgba.data() + i, 4);
                std::memset(body->data() + i, 0, 4);
            }
        }
    } else {
        shape.feet = shape.bottom + 1;
    }
    return shape;
}

// Which colour the game's effect drawer paints the sprite. Red: the damage
// flash. White: the pre-explosion glow (cid 44 eggbot), drawn
// with every colour brightened, so no dark outline pixel survives (the normal
// frame has black outlines and dark red joints; the glow frame's darkest
// colour is 115 grey and its mean about 198,192,189).
ActorFlash classify_flash(const std::vector<std::uint8_t>& rgba) {
    float sum_r = 0.0f, sum_g = 0.0f, sum_b = 0.0f;
    int count = 0, opaque = 0, dark = 0;
    for (std::size_t i = 0; i + 3 < rgba.size(); i += 4) {
        if (rgba[i + 3] == 0) continue;
        ++opaque;
        const int lum = rgba[i] + rgba[i + 1] + rgba[i + 2];
        if (lum < 240) ++dark;
        if (lum < 60) continue;  // skip baked shadow/outline
        sum_r += static_cast<float>(rgba[i]);
        sum_g += static_cast<float>(rgba[i + 1]);
        sum_b += static_cast<float>(rgba[i + 2]);
        ++count;
    }
    if (count < 8) return ActorFlash::None;
    const float inv = 1.0f / static_cast<float>(count);
    const float mr = sum_r * inv, mg = sum_g * inv, mb = sum_b * inv;
    if (mr >= 120.0f && mr > mg * 2.0f && mr > mb * 1.4f) return ActorFlash::Red;
    if (dark * 50 <= opaque && mr >= 160.0f && mg >= 160.0f && mb >= 160.0f) {
        return ActorFlash::White;
    }
    return ActorFlash::None;
}

struct VolumeFrame {
    Vec3 origin;
    Vec3 right;
    Vec3 down;
    Vec3 out;
};

// Extrude an opaque sprite into a rounded chamfer-depth voxel volume fixed in
// world orientation (front matches the 2D art; sides/top give depth in orbits).
void emit_volume(std::vector<Vertex>& out, const std::uint8_t* rgba, int w, int h,
                 const UvRect& uv, const VolumeFrame& f) {
    const int n = w * h;
    std::vector<int> dist(static_cast<std::size_t>(n));
    auto opaque = [&](int x, int y) { return rgba[(static_cast<std::size_t>(y) * w + x) * 4 + 3] != 0; };
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) dist[y * w + x] = opaque(x, y) ? 1 << 20 : 0;
    }
    auto relax = [&](int x, int y, int nx, int ny, int cost) {
        const int d = (nx < 0 || ny < 0 || nx >= w || ny >= h) ? 0 : dist[ny * w + nx];
        int& self = dist[y * w + x];
        self = std::min(self, d + cost);
    };
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (!dist[y * w + x]) continue;
            relax(x, y, x - 1, y, 10); relax(x, y, x, y - 1, 10);
            relax(x, y, x - 1, y - 1, 14); relax(x, y, x + 1, y - 1, 14);
        }
    }
    for (int y = h - 1; y >= 0; --y) {
        for (int x = w - 1; x >= 0; --x) {
            if (!dist[y * w + x]) continue;
            relax(x, y, x + 1, y, 10); relax(x, y, x, y + 1, 10);
            relax(x, y, x + 1, y + 1, 14); relax(x, y, x - 1, y + 1, 14);
        }
    }
    std::vector<int> half(static_cast<std::size_t>(n), 0);
    for (int i = 0; i < n; ++i) {
        if (!dist[i]) continue;
        const float d = static_cast<float>(dist[i]) / 10.0f;
        half[i] = std::clamp(static_cast<int>(2.2f * std::sqrt(d) - 0.7f), 1, kMaxHalfDepth);
    }
    auto depth = [&](int x, int y) {
        return (x < 0 || y < 0 || x >= w || y >= h) ? 0 : half[y * w + x];
    };
    auto tu = [&](float x) { return uv.u0 + (uv.u1 - uv.u0) * (x / static_cast<float>(w)); };
    auto tv = [&](float y) { return uv.v0 + (uv.v1 - uv.v0) * (y / static_cast<float>(h)); };
    auto at = [&](float x, float y, float d) { return f.origin + f.right * x + f.down * y + f.out * d; };
    auto vert = [](const Vec3& p, float u, float v, float shade) {
        return Vertex{p.x, p.y, p.z, u, v, shade};
    };
    for (int y = 0; y < h; ++y) {
        int x = 0;
        while (x < w) {
            const int d = depth(x, y);
            if (!d) { ++x; continue; }
            int end = x;
            while (end + 1 < w && depth(end + 1, y) == d) ++end;
            for (const float side : {1.0f, -1.0f}) {
                const float fd = side * static_cast<float>(d);
                const float shade = side > 0.0f ? 1.0f : kActorBackShade;
                push_quad(out, vert(at(x, y + 1, fd), tu(x), tv(y + 1), shade),
                          vert(at(end + 1, y + 1, fd), tu(end + 1), tv(y + 1), shade),
                          vert(at(end + 1, y, fd), tu(end + 1), tv(y), shade),
                          vert(at(x, y, fd), tu(x), tv(y), shade));
            }
            x = end + 1;
        }
    }
    constexpr float kTop = 1.06f, kLeft = 0.84f, kRight = 0.70f, kBottom = 0.55f;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int d = depth(x, y);
            if (!d) continue;
            const float u = tu(x + 0.5f), v = tv(y + 0.5f);
            auto wall = [&](float ax, float ay, float bx, float by, int nd, float shade) {
                if (nd >= d) return;
                auto span = [&](float lo, float hi) {
                    push_quad(out, vert(at(ax, ay, lo), u, v, shade), vert(at(bx, by, lo), u, v, shade),
                              vert(at(bx, by, hi), u, v, shade), vert(at(ax, ay, hi), u, v, shade));
                };
                if (nd == 0) {
                    span(-static_cast<float>(d), static_cast<float>(d));
                } else {
                    span(static_cast<float>(nd), static_cast<float>(d));
                    span(-static_cast<float>(d), -static_cast<float>(nd));
                }
            };
            wall(x, y, x + 1, y, depth(x, y - 1), kTop);
            wall(x, y + 1, x + 1, y + 1, depth(x, y + 1), kBottom);
            wall(x, y, x, y + 1, depth(x - 1, y), kLeft);
            wall(x + 1, y, x + 1, y + 1, depth(x + 1, y), kRight);
        }
    }
}

void blob_image(std::vector<std::uint8_t>* rgba, int w, int h) {
    rgba->assign(static_cast<std::size_t>(w) * h * 4, 0);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const float dx = (x + 0.5f - w * 0.5f) / (w * 0.5f);
            const float dy = (y + 0.5f - h * 0.5f) / (h * 0.5f);
            const float r = dx * dx + dy * dy;
            if (r >= 1.0f) continue;
            std::uint8_t* p = rgba->data() + (static_cast<std::size_t>(y) * w + x) * 4;
            p[0] = 16;
            p[1] = 12;
            p[2] = 10;
            p[3] = static_cast<std::uint8_t>(255.0f * (1.0f - r));
        }
    }
}

// The first row of a picture (RGBA, `w` wide) that has anything in it.
int first_row(const std::vector<std::uint8_t>& rgba, int w) {
    std::size_t at = 0;
    while (at * 4 + 3 < rgba.size() && rgba[at * 4 + 3] == 0) ++at;
    return static_cast<int>(at) / w;
}

// Whether all that is painted of one picture lies under another. Places are of their upper left corner.
bool covered_by(const std::vector<std::uint8_t>& rgba, int w, int h, int x, int y, const std::vector<std::uint8_t>& over, int over_w, int over_h, int over_x, int over_y) {
    for (int py = 0; py < h; ++py) {
        for (int px = 0; px < w; ++px) {
            if (rgba[static_cast<std::size_t>(py * w + px) * 4 + 3] == 0) continue;
            const int ox = x + px - over_x, oy = y + py - over_y;
            if (ox < 0 || oy < 0 || ox >= over_w || oy >= over_h || over[static_cast<std::size_t>(oy * over_w + ox) * 4 + 3] == 0) return false;
        }
    }
    return true;
}

}  // namespace

namespace {

// 1 on a pad, 0 off it, from its middle in half widths; its rim is a slope.
float on_pad(float x, float z) { return std::clamp((1.03f - std::sqrt(x * x + z * z)) / 0.12f, 0.0f, 1.0f); }

}  // namespace

float Renderer::deck_at(float x, float y) const {
    float lift = 0.0f;
    for (const PropDraw& p : prop_draws_) {
        if (p.ground < kDeck || p.ground_rx <= 0.0f || p.ground_rz <= 0.0f) continue;
        lift = std::max(lift, p.ground * on_pad((x - p.x) / p.ground_rx, (y + p.ground - p.z) / p.ground_rz));
    }
    return lift;
}

void Renderer::collect_actors_and_ui(const FrameSnapshot& snapshot, const Scene& scene,
                                     const WorldMap& world, const ResolvedPalette& pal,
                                     bool mask_fade, int hero_cid, std::vector<ActorDraw>* actors,
                                     std::vector<UiDraw>* ui) {
    sheet_.begin();
    std::vector<std::uint8_t> blob;
    blob_image(&blob, kBlobW, kBlobH);
    const SheetRect blob_rect = sheet_.add(blob.data(), kBlobW, kBlobH);

    auto behind_light_overlay = [&](float fx, float fy, int actor_priority) -> bool {
        if (actor_priority <= 0 || heights_.indoors()) return false;
        const int tx = floor_div(static_cast<int>(std::floor(fx)), 8);
        const int ty = floor_div(static_cast<int>(std::floor(fy)) - 1, 8);
        const WorldCell* wc = world.cell(tx, ty);
        if (!wc) return false;
        for (int bg = 0; bg < 4; ++bg) {
            if (!world.world_layer(bg) || !world.light_layer(bg) || world.ground_light_layer(bg)) {
                continue;
            }
            if (wc->entry[bg] != 0 && world.bg_priority(bg) < actor_priority) return true;
        }
        return false;
    };

    // A sprite without the contact ellipse whose feet sit over blocked terrain
    // or water (open water, a cliff face) is in the air: LoG2 draws fliers at
    // one height over everything, so it holds the level of the nearest dry
    // ground a walker can enter instead of dropping into a sunken pond or
    // cliff drop. Measured on the walk map and water layer.
    auto is_water_cell = [&](int cx, int cy) -> bool {
        if (heights_.inside(cx, cy) && heights_.at(cx, cy).water) return true;
        if (const WorldCell* wc = world.cell(cx, cy)) {
            for (int bg = 0; bg < 4; ++bg) {
                if (world.world_layer(bg) && world.ground_light_layer(bg) && wc->entry[bg] != 0) {
                    return true;
                }
            }
        }
        return false;
    };
    auto flier_level = [&](float fx, float fy, float* lift_out) -> bool {
        if (!world.has_walk()) return false;
        const int tx = floor_div(static_cast<int>(std::floor(fx)), 8);
        const int ty = floor_div(static_cast<int>(std::floor(fy)) - 1, 8);
        if (world.walk(tx, ty) != Walk::Blocked && !is_water_cell(tx, ty)) return false;
        constexpr int kReach = 24;
        int best = -1;
        int bx = 0, by = 0;
        for (int dy = -kReach; dy <= kReach; ++dy) {
            for (int dx = -kReach; dx <= kReach; ++dx) {
                const int d = dx * dx + dy * dy;
                if (d > kReach * kReach || (best >= 0 && d >= best)) continue;
                const int cx = tx + dx, cy = ty + dy;
                if (world.walk(cx, cy) != Walk::Open || !heights_.inside(cx, cy) ||
                    heights_.at(cx, cy).outside || is_water_cell(cx, cy)) {
                    continue;
                }
                best = d;
                bx = cx;
                by = cy;
            }
        }
        if (best < 0) return false;
        *lift_out = heights_.stand_point(static_cast<float>(bx * 8 + 4), static_cast<float>(by * 8 + 8)).y;
        return true;
    };

    // A small thing that lies at the foot of a cliff may be painted over the first of its rock, which
    // rises there: it lies on the floor beside that.
    const auto off_the_rock = [this](const WorldMap& map, float* x, float* y) {
        constexpr int kNear = 2;  // cells
        const int tx = floor_div(static_cast<int>(std::floor(*x)), 8), ty = floor_div(static_cast<int>(std::floor(*y)) - 1, 8);
        if (!map.has_walk() || heights_.plan_at(tx, ty).kind != PlanCell::Kind::Rock) return;
        const float high = heights_.stand_point(*x, *y).y;
        float least = 1e6f, at_x = *x, at_y = *y;
        for (int cy = ty - kNear; cy <= ty + kNear; ++cy) {
            for (int cx = tx - kNear; cx <= tx + kNear; ++cx) {
                if (map.walk(cx, cy) != Walk::Open || !heights_.inside(cx, cy)) continue;
                const float nx = std::clamp(*x, static_cast<float>(cx * 8 + 2), static_cast<float>(cx * 8 + 6));
                const float ny = std::clamp(*y, static_cast<float>(cy * 8 + 2), static_cast<float>(cy * 8 + 7));
                const float off = std::hypot(nx - *x, ny - *y);
                if (off >= least || heights_.stand_point(nx, ny).y >= high) continue;
                least = off;
                at_x = nx;
                at_y = ny;
            }
        }
        *x = at_x;
        *y = at_y;
    };

    auto populate_actor = [&](const SpriteOverride* replacement, std::uint64_t signature, const ActorShape& shape,
                              int screen_x, int screen_y, int w, int h, int oam_index,
                              bool semi_transparent, bool offscreen, float fx, float fy,
                              bool on_prop, int actor_priority, ActorFlash flash) {
        ActorDraw a;
        a.offscreen = offscreen;
        a.flash = flash;
        a.body = sheet_.add(body_rgba_.data(), w, h);
        if (!semi_transparent) a.pixels = body_rgba_;
        a.pixels_w = w;
        a.pixels_h = h;
        if (!a.body.valid) return;
        if (replacement && replacement->model &&
            ensure_vox_gpu(*replacement->model, replacement->scale, replacement->facing_deg,
                           &a.model_key)) {
            a.model = replacement;
            a.fixture = replacement == assets_->sprite(signature);
            a.facing_deg = replacement->facing_deg;
            a.energy = replacement->energy;
        } else if (replacement && replacement->energy) {
            a.facing_deg = replacement->facing_deg;
            a.energy = replacement->energy;
        }
        a.on_prop = on_prop;
        a.ground_pad = (a.model && a.model->model && a.model->ground_height > 0.0f);
        a.baked_shadow = shape.shadow;
        a.shadow = (a.energy && a.energy->replaces_model())
                       ? SheetRect{}
                       : (shape.shadow ? sheet_.add(shadow_rgba_.data(), w, h)
                                       : ((a.on_prop || a.ground_pad) ? SheetRect{} : blob_rect));
        a.art_w = w;
        a.art_h = h;
        a.seen_x = fx - static_cast<float>(world.camera_x());
        a.seen_y = fy - static_cast<float>(world.camera_y());
        a.feet = shape.feet;
        a.oam_index = oam_index;
        a.alpha = semi_transparent ? 0.6f : 1.0f;
        a.behind_overlay = behind_light_overlay(fx, fy, actor_priority);
        if (!shape.shadow && !on_prop && !a.energy && w <= 16 && h <= 16) off_the_rock(world, &fx, &fy);
        StandPoint stand = stand_on_land(world, fx, fy);
        if (!shape.shadow && !on_prop && !a.ground_pad &&
            !(replacement && replacement->solid)) {
            float flight = 0.0f;
            if (flier_level(fx, fy, &flight) && flight > stand.y + 1.0f) {
                stand = StandPoint{flight, fy + heights_.depth_shift_px(flight)};
                // Don't float the contact blob in mid-air above a sunken drop;
                // the 3D shadow map casts the real shadow onto the surface below.
                a.shadow = SheetRect{};
            }
        }
        // A span can be crossed on either level. The game orders the
        // bridge layer above a wading actor, below one crossing the deck.
        const int tx = floor_div(static_cast<int>(fx), 8);
        const int ty = floor_div(static_cast<int>(fy) - 1, 8);
        const PlanCell p = heights_.plan_at(tx, ty);
        if (!p.vault && p.deck > p.level && p.deck >= 0 && !offscreen) {
            const WorldCell* cell = world.cell(tx, ty);
            for (int bg = 0; cell && bg < 4; ++bg) {
                if (!cell->entry[bg] || !world.world_layer(bg) || world.light_layer(bg) ||
                    world.bg_priority(bg) >= actor_priority) continue;
                stand = {8.0f * (heights_.base() + p.level), fy};
                a.behind_overlay = true;
                break;
            }
        }
        a.x = fx;
        a.y = stand.y;
        a.ground_y = stand.y;
        a.z = stand.z;
        const float sx = screen_x + w * 0.5f - kScreenWidth * 0.5f;
        const float sy = screen_y + shape.feet - kScreenHeight * 0.5f;
        a.screen_dist = sx * sx + sy * sy;
        a.player = !offscreen && scene.field && is_game_player(scene.memory, screen_x, screen_y, w, h);
        actors->push_back(std::move(a));
    };

    // Characters waiting outside an indoor room or wholly behind its wall layer
    // in 2D would otherwise stand on top of the raised wall. Walkable cells
    // (behind trees, houses, counters, or on roofs/balconies/stairs) stay drawn.
    auto hidden_on_room_wall = [&](int ft_x, int ft_y, int art_x, int art_y, int w, int h,
                                   int priority, bool offscreen) -> bool {
        if (!heights_.indoors() || !world.has_walk()) return false;
        if (!heights_.inside(ft_x, ft_y)) return true;
        if (world.walk(ft_x, ft_y) != Walk::Blocked) return false;
        const ArtCell& cell = heights_.at(ft_x, ft_y);
        if (cell.outside) return true;
        if (!cell.stood) return false;
        if (!offscreen) {
            return sprite_hidden_by_bg(snapshot, scene, body_rgba_.data(), art_x, art_y, w, h,
                                       priority);
        }
        const std::uint8_t* vram = snapshot.vram.data();
        for (int py = 0; py < h; ++py) {
            const int wy = world.camera_y() + art_y + py;
            const int ty = floor_div(wy, 8);
            for (int px = 0; px < w; ++px) {
                if (body_rgba_[(static_cast<std::size_t>(py) * w + px) * 4 + 3] == 0) continue;
                const int wx = world.camera_x() + art_x + px;
                const int tx = floor_div(wx, 8);
                const WorldCell* wc = world.cell(tx, ty);
                if (!wc) continue;
                bool covered = false;
                for (int bg = 0; bg < 4; ++bg) {
                    if (!world.world_layer(bg) || world.light_layer(bg) ||
                        world.bg_priority(bg) >= priority) {
                        continue;
                    }
                    const BgLayer& layer = scene.layers[bg];
                    if (bg_tile_pixel_opaque(vram, layer.char_base, layer.color256, wc->entry[bg],
                                             wx - tx * 8, wy - ty * 8)) {
                        covered = true;
                        break;
                    }
                }
                if (!covered) return false;
            }
        }
        return true;
    };

    const std::uint8_t* disp_pal = mask_fade ? pal.master.data() : nullptr;
    last_sprites_.clear();
    const FieldSprite& walker = scene.memory.player;
    const bool hero_shown = scene.memory.has_player && std::ranges::any_of(scene.sprites, [&](const Sprite& s) {
        return s.role == SpriteRole::Actor && s.art_w == walker.w && s.art_h == walker.h && std::abs(s.x - walker.x) <= 3 && std::abs(s.y - walker.y) <= 3;
    });
    for (const Sprite& sprite : scene.sprites) {
        compose_sprite(snapshot, sprite, &sprite_rgba_, disp_pal);
        const std::vector<std::uint8_t>* sig_rgba = &sprite_rgba_;
        const bool panel = sprite.role != SpriteRole::Actor;
        if (pal.obj_faded && (sprite.role == SpriteRole::Actor || panel)) {
            compose_sprite(snapshot, sprite, &sprite_sig_rgba_, pal.master.data());
            sig_rgba = &sprite_sig_rgba_;
        }
        const int art_x = sprite.x + (sprite.w - sprite.art_w) / 2;
        const int art_y = sprite.y + (sprite.h - sprite.art_h) / 2;
        const std::uint64_t signature =
            pixel_signature(sig_rgba->data(), sprite.art_w, sprite.art_h);
        const bool game_player = sprite.role == SpriteRole::Actor && scene.field &&
                                 is_game_player(scene.memory, art_x, art_y, sprite.art_w, sprite.art_h);
        const SpriteOverride* replacement = nullptr;
        ActorFlash flash = ActorFlash::None;
        if (assets_ && sprite.role == SpriteRole::Actor) {
            if (scene.field && scene.memory.found && !scene.memory.live_actors.empty()) {
                const FieldSprite* best_la = nullptr;
                int best_d = 99;
                for (const FieldSprite& la : scene.memory.live_actors) {
                    if (la.char_id == 0 || la.w != sprite.art_w || la.h != sprite.art_h) continue;
                    const int dx = std::abs(la.x - art_x);
                    const int dy = std::abs(la.y - art_y);
                    if (dx <= 6 && dy <= 6 && dx + dy < best_d) {
                        best_d = dx + dy;
                        best_la = &la;
                    }
                }
                // Somebody who stands on top of him passes for him by place, not by who he is.
                const bool his = best_la ? best_la->char_id == walker.char_id : !hero_shown;
                if (hero_cid > 0 && game_player && his) {
                    // Where his pose changes size, the sprite shown is one frame behind work RAM and
                    // matches no actor there: it is still him, unless another sprite already is.
                    const FieldSprite& he = best_la ? *best_la : scene.memory.player;
                    replacement = assets_->actor(hero_cid, he.anim_idx, he.dir, he.frame_idx);
                    if (!replacement) replacement = assets_->actor(hero_cid, he.anim_idx, he.dir, 0);
                    if (!replacement) replacement = assets_->actor(hero_cid, 0, he.dir, 0);
                }
                if (best_la) {
                    if (!replacement) {
                        replacement = assets_->actor(best_la->char_id, best_la->anim_idx,
                                                     best_la->dir, best_la->frame_idx);
                    }
                    if (replacement && best_la->hit_flash) flash = classify_flash(sprite_rgba_);
                }
            }
            if (!replacement) replacement = assets_->sprite(signature);
        }
        last_sprites_.push_back({signature, sprite.role, sprite.oam_index, art_x, art_y,
                                 sprite.art_w, sprite.art_h, replacement != nullptr, game_player,
                                 *sig_rgba});
        if (sprite.role == SpriteRole::Actor && note_beam_piece(scene, sprite, replacement)) continue;
        if (sprite.role != SpriteRole::Actor) {
            UiDraw d;
            d.rect = sheet_.add(sprite_rgba_.data(), sprite.art_w, sprite.art_h);
            d.x = art_x;
            d.y = art_y;
            d.w = sprite.art_w;
            d.h = sprite.art_h;
            d.scale_x = sprite.scale_x;
            d.scale_y = sprite.scale_y;
            d.priority = sprite.priority;
            d.oam_index = sprite.oam_index;
            d.alpha = sprite.semi_transparent ? 0.6f : 1.0f;
            d.role = sprite.role;
            d.hud_bar = sprite.role == SpriteRole::Hud &&
                        is_hud_bar_sprite(sprite_rgba_.data(), sprite.art_w, sprite.art_h);
            if (panel) d.rgba = *sig_rgba;
            if (d.rect.valid) ui->push_back(std::move(d));
            continue;
        }
        const ActorShape shape = split_actor(sprite_rgba_, *sig_rgba, sprite.art_w, sprite.art_h,
                                             &body_rgba_, &shadow_rgba_);
        if (shape.bottom < 0) continue;
        const float left = static_cast<float>(world.camera_x() + art_x), top = static_cast<float>(world.camera_y() + art_y);
        const auto art_w = static_cast<float>(sprite.art_w), art_h = static_cast<float>(sprite.art_h);
        if (const PlacedScreen* tv = screen_behind(left, top + static_cast<float>(first_row(sprite_rgba_, sprite.art_w)), left + art_w, top + art_h)) {
            ActorDraw a;
            a.on_screen = true;
            a.body = sheet_.add(sprite_rgba_.data(), sprite.art_w, sprite.art_h);
            a.art_w = sprite.art_w;
            a.art_h = sprite.art_h;
            a.x = tv->foot.x + left - tv->x0;
            a.y = tv->foot.y + tv->y1 - top - art_h;
            a.z = tv->foot.z + 0.3f;  // before the picture's own layers
            if (a.body.valid) actors->push_back(std::move(a));
            continue;
        }
        const float fx = left + sprite.art_w * 0.5f;
        const float fy = top + static_cast<float>(shape.feet);
        const int ft_x = floor_div(static_cast<int>(std::floor(fx)), 8);
        const int ft_y = floor_div(static_cast<int>(std::floor(fy)) - 1, 8);
        if (hidden_on_room_wall(ft_x, ft_y, art_x, art_y, sprite.art_w, sprite.art_h,
                                sprite.priority, false)) {
            continue;
        }
        const bool on_prop = !shape.shadow && heights_.inside(ft_x, ft_y) && heights_.at(ft_x, ft_y).prop >= 0;
        populate_actor(replacement, signature, shape, art_x, art_y, sprite.art_w, sprite.art_h,
                       sprite.oam_index, sprite.semi_transparent, false, fx, fy, on_prop,
                       sprite.priority, flash);
    }

    // Off-screen field actors and static props synthesized from EWRAM + ROM/VRAM.
    if (scene.field && scene.memory.found && !scene.memory.field_sprites.empty()) {
        for (const FieldSprite& fs : scene.memory.field_sprites) {
            // The heap still holds props of the map before, whose tiles are long somebody else's.
            if (fs.prop_record && world.rom_map() && !area_index_.places_prop(world.rom_map(), fs.prop_record)) continue;
            const std::vector<std::uint8_t>* sig_rgba = &sprite_rgba_;
            const std::uint8_t* lut =
                (fs.palette_lut >= 0x08000000u &&
                 fs.palette_lut - 0x08000000u + 256u <= snapshot.rom_size)
                    ? snapshot.rom + (fs.palette_lut - 0x08000000u)
                    : nullptr;
            if (fs.rom_record != 0) {
                const std::size_t expected =
                    static_cast<std::size_t>(fs.color256 ? fs.w * fs.h : (fs.w * fs.h) / 2);
                const std::vector<std::uint8_t>* bytes =
                    rom_sprites_.get(snapshot.rom, snapshot.rom_size, fs.rom_record, expected);
                if (!bytes) continue;
                compose_rom_sprite(snapshot, bytes->data(), bytes->size(), fs.w, fs.h, fs.color256,
                                   fs.palette_bank, fs.hflip, fs.vflip, &sprite_rgba_, disp_pal,
                                   lut);
                if (pal.obj_faded) {
                    compose_rom_sprite(snapshot, bytes->data(), bytes->size(), fs.w, fs.h, fs.color256,
                                       fs.palette_bank, fs.hflip, fs.vflip, &sprite_sig_rgba_,
                                       pal.master.data(), lut);
                    sig_rgba = &sprite_sig_rgba_;
                }
            } else {
                Sprite tmp;
                tmp.x = fs.x;
                tmp.y = fs.y;
                tmp.w = tmp.art_w = fs.w;
                tmp.h = tmp.art_h = fs.h;
                tmp.tile = fs.vram_tile;
                tmp.color256 = fs.color256;
                tmp.hflip = fs.hflip;
                tmp.vflip = fs.vflip;
                tmp.palette_bank = fs.palette_bank;
                tmp.semi_transparent = fs.semi_transparent;
                compose_sprite(snapshot, tmp, &sprite_rgba_, disp_pal);
                if (pal.obj_faded) {
                    compose_sprite(snapshot, tmp, &sprite_sig_rgba_, pal.master.data());
                    sig_rgba = &sprite_sig_rgba_;
                }
            }
            const ActorShape shape =
                split_actor(sprite_rgba_, *sig_rgba, fs.w, fs.h, &body_rgba_, &shadow_rgba_);
            if (shape.bottom < 0) continue;
            const float fx = static_cast<float>(world.camera_x() + fs.x) + fs.w * 0.5f;
            const float fy = static_cast<float>(world.camera_y() + fs.y + shape.feet);
            const int ft_x = floor_div(static_cast<int>(std::floor(fx)), 8);
            const int ft_y = floor_div(static_cast<int>(std::floor(fy)) - 1, 8);
            const std::uint64_t signature = pixel_signature(sig_rgba->data(), fs.w, fs.h);
            const SpriteOverride* replacement = nullptr;
            if (assets_) {
                if (fs.char_id != 0) {
                    replacement = assets_->actor(fs.char_id, fs.anim_idx, fs.dir, fs.frame_idx);
                }
                if (!replacement) replacement = assets_->sprite(signature);
            }
            // A fixture of this very map with a model of its own stays, also on the rim of its floor.
            const bool fixture = fs.prop_record != 0 && replacement != nullptr && heights_.inside(ft_x, ft_y);
            if (!fixture && (!heights_.inside(ft_x, ft_y) || heights_.at(ft_x, ft_y).outside ||
                             heights_.frontier(ft_x, ft_y) < 2 ||
                             hidden_on_room_wall(ft_x, ft_y, fs.x, fs.y, fs.w, fs.h, 2, true))) {
                continue;
            }
            // The OAM dump never sees these: the signature is how a pack `sprite` line finds them.
            if (env::flag("LOG2V_DEBUG_ACTORS")) {
                std::fprintf(stderr, "[actors] offscreen %dx%d sprite %016llx at world (%.0f,%.0f)%s\n", fs.w, fs.h,
                             static_cast<unsigned long long>(signature), fx, fy,
                             replacement ? " (replaced)" : "");
            }
            const bool on_prop = !shape.shadow && heights_.at(ft_x, ft_y).prop >= 0;
            populate_actor(replacement, signature, shape, fs.x, fs.y, fs.w, fs.h, 127,
                           fs.semi_transparent, true, fx, fy, on_prop, 2,
                           fs.hit_flash ? ActorFlash::Red : ActorFlash::None);
        }
    }

    // Lift floating door emblems (e.g. Level Gate number) onto the front face of their door.
    for (ActorDraw& emblem : *actors) {
        // The level number is a centred 32x16 sprite over a 64x64 or 32x32 obstacle.
        // Its dark outline can be classified as a contact shadow.
        const bool number = emblem.art_w == 32 && emblem.art_h == 16;
        if (emblem.model || (!number && (!emblem.on_prop || emblem.baked_shadow))) continue;
        for (ActorDraw& door : *actors) {
            if (&door == &emblem) continue;
            // A smaller wooden barricade fills a cave mouth. Its number
            // and boards share a centre but only the boards touch the floor.
            if (number && door.model && door.model->solid && door.art_w == 32 && door.art_h == 32 &&
                door.x == emblem.x && door.z > emblem.z && door.z - emblem.z <= 16.0f &&
                heights_.planned()) {
                const int tx = floor_div(static_cast<int>(door.x), 8);
                const int ty = floor_div(static_cast<int>(door.z) - 1, 8);
                if (!heights_.plan_at(tx, ty - 1).vault) continue;
                door.on_prop = true;
                door.shadow = {};
                emblem.y = door.y + door.seen_y - emblem.seen_y + 4.0f;  // it swings
                emblem.z = door.z + door.model->offset[2] + kMaxHalfDepth + 2.0f;
                emblem.shadow = {};
                emblem.on_prop = true;
                break;
            }
            if (number && door.model && (door.model->solid || door.fixture) && door.model->model &&
                door.art_w >= 32 && door.art_h >= 32 && emblem.x == door.x) {
                // Compare projected feet even if the two sprites sampled different levels.
                const float dy = (door.z - heights_.depth_shift_px(door.y)) -
                                 (emblem.z - heights_.depth_shift_px(emblem.y));
                // It swings 4 px to either side, down to the foot of a low door.
                if (dy < -4.0f || dy > door.art_h) continue;
                const float half_depth = door.model->model->size_y * door.model->scale * 0.5f;
                const float front = std::max(0.0f, door.model->offset[2] + half_depth);
                emblem.y = door.y + dy + front;
                emblem.z = door.z + front + 2.5f;
                emblem.on_prop = true;
                emblem.shadow = SheetRect{};
                break;
            }
            if (!emblem.on_prop || emblem.baked_shadow || !door.on_prop || door.baked_shadow) continue;
            const float dy = door.z - emblem.z;
            if (dy <= 1.0f || dy > 24.0f) continue;
            if (std::abs(emblem.x - door.x) <= static_cast<float>(door.art_w) * 0.5f &&
                emblem.art_h <= door.art_h) {
                emblem.y = door.y + dy;
                emblem.z = door.z + 2.5f;
                break;
            }
        }
    }
    // Who lies in a closed pod: its lid hides all of him in the picture, and he is inside its model.
    for (ActorDraw& in : *actors) {
        if (in.fixture || in.offscreen || in.pixels.empty()) continue;
        for (const ActorDraw& lid : *actors) {
            if (!lid.fixture || lid.ground_pad || lid.pixels.empty() || lid.oam_index >= in.oam_index) continue;
            const VoxModel& m = *lid.model->model;
            const float half_x = static_cast<float>(m.size_x) * lid.model->scale * 0.5f, half_z = static_cast<float>(m.size_y) * lid.model->scale * 0.5f;
            if (std::abs(in.x - lid.x - lid.model->offset[0]) > half_x || std::abs(in.z - lid.z - lid.model->offset[2]) > half_z) continue;
            const auto corner = [](const ActorDraw& a) {
                return std::pair{static_cast<int>(std::lround(a.seen_x - static_cast<float>(a.art_w) * 0.5f)), static_cast<int>(std::lround(a.seen_y)) - a.feet};
            };
            const auto [x, y] = corner(in);
            const auto [over_x, over_y] = corner(lid);
            if (covered_by(in.pixels, in.pixels_w, in.pixels_h, x, y, lid.pixels, lid.pixels_w, lid.pixels_h, over_x, over_y)) in.unseen = true;
        }
    }
    // Lift walkers standing inside a raised ground pad (e.g. Save Point), an actor or a prop.
    const auto lift_walkers = [&](float px, float floor, float pz, float rx, float rz, float height) {
        if (rx <= 0.0f || rz <= 0.0f) return;
        const float back = height >= kDeck ? height : 0.0f;
        for (ActorDraw& w : *actors) {
            if (w.ground_pad || w.on_prop) continue;
            if (std::abs(w.y - floor) > 4.0f) continue;
            const float t = on_pad((w.x - px) / rx, (w.z + back - pz) / rz);
            if (t <= 0.0f) continue;
            w.y = std::max(w.y, floor + height * t);
            w.z += back * t;
        }
    };
    for (const ActorDraw& pad : *actors) {
        if (!pad.ground_pad) continue;
        lift_walkers(pad.x + pad.model->offset[0], pad.y, pad.z + pad.model->offset[2],
                     static_cast<float>(pad.model->model->size_x) * pad.model->scale * 0.5f,
                     static_cast<float>(pad.model->model->size_y) * pad.model->scale * 0.5f, pad.model->ground_height);
    }
    for (const PropDraw& pad : prop_draws_) {
        if (pad.ground > 0.0f) lift_walkers(pad.x, pad.y, pad.z, pad.ground_rx, pad.ground_rz, pad.ground);
    }
    // Keep walkers out of solid bodies (boulders). The game stops a walker's
    // feet a few px from the rock's art, closer than a deep 3D rock plus the
    // walker's own model, so each walker is pushed straight away from the
    // rock's footprint ellipse until its model's reach toward it clears it.
    for (const ActorDraw& rock : *actors) {
        if (!rock.model || !rock.model->solid || !rock.model->model) continue;
        const VoxModel& rm = *rock.model->model;
        const float ax = static_cast<float>(rm.size_x) * rock.model->scale * 0.5f;
        const float az = static_cast<float>(rm.size_y) * rock.model->scale * 0.5f;
        const float bottom = rock.y + rock.model->offset[1];
        const float top = bottom + static_cast<float>(rm.size_z) * rock.model->scale;
        if (ax <= 0.0f || az <= 0.0f) continue;
        const float cx = rock.x + rock.model->offset[0];
        const float cz = rock.z + rock.model->offset[2];
        const float phi = rock.facing_deg * 3.14159265f / 180.0f;
        const float cs = std::cos(phi), sn = std::sin(phi);
        for (ActorDraw& w : *actors) {
            if (&w == &rock || w.ground_pad || w.on_prop || (w.model && w.model->solid)) continue;
            const float lift = w.model ? w.model->offset[1] : 0.0f;
            if (w.y + lift >= top || w.y + lift + static_cast<float>(w.art_h) <= bottom) continue;
            const float wx = w.x + (w.model ? w.model->offset[0] : 0.0f);
            const float wz = w.z + (w.model ? w.model->offset[2] : 0.0f);
            float dx = wx - cx, dz = wz - cz;
            float dist = std::sqrt(dx * dx + dz * dz);
            if (dist > std::max(ax, az) + 48.0f) continue;
            if (dist < 1e-3f) {
                dx = 0.0f;  // dead centre: out toward the camera
                dz = 1.0f;
                dist = 0.0f;
            } else {
                dx /= dist;
                dz /= dist;
            }
            const float lx = (dx * cs - dz * sn) / ax;
            const float lz = (dx * sn + dz * cs) / az;
            const float edge = 1.0f / std::sqrt(lx * lx + lz * lz);
            const float reach = model_reach(w.model, w.facing_deg, w.art_w, -dx, -dz,
                                            top - (w.y + lift));
            const float push = edge + reach - dist;
            if (push <= 0.0f) continue;
            w.x += dx * push;
            w.z += dz * push;
        }
    }
    // Static crate art can extend beyond the collision cells. Separate a
    // walker from the nearest side in presentation space only.
    for (const PropDraw& box : prop_draws_) {
        if (!box.solid) continue;
        const auto it = prop_meshes_.find(box.key);
        if (it == prop_meshes_.end()) continue;
        const Vec3 origin{box.x, box.y, box.z};
        const Vec3 lo = it->second.lo + origin, hi = it->second.hi + origin;
        for (ActorDraw& w : *actors) {
            if (w.ground_pad || w.on_prop || !w.baked_shadow || (w.model && w.model->solid)) continue;
            if (w.y >= hi.y || w.y + w.art_h <= lo.y || w.x < lo.x - 12 || w.x > hi.x + 12 ||
                w.z < lo.z - 12 || w.z > hi.z + 12) continue;
            const auto reach = [&](float dx, float dz) {
                return model_reach(w.model, w.facing_deg, w.art_w, dx, dz, hi.y - w.y);
            };
            const float west = w.x - lo.x + reach(1, 0), east = hi.x - w.x + reach(-1, 0);
            const float north = w.z - lo.z + reach(0, 1), south = hi.z - w.z + reach(0, -1);
            const float push = std::min({west, east, north, south});
            if (push <= 0) continue;
            if (push == west) w.x -= push;
            else if (push == east) w.x += push;
            else if (push == north) w.z -= push;
            else w.z += push;
        }
    }
    sheet_.upload();
}

const PlacedScreen* Renderer::screen_behind(float left, float top, float right, float bottom) const {
    for (const PropDraw& p : prop_draws_) {
        if (p.screen && p.screen->shows(left, top, right, bottom)) return &*p.screen;
    }
    return nullptr;
}

void Renderer::update_player_turn(ActorDraw* player, const WorldMap& world,
                                  const RenderOptions& options) {
    if (!player || !player->model || player_turn_area_ != world.area()) {
        player_turn_valid_ = false;
    } else {
        const float shown = player->facing_deg;
        if (options.move_x != 0.0f || options.move_y != 0.0f) {
            float move = std::atan2(options.move_x, options.move_y) * 180.0f / 3.14159265f;
            if (move < 0.0f) move += 360.0f;
            const float off = std::fabs(std::remainder(move - shown, 360.0f));
            // The walk/run keeps its cardinal up to 55 degrees off (input/CameraRelative.h).
            player_turn_valid_ = off <= 56.0f;
            player_turn_deg_ = move;
            player_turn_from_ = shown;
            player_turn_idle_ = 0;
        } else if (player_turn_valid_) {
            const bool moved = std::fabs(player->x - player_turn_x_) > 0.5f ||
                               std::fabs(player->z - player_turn_z_) > 0.5f;
            if (shown != player_turn_from_ || (++player_turn_idle_ > 8 && moved)) {
                player_turn_valid_ = false;
            }
        }
    }
    if (player) {
        player_turn_x_ = player->x;
        player_turn_z_ = player->z;
    }
    player_turn_area_ = world.area();
    if (player && player_turn_valid_) player->turn_deg = player_turn_deg_ - player->facing_deg;
}

void Renderer::build_actor_batches(const std::vector<ActorDraw>& actors, const Camera& camera,
                                   float origin_x, float origin_z, ActorBatches* out) {
    const Vec3 up{0, 1, 0};
    for (const ActorDraw& a : actors) {
        if (a.unseen) continue;
        if (a.on_screen) {
            const UvRect uv = sheet_.uv(a.body);
            const float x0 = a.x - origin_x, x1 = x0 + static_cast<float>(a.art_w), z = a.z - origin_z;
            const float y0 = a.y, y1 = y0 + static_cast<float>(a.art_h);
            push_quad(out->bodies_unlit, Vertex{x0, y0, z, uv.u0, uv.v1, 1.0f}, Vertex{x1, y0, z, uv.u1, uv.v1, 1.0f},
                      Vertex{x1, y1, z, uv.u1, uv.v0, 1.0f}, Vertex{x0, y1, z, uv.u0, uv.v0, 1.0f});
            continue;
        }
        const Vec3 base{a.x - origin_x, a.y, a.z - origin_z};
        const float half = a.art_w * 0.5f;
        const Vec3 nudge = camera.ground_forward * (-0.02f * (128 - a.oam_index) / 128.0f);
        std::vector<Vertex>& dst =
            a.on_prop ? out->bodies_unlit : (a.behind_overlay ? out->bodies_behind : out->bodies);
        if (a.ground_pad && a.model) {
            const Vec3 at = base + Vec3{a.model->offset[0], a.model->offset[1], a.model->offset[2]};
            out->model_draws_ground.push_back({a.model_key, at.x, at.y, at.z});
        } else if (a.model) {
            const Vec3 at = base + nudge +
                            Vec3{a.model->offset[0], a.model->offset[1], a.model->offset[2]};
            const unsigned ptex = (a.hand_style && a.model->model)
                                      ? hand_flash_palette_tex(*a.model->model, a.hand_style->core, a.hand_style->glow)
                                      : 0u;
            (a.on_prop ? out->model_draws_unlit
                       : (a.behind_overlay ? out->model_draws_behind : out->model_draws))
                .push_back({a.model_key, at.x, at.y, at.z, a.flash, a.turn_deg, ptex});
        } else if (!a.pixels.empty()) {
            const Vec3 face_right{1.0f, 0.0f, 0.0f};
            const Vec3 face_out{0.0f, 0.0f, 1.0f};
            const float px = static_cast<float>(a.art_w) / static_cast<float>(a.pixels_w);
            const VolumeFrame frame{base + nudge + face_right * -half + up * static_cast<float>(a.feet),
                                    face_right * px, up * -px, face_out * px};
            emit_volume(dst, a.pixels.data(), a.pixels_w, a.pixels_h, sheet_.uv(a.body), frame);
        } else {
            const UvRect uv = sheet_.uv(a.body);
            const float below = static_cast<float>(a.art_h - a.feet);
            const float above = static_cast<float>(a.feet);
            const Vec3 p0 = base + nudge + camera.right * -half + up * -below;
            const Vec3 p1 = base + nudge + camera.right * half + up * -below;
            const Vec3 p2 = base + nudge + camera.right * half + up * above;
            const Vec3 p3 = base + nudge + camera.right * -half + up * above;
            push_quad(a.alpha < 1.0f ? out->bodies_blended : dst,
                      Vertex{p0.x, p0.y, p0.z, uv.u0, uv.v1, 1.0f},
                      Vertex{p1.x, p1.y, p1.z, uv.u1, uv.v1, 1.0f},
                      Vertex{p2.x, p2.y, p2.z, uv.u1, uv.v0, 1.0f},
                      Vertex{p3.x, p3.y, p3.z, uv.u0, uv.v0, 1.0f});
        }
        if (a.shadow.valid) {
            const UvRect uv = sheet_.uv(a.shadow);
            float north, south, w_half;
            if (a.baked_shadow) {
                north = static_cast<float>(a.feet);
                south = static_cast<float>(a.art_h - a.feet);
                w_half = half;
            } else {
                north = south = kBlobH * 0.5f;
                w_half = std::max(6.0f, half * 0.7f);
            }
            const Vec3 shadow_off =
                (!a.baked_shadow && a.model)
                    ? Vec3{a.model->offset[0], 0.0f, a.model->offset[2]}
                    : Vec3{0.0f, 0.0f, 0.0f};
            const Vec3 g = base + shadow_off + up * 0.15f;
            const Vec3 e{1.0f, 0.0f, 0.0f}, f{0.0f, 0.0f, -1.0f};
            const Vec3 p0 = g + e * -w_half + f * north;
            const Vec3 p1 = g + e * w_half + f * north;
            const Vec3 p2 = g + e * w_half + f * -south;
            const Vec3 p3 = g + e * -w_half + f * -south;
            push_quad(out->shadows, Vertex{p0.x, p0.y, p0.z, uv.u0, uv.v0, 1},
                      Vertex{p1.x, p1.y, p1.z, uv.u1, uv.v0, 1},
                      Vertex{p2.x, p2.y, p2.z, uv.u1, uv.v1, 1},
                      Vertex{p3.x, p3.y, p3.z, uv.u0, uv.v1, 1});
        }
    }
}

}  // namespace log2v
