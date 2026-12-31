// Structural detection, watermark/text extraction, shout detection (ALL CAPS or
// closing exclamation marks) and shake state for Legacy of Goku II's priority-0 dialogue boxes.
// Host- and GL-free so it stays decoupled from mGBA, SDL and OpenGL.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

namespace log2v {

struct DialogueSpriteInput {
    int x = 0, y = 0;
    int w = 0, h = 0;
    float scale_x = 1.0f, scale_y = 1.0f;
    int oam_index = 0;
    float alpha = 1.0f;
    // Unfaded RGBA pixels (w * h * 4 bytes).
    const std::uint8_t* rgba = nullptr;
};

struct DialoguePanel {
    int x = 0, y = 0;
    int w = 0, h = 0;
    // Screen-space draw rect in GBA px (equals x,y,w,h when unscaled).
    float draw_x = 0.0f, draw_y = 0.0f;
    float draw_w = 0.0f, draw_h = 0.0f;
    int oam_index = 0;
    float alpha = 1.0f;
    // True for scanline text/choice/banner boxes; false for framed portraits.
    bool is_text_box = false;
    // True for spoken dialogue boxes and their paired portrait (eligible for shout shake).
    bool can_shake = false;
    // The box's own odd-row fill colour and its darker 'Z' watermark shade
    // (unfaded RGB); a portrait carries its text box's fill.
    std::array<std::uint8_t, 3> fill_rgb{32, 139, 90};
    std::array<std::uint8_t, 3> watermark_rgb{32, 98, 65};
    // For text box: w * h * 4 RGBA of crisp text/marker pixels (alpha 255 on content, 0 elsewhere).
    // For portrait: w * h * 4 RGBA of the full unfaded portrait sprite.
    std::vector<std::uint8_t> content_rgba;
    // For text box: w * h single-channel [0..255] reconstructed smooth 'Z' emblem mask.
    std::vector<std::uint8_t> watermark_mask;
};

enum class ShoutState : std::uint8_t {
    None,     // clearly mixed-case, speaker name only, or too little text
    Pending,  // uppercase so far, but short or could still be a typing speaker name;
              // or mixed case ending in two or more exclamation marks
    Certain,  // spoken text after any speaker name is clearly ALL CAPS
};

struct DialogueLayout {
    bool active = false;
    bool all_caps = false;
    ShoutState shout = ShoutState::None;
    int text_pixels = 0;
    std::vector<DialoguePanel> panels;
    // Indices into the input array that were consumed into `panels`.
    std::vector<bool> consumed;
};

// Inspects priority-0 UI candidates, stitches contiguous metallic-framed
// scanline boxes (including multi-row choice boxes, grey system notes,
// affine-scaled dialogue boxes and area-name banners) and pairs any adjacent
// metallic-framed portrait tile(s), extracts crisp content and smooth 'Z'
// watermark buffers, and classifies whether the spoken text is shouted.
DialogueLayout analyze_dialogue(const std::vector<DialogueSpriteInput>& sprites);

// Classifies a dialogue text mask (w x h, non-zero on text pixels, 3 px border)
// into None / Pending / Certain shout, ignoring a leading "SPEAKER:" prefix.
ShoutState classify_dialogue_shout(const std::vector<std::uint8_t>& text_mask, int w, int h);

struct DialogueShakeOutput {
    // Dialogue box + portrait offset in GBA screen pixels.
    float box_dx = 0.0f;
    float box_dy = 0.0f;
    // Brief RPG shout-impact offset for the 3D camera in world pixels
    // (along camera.right and camera.up).
    float cam_dx = 0.0f;
    float cam_dy = 0.0f;
    // Normalized shout intensity [0..1] (1 on onset, ~0.45 sustained).
    float intensity = 0.0f;
};

class DialogueShaker {
public:
    DialogueShakeOutput update(const DialogueLayout& layout, bool paused);

private:
    bool was_active_ = false;
    bool shouting_ = false;
    int last_text_pixels_ = 0;
    std::uint32_t steady_frames_ = 0;
    std::uint32_t shout_frames_ = 0;
    std::uint32_t impact_frames_ = 0;
};

}  // namespace log2v
