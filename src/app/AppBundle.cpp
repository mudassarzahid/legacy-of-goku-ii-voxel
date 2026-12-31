// Snapshot bundles written by --snapshot and restored by --resume.
#include "app/AppInternal.h"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <vector>

#include "core/Path.h"
#include "core/Png.h"
#include "gba/Decode.h"
#include "host/mgba/MgbaHost.h"
#include "render/DayCycle.h"
#include "render/Renderer.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

bool write_frame_png(const std::string& path, const std::uint32_t* xbgr) {
    std::vector<std::uint8_t> rgba(static_cast<std::size_t>(kScreenWidth) * kScreenHeight * 4);
    for (int i = 0; i < kScreenWidth * kScreenHeight; ++i) {
        const std::uint32_t c = xbgr[i];
        rgba[i * 4 + 0] = static_cast<std::uint8_t>(c & 0xFF);
        rgba[i * 4 + 1] = static_cast<std::uint8_t>((c >> 8) & 0xFF);
        rgba[i * 4 + 2] = static_cast<std::uint8_t>((c >> 16) & 0xFF);
        rgba[i * 4 + 3] = 255;
    }
    return write_png(path, rgba.data(), kScreenWidth, kScreenHeight, false);
}

}  // namespace

bool save_view(const std::string& path, const ViewState& view, const std::string& extra) {
    std::ofstream out(fs_path(path));
    if (!out) return false;
    out << "voxel=" << (view.voxel ? 1 : 0) << "\n"
        << "free_look=" << (view.free_look ? 1 : 0) << "\n"
        << "follow=" << (view.follow ? 1 : 0) << "\n"
        << "auto_camera=" << (view.auto_camera ? 1 : 0) << "\n"
        << "yaw=" << view.yaw << "\n"
        << "pitch=" << view.pitch << "\n"
        << "distance=" << view.distance << "\n";
    // The lighting the player saw, so a replay can recreate it (outdoors only).
    if (view.hour >= 0.0f) out << "hour=" << view.hour << "\ntime=" << describe_hour(view.hour) << "\n";
    out << extra;
    return static_cast<bool>(out);
}

bool load_view(const std::string& path, ViewState* view) {
    std::ifstream in(fs_path(path));
    if (!in) return false;
    std::string line;
    while (std::getline(in, line)) {
        const auto eq = line.find('=');
        if (eq == std::string::npos) continue;
        const std::string key = line.substr(0, eq);
        const std::string value = line.substr(eq + 1);
        const float number = static_cast<float>(std::atof(value.c_str()));
        if (key == "voxel") view->voxel = number != 0.0f;
        else if (key == "free_look") view->free_look = number != 0.0f;
        else if (key == "follow") view->follow = number != 0.0f;
        else if (key == "auto_camera") view->auto_camera = number != 0.0f;
        else if (key == "yaw") view->yaw = number;
        else if (key == "pitch") view->pitch = number;
        else if (key == "distance") view->distance = number;
        else if (key == "hour") view->hour = number;
        else if (key == "rom_area") std::sscanf(value.c_str(), "%d/%d", &view->region, &view->sub);
    }
    return true;
}

void dump_scene(const Scene& scene, const WorldMap& world, std::FILE* out) {
    std::fprintf(out, "[scene] field=%d dispcnt=0x%04X bldcnt=0x%04X eva=%d evb=%d"
                " world camera=(%d,%d) ground=bg%d area=%llu revision=%llu\n",
                scene.field ? 1 : 0, scene.dispcnt, scene.bldcnt, scene.blend_eva,
                scene.blend_evb, world.camera_x(), world.camera_y(),
                world.ground_layer(), static_cast<unsigned long long>(world.area()),
                static_cast<unsigned long long>(world.revision()));
    for (int bg = 0; bg < 4; ++bg) {
        const BgLayer& layer = scene.layers[bg];
        std::fprintf(out, "  bg%d enabled=%d filled=%4d world=%d ground=%d screen=0x%05X"
                    " char=0x%05X 256=%d scroll=(%d,%d) priority=%d blended=%d\n",
                    bg, layer.enabled ? 1 : 0, layer.filled, world.world_layer(bg) ? 1 : 0,
                    world.ground_layer() == bg ? 1 : 0, layer.screen_base, layer.char_base,
                    layer.color256 ? 1 : 0, layer.scroll_x, layer.scroll_y, layer.priority,
                    layer.blended ? 1 : 0);
    }
    int actors = 0, hud = 0, dialogue = 0;
    for (const Sprite& sprite : scene.sprites) {
        switch (sprite.role) {
            case SpriteRole::Actor: ++actors; break;
            case SpriteRole::Hud: ++hud; break;
            case SpriteRole::Dialogue: ++dialogue; break;
        }
    }
    std::fprintf(out, "  sprites=%zu actors=%d hud=%d dialogue=%d\n",
                scene.sprites.size(), actors, hud, dialogue);
    std::fprintf(out, "  walk map: found=%d at map px (%d,%d), world has it=%d\n",
                scene.memory.found ? 1 : 0, scene.memory.walk_x, scene.memory.walk_y,
                world.has_walk() ? 1 : 0);
}

