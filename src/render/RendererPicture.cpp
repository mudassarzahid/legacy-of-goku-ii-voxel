// Cutscenes drawn with the field's layers but without a map (he floats up through the clouds when he
// has died, a flyer passes over them): the painted layers stay as they are, the figures before them
// are models and the boxes are the field's.
#include <algorithm>
#include <vector>

#include "gba/Decode.h"
#include "assets/Signature.h"
#include "render/GlCommon.h"
#include "render/PictureMask.h"
#include "render/Renderer.h"

namespace log2v {
namespace {

constexpr std::size_t kPixels = static_cast<std::size_t>(kScreenWidth) * kScreenHeight;

std::uint32_t packed(int r, int g, int b) {
    return static_cast<std::uint32_t>(r) | static_cast<std::uint32_t>(g) << 8 | static_cast<std::uint32_t>(b) << 16 | 0xFF000000u;
}

// `over` in sixteenths over what is there.
std::uint32_t mix(std::uint32_t under, RgbaColor over, int eva, int evb) {
    const auto channel = [&](int shift, int c) { return std::min(255, (c * eva + static_cast<int>(under >> shift & 0xFFu) * evb) / 16); };
    return packed(channel(0, over.r), channel(8, over.g), channel(16, over.b));
}

void paint_layer(const FrameSnapshot& s, const Scene& scene, const BgLayer& layer, std::vector<std::uint32_t>* picture) {
    for (int y = 0; y < kScreenHeight; ++y) {
        for (int x = 0; x < kScreenWidth; ++x) {
            const int mx = (x + layer.scroll_x) & 255, my = (y + layer.scroll_y) & 255;
            const std::uint16_t e = layer.entries[static_cast<std::size_t>(my / 8 * kMapTiles + mx / 8)];
            if (e == 0) continue;
            const int px = (e & 0x0400u) ? 7 - mx % 8 : mx % 8, py = (e & 0x0800u) ? 7 - my % 8 : my % 8;
            const RgbaColor c = sample_bg_tile(s.vram.data(), s.palette.data(), layer.char_base, e & 0x3FF, layer.color256, px, py);
            if (c.a == 0) continue;
            std::uint32_t& to = (*picture)[static_cast<std::size_t>(y * kScreenWidth + x)];
            to = layer.blended ? mix(to, c, scene.blend_eva, scene.blend_evb) : packed(c.r, c.g, c.b);
        }
    }
}

void paint_sprite(const Sprite& s, const std::vector<std::uint8_t>& rgba, const Scene& scene, std::vector<std::uint32_t>* picture) {
    if (s.affine) return;
    for (int y = std::max(0, -s.y); y < std::min(s.h, kScreenHeight - s.y); ++y) {
        for (int x = std::max(0, -s.x); x < std::min(s.w, kScreenWidth - s.x); ++x) {
            const std::uint8_t* p = &rgba[4 * static_cast<std::size_t>(y * s.w + x)];
            if (p[3] == 0) continue;
            std::uint32_t& to = (*picture)[static_cast<std::size_t>((s.y + y) * kScreenWidth + s.x + x)];
            to = s.semi_transparent ? mix(to, {p[0], p[1], p[2], 255}, scene.blend_eva, scene.blend_evb) : packed(p[0], p[1], p[2]);
        }
    }
}

}  // namespace

// A figure of the pack at its sprite's place, in the light the picture round it has.
void Renderer::draw_picture_figure(const PropGpu& gpu, float cx, float cy, const ResolvedPalette& pal) {
    int x, y, w, h;
    game_rect(&x, &y, &w, &h);
    glViewport(x, y, w, h);
    const Vec3 centre = (gpu.lo + gpu.hi) * 0.5f;
    const Mat4 matrix = Mat4::ortho(-cx, kScreenWidth - cx, cy - kScreenHeight, cy, -128, 128) *
                        Mat4::look_at(centre + Vec3{0, 0.35f, 1}, centre, {0, 1, 0});
    screen_shader_.use();
    glUniformMatrix4fv(u_screen_transform_, 1, GL_FALSE, &matrix.m[0][0]);
    glUniform1i(u_screen_mode_, 2);
    glUniform3fv(u_screen_scale_, 1, pal.obj_scale);
    glUniform3fv(u_screen_bias_, 1, pal.obj_bias);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, gpu.palette_tex);
    glEnable(GL_DEPTH_TEST);
    gpu.mesh.draw();
    glDisable(GL_DEPTH_TEST);
    glViewport(0, 0, width_, height_);
}

// A silhouette layer identifies the whole composition even when the flames behind it animate.
bool Renderer::draw_picture_models(const FrameSnapshot& snapshot, const Scene& scene, const ResolvedPalette& pal) {
    if (assets_->pictures().empty()) return false;
    for (const BgLayer& layer : scene.layers) {
        const auto mask = picture_mask(snapshot, layer);
        if (!mask.key) continue;
        std::vector<std::pair<const PropOverride*, const PropGpu*>> meshes;
        for (const auto& part : assets_->pictures()) {
            const auto& alt = part.extra_anchors;
            if (part.anchor != mask.key && std::find(alt.begin(), alt.end(), mask.key) == alt.end()) continue;
            const auto& frames = part.anim_frames;
            const auto& model = frames.empty() ? part.model : frames[(snapshot.frame / part.anim_ticks) % frames.size()];
            const auto* gpu = ensure_vox_gpu(*model, part.scale, part.facing_deg, nullptr);
            if (!gpu) return false;
            meshes.emplace_back(&part, gpu);
        }
        if (meshes.empty()) continue;
        const std::vector<std::uint32_t> backdrop(kPixels, 0);
        draw_frame_fullscreen(backdrop.data());
        ResolvedPalette tint = pal;
        float depth = meshes.front().first->origin[2];
        for (const auto& [part, gpu] : meshes) {
            // Foreground silhouettes stand in front of the fire even where the meshes overlap.
            if (depth != part->origin[2]) glClear(GL_DEPTH_BUFFER_BIT);
            depth = part->origin[2];
            for (int c = 0; c < 3; ++c) {
                tint.obj_scale[c] = pal.bg_scale[c] * (depth > 0 ? 0.32f : 1.0f);
                tint.obj_bias[c] = pal.bg_bias[c];
            }
            draw_picture_figure(*gpu, mask.cx + part->origin[0], mask.cy + part->origin[1], tint);
        }
        return true;
    }
    return false;
}

