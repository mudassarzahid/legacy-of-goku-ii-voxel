// Debug and capture output: the atlas and map dumps, heights PPM, screenshots, the asset dump.
// (Renderer.cpp was one file of 2700 lines; the parts share RendererCommon.h.)
#include "render/Renderer.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include "assets/Signature.h"
#include "core/Env.h"
#include "core/Path.h"
#include "core/Png.h"
#include "render/GlCommon.h"
#include "shaders_embedded.h"
#include "render/RendererCommon.h"

namespace log2v {

namespace {

void write_ppm(const char* path, const std::uint8_t* rgba, int w, int h, bool flip) {
    std::FILE* f = open_file(path, "wb");
    if (!f) {
        std::fprintf(stderr, "[render] cannot write %s\n", path);
        return;
    }
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    std::vector<std::uint8_t> row(static_cast<std::size_t>(w) * 3);
    for (int i = 0; i < h; ++i) {
        const int y = flip ? h - 1 - i : i;  // GL rows are bottom-up
        const std::uint8_t* src = rgba + static_cast<std::size_t>(y) * w * 4;
        for (int x = 0; x < w; ++x) {
            row[x * 3 + 0] = src[x * 4 + 0];
            row[x * 3 + 1] = src[x * 4 + 1];
            row[x * 3 + 2] = src[x * 4 + 2];
        }
        std::fwrite(row.data(), 1, row.size(), f);
    }
    std::fclose(f);
}

}  // namespace

void Renderer::draw_atlas_debug(const FrameSnapshot& snapshot, const Scene& scene,
                                const WorldMap& world) {
    update_tiles(snapshot, scene, world);
    glViewport(0, 0, width_, height_);
    glDisable(GL_DEPTH_TEST);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    std::vector<TileVertex> quads;
    for (int t = 0; t < kBgTiles; ++t) {
        const int col = t % 32;
        const int row = t / 32;
        const float x0 = static_cast<float>(col) * 8.0f;
        const float y0 = static_cast<float>(row) * 8.0f;
        const float layer = static_cast<float>(t);
        push_quad(quads, TileVertex{x0, y0, 0, 0, 0, layer, 1},
                  TileVertex{x0 + 8, y0, 0, 1, 0, layer, 1},
                  TileVertex{x0 + 8, y0 + 8, 0, 1, 1, layer, 1},
                  TileVertex{x0, y0 + 8, 0, 0, 1, layer, 1});
    }
    terrain_mesh_.upload(quads);
    terrain_valid_ = false;
    const Mat4 ortho = Mat4::ortho(0, 256, 256, 0, -1, 1);
    const float black[3] = {0, 0, 0};
    bind_terrain_shader(ortho, Vec3{0, 0, 0}, 1e6f, 2e6f, black);
    glUniform1f(u_terrain_alpha_cutoff_, 0.0f);
    terrain_mesh_.draw();
    gl_check("draw_atlas_debug");
}

void Renderer::draw_map_debug(const FrameSnapshot& snapshot, const Scene& scene,
                              const WorldMap& world) {
    update_tiles(snapshot, scene, world);
    glViewport(0, 0, width_, height_);
    glDisable(GL_DEPTH_TEST);
    glClearColor(0.1f, 0.1f, 0.1f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    // 48x32 tiles around the view centre, every world layer composited.
    int ctx = floor_div(world.camera_x() + kScreenWidth / 2, 8);
    int cty = floor_div(world.camera_y() + kScreenHeight / 2, 8);
    // LOG2V_DEBUG_MAP_AT=x,y: centre on that world tile instead, to see the
    // art of the solve window outside the screen (the ROM's map holds it).
    if (const char* at = env::text("LOG2V_DEBUG_MAP_AT")) {
        int ax = 0, ay = 0;
        if (std::sscanf(at, "%d,%d", &ax, &ay) == 2) {
            ctx = ax;
            cty = ay;
        }
    }
    const int x0 = ctx - 24, y0 = cty - 16;
    // Record the world bounds so a crop can be located on the map.
    std::fprintf(stderr, "[map] world tiles x=%d..%d rows %d..%d\n", x0, x0 + 47, y0, y0 + 31);
    // LOG2V_DEBUG_MAP_LAYERS: bit mask of the BGs to draw (default: all but
    // the light layers, which would cover the art they light).
    // LOG2V_DEBUG_MAP_WALK=1 darkens the cells the walk map blocks.
    const char* mask_env = env::text("LOG2V_DEBUG_MAP_LAYERS");
    const int mask = mask_env ? std::atoi(mask_env) : -1;
    const bool show_walk = env::flag("LOG2V_DEBUG_MAP_WALK");
    std::vector<TileVertex> quads;
    for (int bg = 3; bg >= 0; --bg) {
        if (!world.world_layer(bg)) continue;
        if (mask_env ? ((mask >> bg) & 1) == 0 : world.light_layer(bg)) continue;
        const bool opaque = bg == world.ground_layer();
        for (int ty = 0; ty < 32; ++ty) {
            for (int tx = 0; tx < 48; ++tx) {
                const WorldCell* cell = world.cell(x0 + tx, y0 + ty);
                if (!cell || !cell->entry[bg]) continue;
                const std::uint16_t e = cell->entry[bg];
                const UvRect uv = tile_uv((e & 0x400) != 0, (e & 0x800) != 0);
                const float layer = static_cast<float>(e & 0x3FF) + (opaque ? kOpaqueLayer : 0.0f);
                const float px = tx * 8.0f, py = ty * 8.0f;
                const float s =
                    show_walk && world.walk(x0 + tx, y0 + ty) == Walk::Blocked ? 0.4f : 1.0f;
                push_quad(quads, TileVertex{px, py, 0, uv.u0, uv.v0, layer, s},
                          TileVertex{px + 8, py, 0, uv.u1, uv.v0, layer, s},
                          TileVertex{px + 8, py + 8, 0, uv.u1, uv.v1, layer, s},
                          TileVertex{px, py + 8, 0, uv.u0, uv.v1, layer, s});
            }
        }
    }
    terrain_mesh_.upload(quads);
    terrain_valid_ = false;
    const Mat4 ortho = Mat4::ortho(0, 384, 256, 0, -1, 1);
    const float grey[3] = {0.1f, 0.1f, 0.1f};
    bind_terrain_shader(ortho, Vec3{0, 0, 0}, 1e6f, 2e6f, grey);
    terrain_mesh_.draw();
    gl_check("draw_map_debug");
}

bool Renderer::dump_heights(const std::string& path) const {
    const int w = heights_.width(), h = heights_.height();
    if (w <= 0 || h <= 0) return false;
    constexpr int kScale = 6;
    std::vector<std::uint8_t> rgba(static_cast<std::size_t>(w) * kScale * h * kScale * 4, 0);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& c = heights_.at(heights_.x0() + x, heights_.y0() + y);
            std::uint8_t r = 0, g = 0, b = 0;
            const int level = std::min(255, 40 + c.lift * 24);
            switch (c.kind) {
                case ArtCell::Ground: r = g = b = static_cast<std::uint8_t>(level); break;
                case ArtCell::Deco: r = static_cast<std::uint8_t>(level); g = static_cast<std::uint8_t>(level); b = 40; break;
                case ArtCell::Face: r = 200; g = static_cast<std::uint8_t>(c.base * 24); b = 40; break;
                case ArtCell::Ramp: r = 40; g = 160; b = 220; break;
                default: break;
            }
            for (int sy = 0; sy < kScale; ++sy) {
                for (int sx = 0; sx < kScale; ++sx) {
                    std::uint8_t* p = rgba.data() +
                        ((static_cast<std::size_t>(y) * kScale + sy) * w * kScale + x * kScale + sx) * 4;
                    p[0] = r;
                    p[1] = g;
                    p[2] = b;
                    p[3] = 255;
                }
            }
        }
    }
    write_ppm(path.c_str(), rgba.data(), w * kScale, h * kScale, false);
    return true;
}

