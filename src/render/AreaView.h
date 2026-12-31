#pragma once

namespace log2v {

// How Renderer::render_rom_area looks at an area map.
struct AreaView {
    int scale = 2;  // image px per map px
    // Orthographic from above one side, so the 3D sides show; else the game's
    // oblique projection.
    bool angled = true;
    float yaw_deg = 30.0f;  // angled: turned from south toward east
    // Angled: only the square of this many tiles round a map tile (0: whole).
    float focus_x = 0.0f, focus_y = 0.0f, reach = 0.0f;
};

}  // namespace log2v