bool Renderer::draw_picture(const FrameSnapshot& snapshot, const Scene& scene, const RenderOptions& options) {
    if (!assets_ || scene.field || !looks_like_field(snapshot)) return false;
    const ResolvedPalette& pal = palette_resolver_.resolve(snapshot);
    if (scene.sprites.empty()) return draw_picture_models(snapshot, scene, pal);
    struct Figure {
        const PropGpu* gpu;
        float x, y;
        int priority;
    };
    std::vector<Figure> figures;
    std::vector<std::vector<std::uint8_t>> unfaded(scene.sprites.size());
    std::vector<DialogueSpriteInput> boxes;
    std::vector<std::size_t> box_of;
    std::vector<bool> done(scene.sprites.size(), false);
    for (std::size_t i = 0; i < scene.sprites.size(); ++i) {
        const Sprite& s = scene.sprites[i];
        compose_sprite(snapshot, s, &unfaded[i], pal.master.data());
        if (s.priority == 0) {
            boxes.push_back({s.x, s.y, s.art_w, s.art_h, s.scale_x, s.scale_y, s.oam_index, 1.0f, unfaded[i].data()});
            box_of.push_back(i);
            continue;
        }
        if (s.affine || s.semi_transparent) continue;
        if (sprite_hidden_by_bg(snapshot, scene, unfaded[i].data(), s.x, s.y, s.w, s.h, s.priority)) {
            done[i] = true;
            continue;
        }
        const auto* pose = assets_->sprite(pixel_signature(unfaded[i].data(), s.w, s.h));
        if (!pose || !pose->model || pose->model->voxels.empty()) continue;
        const PropGpu* gpu = ensure_vox_gpu(*pose->model, pose->scale, pose->facing_deg, nullptr);
        if (!gpu) continue;
        int top = s.h, bottom = -1;
        for (int y = 0; y < s.h; ++y) {
            for (int x = 0; x < s.w; ++x) {
                if (unfaded[i][4 * static_cast<std::size_t>(y * s.w + x) + 3] == 0) continue;
                top = std::min(top, y);
                bottom = y;
            }
        }
        if (bottom < top) continue;
        figures.push_back({gpu, static_cast<float>(s.x) + 0.5f * static_cast<float>(s.w),
                           static_cast<float>(s.y) + 0.5f * static_cast<float>(top + bottom + 1), s.priority});
        done[i] = true;
    }
    DialogueLayout dialogue;
    if (!boxes.empty()) dialogue = analyze_dialogue(boxes);
    for (std::size_t k = 0; dialogue.active && k < boxes.size(); ++k) {
        if (dialogue.consumed[k]) done[box_of[k]] = true;
    }
    if (figures.empty() && !dialogue.active) return false;
    // A layer in front of a figure would need a picture of its own: none of these scenes has one.
    for (const BgLayer& layer : scene.layers) {
        for (const Figure& f : figures) {
            if (layer.enabled && layer.filled > 0 && layer.priority < f.priority) return false;
        }
    }
    const auto backdrop = static_cast<unsigned>(snapshot.palette[0] | snapshot.palette[1] << 8);
    const auto five = [](unsigned v) { return static_cast<int>((v & 31u) * 255u / 31u); };
    std::vector<std::uint32_t> picture(kPixels, packed(five(backdrop), five(backdrop >> 5), five(backdrop >> 10)));
    std::vector<std::uint8_t> shown;
    for (int priority = 3; priority >= 0; --priority) {
        for (std::size_t bg = scene.layers.size(); bg-- > 0;) {
            const BgLayer& layer = scene.layers[bg];
            if (layer.enabled && layer.priority == priority) paint_layer(snapshot, scene, layer, &picture);
        }
        for (std::size_t i = scene.sprites.size(); i-- > 0;) {
            const Sprite& s = scene.sprites[i];
            if (done[i] || s.priority != priority) continue;
            compose_sprite(snapshot, s, &shown);
            paint_sprite(s, shown, scene, &picture);
        }
    }
    draw_frame_fullscreen(picture.data());
    std::stable_sort(figures.begin(), figures.end(), [](const Figure& a, const Figure& b) { return a.priority > b.priority; });
    for (const Figure& f : figures) draw_picture_figure(*f.gpu, f.x, f.y, pal);
    if (dialogue.active && !options.hide_hud) {
        draw_dialogue_overlay(dialogue, dialogue_shaker_.update(dialogue, options.paused), pal.obj_scale, pal.obj_bias);
    }
    gl_check("draw_picture");
    return true;
}

}  // namespace log2v
