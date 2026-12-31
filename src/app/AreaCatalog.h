// The area catalog: every field area of the ROM's table, solved whole from
// the cartridge alone, and the groups of content it holds (trees, cliffs,
// buildings, ...), so areas can be played and checked one group at a time.
#pragma once

#include <string>
#include <vector>

namespace log2v {

struct AppOptions;

// `log2v --area-catalog FILE.tsv`: opens a hidden GL context, solves each
// area (Renderer::summarize_rom_areas) with the asset pack in `assets_dir`
// and writes one row per FieldMap. Returns the process exit code.
int run_area_catalog(const std::string& rom_path, const std::string& assets_dir,
                     const std::string& out_path);

// `log2v --area-render DIR [--area R/S[/V]]...`: draws each area map (or the
// ones named) as `area_view` says, from the cartridge alone
// (Renderer::render_rom_area), as DIR/R-S-vV.png, then the close-ups of
// `--area-spots`, twice as large, as DIR/NAME.png. Returns the exit code.
int run_area_renders(const AppOptions& options);

// `log2v --terrain-audit FILE.tsv [--area R/S[/V]]...`: counts, for each area
// (or the ones named), where the built terrain disagrees with the game's
// collision (voxel/TerrainAudit), one row per map. tools/terrain_audit.py runs
// it over both ROMs and holds every map to its last accepted counts.
int run_terrain_audit(const std::string& rom_path, const std::string& assets_dir, const std::string& out_path,
                      const std::vector<std::string>& only);

}  // namespace log2v