bool write_snapshot(const std::string& dir, MgbaHost& host, const WorldMap& world,
                    const Renderer& renderer, const Scene& scene, const ViewState& view,
                    const std::string& save_path, std::uint64_t frame) {
    namespace fs = std::filesystem;
    std::error_code ec;
    fs::create_directories(fs_path(dir), ec);
    bool ok = host.save_state(dir + "/state.ss");
    ok = world.save(dir + "/world.bin") && ok;
    ok = renderer.save_heights(dir + "/heights.bin") && ok;
    char extra[256];
    int region = 0, sub = 0;
    char rom_area[48] = "";
    if (world.rom_area(&region, &sub)) std::snprintf(rom_area, sizeof(rom_area), "rom_area=%d/%d\n", region, sub);
    std::snprintf(extra, sizeof(extra), "rom=%s\nframe=%llu\narea=%llu\n%s", host.game_code().c_str(),
                  static_cast<unsigned long long>(frame),
                  static_cast<unsigned long long>(world.area()), rom_area);
    ok = save_view(dir + "/view.ini", view, extra) && ok;
    if (fs::exists(fs_path(save_path), ec)) {
        fs::copy_file(fs_path(save_path), fs_path(dir + "/game.sav"), fs::copy_options::overwrite_existing, ec);
    }
    write_frame_png(dir + "/frame2d.png", host.framebuffer());
    if (std::FILE* f = open_file(dir + "/scene.txt", "w")) {
        dump_scene(scene, world, f);
        std::fprintf(f, "\nsprites drawn (signature, role, oam, screen box):\n");
        for (const Renderer::SpriteRecord& s : renderer.last_sprites()) {
            std::fprintf(f, "  %016llx %s oam%d at %d,%d %dx%d%s\n",
                         static_cast<unsigned long long>(s.signature),
                         s.role == SpriteRole::Actor ? "actor" : s.role == SpriteRole::Hud ? "hud" : "dialogue",
                         s.oam_index, s.x, s.y, s.w, s.h, s.overridden ? " (replaced)" : "");
        }
        std::fclose(f);
    }
    if (std::FILE* f = open_file(dir + "/heights.txt", "w")) {
        std::fputs("Per-cell classification of the solved window (see HeightModel::debug_grid):\n", f);
        std::fputs(renderer.heights_grid().c_str(), f);
        std::fclose(f);
    }
    renderer.dump_assets(dir + "/assets", world);
    return ok;
}

bool resume_from(const std::string& dir, MgbaHost& host, WorldMap& world, Renderer& renderer,
                 bool fresh_heights, ViewState* view) {
    if (!host.load_state(dir + "/state.ss")) return false;
    if (!world.load(dir + "/world.bin", fresh_heights)) {
        std::fprintf(stderr, "[resume] no world cache in %s: starting an empty one\n", dir.c_str());
        world.reset();
    }
    if (!fresh_heights && !renderer.load_heights(dir + "/heights.bin", world.area())) {
        std::fprintf(stderr, "[resume] no height memory in %s\n", dir.c_str());
    }
    load_view(dir + "/view.ini", view);
    return true;
}

}  // namespace log2v
