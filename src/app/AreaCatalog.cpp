#include "app/AreaCatalog.h"

#include <SDL.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "app/App.h"
#include "assets/AssetPack.h"
#include "core/Path.h"
#include "gba/FieldAreas.h"
#include "gba/FieldPalette.h"
#include "render/GlCommon.h"
#include "render/Renderer.h"
#include "voxel/TerrainAudit.h"

namespace log2v {
namespace {

// Thresholds a group needs, in cells of the whole map. A lone 3-row rock or
// a single tree's trunk should not put an area in a group whose pass is
// about getting that kind of content right.
constexpr int kMinFaceCells = 24;    // about two 4x3 cliff faces
constexpr int kMinStoodCells = 16;   // one small house front
constexpr int kMinPassCells = 6;

int cliff_count(const Renderer::AreaSummary& s) {
    return std::max(s.face_cells, s.rock_cells);
}

std::string area_groups(const Renderer::AreaSummary& s) {
    if (!s.valid) return "-";
    std::string groups;
    auto add = [&groups](const char* name) {
        if (!groups.empty()) groups += ',';
        groups += name;
    };
    if (s.indoors) add("room");
    if (!s.indoors && cliff_count(s) >= kMinFaceCells) add("cliffs");
    if (s.pass_cells >= kMinPassCells || s.slope_cells >= kMinPassCells) add("slopes");
    if (s.trees > 0 || s.forest_trees > 0) add("trees");
    if (!s.indoors && s.stood_cells >= kMinStoodCells) add("buildings");
    if (s.props > 0 || s.dome) add("props");
    if (s.water_layer || s.water_cells) add("water");
    if (s.bridge_cells) add("bridges");
    if (s.forest_trees) add("forests");
    if (s.dome) add("domes");
    if (s.levels > 1) add("multilevel");
    if (s.light_layer) add("light");
    if (s.backdrop) add("backdrop");
    return groups.empty() ? "plain" : groups;
}


// The ROM, its field palette and a renderer on a hidden GL context: what
// the catalog and the area renders both solve the areas with.
template <typename Fn>
int with_rom_renderer(const char* tag, const std::string& rom_path, const std::string& assets_dir, Fn fn) {
    std::ifstream rom_file(fs_path(rom_path), std::ios::binary);
    const std::vector<std::uint8_t> rom((std::istreambuf_iterator<char>(rom_file)),
                                        std::istreambuf_iterator<char>());
    if (rom.empty()) {
        std::fprintf(stderr, "[%s] cannot read %s\n", tag, rom_path.c_str());
        return 1;
    }
    std::size_t bg_off = 0, obj_off = 0;
    if (!find_rom_field_palette(rom.data(), rom.size(), &bg_off, &obj_off)) {
        std::fprintf(stderr, "[%s] no field palette in this ROM\n", tag);
        return 1;
    }
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        std::fprintf(stderr, "[%s] SDL_Init failed: %s\n", tag, SDL_GetError());
        return 1;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 2);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_Window* window = SDL_CreateWindow("log2v areas", SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
                                          64, 64, SDL_WINDOW_OPENGL | SDL_WINDOW_HIDDEN);
    SDL_GLContext gl = window ? SDL_GL_CreateContext(window) : nullptr;
    if (!gl) {
        std::fprintf(stderr, "[%s] no GL context: %s\n", tag, SDL_GetError());
        if (window) SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    SDL_GL_MakeCurrent(window, gl);
    int code = 1;
    {
        Renderer renderer;
        std::string error;
        AssetPack assets;
        if (!load_gl_functions(SDL_GL_GetProcAddress, &error)) {
            std::fprintf(stderr, "[%s] %s\n", tag, error.c_str());
        } else if (!renderer.init(&error)) {
            std::fprintf(stderr, "[%s] renderer init failed: %s\n", tag, error.c_str());
        } else {
            std::string log;
            assets.load(assets_dir, &log);
            if (!log.empty()) std::fprintf(stderr, "[assets] %s", log.c_str());
            renderer.set_assets(&assets);
            renderer.set_async_builds(false);
            code = fn(renderer, rom, rom.data() + bg_off);
            renderer.shutdown();
        }
    }
    SDL_GL_DeleteContext(gl);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return code;
}

// "R/S" or "R/S/V" (variant); false when the text is neither.
bool parse_area(const std::string& text, int* region, int* sub, int* variant) {
    *variant = -1;
    const int n = std::sscanf(text.c_str(), "%d/%d/%d", region, sub, variant);
    return n >= 2;
}

// Whether `area` is one of `only` ("R/S" names every variant), or `only` is empty.
bool wanted_area(const AreaSpec& area, const std::vector<std::string>& only) {
    if (only.empty()) return true;
    for (const std::string& want : only) {
        int r = 0, s = 0, v = -1;
        if (parse_area(want, &r, &s, &v) && r == area.region && s == area.sub && (v < 0 || v == area.variant)) {
            return true;
        }
    }
    return false;
}

}  // namespace

int run_area_catalog(const std::string& rom_path, const std::string& assets_dir,
                     const std::string& out_path) {
    return with_rom_renderer("catalog", rom_path, assets_dir,
                             [&](Renderer& renderer, const std::vector<std::uint8_t>& rom,
                                 const std::uint8_t* palette) {
        int code = 1;
        std::vector<std::pair<const AreaSpec*, Renderer::AreaSummary>> rows;
        if (!renderer.summarize_rom_areas(rom.data(), rom.size(), palette, &rows)) {
            std::fprintf(stderr, "[catalog] no area table in this ROM\n");
        }
        std::FILE* out = rows.empty() ? nullptr : open_file(out_path, "w");
        if (out) {
            std::fprintf(out,
                         "region\tsub\tvariant\tfmap\ttiles_w\ttiles_h\texits\tgroups\tindoors\t"
                         "ground\tfaces\tpasses\tslopes\tstood\ttree_cells\tsunken\toutside\t"
                         "levels\tmax_lift\ttrees\tpack_trees\tforest_trees\tprops\tcliff_kit\t"
                         "dome\twater\tlight\ttiles_used\tms\tcliffs\tbridges\twater_cells\tbackdrop\n");
            std::map<std::string, int> per_group;
            for (const auto& [spec, s] : rows) {
                const std::string groups = area_groups(s);
                std::size_t from = 0;
                while (from <= groups.size()) {
                    const std::size_t comma = groups.find(',', from);
                    const std::size_t end = comma == std::string::npos ? groups.size() : comma;
                    ++per_group[groups.substr(from, end - from)];
                    from = end + 1;
                }
                std::fprintf(out,
                             "%d\t%d\t%d\t0x%08x\t%d\t%d\t%zu\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t"
                             "%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.0f\t%d\t%d\t%d\t%s\n",
                             spec->region, spec->sub, spec->variant, spec->fmap_addr, s.tiles_w,
                             s.tiles_h, spec->exits.size(), groups.c_str(), s.indoors ? 1 : 0,
                             s.ground_cells, s.face_cells, s.pass_cells, s.slope_cells, s.stood_cells,
                             s.tree_cells, s.sunken_cells, s.outside_cells, s.levels, s.max_lift, s.trees,
                             s.pack_trees, s.forest_trees, s.props, s.cliff_kit_columns, s.dome ? 1 : 0,
                             s.water_layer ? 1 : 0, s.light_layer ? 1 : 0, s.tiles_used, s.ms,
                             cliff_count(s), s.bridge_cells, s.water_cells, s.backdrop ? s.backdrop : "-");
            }
            std::fclose(out);
            std::printf("[catalog] %zu area maps -> %s\n", rows.size(), out_path.c_str());
            for (const auto& [group, count] : per_group) {
                std::printf("[catalog]   %-10s %d\n", group.c_str(), count);
            }
            code = 0;
        } else if (!rows.empty()) {
            std::fprintf(stderr, "[catalog] cannot write %s\n", out_path.c_str());
        }
        return code;
    });
}

int run_area_renders(const AppOptions& options) {
    return with_rom_renderer("area-render", options.rom_path, options.assets_dir,
                             [&](Renderer& renderer, const std::vector<std::uint8_t>& rom,
                                 const std::uint8_t* palette) {
        const std::vector<AreaSpec>* areas = renderer.load_rom_areas(rom.data(), rom.size());
        if (!areas) {
            std::fprintf(stderr, "[area-render] no area table in this ROM\n");
            return 1;
        }
        std::error_code ec;
        std::filesystem::create_directories(fs_path(options.area_render_dir), ec);
        int at = 0, done = 0, failed = 0;
        const auto draw = [&](const AreaSpec& area, const AreaView& view, const std::string& name) {
            if (at++ % options.area_parts != options.area_part) return;
            const std::string path = utf8_string(fs_path(options.area_render_dir) / (name + ".png"));
            std::string note;
            const bool ok = renderer.render_rom_area(area, palette, view, path, &note);
            ++(ok ? done : failed);
            std::fprintf(ok ? stdout : stderr, "[area-render] %s.png %s\n", name.c_str(), note.c_str());
        };
        for (const AreaSpec& area : *areas) {
            if (!wanted_area(area, options.area_only)) continue;
            draw(area, options.area_view,
                 std::to_string(area.region) + "-" + std::to_string(area.sub) + "-v" + std::to_string(area.variant));
        }
        std::ifstream spots(fs_path(options.area_spots_path));
        for (std::string line; std::getline(spots, line);) {
            char name[64];
            int region = 0, sub = 0, variant = 0;
            AreaView view = options.area_view;
            view.scale *= 2;
            if (std::sscanf(line.c_str(), "%63s %d/%d/%d %f,%f,%f %f", name, &region, &sub, &variant,
                            &view.focus_x, &view.focus_y, &view.reach, &view.yaw_deg) != 8) {
                continue;
            }
            for (const AreaSpec& area : *areas) {
                if (area.region == region && area.sub == sub && area.variant == variant) draw(area, view, name);
            }
        }
        std::printf("[area-render] %d pictures -> %s (%d did not build)\n", done, options.area_render_dir.c_str(), failed);
        return done > 0 ? 0 : 1;
    });
}

int run_terrain_audit(const std::string& rom_path, const std::string& assets_dir, const std::string& out_path,
                      const std::vector<std::string>& only) {
    return with_rom_renderer("audit", rom_path, assets_dir,
                             [&](Renderer& renderer, const std::vector<std::uint8_t>& rom,
                                 const std::uint8_t* palette) {
        const std::vector<AreaSpec>* areas = renderer.load_rom_areas(rom.data(), rom.size());
        std::FILE* out = areas ? open_file(out_path, "w") : nullptr;
        if (!out) {
            std::fprintf(stderr, "[audit] %s\n", areas ? ("cannot write " + out_path).c_str()
                                                       : "no area table in this ROM");
            return 1;
        }
        std::fprintf(out, "area\tindoors\twalkable\tburied\topen_pairs\tcut_ground\tedges\tbarriers\t"
                          "barriers_n\tbarriers_s\tbarriers_w\tbarriers_e\trock_edges\trock_barriers\t"
                          "rising\tnot_rising\ttops\trock_tops\n");
        int done = 0;
        for (const AreaSpec& area : *areas) {
            if (!wanted_area(area, only)) continue;
            TerrainAudit a;
            bool indoors = false;
            if (!renderer.audit_rom_area(area, palette, &a, &indoors)) continue;
            std::fprintf(out, "%d/%d/%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n",
                         area.region, area.sub, area.variant, indoors ? 1 : 0, a.walkable, a.buried,
                         a.open_pairs, a.cut_ground, a.all_edges(), a.all_barriers(), a.barriers[0],
                         a.barriers[1], a.barriers[2], a.barriers[3], a.rock_edges, a.rock_barriers,
                         a.rising, a.not_rising, a.tops, a.rock_tops);
            ++done;
        }
        std::fclose(out);
        std::printf("[audit] %d area maps -> %s\n", done, out_path.c_str());
        return done > 0 ? 0 : 1;
    });
}

}  // namespace log2v