bool Renderer::capture(const std::string& path) {
    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(width_) * height_ * 4);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, width_, height_, GL_RGBA, GL_UNSIGNED_BYTE, pixels.data());
    if (path.size() > 4 && path.compare(path.size() - 4, 4, ".png") == 0) {
        return write_png(path, pixels.data(), width_, height_, true);
    }
    write_ppm(path.c_str(), pixels.data(), width_, height_, true);
    return true;
}

bool Renderer::read_pixels_rgb(std::vector<std::uint8_t>* out, int* w, int* h) const {
    if (!out || width_ <= 0 || height_ <= 0) return false;
    const std::size_t row_bytes = static_cast<std::size_t>(width_) * 3;
    std::vector<std::uint8_t> raw(row_bytes * static_cast<std::size_t>(height_));
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, width_, height_, GL_RGB, GL_UNSIGNED_BYTE, raw.data());
    out->resize(raw.size());
    for (int y = 0; y < height_; ++y) {
        const std::uint8_t* src = raw.data() + static_cast<std::size_t>(height_ - 1 - y) * row_bytes;
        std::memcpy(out->data() + static_cast<std::size_t>(y) * row_bytes, src, row_bytes);
    }
    if (w) *w = width_;
    if (h) *h = height_;
    return true;
}

bool Renderer::dump_assets(const std::string& dir, const WorldMap& world) const {
    namespace fs = std::filesystem;
    const fs::path base = fs_path(dir);
    std::error_code ec;
    fs::create_directories(base / "tiles", ec);
    fs::create_directories(base / "sprites", ec);
    std::ofstream index(base / "index.tsv");
    if (!index) return false;
    index << "# kind\tsignature\tsize\twhere\tnote\n";
    // The named pixels (through the field palette), what the pack matches:
    // a dump taken mid-fade lists the same keys as one taken after it.
    const std::vector<std::uint8_t>& pixels = tiles_.sig_pixels();
    if (pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256 && world.valid()) {
        // Tiles on screen (plus a margin), each signature once with where it
        // is drawn (layer, tile number, world tile).
        std::map<std::uint64_t, std::vector<std::string>> seen;
        std::map<std::uint64_t, TileRole> seen_roles;
        int tx0 = floor_div(world.camera_x(), 8) - 2, ty0 = floor_div(world.camera_y(), 8) - 2;
        // LOG2V_DEBUG_MAP_AT=x,y: the box centred on that world tile, as for
        // --dump-map: the cells of a building whose anchor is off screen.
        if (const char* at = env::text("LOG2V_DEBUG_MAP_AT")) {
            int ax = 0, ay = 0;
            if (std::sscanf(at, "%d,%d", &ax, &ay) == 2) {
                tx0 = ax - (kScreenWidth / 8 + 4) / 2;
                ty0 = ay - (kScreenHeight / 8 + 4) / 2;
            }
        }
        for (int ty = ty0; ty < ty0 + kScreenHeight / 8 + 4; ++ty) {
            for (int tx = tx0; tx < tx0 + kScreenWidth / 8 + 4; ++tx) {
                const WorldCell* cell = world.cell(tx, ty);
                if (!cell) continue;
                for (int bg = 0; bg < 4; ++bg) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e || !world.world_layer(bg)) continue;
                    const std::uint8_t* rgba = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
                    const std::uint64_t sig = pixel_signature(rgba, 8, 8);
                    auto& where = seen[sig];
                    if (where.empty()) {
                        // The role the height model reads (the pack's or Void).
                        if (static_cast<int>(tile_roles_.size()) == kBgTiles) {
                            seen_roles[sig] = static_cast<TileRole>(tile_roles_[e & 0x3FFu]);
                        }
                        write_png(utf8_string(base / "tiles" / (signature_hex(sig) + ".png")),
                                  rgba, 8, 8, false, true);
                    }
                    if (where.size() < 6) {
                        where.push_back("bg" + std::to_string(bg) + (bg == world.ground_layer() ? "(ground)" : "") +
                                        ":tile" + std::to_string(e & 0x3FFu) + "@" + std::to_string(tx) +
                                        "," + std::to_string(ty));
                    }
                }
            }
        }
        // Every cell of the same box, one line each: what a pack entry for a
        // whole object (a prop's anchor and confirm tiles, a cliff kit) is
        // read from. index.tsv keeps 6 places per signature, so agents
        // rebuilt this grid from world.bin by hand.
        std::ofstream cells(base / "cells.tsv");
        cells << "# x\ty\twalk\tbg0\tbg1\tbg2\tbg3\t(signature, h/v = flipped, - = empty; walk . open # blocked ? unknown;"
              << " ground bg" << world.ground_layer() << "; over the walker:";
        for (int bg = 0; bg < 4; ++bg) {
            if (world.world_layer(bg) && world.over_layer(bg)) cells << " bg" << bg;
        }
        cells << ")\n";
        for (int ty = ty0; ty < ty0 + kScreenHeight / 8 + 4; ++ty) {
            for (int tx = tx0; tx < tx0 + kScreenWidth / 8 + 4; ++tx) {
                const WorldCell* cell = world.cell(tx, ty);
                if (!cell) continue;
                const Walk walk = world.walk(tx, ty);
                cells << tx << "\t" << ty << "\t"
                      << (walk == Walk::Open ? "." : walk == Walk::Blocked ? "#" : "?");
                for (int bg = 0; bg < 4; ++bg) {
                    const std::uint16_t e = cell->entry[bg];
                    cells << "\t";
                    if (!e || !world.world_layer(bg)) {
                        cells << "-";
                        continue;
                    }
                    const std::uint8_t* rgba = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
                    cells << signature_hex(pixel_signature(rgba, 8, 8)) << ((e & 0x400) ? "h" : "")
                          << ((e & 0x800) ? "v" : "");
                }
                cells << "\n";
            }
        }
        for (const auto& [sig, where] : seen) {
            const auto known_role = seen_roles.find(sig);
            const TileRole role = known_role != seen_roles.end() ? known_role->second
                                  : assets_                      ? assets_->tile_role(sig)
                                                                 : TileRole::Auto;
            index << "tile\t" << signature_hex(sig) << "\t8x8\t";
            for (std::size_t i = 0; i < where.size(); ++i) index << (i ? " " : "") << where[i];
            index << "\trole="
                  << (role == TileRole::Ground ? "ground"
                      : role == TileRole::Wall ? "wall"
                      : role == TileRole::Void ? "void"
                                               : "auto")
                  << "\n";
        }
    }
    for (const SpriteRecord& s : last_sprites_) {
        write_png(utf8_string(base / "sprites" / (signature_hex(s.signature) + ".png")),
                  s.rgba.data(), s.w, s.h, false, true);
        const char* role = s.role == SpriteRole::Actor ? "actor" : s.role == SpriteRole::Hud ? "hud" : "dialogue";
        index << "sprite\t" << signature_hex(s.signature) << "\t" << s.w << "x" << s.h << "\toam"
              << s.oam_index << "@screen " << s.x << "," << s.y << "\t" << role
              << (s.overridden ? " (replaced by the pack)" : "") << "\n";
    }
    return true;
}

}  // namespace log2v
