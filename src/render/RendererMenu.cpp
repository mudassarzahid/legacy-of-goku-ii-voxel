// The pause menu, drawn anew from what the game holds (gba/GameMenu.h): the fighter on a stage with
// his figures and moves on one page, the items as models, the quests and the options.
//
// The game keeps running it: it takes the keys, turns the pages and says what is chosen. Whatever
// this does not know how to read is left to the game's own picture.
#include "render/Renderer.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "assets/Signature.h"
#include "gba/FieldChunks.h"
#include "gba/GameMenu.h"
#include "render/MenuCanvas.h"
#include "render/MoveShow.h"
#include "render/TitleFight.h"
#include "render/TitleTransition.h"

namespace log2v {
namespace {

constexpr float kFramesPerSecond = 59.7275f;

// The faces of the status page in the order of the cartridge, and who stands there then.
struct Form {
    int fighter;
    const char* folder;  // under models/characters
    bool golden;         // a Super Saiyan
};
constexpr std::array<Form, MenuBook::kFaces> kForms{{
    {0, "playable/gohan_gi_base", false}, {0, "playable/gohan_armor_pad", false}, {0, "playable/gohan_armor_base", false},
    {0, "playable/gohan_overalls", false}, {0, "playable/gohan_armor_ssj2", true}, {0, "playable/gohan_armor_ssj", true},
    {4, "playable/goku_base", false}, {4, "playable/goku_ssj", true}, {5, "npcs/hercule", false},
    {1, "playable/piccolo_cape", false}, {1, "playable/piccolo_nocape", false}, {3, "playable/trunks_jacket_base", false},
    {3, "playable/trunks_armor_base", false}, {3, "playable/trunks_armor_ssj", true}, {3, "playable/trunks_jacket_ssj", true},
    {3, "playable/trunks_intro_base", false}, {2, "playable/vegeta_base", false}, {2, "playable/vegeta_ssj", true},
}};
constexpr std::array<int, kFighters> kUsualFace{0, 9, 16, 11, 6, 8};
// Their light: what surrounds them, and the clouds' second colour.
constexpr std::array<Ink, kFighters> kLight{{{0.42f, 0.52f, 1.0f}, {0.36f, 0.95f, 0.45f}, {0.30f, 0.55f, 1.0f}, {0.72f, 0.45f, 1.0f},
                                             {1.0f, 0.52f, 0.20f}, {1.0f, 0.72f, 0.25f}}};
constexpr Ink kGoldLight{1.0f, 0.80f, 0.22f};

constexpr Ink kWhite{0.96f, 0.97f, 1.0f}, kGold{1.0f, 0.78f, 0.22f}, kDim{0.62f, 0.62f, 0.80f}, kFaint{0.50f, 0.49f, 0.70f};
constexpr Ink kGlass{0.105f, 0.062f, 0.22f, 0.79f}, kRim{0.60f, 0.56f, 0.95f, 0.9f}, kGoldRim{1.0f, 0.74f, 0.25f, 1.0f};
constexpr Ink kClouds{0.74f, 0.20f, 0.78f};
constexpr Ink kHealth{1.0f, 0.20f, 0.24f}, kEnergy{0.12f, 0.90f, 0.52f}, kExperience{1.0f, 0.76f, 0.20f};

float smooth(float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

std::string with(std::string text, const char* what, const std::string& in) {
    if (const auto at = text.find(what); at != std::string::npos) text.replace(at, 2, in);
    return text;
}

int page_place(MenuPage page) {  // from left to right: R goes on, L back, round and round
    switch (page) {
        case MenuPage::Journal: return 0;
        case MenuPage::Status: return 1;
        case MenuPage::Items: return 2;
        default: return 3;
    }
}

}  // namespace

// What the menu keeps from one frame to the next.
struct Renderer::Menu {
    MenuBook book;
    MenuCanvas canvas;
    const std::uint8_t* rom = nullptr;  // whose lettering the canvas has
    bool pause_palette_loaded = false;  // status-page portraits need the pause menu's palette
    bool title_art_loaded = false;
    std::uint64_t pack = 0;             // revision of the pack `asked` goes by

    bool up = false;
    MenuPage page = MenuPage::None;
    GameMenu files;
    std::optional<std::uint32_t> title_start;
    std::uint32_t frame = 0;  // the last one drawn
    std::uint32_t chosen_since = 0;
    std::uint32_t object = 0;
    int fighter = -1, chosen = 0, tab = 0;
    float turn = 0.0f;    // where the page comes from: +1 from the right
    float marker = 0.0f;  // of the headline, 0..3
    float row = 0.0f, top = 0.0f;
    float acting = 0.0f;  // 0: he stands there, 1: he shows a move
    std::array<float, 5> bars{};  // as drawn: health, energy, strength, power, endurance
    std::array<float, 5> was{};
    float exp = 0.0f;
    Ink light = kLight[0];
    std::array<int, kFighters> faces = kUsualFace;
    std::unordered_map<std::string, std::uint32_t> asked;  // models on their way, since which frame
    std::unordered_map<std::uint32_t, std::uint64_t> pictures;  // signature of an item's sprite

    // Moves a figure towards where it belongs, a share of the way each sixtieth of a second.
    static void ease(float* v, float to, float share, std::uint32_t frames) {
        *v = to + (*v - to) * std::pow(1.0f - share, static_cast<float>(std::min<std::uint32_t>(frames, 600)));
        if (std::abs(*v - to) < 1e-4f) *v = to;
    }
};

// Headless captures may run many ticks after the skip before drawing their first frame.
void Renderer::start_title(std::uint32_t frame) {
    if (menu_) menu_->title_start = frame;
}

void Renderer::MenuDeleter::operator()(Menu* menu) const { delete menu; }

bool Renderer::init_menu(std::string* error) {
    menu_.reset(new Menu);
    return menu_->canvas.init(error);
}

// A model by its file. In the window a worker loads and meshes it: null until it is there.
const Renderer::PropGpu* Renderer::menu_model(const std::string& file, float scale) {
    const std::shared_ptr<const VoxModel> model = assets_->lent_model(file);
    if (model) {
        const VoxMeshKey key = vox_mesh_key({model.get(), scale, 0.0f, nullptr});
        if (!terrain_async_ || prop_meshes_.contains(key) || cast_meshes_.contains(key)) return ensure_vox_gpu(*model, scale, 0.0f, nullptr);
    }
    // One that never came, or was dropped again, is asked for anew after two seconds.
    const auto [it, fresh] = menu_->asked.try_emplace(file, menu_->frame);
    if (!fresh && menu_->frame - it->second < 120) return nullptr;
    it->second = menu_->frame;
    if (terrain_async_) {
        cast_first({{0, 0, 0, file, model, scale, 0.0f}});
        return nullptr;
    }
    auto loaded = std::make_shared<VoxModel>();
    std::string error;
    if (!load_vox(file, loaded.get(), &error)) {
        std::fprintf(stderr, "[menu] %s\n", error.c_str());
        return nullptr;
    }
    return ensure_vox_gpu(*assets_->lend_model(file, std::move(loaded)), scale, 0.0f, nullptr);
}

const Renderer::PropGpu* Renderer::menu_switch_model(const GameMenu::SwitchSlot& slot, std::uint8_t anim, std::uint8_t frame, bool* golden) {
    const std::vector<ActorFrame> frames = assets_->actor_frames(slot.char_id);
    const ActorFrame* pick = nullptr;
    const ActorFrame* idle = nullptr;
    const ActorFrame* any = nullptr;
    for (const ActorFrame& f : frames) {
        if (!any) any = &f;
        if (f.dir == 0 && f.anim_idx == 0 && f.frame_idx == 0) idle = &f;
        if (f.dir == 0 && f.anim_idx == anim && f.frame_idx == frame) {
            pick = &f;
            break;
        }
    }
    if (!pick) pick = idle ? idle : any;
    if (pick) {
        if (golden) *golden = pick->file.find("_ssj") != std::string::npos;
        return menu_model(pick->file, pick->scale);
    }
    const Form& form = kForms[static_cast<std::size_t>(kUsualFace[static_cast<std::size_t>(slot.fighter)])];
    if (golden) *golden = form.golden;
    return menu_model(assets_->dir() + "/models/characters/" + form.folder + "/idle_0.vox", 0.5f);
}

const Renderer::PropGpu* Renderer::menu_item_model(const FrameSnapshot& snapshot, const MenuBook::Item& item) {
    if (item.sprite == 0) return nullptr;
    const auto [it, fresh] = menu_->pictures.try_emplace(item.sprite, 0);
    if (fresh) {
        // The pack knows it by its sprite on the field, so one line serves both.
        std::size_t bg = 0, obj = 0;
        std::vector<std::uint8_t> rows, tiles(256), rgba;
        if (find_rom_field_palette(snapshot.rom, snapshot.rom_size, &bg, &obj) &&
            decode_rom_record(snapshot.rom, snapshot.rom_size, item.sprite, 256, &rows)) {
            // Unlike all other sprites it is kept as a picture, row by row: the game cuts the tiles.
            for (std::size_t i = 0; i < tiles.size(); ++i) {
                const std::size_t x = i % 16, y = i / 16;
                tiles[(y / 8 * 2 + x / 8) * 64 + y % 8 * 8 + x % 8] = rows[i];
            }
            std::array<std::uint8_t, kPaletteSize> palette{};
            std::copy_n(snapshot.rom + bg, 512, palette.begin());
            std::copy_n(snapshot.rom + obj, 512, palette.begin() + 512);
            compose_rom_sprite(snapshot, tiles.data(), tiles.size(), 16, 16, true, 0, false, false, &rgba, palette.data());
            it->second = pixel_signature(rgba.data(), 16, 16);
        }
    }
    const std::string* file = it->second ? assets_->sprite_file(it->second) : nullptr;
    return file ? menu_model(*file, 1.0f) : nullptr;
}

Mat4 Renderer::menu_shot_proj(const MenuShot& shot, Vec3* eye_out) const {
    const MenuCanvas& canvas = menu_->canvas;
    constexpr float kFocal = 340.0f;
    const float cp = std::cos(shot.pitch), sp = std::sin(shot.pitch);
    const float sy = std::sin(shot.yaw), cy = std::cos(shot.yaw);
    const Vec3 eye{shot.target.x + shot.dist * cp * sy,
                   shot.target.y + shot.dist * sp,
                   shot.target.z + shot.dist * cp * cy};
    if (eye_out) *eye_out = eye;
    const Mat4 view = Mat4::look_at(eye, shot.target, {0, 1, 0});
    const float zoom = 2.0f * shot.px * canvas.size() * canvas.unit() * kFocal;
    float cx = 0, cy_clip = 0;
    canvas.clip(shot.x, shot.y, &cx, &cy_clip);
    Mat4 proj;
    proj.m[0][0] = zoom / static_cast<float>(width_);
    proj.m[1][1] = zoom / static_cast<float>(height_);
    proj.m[2][0] = -cx;
    proj.m[2][1] = -cy_clip;
    constexpr float kNear = 12.0f, kEnd = 1200.0f;
    proj.m[2][2] = (kEnd + kNear) / (kNear - kEnd);
    proj.m[2][3] = -1.0f;
    proj.m[3][2] = 2.0f * kEnd * kNear / (kNear - kEnd);
    return proj * view;
}

// Models in a view of their own: `shot.target` projects to `(shot.x, shot.y)` on the canvas.
void Renderer::draw_menu_models(const MenuShot& shot, const std::vector<MenuModel>& models) {
    MenuCanvas& canvas = menu_->canvas;
    canvas.flush();
    const float alpha = canvas.alpha() * shot.alpha;
    if (models.empty() || alpha <= 0.01f) return;
    Vec3 eye{};
    const Mat4 onto = menu_shot_proj(shot, &eye);

    const float sy = std::sin(shot.yaw), cy = std::cos(shot.yaw);
    DayLighting day;
    day.light_dir = normalize(Vec3{-0.45f * cy + 0.62f * sy, 0.72f, 0.62f * cy + 0.45f * sy});
    const float l = shot.light;
    day.sun_color = Vec3{0.62f, 0.60f, 0.58f} * l;
    day.sky_color = Vec3{0.62f, 0.62f, 0.70f} * l;
    day.ground_color = Vec3{0.40f, 0.34f, 0.50f} * l;
    DayLighting own;  // what shines by itself
    own.light_dir = day.light_dir;
    own.sun_color = Vec3{0.12f, 0.12f, 0.12f};
    own.sky_color = own.ground_color = Vec3{1.08f, 1.08f, 1.08f} * l;

    mesh_opaque_shader_.use();
    glUniform3f(u_omesh_offset_, 0, 0, 0);
    glUniform3f(u_omesh_camera_, eye.x, eye.y, eye.z);
    glUniform3f(u_omesh_eye_, eye.x, eye.y, eye.z);
    glUniform1f(u_omesh_depth_bias_, 0.0f);
    glUniform3f(u_omesh_fog_color_, 0, 0, 0);
    glUniform3f(u_omesh_fog_zenith_, 0, 0, 0);
    glUniform1f(u_omesh_fog_near_, 1e6f);
    glUniform1f(u_omesh_fog_far_, 2e6f);
    glUniform1i(u_omesh_tex_, 0);
    glUniform1i(u_omesh_shadow_map_, 1);
    glUniform1f(u_omesh_shadow_, 0.0f);
    glUniform3f(u_omesh_pal_scale_, 1, 1, 1);
    glUniform3f(u_omesh_pal_bias_, 0, 0, 0);
    bind_neighbor_clip(u_omesh_clip_, nullptr, 0, 0);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, shadow_depth_);  // its strength is 0, but the sampler wants a depth map
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    if (shot.clear_depth) glClear(GL_DEPTH_BUFFER_BIT);
    static constexpr std::array<float, 9> kUpright{1, 0, 0, 0, 1, 0, 0, 0, 1};
    auto draw_all = [&] {
        for (const MenuModel& m : models) {
            DayLighting lit = m.shines ? own : day;
            lit.sky_color += m.bounce;
            lit.ground_color += m.bounce;
            upload_light_uniforms(u_omesh_light_, lit, {}, 0.0f);
            const Vec3 middle = m.centred ? (m.gpu->lo + m.gpu->hi) * 0.5f : Vec3{};
            const float s = std::sin(m.yaw), c = std::cos(m.yaw);
            Mat4 place = Mat4::identity();
            for (std::size_t i = 0; i < 3; ++i) place.m[i][i] = m.size;
            const Vec3 off{middle.x * c + middle.z * s, middle.y, middle.z * c - middle.x * s};
            Vec3 to = m.at - off * m.size;
            if (m.pitch != 0.0f || m.roll != 0.0f) {
                const Vec3 f{s, 0.0f, c}, r{c, 0.0f, -s}, u{0.0f, 1.0f, 0.0f};
                const float cp = std::cos(m.pitch), sp = std::sin(m.pitch);
                const float cr = std::cos(m.roll), sr = std::sin(m.roll);
                const Vec3 f1 = f * cp + u * sp;
                const Vec3 u1 = u * cp - f * sp;
                const Vec3 r2 = r * cr + u1 * sr;
                const Vec3 u2 = u1 * cr - r * sr;
                const Vec3 col0 = r2 * r.x + f1 * f.x;
                const Vec3 col1 = u2;
                const Vec3 col2 = r2 * r.z + f1 * f.z;
                const std::array<float, 9> lean{col0.x, col0.y, col0.z, col1.x, col1.y, col1.z, col2.x, col2.y, col2.z};
                glUniformMatrix3fv(u_omesh_lean_, 1, GL_FALSE, lean.data());
                const float pivot_y = 0.5f * (m.gpu->lo.y + m.gpu->hi.y);
                to += (Vec3{0.0f, pivot_y, 0.0f} - u2 * pivot_y) * m.size;
            } else {
                glUniformMatrix3fv(u_omesh_lean_, 1, GL_FALSE, kUpright.data());
            }
            place.m[3] = {to.x, to.y, to.z, 1.0f};
            const Mat4 all = onto * place;
            glUniformMatrix4fv(u_omesh_view_proj_, 1, GL_FALSE, &all.m[0][0]);
            glUniform2f(u_omesh_turn_, s, c);
            glActiveTexture(GL_TEXTURE0);
            glBindTexture(GL_TEXTURE_2D, m.palette_tex ? m.palette_tex : m.gpu->palette_tex);
            m.gpu->mesh.draw();
        }
    };
    if (alpha < 0.995f) {
        // Its front only, so nothing of its inside shows through.
        glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
        draw_all();
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glDepthFunc(GL_LEQUAL);
        glEnable(GL_BLEND);
        glBlendColor(0, 0, 0, alpha);
        glBlendFunc(GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA);
        draw_all();
        glDisable(GL_BLEND);
        glDepthFunc(GL_LESS);
    } else {
        draw_all();
    }
    glDisable(GL_DEPTH_TEST);
    glUniformMatrix3fv(u_omesh_lean_, 1, GL_FALSE, kUpright.data());
    glUniform2f(u_omesh_turn_, 0.0f, 1.0f);
}

// The headline: the four pages, the one that is open lit, and the shoulder buttons that turn them.
void Renderer::menu_headline(const GameMenu& m) {
    MenuCanvas& c = menu_->canvas;
    constexpr float kLeft = 23.0f, kCell = 48.5f, kTop = 3.0f, kHigh = 13.0f;
    c.panel(kLeft, kTop, 4 * kCell, kHigh, kGlass, kRim.lit(0.55f), 4, 0.6f);
    c.panel(kLeft + kCell * menu_->marker, kTop, kCell, kHigh, {0.36f, 0.18f, 0.10f, 0.95f}, kGoldRim, 4, 0.9f, 0.32f);
    const std::array<int, 4> names{menu_text::kJournal, menu_text::kStatus, menu_text::kItems, menu_text::kOptions};
    for (std::size_t i = 0; i < names.size(); ++i) {
        const std::string name = menu_->book.text(names[i], m.language);
        const float near = std::clamp(1.0f - std::abs(menu_->marker - static_cast<float>(i)), 0.0f, 1.0f);
        const float size = c.fit(MenuBook::kTitle, name, 0.52f, kCell - 6);
        c.text(MenuBook::kTitle, kLeft + kCell * (static_cast<float>(i) + 0.5f), kTop + 0.5f * (kHigh - c.capitals(MenuBook::kTitle) * size), name,
               Ink::mix(kDim, {1.0f, 0.93f, 0.72f}, near), size, MenuCanvas::Align::Centre);
    }
    for (const bool on : {false, true}) {
        const int state = m.buttons[on ? GameMenu::kPageOn : GameMenu::kPageBack];
        const float x = on ? 240.0f - 7.0f - 11.0f : 7.0f;
        c.panel(x, kTop + 1, 11, 11, state == 1 ? Ink{0.75f, 0.50f, 0.14f, 1} : Ink{0.22f, 0.20f, 0.34f, 1}, state == 1 ? kGoldRim : kRim, 3, 0.8f,
                state == 1 ? 0.6f : 0.0f);
        c.text(MenuBook::kSmall, x + 5.5f, kTop + 3.7f, on ? "R" : "L", kWhite, 1, MenuCanvas::Align::Centre);
    }
}

// How far down a long list is.
void Renderer::menu_track(float x, float y, float h, float from, float share) {
    menu_->canvas.panel(x, y, 1.6f, h, {0.16f, 0.13f, 0.30f, 0.9f}, {0, 0, 0, 0}, 0.8f, 0);
    menu_->canvas.panel(x, y + h * from, 1.6f, h * share, kGold, {0, 0, 0, 0}, 0.8f, 0);
}

// A fighter with his figures and what he can do. Down goes through his moves, and he shows them.
void Renderer::menu_status(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const int who = m.party[static_cast<std::size_t>(m.tab)];
    const GameMenu::Fighter& f = m.fighters[static_cast<std::size_t>(who)];
    const Form& form = kForms[static_cast<std::size_t>(k.faces[static_cast<std::size_t>(who)])];
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    auto on = [&](int button) { return m.buttons[static_cast<std::size_t>(button)] == 0; };
    auto hit = [&](int button) { return m.buttons[static_cast<std::size_t>(button)] == 1; };
    const float blink = 0.72f + 0.28f * std::sin(time * 5.0f);

    // Left: who it is.
    constexpr float kX = 6, kY = 20, kW = 84, kH = 134, kMid = kX + 0.5f * kW;
    c.panel(kX, kY, kW, kH, kGlass, Ink::mix(kRim, k.light, 0.45f), 4, 1.0f, 0.05f);
    const auto count = static_cast<float>(m.party.size());
    const float step = std::min(15.5f, 62.0f / count), from = kMid - 0.5f * step * count;
    for (std::size_t i = 0; i < m.party.size(); ++i) {
        const bool his = static_cast<int>(i) == m.tab;
        const float side = his ? step - 0.5f : step - 2.5f, x = from + (static_cast<float>(i) + 0.5f) * step;
        if (his) c.glow(x, kY + 11, 15, 13, k.light.faded(0.55f), 1.6f);
        c.face(x - 0.5f * side, kY + 11 - 0.5f * side, side, k.faces[static_cast<std::size_t>(m.party[i])], his ? 1.0f : 0.45f, his ? kGoldRim : kRim.faded(0.5f));
    }
    if (m.party.size() > 1) {
        c.arrow(kX + 6, kY + 11, 5.2f, MenuCanvas::Point::Left, on(GameMenu::kLeft) ? kGold.faded(blink) : hit(GameMenu::kLeft) ? kWhite : kFaint.faded(0.5f), on(GameMenu::kLeft) ? 0.8f : 0.0f);
        c.arrow(kX + kW - 6, kY + 11, 5.2f, MenuCanvas::Point::Right, on(GameMenu::kRight) ? kGold.faded(blink) : hit(GameMenu::kRight) ? kWhite : kFaint.faded(0.5f), on(GameMenu::kRight) ? 0.8f : 0.0f);
    }

    // The stage.
    const bool shows = m.chosen > 0 && f.knows[static_cast<std::size_t>(m.chosen - 1)];
    const MoveShow show = shows ? show_move(who, m.chosen - 1, static_cast<int>(k.frame - k.chosen_since)) : show_rest(static_cast<int>(k.frame));
    const float act = smooth(k.acting), px = 1.78f - 0.50f * act;
    const float foot_x = kMid - 17.0f * act, foot_y = kY + 88.5f;
    float left = 0, right = 0, high = 0, low = 0;
    c.clip(kX + 1, kY + kH - 1, &left, &low);
    c.clip(kX + kW - 1, kY + 1, &right, &high);
    c.flush();
    auto pixel = [](float clip, int size) { return static_cast<int>(std::lround((clip * 0.5f + 0.5f) * static_cast<float>(size))); };
    glEnable(GL_SCISSOR_TEST);
    glScissor(pixel(left, width_), pixel(low, height_), std::max(1, pixel(right, width_) - pixel(left, width_)), std::max(1, pixel(high, height_) - pixel(low, height_)));
    const Ink aura = form.golden ? kGoldLight : kLight[static_cast<std::size_t>(who)];
    const float blaze = (form.golden ? 0.62f : 0.26f) + 0.75f * show.charge;
    c.stage(foot_x, foot_y, 31 - 9 * act, 7.4f - 2.1f * act, aura);
    c.aura(foot_x, foot_y - 28 * px / 1.78f, 30 * px / 1.78f + 7 * show.charge, 39 * px / 1.78f + 7 * show.charge, aura.faded(blaze), 1.0f + show.charge);
    const std::string cast = assets_->dir() + "/models/characters/";
    const std::string body_file = cast + form.folder + "/" + show.pose;
    const PropGpu* body = menu_model(body_file, 0.5f);
    if (!body) body = menu_model(cast + form.folder + "/idle_0.vox", 0.5f);
    const float yaw = (1.0f - act) * 0.42f * std::sin(time * 0.7f) + act * kShowYaw;
    unsigned body_pal = 0;
    if (shows && body) {
        const bool fires = show.pose.rfind("ki_blast_", 0) == 0 || show.pose.rfind("kame_charge", 0) == 0 ||
                           show.pose.rfind("masenko_charge", 0) == 0 || show.pose.rfind("bigbang_", 0) == 0 ||
                           show.pose.rfind("solar_flare", 0) == 0;
        if (fires) {
            if (const std::shared_ptr<const VoxModel> vox = assets_->model(body_file)) {
                const auto glow = move_light(who, m.chosen - 1);
                const EnergyStyle::Colour core{std::min(1.0f, 0.65f + 0.35f * glow[0]),
                                               std::min(1.0f, 0.65f + 0.35f * glow[1]),
                                               std::min(1.0f, 0.65f + 0.35f * glow[2])};
                body_pal = hand_flash_palette_tex(*vox, core, glow);
            }
        }
    }
    std::vector<MenuModel> models;
    if (body) models.push_back({body, {0, show.lift, 0}, yaw, 1.0f, false, false, body_pal});
    for (const MoveShow::Effect& e : show.effects) {
        const PropGpu* gpu = menu_model(cast + "projectiles/" + e.model, 0.5f);
        if (!gpu) continue;
        const float dir = yaw + e.aside;
        models.push_back({gpu, {std::sin(dir) * e.ahead, e.up, std::cos(dir) * e.ahead}, dir + e.spin, e.size, true, true});
        // What shines lights the air round it.
        c.glow(foot_x + std::sin(dir) * e.ahead * px, foot_y - e.up * px, 22 * e.size * px, 22 * e.size * px, Ink{e.light[0], e.light[1], e.light[2], 0.55f}, 1.8f);
    }
    draw_menu_models({foot_x, foot_y, px, 0.24f, 1.0f, 1.0f}, models);
    if (show.flash > 0) c.glow(foot_x + 34 * px, foot_y - 14 * px, 60, 60, Ink{1.0f, 0.95f, 0.85f, show.flash}, 1.5f);
    c.flush();
    glDisable(GL_SCISSOR_TEST);

    // His name, his level and how far it is to the next.
    const std::string name = k.book.text(menu_text::kFighterNames + who, m.language);
    const float name_size = c.fit(MenuBook::kTitle, name, 0.82f, kW - 10);
    c.text(MenuBook::kTitle, kMid, kY + 98, name, form.golden ? kGoldLight : kWhite, name_size, MenuCanvas::Align::Centre);
    const int level = k.book.level_of(f.exp);
    const std::uint32_t begun = k.book.level_exp(level), next = k.book.level_exp(level + 1);
    c.text(MenuBook::kSmall, kX + 6, kY + 110, with(k.book.text(menu_text::kLevel, m.language), "%d", std::to_string(level)), kGold);
    c.panel(kX + 5, kY + 117.6f, kW - 10, 4.6f, {0.05f, 0.04f, 0.10f, 0.9f}, kRim.faded(0.55f), 1.2f, 0.5f);
    c.gauge(kX + 5.6f, kY + 118.2f, kW - 11.2f, 3.4f, k.exp, 0, kExperience, 0.4f);
    if (next > begun)
        c.text(MenuBook::kSmall, kX + kW - 6, kY + 110, std::to_string(static_cast<int>(100.0f * static_cast<float>(f.exp - begun) / static_cast<float>(next - begun))) + "%", kWhite, 1, MenuCanvas::Align::Right);
    const std::array<std::pair<int, std::string>, 2> counts{{{menu_text::kExp, std::to_string(f.exp)}, {menu_text::kNext, next > f.exp ? std::to_string(next - f.exp) : "-"}}};
    for (std::size_t i = 0; i < counts.size(); ++i) {
        const float y = kY + 123.0f + 4.7f * static_cast<float>(i);
        c.text(MenuBook::kSmall, kX + 6, y, k.book.text(counts[i].first, m.language), kDim, 0.66f);
        c.text(MenuBook::kSmall, kX + kW - 6, y, counts[i].second, i == 0 ? kWhite : kDim, 0.66f, MenuCanvas::Align::Right);
    }

    // Right, above: his figures.
    constexpr float kRx = 94, kRw = 140, kFh = 57;
    c.panel(kRx, kY, kRw, kFh, kGlass, kRim, 4);
    struct Line {
        int name, now, most;
        float y;
    };
    const std::array<Line, 5> lines{{{menu_text::kHealth, f.hp, f.hp_most, 6}, {menu_text::kEnergy, f.ep, f.ep_most, 16},
                                     {menu_text::kStrength, f.strength, 100, 27.5f}, {menu_text::kPower, f.power, 100, 36.5f}, {menu_text::kEndurance, f.endurance, 100, 45.5f}}};
    for (std::size_t i = 0; i < lines.size(); ++i) {
        const Line& l = lines[i];
        const float y = kY + l.y;
        c.text(MenuBook::kSmall, kRx + 7, y, k.book.text(l.name, m.language), kWhite);
        if (i < 2) c.gauge(kRx + 29, y - 0.6f, 66, 7.2f, k.bars[i], k.was[i], i == 0 ? kHealth : kEnergy, 0.5f * static_cast<float>(i));
        else c.ticks(kRx + 29, y, 66, 6, k.bars[i], k.was[i], 20, {1.0f, 0.22f, 0.12f}, {1.0f, 0.95f, 0.25f});
        const std::string most = "/" + std::to_string(l.most);
        c.text(MenuBook::kSmall, kRx + kRw - 6, y, most, kDim, 1, MenuCanvas::Align::Right);
        c.text(MenuBook::kSmall, kRx + kRw - 7 - c.width(MenuBook::kSmall, most), y, std::to_string(l.now), i < 2 ? kWhite : kGold, 1, MenuCanvas::Align::Right);
    }

    // Right, below: his moves.
    constexpr float kMy = kY + kFh + 3, kMh = kH - kFh - 3;
    c.panel(kRx, kMy, kRw, kMh, kGlass, m.chosen > 0 ? kGoldRim.lit(0.85f) : kRim, 4, 1.0f, m.chosen > 0 ? 0.10f : 0.0f);
    auto move_name = [&](int move) {
        if (!f.knows[static_cast<std::size_t>(move)]) return k.book.text(move == 0 ? menu_text::kNoMelee : menu_text::kNoEnergy, m.language);
        return k.book.text(move_text(who, move), m.language);
    };
    auto badge = [&](int move, float x, float y, float size, bool lit) {
        const std::array<float, 3> tone = move_light(who, move);
        const bool knows = f.knows[static_cast<std::size_t>(move)];
        const bool behind = m.chosen > 0 && !lit;
        const Ink ink = knows && !behind ? Ink{tone[0], tone[1], tone[2], 1} : kFaint;
        c.panel(x - 0.5f * size, y - 0.5f * size, size, size, ink.lit(0.22f), lit ? kGoldRim : ink.faded(0.8f), 0.28f * size, 0.7f, lit ? 0.25f : 0.0f);
        if (!knows) {
            c.text(MenuBook::kSmall, x, y - 3 * size / 14, "?", kDim, size / 14, MenuCanvas::Align::Centre);
            return;
        }
        c.glow(x, y, 0.62f * size, 0.62f * size, ink.faded(lit ? 0.9f : 0.6f), 1.5f);
        const MoveBadge b = move_badge(who, move);
        if (const PropGpu* gpu = menu_model(cast + "projectiles/" + b.model, 0.5f)) {
            const Vec3 span = gpu->hi - gpu->lo;
            const float wide = std::max({span.x, span.y, span.z, 1.0f});
            draw_menu_models({x, y, 0.66f * size / wide, 0.35f, behind ? 0.45f : 1.0f, 1.0f}, {{gpu, {}, b.yaw + (lit ? 0.5f * std::sin(time * 2.0f) : 0.0f), 1.0f, true, true}});
        }
    };
    if (m.chosen == 0) {
        for (int i = 0; i < kMovesEach; ++i) {
            const float y = kMy + 14.0f + 21.0f * static_cast<float>(i);
            const bool knows = f.knows[static_cast<std::size_t>(i)];
            badge(i, kRx + 15, y, 15, false);
            const std::string title = move_name(i);
            const float room = kRw - 34.0f;
            c.text(MenuBook::kSmall, kRx + 27, y - (knows ? 6.0f : 5.6f), title, knows ? kWhite : kFaint, c.fit(MenuBook::kSmall, title, knows ? 1.0f : 0.85f, room));
            const std::string below = knows ? k.book.text(i == 0 ? menu_text::kNoMelee : menu_text::kNoEnergy, m.language) : k.book.text(menu_text::kNotYet, m.language);
            c.text(MenuBook::kSmall, kRx + 27, y + 2.6f, below, knows ? kDim : kFaint.lit(0.85f), c.fit(MenuBook::kSmall, below, 0.72f, room), MenuCanvas::Align::Left);
        }
    } else {
        for (int i = 0; i < kMovesEach; ++i) badge(i, kRx + kRw - 11 - 14.0f * static_cast<float>(kMovesEach - 1 - i), kMy + 11, i == m.chosen - 1 ? 12.5f : 10.0f, i == m.chosen - 1);
        const bool knows = f.knows[static_cast<std::size_t>(m.chosen - 1)];
        const std::string title = move_name(m.chosen - 1);
        const float size = c.fit(MenuBook::kTitle, title, 0.60f, kRw - 54);
        c.text(MenuBook::kTitle, kRx + 6, kMy + 11 - 0.5f * size * c.capitals(MenuBook::kTitle), title, knows ? kGold : kDim, size);
        c.streak(kRx + 0.5f * kRw, kMy + 20.5f, 0.5f * kRw - 5, 0.9f, kGold.faded(0.5f));
        const std::string about = knows ? k.book.text(move_text(who, m.chosen - 1) + 5, m.language) : k.book.text(menu_text::kNotYet, m.language);
        // As large as the lines fit in what is left.
        float letters = 0.92f;
        std::vector<std::string> rows;
        for (;; letters -= 0.04f) {
            rows = c.wrap(MenuBook::kSmall, about, letters, kRw - 14);
            if (static_cast<float>(rows.size()) * 8.4f * letters < kMh - 27 || letters < 0.6f) break;
        }
        const auto told = static_cast<std::size_t>(3 * (k.frame - k.chosen_since));  // written out as he goes on
        std::size_t before = 0;
        for (std::size_t i = 0; i < rows.size(); ++i) {
            if (told > before) c.text(MenuBook::kSmall, kRx + 7, kMy + 25 + 8.4f * letters * static_cast<float>(i), rows[i].substr(0, told - before), kWhite, letters);
            before += rows[i].size();
        }
    }
    const float ay = kMy + kMh;
    if (on(GameMenu::kDown) || hit(GameMenu::kDown)) c.arrow(kRx + 0.5f * kRw, ay - 0.5f + 0.8f * std::sin(time * 5), 5.2f, MenuCanvas::Point::Down, hit(GameMenu::kDown) ? kWhite : kGold.faded(blink), 0.8f);
    if (on(GameMenu::kUp) || hit(GameMenu::kUp)) c.arrow(kRx + 0.5f * kRw, kMy + 0.5f - 0.8f * std::sin(time * 5), 5.2f, MenuCanvas::Point::Up, hit(GameMenu::kUp) ? kWhite : kGold.faded(blink), 0.8f);
}

void Renderer::menu_items(const FrameSnapshot& snapshot, const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    constexpr float kX = 6, kY = 20, kH = 134, kLw = 122, kRx = 132, kRw = 102, kRow = 16.25f, kRows = 8;
    c.panel(kX, kY, kLw, kH, kGlass, kRim, 4);
    c.panel(kRx, kY, kRw, kH, kGlass, Ink::mix(kRim, k.light, 0.35f), 4);
    if (m.items.empty()) {
        const auto lines = c.wrap_even(MenuBook::kSmall, k.book.text(menu_text::kInventoryEmpty, m.language), 1, kLw - 16);
        for (std::size_t i = 0; i < lines.size(); ++i) c.text(MenuBook::kSmall, kX + 0.5f * kLw, kY + 60 + 9 * static_cast<float>(i), lines[i], kDim, 1, MenuCanvas::Align::Centre);
        return;
    }
    const auto count = static_cast<float>(m.items.size());
    auto row_y = [&](float row) { return kY + 2 + kRow * (row - k.top); };
    const float wide_row = kLw - (count > kRows ? 8.5f : 5.0f);
    c.panel(kX + 2.5f, row_y(k.row) + 0.4f, wide_row, kRow - 0.8f, {0.42f, 0.24f, 0.09f, 0.9f}, kGoldRim, 3, 0.8f, 0.18f);
    const int first = static_cast<int>(std::lround(k.top));
    for (int i = first; i < std::min(first + static_cast<int>(kRows), static_cast<int>(m.items.size())); ++i) {
        const GameMenu::Held& held = m.items[static_cast<std::size_t>(i)];
        const bool chosen = i == m.chosen;
        const float y = row_y(static_cast<float>(i)) + 0.5f * kRow;
        const std::string number = std::to_string(held.count) + (held.item->most > 1 ? "/" + std::to_string(held.item->most) : "");
        const float room = kLw - 32.0f - (held.item->most > 1 ? c.width(MenuBook::kSmall, number, 0.85f) + 6 : 0);
        const std::string name = k.book.text(held.item->name, m.language);
        c.text(MenuBook::kSmall, kX + 23, y - 3, name, chosen ? Ink{1.0f, 0.92f, 0.62f} : kWhite, c.fit(MenuBook::kSmall, name, 1, room));
        if (held.item->most > 1) c.text(MenuBook::kSmall, kX + wide_row - 1, y - 2.6f, number, chosen ? kGold : kDim, 0.85f, MenuCanvas::Align::Right);
    }
    for (int i = first; i < std::min(first + static_cast<int>(kRows), static_cast<int>(m.items.size())); ++i) {
        const PropGpu* gpu = menu_item_model(snapshot, *m.items[static_cast<std::size_t>(i)].item);
        if (!gpu) continue;
        const Vec3 span = gpu->hi - gpu->lo;
        const bool chosen = i == m.chosen;
        const float side = chosen ? 14.5f : 12.5f, wide = std::max({span.x, span.y, 1.0f});
        draw_menu_models({kX + 13, row_y(static_cast<float>(i)) + 0.5f * kRow, side / wide, 0.30f, chosen ? 1.1f : 0.92f, 1.0f},
                         {{gpu, {}, chosen ? 0.5f * std::sin(time * 2.2f) : -0.22f, 1.0f, false, true}});
    }
    if (count > kRows) {
        const float beat = 0.8f * std::sin(time * 5);
        if (k.top > 0.5f) c.arrow(kX + 0.5f * kLw, kY + 0.5f - beat, 5.2f, MenuCanvas::Point::Up, kGold, 0.8f);
        if (k.top < count - kRows - 0.5f) c.arrow(kX + 0.5f * kLw, kY + kH - 0.5f + beat, 5.2f, MenuCanvas::Point::Down, kGold, 0.8f);
        menu_track(kX + kLw - 4.2f, kY + 5, kH - 10, k.top / count, kRows / count);
    }

    // The one that is chosen, large, on its stage.
    const GameMenu::Held& held = m.items[static_cast<std::size_t>(std::min<std::size_t>(static_cast<std::size_t>(m.chosen), m.items.size() - 1))];
    constexpr float kMid = kRx + 0.5f * kRw, kFoot = kY + 72;
    const float grow = smooth(static_cast<float>(k.frame - k.chosen_since) / 14.0f);
    c.glow(kMid, kFoot - 28, 56, 50, k.light.faded(0.42f), 1.7f);
    c.glow(kMid, kFoot - 28, 30 + 22 * grow, 30 + 22 * grow, kGold.faded(0.8f * (1.0f - grow)), 9.0f, 1.0f);
    c.stage(kMid, kFoot, 32, 7.6f, k.light);
    const PropGpu* gpu = menu_item_model(snapshot, *held.item);
    if (gpu) {
        const Vec3 span = gpu->hi - gpu->lo;
        const float wide = std::max({span.x, span.z, span.y * 1.06f, 1.0f});
        // Its front first, then round and round.
        const float seen = static_cast<float>(k.frame - k.chosen_since) / kFramesPerSecond;
        const float spin = -0.35f + 1.1f * std::max(0.0f, seen - 1.0f) * smooth((seen - 1.0f) * 0.7f), bob = 1.6f * std::sin(time * 1.9f);
        draw_menu_models({kMid, kFoot - 32 - bob, (0.72f + 0.28f * grow) * 50.0f / wide, 0.26f, 1.08f, 1.0f}, {{gpu, {}, spin, 1.0f, false, true}});
    }
    const std::string name = k.book.text(held.item->name, m.language);
    c.text(MenuBook::kTitle, kMid, kY + 84, name, kGold, c.fit(MenuBook::kTitle, name, 0.66f, kRw - 10), MenuCanvas::Align::Centre);
    c.streak(kMid, kY + 95.5f, 0.5f * kRw - 6, 0.9f, kGold.faded(0.5f));
    const auto lines = c.wrap_even(MenuBook::kSmall, k.book.text(held.item->about, m.language), 0.95f, kRw - 12);
    for (std::size_t i = 0; i < lines.size() && i < 4; ++i)
        c.text(MenuBook::kSmall, kMid, kY + 100 + 8.2f * static_cast<float>(i), lines[i], kWhite, 0.95f, MenuCanvas::Align::Centre);
    if (held.item->usable && lines.size() < 4) {
        c.panel(kMid - 5, kY + kH - 13, 10, 10, {0.16f, 0.45f, 0.24f, 1}, {0.5f, 1.0f, 0.6f, 1}, 5, 0.8f, 0.2f);
        c.text(MenuBook::kSmall, kMid, kY + kH - 11, "A", kWhite, 1, MenuCanvas::Align::Centre);
    }
}

void Renderer::menu_journal(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    constexpr float kX = 6, kY = 20, kW = 228, kH = 134, kHead = 15, kSize = 1.0f, kLine = 8.0f;
    c.panel(kX, kY, kW, kH, kGlass, kRim, 4);
    for (int t = 0; t < 2; ++t) {
        const bool open = t == std::min(m.tab, 1);
        const float x = kX + 14 + 101.0f * static_cast<float>(t);
        if (open) c.panel(x, kY + 3, 99, kHead - 3, {0.40f, 0.22f, 0.09f, 0.9f}, kGoldRim, 3, 0.7f, 0.12f);
        const std::string name = k.book.text(t == 0 ? menu_text::kQuests : menu_text::kFinished, m.language) + "  " + std::to_string(m.quests[static_cast<std::size_t>(t)].size());
        c.text(MenuBook::kSmall, x + 49.5f, kY + 6, name, open ? Ink{1.0f, 0.93f, 0.70f} : kDim, 1, MenuCanvas::Align::Centre);
    }
    const float blink = 0.72f + 0.28f * std::sin(time * 5.0f);
    c.arrow(kX + 7, kY + 9, 5.2f, MenuCanvas::Point::Left, m.tab > 0 ? kGold.faded(blink) : kFaint.faded(0.4f), m.tab > 0 ? 0.8f : 0.0f);
    c.arrow(kX + kW - 7, kY + 9, 5.2f, MenuCanvas::Point::Right, m.tab == 0 ? kGold.faded(blink) : kFaint.faded(0.4f), m.tab == 0 ? 0.8f : 0.0f);

    const auto& quests = m.quests[static_cast<std::size_t>(std::min(m.tab, 1))];
    if (quests.empty()) {
        c.text(MenuBook::kSmall, kX + 0.5f * kW, kY + 70, k.book.text(m.tab == 0 ? menu_text::kNoQuestsOpen : menu_text::kNoQuestsDone, m.language), kDim, 1, MenuCanvas::Align::Centre);
        return;
    }
    // The game scrolls by one quest, down to its last three. Here more fit on the page, so it stops sooner.
    std::vector<std::vector<std::string>> texts;
    std::vector<float> high;
    for (const GameMenu::Quest& q : quests) {
        texts.push_back(c.wrap_even(MenuBook::kSmall, k.book.text_at(q.text), kSize, kW - 40));
        high.push_back(std::max(15.5f, kLine * static_cast<float>(texts.back().size()) + 5.0f));
    }
    constexpr float kRoom = kH - kHead - 6;
    std::size_t first = std::min(static_cast<std::size_t>(m.chosen), quests.size() - 1);
    auto fits_from = [&](std::size_t at) {
        float sum = 0;
        for (std::size_t i = at; i < high.size(); ++i) sum += high[i];
        return sum <= kRoom;
    };
    while (first > 0 && fits_from(first - 1)) --first;
    float y = kY + kHead + 4;
    std::size_t end = first;
    struct Mark {
        float y;
        const char* file;
    };
    std::vector<Mark> marks;
    for (; end < quests.size() && y + high[end] <= kY + kHead + 4 + kRoom + 0.5f; ++end) {
        const GameMenu::Quest& q = quests[end];
        const float middle = y + 0.5f * high[end];
        if (q.main) c.panel(kX + 3, y + 0.5f, kW - 6, high[end] - 1, {0.34f, 0.20f, 0.10f, 0.75f}, kGoldRim.faded(0.6f), 3, 0.6f, 0.05f);
        else if (end > first) c.streak(kX + 0.5f * kW, y, 0.5f * kW - 12, 0.5f, kRim.faded(0.30f));
        const float text_y = middle - 0.5f * (kLine * static_cast<float>(texts[end].size()) - 2.0f);
        for (std::size_t i = 0; i < texts[end].size(); ++i)
            c.text(MenuBook::kSmall, kX + 28, text_y + kLine * static_cast<float>(i), texts[end][i], q.main ? Ink{1.0f, 0.88f, 0.50f} : m.tab == 1 ? Ink{0.82f, 0.83f, 0.94f} : kWhite, kSize);
        marks.push_back({middle, m.tab == 1 ? "quest_done" : q.main ? "quest_star_gold" : "quest_star_bronze"});
        y += high[end];
    }
    for (const Mark& mark : marks) {
        const bool golden = mark.file[11] == 'g';
        if (golden) c.glow(kX + 15, mark.y, 15, 13, kGold.faded(0.5f), 1.5f);
        if (const PropGpu* gpu = menu_model(assets_->dir() + "/models/items/" + mark.file + ".vox", 1.0f))
            draw_menu_models({kX + 15, mark.y, 12.5f / std::max(gpu->hi.x - gpu->lo.x, 1.0f), 0.2f, m.tab == 1 ? 0.84f : 1.05f, 1.0f},
                             {{gpu, {}, golden ? 0.7f * std::sin(time * 1.6f) : m.tab == 1 ? -0.25f : 0.35f * std::sin(time * 1.2f + mark.y), 1.0f, false, true}});
    }
    const auto count = static_cast<float>(quests.size());
    if (first > 0 || end < quests.size()) menu_track(kX + kW - 5, kY + kHead + 4, kRoom, static_cast<float>(first) / count, static_cast<float>(end - first) / count);
    const float beat = 0.8f * std::sin(time * 5);
    if (first > 0) c.arrow(kX + 0.5f * kW, kY + kHead + 3 - beat, 5.2f, MenuCanvas::Point::Up, kGold, 0.8f);
    if (end < quests.size()) c.arrow(kX + 0.5f * kW, kY + kH - 0.5f + beat, 5.2f, MenuCanvas::Point::Down, kGold, 0.8f);
}

void Renderer::menu_options(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    constexpr float kX = 14, kY = 20, kW = 212, kRow = 24;
    c.panel(kX, kY, kW, 134, kGlass, kRim, 4);
    const std::array<int, 3> names{menu_text::kTextSpeed, menu_text::kSoundVolume, menu_text::kMusicVolume};
    if (k.row < 3.0f) c.panel(kX + 4, kY + 12 + kRow * k.row, kW - 8, kRow - 3, {0.42f, 0.24f, 0.09f, 0.9f}, kGoldRim, 3, 0.8f, 0.18f);
    for (std::size_t i = 0; i < names.size(); ++i) {
        const float y = kY + 12 + kRow * static_cast<float>(i) + 0.5f * (kRow - 3);
        const bool chosen = m.chosen == static_cast<int>(i);
        const std::string name = k.book.text(names[i], m.language);
        c.text(MenuBook::kSmall, kX + 12, y - 3, name, chosen ? Ink{1.0f, 0.93f, 0.70f} : kWhite, c.fit(MenuBook::kSmall, name, 1, 88));
        const float full = static_cast<float>(m.options[i]) / kOptionMost;
        c.ticks(kX + 114, y - 3.5f, 72, 7, full, full, kOptionMost, chosen ? Ink{1.0f, 0.55f, 0.12f} : Ink{0.45f, 0.42f, 0.80f}, chosen ? kGold : Ink{0.72f, 0.70f, 1.0f});
        c.text(MenuBook::kSmall, kX + kW - 12, y - 3, std::to_string(m.options[i]), chosen ? kGold : kDim, 1, MenuCanvas::Align::Right);
        if (chosen) {
            const float beat = 0.6f * std::sin(time * 5);
            c.arrow(kX + 108 - beat, y, 5.0f, MenuCanvas::Point::Left, m.options[i] > 0 ? kGold : kFaint.faded(0.4f), 0.5f);
            c.arrow(kX + 189 + beat, y, 5.0f, MenuCanvas::Point::Right, m.options[i] < kOptionMost ? kGold : kFaint.faded(0.4f), 0.5f);
        }
    }
    for (int i = 0; i < 2; ++i) {
        const bool chosen = m.chosen == 3 + i;
        const float x = kX + 12 + 98.0f * static_cast<float>(i);
        c.panel(x, kY + 99, 90, 18, chosen ? Ink{0.42f, 0.24f, 0.09f, 0.95f} : Ink{0.16f, 0.12f, 0.30f, 0.9f}, chosen ? kGoldRim : kRim.faded(0.7f), 4, 0.8f, chosen ? 0.25f : 0.0f);
        c.text(MenuBook::kSmall, x + 45, kY + 105, k.book.text(i == 0 ? menu_text::kSleep : menu_text::kCredits, m.language), chosen ? Ink{1.0f, 0.93f, 0.70f} : kWhite, 1, MenuCanvas::Align::Centre);
    }
}

// One 3D fighter on a glowing stage disc (shared by Switch Characters and File Select).
void Renderer::draw_menu_fighter(const MenuFighter& f) {
    MenuCanvas& c = menu_->canvas;
    const Ink tone = f.golden ? kGoldLight : kLight[static_cast<std::size_t>(f.fighter)];
    const float s = f.stage_scale;
    if (f.chosen || f.aura) {
        c.glow(f.cx, f.foot_y - 24.0f * s, 0.58f * f.slot_w, 30.0f * s, tone.faded(f.chosen ? 0.38f : 0.24f), 1.7f);
        c.stage(f.cx, f.foot_y, 0.42f * f.slot_w, 5.2f * s, tone);
        c.aura(f.cx, f.foot_y - 22.0f * s, 0.44f * f.slot_w, 30.0f * s,
               tone.faded(f.chosen ? (f.golden ? 0.58f : 0.30f) : (f.golden ? 0.36f : 0.20f)), 1.0f);
    } else if (f.locked) {
        c.stage(f.cx, f.foot_y, 0.32f * f.slot_w, 4.0f * s, kFaint.faded(0.20f));
    } else {
        c.stage(f.cx, f.foot_y, 0.35f * f.slot_w, 4.2f * s, tone.faded(0.35f));
    }
    if (f.body) {
        draw_menu_models({f.cx, f.foot_y, f.px, 0.24f, f.light, f.alpha}, {{f.body, {0, 0, 0}, f.yaw, 1.0f, false, false}});
    }
}

// The Switch Characters screen: title, all offered fighters side by side in their
// current clothes, left/right arrows matching the game's button states, and B/A prompts.
void Renderer::menu_switch(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    const float blink = 0.72f + 0.28f * std::sin(time * 5.0f);
    auto btn_on = [&](std::uint8_t id) { return m.buttons[id] == 0; };
    auto btn_hit = [&](std::uint8_t id) { return m.buttons[id] == 1; };

    // Top title using the cartridge's heading font and localized label.
    const std::string title = k.book.text(menu_text::kSwitchCharacters, m.language);
    const float title_size = c.fit(MenuBook::kTitle, title, 0.86f, 206.0f);
    c.glow(120.0f, 16.5f, 96.0f, 12.0f, k.light.faded(0.28f), 1.8f);
    c.text(MenuBook::kTitle, 120.0f, 16.5f - 0.5f * c.capitals(MenuBook::kTitle) * title_size, title,
           {1.0f, 0.92f, 0.64f}, title_size, MenuCanvas::Align::Centre);
    c.streak(120.0f, 27.0f, 88.0f, 0.9f, kGold.faded(0.55f));

    // Central glass stage panel holding the offered fighters side by side.
    constexpr float kX = 16.0f, kY = 32.0f, kW = 208.0f, kH = 92.0f;
    c.panel(kX, kY, kW, kH, kGlass, Ink::mix(kRim, k.light, 0.45f), 5, 1.0f, 0.08f);

    if (m.switch_slots.size() > 1) {
        const float beat = 0.7f * std::sin(time * 5.0f);
        const bool l_on = btn_on(GameMenu::kLeft), l_hit = btn_hit(GameMenu::kLeft);
        const bool r_on = btn_on(GameMenu::kRight), r_hit = btn_hit(GameMenu::kRight);
        c.arrow(8.0f - (l_on ? beat : 0.0f), kY + 0.5f * kH, 6.2f, MenuCanvas::Point::Left,
                l_hit ? kWhite : l_on ? kGold.faded(blink) : kFaint.faded(0.45f),
                l_hit ? 1.0f : l_on ? 0.8f : 0.0f);
        c.arrow(232.0f + (r_on ? beat : 0.0f), kY + 0.5f * kH, 6.2f, MenuCanvas::Point::Right,
                r_hit ? kWhite : r_on ? kGold.faded(blink) : kFaint.faded(0.45f),
                r_hit ? 1.0f : r_on ? 0.8f : 0.0f);
    }

    const std::size_t n = m.switch_slots.size();
    const float slot_w = std::min(48.0f, (kW - 10.0f) / static_cast<float>(std::max<std::size_t>(n, 1)));
    const float start_x = kX + 0.5f * (kW - slot_w * static_cast<float>(n));
    const float foot_y = kY + 67.5f;
    auto slot_x = [&](float idx) { return start_x + (idx + 0.5f) * slot_w; };

    // Highlight card gliding smoothly behind the chosen fighter.
    const float sel_x = slot_x(std::clamp(k.row, 0.0f, static_cast<float>(n - 1)));
    const float card_w = slot_w - 2.0f;
    c.panel(sel_x - 0.5f * card_w, kY + 5.0f, card_w, kH - 10.0f,
            {0.34f, 0.18f, 0.10f, 0.62f}, kGoldRim, 4, 0.9f, 0.28f);

    // Clip stages, auras and 3D figures neatly inside the central panel.
    float sc_l = 0, sc_r = 0, sc_hi = 0, sc_lo = 0;
    c.clip(kX + 1.0f, kY + kH - 1.0f, &sc_l, &sc_lo);
    c.clip(kX + kW - 1.0f, kY + 1.0f, &sc_r, &sc_hi);
    c.flush();
    auto pixel = [](float clip, int size) {
        return static_cast<int>(std::lround((clip * 0.5f + 0.5f) * static_cast<float>(size)));
    };
    glEnable(GL_SCISSOR_TEST);
    glScissor(pixel(sc_l, width_), pixel(sc_lo, height_),
              std::max(1, pixel(sc_r, width_) - pixel(sc_l, width_)),
              std::max(1, pixel(sc_hi, height_) - pixel(sc_lo, height_)));

    const float base_px = n >= 5 ? 1.40f : 1.54f;
    const auto walk_frame = static_cast<std::uint8_t>((k.frame / 8u) % 4u);
    constexpr float kPi = 3.14159265f;

    for (std::size_t i = 0; i < n; ++i) {
        const GameMenu::SwitchSlot& slot = m.switch_slots[i];
        const bool chosen = static_cast<int>(i) == m.chosen;
        const float cx = slot_x(static_cast<float>(i));
        bool golden = false;
        const PropGpu* body = menu_switch_model(slot, chosen ? 1u : 0u, chosen ? walk_frame : 0u, &golden);
        const float px = chosen ? base_px * 1.12f : base_px;
        const float yaw = slot.locked ? kPi : (chosen ? 0.26f * std::sin(time * 1.1f) : 0.0f);
        const float lit = chosen ? 1.08f : (slot.locked ? 0.24f : 0.42f);
        draw_menu_fighter({body, cx, foot_y, slot_w, px, yaw, 1.0f, lit, 1.0f, chosen, slot.locked, golden, false, slot.fighter});
    }
    c.flush();
    glDisable(GL_SCISSOR_TEST);

    // Fighter names below their stages, using the cartridge's localized names.
    for (std::size_t i = 0; i < n; ++i) {
        const GameMenu::SwitchSlot& slot = m.switch_slots[i];
        const bool chosen = static_cast<int>(i) == m.chosen;
        const float cx = slot_x(static_cast<float>(i));
        const std::string name = k.book.text(menu_text::kFighterNames + slot.fighter, m.language);
        const float max_s = chosen ? 0.90f : 0.78f;
        const float size = c.fit(MenuBook::kSmall, name, max_s, slot_w - 5.0f);
        const Ink ink = chosen ? Ink{1.0f, 0.93f, 0.68f} : (slot.locked ? kFaint.faded(0.55f) : kDim);
        c.text(MenuBook::kSmall, cx, kY + 76.5f, name, ink, size, MenuCanvas::Align::Centre);
    }

    // Bottom B CANCEL and A SWITCH prompts using the cartridge's own words.
    for (const bool accept : {false, true}) {
        const std::uint8_t id = accept ? GameMenu::kAccept : GameMenu::kCancel;
        const bool hit = btn_hit(id);
        const float px = accept ? 126.0f : 28.0f, py = 132.0f, pw = 86.0f, ph = 18.0f;
        const Ink tone = accept ? Ink{0.30f, 1.0f, 0.48f} : Ink{1.0f, 0.36f, 0.34f};
        c.panel(px, py, pw, ph, hit ? Ink{0.36f, 0.22f, 0.12f, 0.92f} : kGlass,
                hit ? kGoldRim : kRim.faded(0.8f), 5, 0.8f, hit ? 0.35f : 0.05f);
        const std::string label = k.book.text(accept ? menu_text::kSwitch : menu_text::kCancel, m.language);
        const float lsize = c.fit(MenuBook::kSmall, label, 1.0f, pw - 26.0f);
        const float lw = c.width(MenuBook::kSmall, label, lsize);
        const float total = 12.0f + 5.0f + lw;
        const float bx = px + 0.5f * (pw - total);
        const float by = py + 3.0f;
        c.panel(bx, by, 12.0f, 12.0f, tone.lit(hit ? 0.65f : 0.38f), tone, 6, 0.9f,
                hit ? 0.55f : 0.18f + 0.08f * std::sin(time * 4.0f));
        c.text(MenuBook::kSmall, bx + 6.1f, by + 3.1f, accept ? "A" : "B", kWhite, 1.0f, MenuCanvas::Align::Centre);
        c.text(MenuBook::kSmall, bx + 17.0f, by + 3.1f, label, hit ? kGold : kWhite, lsize);
    }
}

namespace {
using Fight = TitleFight;

constexpr float kArenaHalfX = 140.0f, kArenaHalfZ = 88.0f, kArenaThick = 11.0f;

Ink attack_colour(const Fight::Flash& e) {
    switch (e.owner) {
        case Fight::Cell: return {0.72f, 0.23f, 1};
        case Fight::Goku: case Fight::Gohan: return {0.13f, 0.66f, 1};
        case Fight::Seventeen: return {0.12f, 1, 0.66f};
        case Fight::Piccolo: return {1, 0.30f, 0.64f};
        case Fight::Trunks: return {0.60f, 0.84f, 1};
        default: return {1, 0.55f, 0.08f};
    }
}

struct ArenaProject {
    Mat4 onto;
    float width, height, unit, left, top, inv_size;

    bool point(Vec3 p, float* sx, float* sy, float* scale) const {
        const float cx = onto.m[0][0] * p.x + onto.m[1][0] * p.y + onto.m[2][0] * p.z + onto.m[3][0];
        const float cy = onto.m[0][1] * p.x + onto.m[1][1] * p.y + onto.m[2][1] * p.z + onto.m[3][1];
        const float cw = onto.m[0][3] * p.x + onto.m[1][3] * p.y + onto.m[2][3] * p.z + onto.m[3][3];
        if (cw <= 15.0f) return false;
        const float ndc_x = cx / cw, ndc_y = cy / cw;
        const float px_x = (ndc_x * 0.5f + 0.5f) * width / unit + left;
        const float px_y = (0.5f - ndc_y * 0.5f) * height / unit + top;
        *sx = 120.0f + (px_x - 120.0f) * inv_size;
        *sy = 80.0f + (px_y - 80.0f) * inv_size;
        *scale = 340.0f / cw;
        return true;
    }
};

void sparks(MenuCanvas& c, float x, float y, float radius, float phase, Ink colour, float scale) {
    for (int i = 0; i < 11; ++i) {
        const float angle = 2.4f * i + phase * 0.28f;
        const float r = radius * (0.53f + 0.19f * (i % 4));
        const float dx = r * std::cos(angle), dy = r * std::sin(angle);
        const float tail = phase * phase;
        c.ray(x + dx * tail, y + dy * tail, x + dx, y + dy, (0.7f * (1 - phase) + 0.26f) * scale, colour);
    }
}

void title_beam(MenuCanvas& c, const ArenaProject& proj, const Fight::Flash& e, Ink colour, float beat) {
    const bool spiral = e.kind == Fight::Cannon;
    const float reach = std::min(e.phase * (spiral ? 7.0f : 1.0f), 1.0f);
    const Vec3 a{e.x, e.y, e.z};
    const Vec3 b{std::lerp(e.x, e.end_x, reach), std::lerp(e.y, e.end_y, reach), std::lerp(e.z, e.end_z, reach)};
    float ax = 0, ay = 0, as = 1, bx = 0, by = 0, bs = 1;
    if (!proj.point(a, &ax, &ay, &as) || !proj.point(b, &bx, &by, &bs)) return;
    const float ms = 0.5f * (as + bs);
    const float width = ((spiral ? 2.1f : 3.2f) + 0.31f * std::sin(beat)) * ms;
    c.ray(ax, ay, bx, by, width * 2.7f, colour.faded(0.65f));
    c.ray(ax, ay, bx, by, width, colour.lit(1.4f));
    c.ray(ax, ay, bx, by, width * 0.52f, kWhite);
    if (spiral) {
        // True 3D corkscrew helix around the beam vector so it wraps solidly from every orbit angle.
        const Vec3 dir = normalize(b - a);
        const Vec3 up = std::abs(dir.y) < 0.9f ? normalize(cross(Vec3{0, 1, 0}, dir)) : Vec3{1, 0, 0};
        const Vec3 side = cross(dir, up);
        const Vec3 delta = b - a;
        const float len = std::hypot(delta.x, delta.y, delta.z);
        float px = ax, py = ay;
        for (int i = 1; i <= 40; ++i) {
            const float u = static_cast<float>(i) / 40.0f;
            const float ang = 0.55f * len * u - beat;
            const Vec3 hp = a + (b - a) * u + (up * std::sin(ang) + side * std::cos(ang)) * 3.1f;
            float nx = 0, ny = 0, ns = 1;
            if (proj.point(hp, &nx, &ny, &ns)) {
                c.ray(px, py, nx, ny, 0.78f * ns, kGold.lit(1.4f));
                px = nx;
                py = ny;
            }
        }
        sparks(c, bx, by, 10.0f * bs, std::fmod(e.phase * 5.0f, 1.0f), kGold, bs);
    }
    c.glow(ax, ay, 10.0f * as, 10.0f * as, colour, 1, 0.5f, 0.4f);
    c.glow(bx, by, 7.0f * bs, 7.0f * bs, kWhite, 1.3f);
}

void title_flash(MenuCanvas& c, const ArenaProject& proj, const Fight::Flash& e, float beat) {
    if (e.kind == Fight::Dust) return;  // drawn flat in 3D on the stone deck
    const float u = e.phase;
    const Ink colour = attack_colour(e);
    if (e.kind == Fight::Wave || e.kind == Fight::Cannon) {
        title_beam(c, proj, e, colour, beat);
        return;
    }
    float x = 0, y = 0, s = 1;
    if (!proj.point({e.x, e.y, e.z}, &x, &y, &s)) return;
    switch (e.kind) {
        case Fight::Charge: {
            const float r = (2.0f + 5.0f * u + 0.4f * std::sin(beat)) * s;
            c.glow(x, y, r * 2.0f, r * 2.0f, colour, 1, 0.6f, 0.45f);
            c.glow(x, y, r, r, kWhite, 0.8f);
            sparks(c, x, y, (14.0f - 8.0f * u) * s, 1.0f - u, colour, s);
            break;
        }
        case Fight::Clash: {
            const float power = smooth(u / 0.20f) * smooth((1.0f - u) / 0.20f);
            const float r = (7.0f + 7.0f * u + 0.7f * std::sin(beat)) * power * s;
            c.glow(x, y, 3.0f * r, 3.0f * r, Ink{0.30f, 0.65f, 1, power}, 1.8f, 0.58f, 0.42f);
            c.glow(x, y, r, r, kWhite.lit(1.9f), 0.7f);
            c.streak(x, y, 43.0f * s, 2.8f * s, kWhite.faded(0.8f * power));
            sparks(c, x, y, 2.2f * r, std::fmod(beat, 1.0f), kWhite.faded(power), s);
            break;
        }
        case Fight::Shield: {
            const float power = smooth(u * 5.0f) * smooth((1.0f - u) * 8.0f);
            c.glow(x, y, 23.0f * s, 26.0f * s, colour.faded(power), 3.0f, 0.96f, 0.79f);
            c.glow(x, y, 22.0f * s, 25.0f * s, kWhite.faded(0.64f * power), 5.0f, 0.86f, 0.8f);
            break;
        }
        case Fight::Shot: {
            float ex = 0, ey = 0, es = 1;
            if (proj.point({e.end_x, e.end_y, e.end_z}, &ex, &ey, &es)) {
                c.ray(x, y, ex, ey, 2.6f * s, colour);
            }
            c.glow(x, y, 7.0f * s, 7.0f * s, colour.lit(1.6f), 1, 0.35f, 0.47f);
            c.glow(x, y, 3.0f * s, 3.0f * s, kWhite, 0.6f);
            break;
        }
        case Fight::Cut: case Fight::Hit: {
            const float r = (7.0f + 10.0f * u) * s;
            if (e.kind == Fight::Cut) c.ray(x - 11.0f * s, y - 21.0f * s, x + 5.0f * s, y + 10.0f * s, 2.0f * s, kWhite.faded(1.0f - u));
            c.glow(x, y, r, r, kGold.faded(1.0f - u), 1.6f, 0.47f, 0.83f);
            c.glow(x, y, 6.0f * s, 6.0f * s, kWhite.faded(1.0f - u), 0.9f);
            sparks(c, x, y, r, u, Ink{1, 0.93f, 0.62f, 1.0f - u}, s);
            break;
        }
        case Fight::Warp:
            for (int i = -4; i <= 4; ++i) {
                const float dx = 1.9f * static_cast<float>(i) * s, dy = (22.0f - std::abs(1.9f * static_cast<float>(i))) * s;
                c.ray(x + dx, y - dy, x + dx, y + dy, 0.8f * s, kGoldLight.faded(std::sin(u * 3.14159f)));
            }
            break;
        default: break;
    }
}

Vec3 spill(const Fight& fight, const Fight::Fighter& actor) {
    Vec3 light;
    for (const auto& e : fight.lights) {
        const float dx = e.x - actor.x, dy = e.y - (actor.y + 17.0f), dz = e.z - actor.z;
        const float strength = e.kind == Fight::Clash ? 1.3f * smooth((1 - e.phase) * 5) :
                               e.kind == Fight::Charge ? 0.75f * e.phase : 0.43f * (1 - e.phase);
        const auto ink = attack_colour(e);
        light += Vec3{ink.r, ink.g, ink.b} * (strength / (1 + (dx * dx + dy * dy + dz * dz) / 700.0f));
    }
    return light;
}
}  // namespace

void Renderer::menu_fight() {
    MenuCanvas& c = menu_->canvas;
    const unsigned elapsed = menu_->frame - *menu_->title_start;
    const auto fight = title_fight(elapsed);
    const float beat = static_cast<float>(elapsed % static_cast<unsigned>(kTitleLength)) * (6.2831853f / 12.0f);

    const MenuShot shot{120.0f, fight.camera.screen_y, 1.0f, fight.camera.pitch, 1.0f, 1.0f,
                        fight.camera.yaw, fight.camera.dist,
                        {fight.camera.target_x, fight.camera.target_y, fight.camera.target_z}, false};
    const Mat4 onto = menu_shot_proj(shot);
    const ArenaProject proj{onto, static_cast<float>(width_), static_cast<float>(height_),
                            c.unit(), c.left(), c.top(), 1.0f / std::max(0.01f, c.size())};

    // Pass 1: 3D stone arena slab (depth-tested & depth-writing).
    c.flush();
    c.set_arena_proj(onto);
    glClear(GL_DEPTH_BUFFER_BIT);
    c.arena_3d(kArenaHalfX, kArenaHalfZ, kArenaThick);
    c.flush_3d(true, true);

    // Pass 2: Flat 3D floor shadows, floor energy glow pools and landing dust rings.
    const std::string cast = assets_->dir() + "/models/characters/";
    std::vector<MenuModel> models;
    struct AuraItem {
        float sx, sy, s, blaze;
        Ink aura;
    };
    std::vector<AuraItem> auras;
    for (std::size_t i = 0; i < fight.cast.size(); ++i) {
        const auto& p = fight.cast[i];
        if (!p.visible) continue;
        const auto* body = menu_model(cast + p.clip, 0.5f);
        if (!body) continue;
        const float grounded = 1.0f / (1.0f + std::max(0.0f, p.y) * 0.045f);
        c.floor_shadow(p.x, p.z, 13.0f + std::min(p.y, 50.0f) * 0.14f, 0.78f * grounded, kArenaHalfX, kArenaHalfZ);
        const auto light = spill(fight, p);
        if (light.x + light.y + light.z > 0.02f) {
            c.floor_glow(p.x, p.z, 22.0f, Ink{light.x, light.y, light.z, 0.9f * grounded}, 1.5f, 0.0f, 0.7f, kArenaHalfX, kArenaHalfZ);
        }
        const bool gold = i == Fight::Goku || i == Fight::Gohan || i == Fight::Trunks || i == Fight::Vegeta;
        const Ink aura = gold ? kGoldLight : (i == Fight::Piccolo || i == Fight::Cell ? kLight[1] : kLight[3]);
        const bool airborne = p.y > 4.0f;
        float sx = 0, sy = 0, sc = 1;
        if (proj.point({p.x, p.y + 16.0f, p.z}, &sx, &sy, &sc)) {
            auras.push_back({sx, sy, sc, (airborne ? 0.34f : 0.24f) + 0.25f * light.y, aura});
        }
        models.push_back({body, {p.x, p.y, p.z}, p.yaw, p.size, false, false, 0, light, p.pitch, p.roll});
    }
    for (const auto& e : fight.lights) {
        if (e.kind == Fight::Dust) {
            const float u = e.phase;
            c.floor_glow(e.x, e.z, 8.0f + 18.0f * u, kWhite.faded(1.0f - u), 2.0f, 0.85f, 0.82f, kArenaHalfX, kArenaHalfZ);
        }
    }
    c.flush_3d(false, false);

    // Pass 3: Rising energy auras behind the solid 3D fighters.
    for (const auto& a : auras) {
        c.aura(a.sx, a.sy, 18.0f * a.s, 27.0f * a.s, a.aura.faded(a.blaze), 1.3f);
    }
    // Pass 4: Solid 3D voxel fighters in the shared depth buffer with the arena slab.
    draw_menu_models(shot, models);
    // Pass 5: 3D projected energy beams, spirals, clashes, barriers, shots and hits.
    for (const auto& e : fight.lights) title_flash(c, proj, e, beat);
}

void Renderer::menu_title(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;

    if (c.alpha() > 0.01f) menu_fight();

    // Large, sharp game logo at the top over a warm cosmic glow.
    if (c.has_title_art()) {
        const float aspect = static_cast<float>(c.title_logo_w()) / static_cast<float>(c.title_logo_h());
        const float logo_h = 66.0f - 0.6f * c.top();
        const float logo_w = std::min(212.0f, logo_h * aspect);
        const float lx = 120.0f - 0.5f * logo_w, ly = 5.0f + c.top();
        c.glow(120.0f, ly + 0.52f * logo_h, 0.68f * logo_w, 0.62f * logo_h, kGoldLight.faded(0.24f), 1.9f);
        c.title_logo(lx, ly, logo_w, logo_h);
    }

    // Centered glass frame holding START and OPTIONS with a gliding gold highlight.
    constexpr float kX = 71.0f, kY = 91.0f, kW = 98.0f, kH = 45.0f;
    constexpr float kRowH = 18.0f, kRowGap = 3.0f, kRowY0 = kY + 3.0f;
    c.panel(kX, kY, kW, kH, kGlass, Ink::mix(kRim, kGoldLight, 0.25f), 5.0f, 1.0f, 0.12f);
    const float sel_row = std::clamp(k.row, 0.0f, 1.0f);
    const float sel_y = kRowY0 + sel_row * (kRowH + kRowGap);
    c.panel(kX + 3.5f, sel_y, kW - 7.0f, kRowH, {0.42f, 0.24f, 0.09f, 0.94f}, kGoldRim, 3.5f, 0.9f, 0.24f);

    const std::array<int, 2> entries{menu_text::kStart, menu_text::kOptions};
    for (int i = 0; i < 2; ++i) {
        const bool chosen = m.chosen == i;
        const float cy = kRowY0 + static_cast<float>(i) * (kRowH + kRowGap) + 0.5f * kRowH;
        const std::string label = k.book.text(entries[static_cast<std::size_t>(i)], m.language);
        const float size = c.fit(MenuBook::kTitle, label, chosen ? 0.60f : 0.54f, kW - 36.0f);
        const Ink ink = chosen ? Ink{1.0f, 0.94f, 0.70f} : kDim;
        c.text(MenuBook::kTitle, kX + 0.5f * kW, cy - 0.5f * c.capitals(MenuBook::kTitle) * size, label, ink, size,
               MenuCanvas::Align::Centre);
    }

    // Two spinning 3D Dragon Balls flanking the selected entry, echoing the game's title cursor.
    const float orb_y = sel_y + 0.5f * kRowH;
    const PropGpu* orb = menu_model(assets_->dir() + "/models/items/dragon_ball_4.vox", 1.0f);
    for (const float ox : {kX + 10.5f, kX + kW - 10.5f}) {
        c.glow(ox, orb_y, 12.0f, 12.0f, kGold.faded(0.65f), 1.6f);
        if (orb) {
            const Vec3 span = orb->hi - orb->lo;
            const float wide = std::max({span.x, span.y, span.z, 1.0f});
            draw_menu_models({ox, orb_y, 9.5f / wide, 0.25f, 1.1f, 1.0f},
                             {{orb, {}, time * 1.8f, 1.0f, true, true}});
        }
    }

    // The game's line, letter for letter, backed by a soft dark strip so orbiting bright stone never washes it out.
    c.panel(c.left() - 8.0f, c.bottom() - 12.5f, c.right() - c.left() + 16.0f, 16.0f,
            {0.025f, 0.012f, 0.055f, 0.68f}, {0, 0, 0, 0}, 0.0f, 0.0f);
    c.text(MenuBook::kText, 120.0f, c.bottom() - 9.0f, "(c) 2003 Bird Studios/SHUEISHA, Toei Animation.", {0.94f, 0.95f, 1.0f, 0.95f}, 0.6f,
           MenuCanvas::Align::Centre);
}

// Options page opened from the title screen: localized sliders, Language row on multi-language
// cartridges, plus Credits and Exit buttons.
void Renderer::menu_title_options(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;

    const std::string title = k.book.text(menu_text::kOptions, m.language);
    const float title_size = c.fit(MenuBook::kTitle, title, 0.86f, 206.0f);
    c.glow(120.0f, 13.5f, 88.0f, 11.0f, k.light.faded(0.28f), 1.8f);
    c.text(MenuBook::kTitle, 120.0f, 13.5f - 0.5f * c.capitals(MenuBook::kTitle) * title_size, title,
           {1.0f, 0.92f, 0.64f}, title_size, MenuCanvas::Align::Centre);
    c.streak(120.0f, 23.5f, 84.0f, 0.9f, kGold.faded(0.55f));

    constexpr float kX = 14.0f, kY = 28.0f, kW = 212.0f, kH = 124.0f;
    c.panel(kX, kY, kW, kH, kGlass, kRim, 4.0f);

    const bool has_lang = k.book.languages() > 1;
    const int first_slider = has_lang ? 1 : 0;
    const int upper_rows = first_slider + 3;
    const float row_h = has_lang ? 20.5f : 24.0f;
    const float row_y0 = kY + (has_lang ? 6.0f : 11.0f);
    const float beat = 0.6f * std::sin(time * 5.0f);

    if (k.row < static_cast<float>(upper_rows) - 0.45f) {
        const float clamped = std::clamp(k.row, 0.0f, static_cast<float>(upper_rows - 1));
        c.panel(kX + 4.0f, row_y0 + row_h * clamped, kW - 8.0f, row_h - 2.5f,
                {0.42f, 0.24f, 0.09f, 0.9f}, kGoldRim, 3.0f, 0.8f, 0.18f);
    }

    if (has_lang) {
        const bool chosen = m.chosen == 0;
        const float y = row_y0 + 0.5f * (row_h - 2.5f);
        const std::string label = k.book.text(menu_text::kLanguage, m.language);
        c.text(MenuBook::kSmall, kX + 12.0f, y - 3.0f, label, chosen ? Ink{1.0f, 0.93f, 0.70f} : kWhite,
               c.fit(MenuBook::kSmall, label, 1.0f, 88.0f));
        const std::string lang = k.book.language_name(m.language);
        const float lang_mid = kX + 150.0f;
        c.text(MenuBook::kSmall, lang_mid, y - 3.0f, lang, chosen ? kGold : kWhite,
               c.fit(MenuBook::kSmall, lang, 1.0f, 68.0f), MenuCanvas::Align::Centre);
        if (chosen) {
            c.arrow(kX + 108.0f - beat, y, 5.0f, MenuCanvas::Point::Left, kGold, 0.5f);
            c.arrow(kX + 192.0f + beat, y, 5.0f, MenuCanvas::Point::Right, kGold, 0.5f);
        }
    }

    const std::array<int, 3> names{menu_text::kTextSpeed, menu_text::kSoundVolume, menu_text::kMusicVolume};
    for (int i = 0; i < 3; ++i) {
        const int r = first_slider + i;
        const float y = row_y0 + row_h * static_cast<float>(r) + 0.5f * (row_h - 2.5f);
        const bool chosen = m.chosen == r;
        const std::string name = k.book.text(names[static_cast<std::size_t>(i)], m.language);
        c.text(MenuBook::kSmall, kX + 12.0f, y - 3.0f, name, chosen ? Ink{1.0f, 0.93f, 0.70f} : kWhite,
               c.fit(MenuBook::kSmall, name, 1.0f, 88.0f));
        const float full = static_cast<float>(m.options[static_cast<std::size_t>(i)]) / kOptionMost;
        c.ticks(kX + 114.0f, y - 3.5f, 72.0f, 7.0f, full, full, kOptionMost,
                chosen ? Ink{1.0f, 0.55f, 0.12f} : Ink{0.45f, 0.42f, 0.80f},
                chosen ? kGold : Ink{0.72f, 0.70f, 1.0f});
        c.text(MenuBook::kSmall, kX + kW - 12.0f, y - 3.0f,
               std::to_string(m.options[static_cast<std::size_t>(i)]), chosen ? kGold : kDim, 1.0f,
               MenuCanvas::Align::Right);
        if (chosen) {
            c.arrow(kX + 108.0f - beat, y, 5.0f, MenuCanvas::Point::Left,
                    m.options[static_cast<std::size_t>(i)] > 0 ? kGold : kFaint.faded(0.4f), 0.5f);
            c.arrow(kX + 189.0f + beat, y, 5.0f, MenuCanvas::Point::Right,
                    m.options[static_cast<std::size_t>(i)] < kOptionMost ? kGold : kFaint.faded(0.4f), 0.5f);
        }
    }

    for (int i = 0; i < 2; ++i) {
        const bool chosen = m.chosen == upper_rows + i;
        const float x = kX + 12.0f + 98.0f * static_cast<float>(i);
        const float by = kY + kH - 25.0f;
        c.panel(x, by, 90.0f, 18.0f,
                chosen ? Ink{0.42f, 0.24f, 0.09f, 0.95f} : Ink{0.16f, 0.12f, 0.30f, 0.9f},
                chosen ? kGoldRim : kRim.faded(0.7f), 4.0f, 0.8f, chosen ? 0.25f : 0.0f);
        const std::string label = k.book.text(i == 0 ? menu_text::kCredits : menu_text::kExit, m.language);
        c.text(MenuBook::kSmall, x + 45.0f, by + 6.0f, label, chosen ? Ink{1.0f, 0.93f, 0.70f} : kWhite,
               c.fit(MenuBook::kSmall, label, 1.0f, 80.0f), MenuCanvas::Align::Centre);
    }
}

// File Select / Delete Game screen: L/R mode header, three save-slot cards with 3D party
// figures in their live save clothes, localized area name, active fighter & level, or NEW GAME.
void Renderer::menu_file_select(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    const Ink del_rim{1.0f, 0.36f, 0.24f, 1.0f};
    const Ink accent = m.delete_mode ? del_rim : kGoldRim;
    const Ink accent_fill = m.delete_mode ? Ink{0.44f, 0.13f, 0.12f, 0.92f} : Ink{0.38f, 0.21f, 0.09f, 0.90f};

    // Header bar matching menu_headline: L/R shoulder buttons + Select Game / Delete Game tabs.
    constexpr float kLeft = 23.0f, kCell = 97.0f, kTop = 3.0f, kHigh = 13.0f;
    c.panel(kLeft, kTop, 2.0f * kCell, kHigh, kGlass, kRim.lit(0.55f), 4.0f, 0.6f);
    const float mode_pos = std::clamp(k.marker, 0.0f, 1.0f);
    c.panel(kLeft + kCell * mode_pos, kTop, kCell, kHigh, accent_fill, accent, 4.0f, 0.9f, 0.30f);
    const std::array<int, 2> mode_names{menu_text::kSelectGame, menu_text::kDeleteGame};
    for (int i = 0; i < 2; ++i) {
        const std::string name = k.book.text(mode_names[static_cast<std::size_t>(i)], m.language);
        const float near = std::clamp(1.0f - std::abs(mode_pos - static_cast<float>(i)), 0.0f, 1.0f);
        const float size = c.fit(MenuBook::kTitle, name, 0.56f, kCell - 10.0f);
        const Ink lit = i == 1 ? Ink{1.0f, 0.78f, 0.68f} : Ink{1.0f, 0.93f, 0.72f};
        c.text(MenuBook::kTitle, kLeft + kCell * (static_cast<float>(i) + 0.5f),
               kTop + 0.5f * (kHigh - c.capitals(MenuBook::kTitle) * size), name, Ink::mix(kDim, lit, near), size,
               MenuCanvas::Align::Centre);
    }
    for (const bool on : {false, true}) {
        const int state = m.buttons[on ? GameMenu::kPageOn : GameMenu::kPageBack];
        const float x = on ? 240.0f - 7.0f - 11.0f : 7.0f;
        c.panel(x, kTop + 1.0f, 11.0f, 11.0f,
                state == 1 ? Ink{0.75f, 0.50f, 0.14f, 1} : Ink{0.22f, 0.20f, 0.34f, 1},
                state == 1 ? kGoldRim : kRim, 3.0f, 0.8f, state == 1 ? 0.6f : 0.0f);
        c.text(MenuBook::kSmall, x + 5.5f, kTop + 3.7f, on ? "R" : "L", kWhite, 1.0f, MenuCanvas::Align::Centre);
    }

    // Three save-slot cards.
    constexpr float kX = 12.0f, kW = 216.0f, kCardH = 40.0f, kGap = 4.5f, kY0 = 23.0f;
    auto card_y = [&](float s) { return kY0 + s * (kCardH + kGap); };
    for (int s = 0; s < kSaveSlots; ++s) {
        const bool chosen = s == m.chosen;
        const float y = card_y(static_cast<float>(s));
        c.panel(kX, y, kW, kCardH, kGlass, chosen ? accent.faded(0.55f) : kRim.faded(0.65f), 4.5f, 0.9f, 0.0f);
    }
    const float sel_y = card_y(std::clamp(k.row, 0.0f, static_cast<float>(kSaveSlots - 1)));
    c.panel(kX, sel_y, kW, kCardH,
            m.delete_mode ? Ink{0.26f, 0.09f, 0.16f, 0.78f} : Ink{0.24f, 0.15f, 0.12f, 0.70f},
            accent, 4.5f, 1.1f, 0.24f);

    const PropGpu* orb = menu_model(assets_->dir() + "/models/items/dragon_ball_4.vox", 1.0f);
    const auto walk_frame = static_cast<std::uint8_t>((k.frame / 8u) % 4u);
    auto pixel = [](float clip, int size) {
        return static_cast<int>(std::lround((clip * 0.5f + 0.5f) * static_cast<float>(size)));
    };

    for (int s = 0; s < kSaveSlots; ++s) {
        const GameMenu::SaveSlot& slot = m.save_slots[static_cast<std::size_t>(s)];
        const bool chosen = s == m.chosen;
        const float y = card_y(static_cast<float>(s));
        const float mid_y = y + 0.5f * kCardH;

        // Left slot orb: spinning 3D Dragon Ball on the chosen slot, quiet medallion on others.
        const float orb_x = kX + 13.5f;
        if (chosen) {
            c.glow(orb_x, mid_y, 15.0f, 15.0f, (m.delete_mode ? del_rim : kGold).faded(0.75f), 1.6f);
            if (orb) {
                const Vec3 span = orb->hi - orb->lo;
                const float wide = std::max({span.x, span.y, span.z, 1.0f});
                draw_menu_models({orb_x, mid_y, 12.5f / wide, 0.25f, 1.1f, 1.0f},
                                 {{orb, {}, time * 1.8f, 1.0f, true, true}});
            }
        } else {
            c.panel(orb_x - 5.0f, mid_y - 5.0f, 10.0f, 10.0f, {0.14f, 0.12f, 0.24f, 0.85f},
                    kRim.faded(0.45f), 5.0f, 0.7f, 0.0f);
        }

        constexpr float kStageX = kX + 27.0f, kStageW = 98.0f;
        constexpr float kTextX = kX + 128.0f, kTextW = kW - 134.0f;
        if (!slot.used) {
            c.panel(kStageX + 2.0f, y + 6.0f, 34.0f, kCardH - 12.0f, {0.06f, 0.04f, 0.13f, 0.82f},
                    kRim.faded(0.35f), 3.0f, 0.7f, 0.0f);
            c.text(MenuBook::kTitle, kStageX + 19.0f, mid_y - 0.5f * c.capitals(MenuBook::kTitle) * 0.72f, "Z",
                   kFaint.faded(0.45f), 0.72f, MenuCanvas::Align::Centre);
            const std::string label = k.book.text(menu_text::kNewGame, m.language);
            const float size = c.fit(MenuBook::kTitle, label, 0.64f, kTextW);
            const Ink ink = chosen && !m.delete_mode ? Ink{1.0f, 0.93f, 0.68f} : kDim;
            c.text(MenuBook::kTitle, kTextX + 0.5f * kTextW, mid_y - 0.5f * c.capitals(MenuBook::kTitle) * size, label,
                   ink, size, MenuCanvas::Align::Centre);
            continue;
        }

        // Clip 3D party figures inside this slot's card.
        float sc_l = 0, sc_r = 0, sc_hi = 0, sc_lo = 0;
        c.clip(kX + 1.0f, y + kCardH - 1.0f, &sc_l, &sc_lo);
        c.clip(kX + kW - 1.0f, y + 1.0f, &sc_r, &sc_hi);
        c.flush();
        glEnable(GL_SCISSOR_TEST);
        glScissor(pixel(sc_l, width_), pixel(sc_lo, height_),
                  std::max(1, pixel(sc_r, width_) - pixel(sc_l, width_)),
                  std::max(1, pixel(sc_hi, height_) - pixel(sc_lo, height_)));

        const std::size_t count = slot.party.size();
        const float step = count <= 1 ? 30.0f : std::min(24.0f, kStageW / static_cast<float>(count));
        const float start_x = kStageX + 0.5f * (kStageW - step * static_cast<float>(count));
        const float foot_y = y + kCardH - 4.0f;
        const float px = count >= 5 ? 0.84f : (count >= 4 ? 0.92f : 0.98f);
        constexpr float kPi = 3.14159265f;
        for (std::size_t i = 0; i < count; ++i) {
            const GameMenu::SwitchSlot& member = slot.party[i];
            const bool active = member.fighter == slot.active_fighter;
            const float cx = start_x + (static_cast<float>(i) + 0.5f) * step;
            bool golden = false;
            const bool anim_walk = chosen && !member.locked;
            const PropGpu* body = menu_switch_model(member, anim_walk ? 1u : 0u, anim_walk ? walk_frame : 0u, &golden);
            const float yaw = member.locked ? kPi : (chosen && active ? 0.22f * std::sin(time * 1.2f) : 0.0f);
            const float lit = member.locked ? (chosen ? 0.42f : 0.30f) : (chosen ? (active ? 1.08f : 0.94f) : 0.68f);
            draw_menu_fighter({body, cx, foot_y, std::min(step * 1.15f, 34.0f), active && chosen ? px * 1.04f : px,
                               yaw, 1.0f, lit, 0.55f, chosen && active && !member.locked, member.locked, golden, false,
                               member.fighter});
        }
        c.flush();
        glDisable(GL_SCISSOR_TEST);

        // Right side: localized area name + active fighter name & level.
        const std::string place = slot.area_name >= 0 ? k.book.text(slot.area_name, m.language) : std::string{};
        const std::string who_name = k.book.text(menu_text::kFighterNames + slot.active_fighter, m.language);
        const std::string lvl = slot.active_level > 0
                                    ? with(k.book.text(menu_text::kLevel, m.language), "%d",
                                           std::to_string(slot.active_level))
                                    : std::string{};
        const std::string meta = lvl.empty() ? who_name : (who_name + "  " + lvl);
        const float text_mid = kTextX + 0.5f * kTextW;
        if (!place.empty()) {
            const auto lines = c.wrap_even(MenuBook::kSmall, place, 0.88f, kTextW);
            const std::size_t show_lines = std::min<std::size_t>(lines.size(), 2u);
            const float top_y = show_lines == 1 ? y + 9.0f : y + 6.0f;
            for (std::size_t i = 0; i < show_lines; ++i) {
                const float ls = c.fit(MenuBook::kSmall, lines[i], 0.88f, kTextW);
                c.text(MenuBook::kSmall, text_mid, top_y + 8.0f * static_cast<float>(i), lines[i],
                       chosen ? kWhite : Ink{0.82f, 0.83f, 0.94f}, ls, MenuCanvas::Align::Centre);
            }
            const float ms = c.fit(MenuBook::kSmall, meta, 0.78f, kTextW);
            c.text(MenuBook::kSmall, text_mid, y + kCardH - 11.5f, meta,
                   chosen ? (m.delete_mode ? Ink{1.0f, 0.68f, 0.58f} : kGold) : kDim, ms, MenuCanvas::Align::Centre);
        } else {
            const float ms = c.fit(MenuBook::kSmall, meta, 0.90f, kTextW);
            c.text(MenuBook::kSmall, text_mid, mid_y - 3.0f, meta,
                   chosen ? kGold : kWhite, ms, MenuCanvas::Align::Centre);
        }
    }
}

// Confirmation modal for erasing a saved game on the File Select screen.
void Renderer::menu_delete_question(const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const float up = smooth(m.question);
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    c.place(0, 0, 1, 1);
    c.panel(-400, -400, 1040, 960, {0.0f, 0.0f, 0.015f, 0.74f * up}, {0, 0, 0, 0}, 0, 0);
    c.place(0, 0, 0.86f + 0.14f * up, up);
    constexpr float kX = 48.0f, kY = 54.0f, kW = 144.0f, kH = 52.0f;
    c.panel(kX, kY, kW, kH, {0.16f, 0.07f, 0.22f, 0.97f}, {1.0f, 0.36f, 0.24f, 1.0f}, 5.0f, 1.2f, 0.26f);
    const std::string ask = k.book.text(menu_text::kDeleteGameQ, m.language);
    c.text(MenuBook::kSmall, kX + 0.5f * kW, kY + 13.0f, ask, kWhite,
           c.fit(MenuBook::kSmall, ask, 1.05f, kW - 18.0f), MenuCanvas::Align::Centre);
    for (const bool yes : {false, true}) {
        const float x = kX + (yes ? 84.0f : 28.0f);
        const Ink tone = yes ? Ink{0.30f, 1.0f, 0.48f} : Ink{1.0f, 0.36f, 0.34f};
        c.panel(x, kY + 30.0f, 12.0f, 12.0f, tone.lit(0.38f), tone, 6.0f, 0.9f, 0.18f + 0.10f * std::sin(time * 4.0f));
        c.text(MenuBook::kSmall, x + 6.1f, kY + 33.1f, yes ? "A" : "B", kWhite, 1.0f, MenuCanvas::Align::Centre);
        c.text(MenuBook::kSmall, x + 16.0f, kY + 33.1f, k.book.text(yes ? menu_text::kYes : menu_text::kNo, m.language),
               kWhite);
    }
}

// Whether to use what is chosen.
void Renderer::menu_question(const FrameSnapshot& snapshot, const GameMenu& m) {
    Menu& k = *menu_;
    MenuCanvas& c = k.canvas;
    const float up = smooth(m.question);
    const auto time = static_cast<float>(k.frame) / kFramesPerSecond;
    c.place(0, 0, 1, 1);
    c.panel(-400, -400, 1040, 960, {0.0f, 0.0f, 0.015f, 0.74f * up}, {0, 0, 0, 0}, 0, 0);
    c.place(0, 0, 0.86f + 0.14f * up, up);
    const GameMenu::Held& held = m.items[static_cast<std::size_t>(m.chosen)];
    constexpr float kX = 42, kY = 52, kW = 156, kH = 56;
    c.panel(kX, kY, kW, kH, {0.13f, 0.08f, 0.28f, 0.97f}, kGoldRim, 5, 1.2f, 0.22f);
    const std::string ask = with(k.book.text(menu_text::kUse, m.language), "%s", k.book.text(held.item->name, m.language));
    c.text(MenuBook::kSmall, kX + 100, kY + 14, ask, kWhite, c.fit(MenuBook::kSmall, ask, 1.05f, 104), MenuCanvas::Align::Centre);
    for (const bool yes : {false, true}) {
        const float x = kX + (yes ? 106.0f : 58.0f);
        const Ink tone = yes ? Ink{0.30f, 1.0f, 0.48f} : Ink{1.0f, 0.36f, 0.34f};
        c.panel(x, kY + 32, 12, 12, tone.lit(0.38f), tone, 6, 0.9f, 0.18f + 0.10f * std::sin(time * 4));
        c.text(MenuBook::kSmall, x + 6.1f, kY + 35.1f, yes ? "A" : "B", kWhite, 1, MenuCanvas::Align::Centre);
        c.text(MenuBook::kSmall, x + 16, kY + 35.1f, k.book.text(yes ? menu_text::kYes : menu_text::kNo, m.language), kWhite);
    }
    c.glow(kX + 26, kY + 28, 30, 30, k.light.faded(0.55f), 1.6f);
    if (const PropGpu* gpu = menu_item_model(snapshot, *held.item)) {
        const Vec3 span = gpu->hi - gpu->lo;
        draw_menu_models({kX + 26, kY + 28, 36.0f / std::max({span.x, span.y, span.z, 1.0f}), 0.26f, 1.1f, 1.0f}, {{gpu, {}, time * 1.6f, 1.0f, false, true}});
    }
}

// Asks for what this opening of the menu may show, in the order it is likely wanted.
void Renderer::menu_prepare(const FrameSnapshot& snapshot, const GameMenu& m) {
    if (!terrain_async_) return;  // a capture loads what it draws
    const std::string cast = assets_->dir() + "/models/characters/";
    if (m.page == MenuPage::Title) {
        menu_model(assets_->dir() + "/models/items/dragon_ball_4.vox", 1.0f);
        for (const auto& clip : title_clips()) menu_model(cast + clip, 0.5f);
        return;
    }
    if (m.page == MenuPage::TitleOptions) return;
    for (std::size_t i = 0; i < m.party.size(); ++i) {
        const auto who = static_cast<std::size_t>(m.party[(i + static_cast<std::size_t>(m.tab)) % m.party.size()]);
        const std::string folder = cast + kForms[static_cast<std::size_t>(menu_->faces[who])].folder + "/";
        for (const char* pose : {"idle_0.vox", "idle_1.vox"}) menu_model(folder + pose, 0.5f);
        for (int move = 0; move < kMovesEach; ++move) {
            if (!m.fighters[who].knows[static_cast<std::size_t>(move)]) continue;
            for (int t = 0; t < kShowLength; t += 2) {
                const MoveShow show = show_move(static_cast<int>(who), move, t);
                menu_model(folder + show.pose, 0.5f);
                for (const MoveShow::Effect& e : show.effects) menu_model(cast + "projectiles/" + e.model, 0.5f);
            }
        }
    }
    for (const GameMenu::Held& held : m.items) menu_item_model(snapshot, *held.item);
    for (const GameMenu::SwitchSlot& slot : m.switch_slots) {
        menu_switch_model(slot, 0u, 0u);
        for (std::uint8_t fr = 0; fr < 4u; ++fr) menu_switch_model(slot, 1u, fr);
    }
    if (m.page == MenuPage::FileSelect) {
        menu_model(assets_->dir() + "/models/items/dragon_ball_4.vox", 1.0f);
        for (const GameMenu::SaveSlot& slot : m.save_slots) {
            for (const GameMenu::SwitchSlot& member : slot.party) {
                menu_switch_model(member, 0u, 0u);
                for (std::uint8_t fr = 0; fr < 4u; ++fr) menu_switch_model(member, 1u, fr);
            }
        }
    }
    for (const char* mark : {"quest_star_gold", "quest_star_bronze", "quest_done"}) menu_model(assets_->dir() + "/models/items/" + mark + ".vox", 1.0f);
}

// Where a shot would go: a trail of light over the ground, or the middle of his own view.
void Renderer::draw_aim(const FrameSnapshot& snapshot, const RenderOptions& options, float distance) {
    if (!options.aims || !menu_ || !seen_.valid) return;
    MenuCanvas& c = menu_->canvas;
    c.begin(width_, height_, static_cast<float>(snapshot.frame % 2150200u) / kFramesPerSecond);
    if (first_person(distance)) {
        c.glow(0.5f * kScreenWidth, 0.5f * kScreenHeight, 3.6f, 3.6f, {1.0f, 0.86f, 0.42f, 0.9f}, 7.0f, 0.8f, 0.72f);
    } else {
        constexpr int kLights = 5;
        const Mat4& m = seen_.camera.view_proj;
        for (int i = 0; i < kLights; ++i) {
            const float ahead = 17.0f + 8.5f * static_cast<float>(i) + 8.5f * std::fmod(static_cast<float>(snapshot.frame) / 34.0f, 1.0f);
            const Vec3 p = seen_.feet + Vec3{options.move_x * ahead, 2.0f, options.move_y * ahead};
            const float w = m.m[0][3] * p.x + m.m[1][3] * p.y + m.m[2][3] * p.z + m.m[3][3];
            if (w < 1.0f) continue;
            const float x = (m.m[0][0] * p.x + m.m[1][0] * p.y + m.m[2][0] * p.z + m.m[3][0]) / w;
            const float y = (m.m[0][1] * p.x + m.m[1][1] * p.y + m.m[2][1] * p.z + m.m[3][1]) / w;
            const float px = static_cast<float>(height_) / (2.0f * seen_.camera.tan_half_fov * w * c.unit());  // GBA px a world px there
            const float share = (ahead - 17.0f) / (8.5f * kLights), fade = std::min(1.0f, share * 6.0f) * (1.0f - share);
            c.glow((x * 0.5f + 0.5f) * static_cast<float>(width_) / c.unit() + c.left(), (0.5f - y * 0.5f) * static_cast<float>(height_) / c.unit() + c.top(),
                   5.0f * px, 3.4f * px, {1.0f, 0.80f, 0.34f, 1.3f * fade}, 1.9f);
        }
    }
    c.flush();
    glDisable(GL_BLEND);
}

bool Renderer::draw_menu(const FrameSnapshot& snapshot) {
    const std::uint16_t mode = snapshot.dispcnt & 0x0E07;
    if (!assets_ || (mode != 0x0E00 && mode != 0x0C00)) {
        if (menu_) menu_->up = false;
        return false;
    }
    if (!menu_) return false;
    Menu& k = *menu_;
    GameMenu m;
    const bool continuing = k.up && k.rom == snapshot.rom && snapshot.frame - k.frame <= 600;
    const auto* files = continuing && k.page == MenuPage::FileSelect ? &k.files : nullptr;
    if (!k.book.read(snapshot.rom, snapshot.rom_size) ||
        (!read_game_menu(snapshot, k.book, &m) && !title_transition(snapshot, files, &m))) {
        k.up = false;
        return false;
    }
    // Language select keeps the game's own picture when shown (--full-intro).
    if (m.page == MenuPage::Language) {
        k.up = false;
        return false;
    }
    const bool pause_page = m.page == MenuPage::Journal || m.page == MenuPage::Status || m.page == MenuPage::Items ||
                            m.page == MenuPage::Options || m.page == MenuPage::Bare || m.page == MenuPage::Switch;
    if (k.rom != snapshot.rom) {
        k.rom = snapshot.rom;
        k.pause_palette_loaded = false;
        k.title_art_loaded = false;
        k.pictures.clear();
        k.canvas.load(k.book, snapshot.palette.data());
        k.pause_palette_loaded = pause_page;
    } else if (pause_page && !k.pause_palette_loaded) {
        // Reload portraits once the pause menu's palette is active (the title screen uses another palette).
        k.canvas.load(k.book, snapshot.palette.data());
        k.pause_palette_loaded = true;
    }
    if (m.page == MenuPage::Title && !k.title_art_loaded) {
        TitleArt art;
        if (!extract_title_art(snapshot, m.title_backdrop, &art)) {
            k.up = false;
            return false;
        }
        k.canvas.load_title_art(art);
        k.title_art_loaded = true;
    }
    if (k.pack != assets_->revision()) {
        k.pack = assets_->revision();
        k.asked.clear();
    }

    const std::uint32_t passed = k.up ? snapshot.frame - k.frame : 0;
    const bool opened = !continuing;
    const bool changed = k.page != m.page;
    if (m.page == MenuPage::FileSelect) k.files = m;
    if (m.page != MenuPage::Title) k.title_start.reset();
    else if (!k.title_start || (opened && k.page == MenuPage::Title)) k.title_start = snapshot.frame;
    k.page = m.page;
    // Up already when first seen, as in a state that was saved there: nothing has to come in.
    const bool joined = opened && m.light >= 1.0f && m.shown >= 1.0f;
    k.frame = snapshot.frame;
    k.up = true;
    const bool front_page = m.page == MenuPage::Title || m.page == MenuPage::TitleOptions || m.page == MenuPage::FileSelect;
    const int who = m.page == MenuPage::Switch
                        ? (m.chosen >= 0 && m.chosen < static_cast<int>(m.switch_slots.size())
                               ? m.switch_slots[static_cast<std::size_t>(m.chosen)].fighter
                               : k.fighter)
                        : m.page == MenuPage::FileSelect
                              ? (m.save_slots[static_cast<std::size_t>(m.chosen)].used
                                     ? m.save_slots[static_cast<std::size_t>(m.chosen)].active_fighter
                                     : -1)
                        : (m.party.empty() ? k.fighter : m.party[static_cast<std::size_t>(m.tab)]);
    if (m.face >= 0 && who >= 0 && kForms[static_cast<std::size_t>(m.face)].fighter == who) k.faces[static_cast<std::size_t>(who)] = m.face;
    if (m.leaving) k.turn = static_cast<float>(m.turn);
    const bool turned = opened || changed || k.object != m.object;
    if (turned) {
        k.object = m.object;
    }
    // Once for the fighters' moves, and for the items, switch roster, title, or file select as soon as known.
    if (opened || (turned && (m.page == MenuPage::Items || m.page == MenuPage::Switch ||
                              m.page == MenuPage::Title || m.page == MenuPage::FileSelect))) {
        menu_prepare(snapshot, m);
    }
    const bool other = turned || who != k.fighter;
    if (other || m.chosen != k.chosen || m.tab != k.tab) k.chosen_since = joined ? k.frame - 60 : k.frame;
    const float marker_target = m.page == MenuPage::FileSelect ? (m.delete_mode ? 1.0f : 0.0f)
                                                               : static_cast<float>(page_place(m.page));
    if (opened || (turned && front_page)) {
        k.turn = 0.0f;
        k.marker = marker_target;
        if (opened) {
            k.exp = 0.0f;
            k.bars.fill(0.0f);
            k.acting = 0.0f;
        }
    }
    k.fighter = who;
    k.chosen = m.chosen;
    k.tab = m.tab;

    // Everything on the page moves to where it belongs.
    const std::uint32_t frames = joined ? 600 : std::max<std::uint32_t>(passed, opened ? 0 : 1);
    Menu::ease(&k.marker, marker_target, 0.16f, frames);
    const auto listed = static_cast<float>(m.items.size());
    const auto chosen = static_cast<float>(m.chosen);
    if (turned) {
        k.row = chosen;
        k.top = std::clamp(chosen - 3.5f, 0.0f, std::max(0.0f, listed - 8.0f));
    }
    Menu::ease(&k.row, chosen, 0.30f, frames);
    if (chosen < k.top + 1.0f) k.top = std::max(0.0f, chosen - 1.0f);
    if (chosen > k.top + 6.0f) k.top = std::clamp(chosen - 6.0f, 0.0f, std::max(0.0f, listed - 8.0f));
    k.top = std::round(k.top);
    Ink light = who >= 0 ? kLight[static_cast<std::size_t>(who)] : kLight[3];
    if (m.page == MenuPage::Title) {
        light = kGoldLight;
    } else if (m.page == MenuPage::TitleOptions) {
        light = kLight[3];
    } else if (m.page == MenuPage::None) {
        light = continuing ? k.light : kGoldLight;
    } else if (m.page == MenuPage::FileSelect) {
        light = m.delete_mode ? Ink{1.0f, 0.34f, 0.28f} : (who >= 0 ? kLight[static_cast<std::size_t>(who)] : kGoldLight);
    } else if (m.page == MenuPage::Switch && m.chosen >= 0 && m.chosen < static_cast<int>(m.switch_slots.size())) {
        bool golden = false;
        menu_switch_model(m.switch_slots[static_cast<std::size_t>(m.chosen)], 0u, 0u, &golden);
        if (golden) light = kGoldLight;
    } else if (who >= 0 && m.page == MenuPage::Status) {
        const GameMenu::Fighter& f = m.fighters[static_cast<std::size_t>(who)];
        if (kForms[static_cast<std::size_t>(k.faces[static_cast<std::size_t>(who)])].golden) light = kGoldLight;
        const std::array<float, 5> to{static_cast<float>(f.hp) / static_cast<float>(f.hp_most), static_cast<float>(f.ep) / static_cast<float>(f.ep_most),
                                      0.01f * static_cast<float>(f.strength), 0.01f * static_cast<float>(f.power), 0.01f * static_cast<float>(f.endurance)};
        for (std::size_t i = 0; i < to.size(); ++i) {
            Menu::ease(&k.bars[i], to[i], 0.10f, frames);
            Menu::ease(&k.was[i], to[i], 0.045f, frames);
        }
        const int level = k.book.level_of(f.exp);
        const std::uint32_t begun = k.book.level_exp(level), next = k.book.level_exp(level + 1);
        Menu::ease(&k.exp, next > begun ? static_cast<float>(f.exp - begun) / static_cast<float>(next - begun) : 1.0f, 0.08f, frames);
        const bool shows = m.chosen > 0 && f.knows[static_cast<std::size_t>(m.chosen - 1)];
        Menu::ease(&k.acting, shows ? 1.0f : 0.0f, 0.14f, frames);
    }
    k.light = opened ? light : Ink::mix(light, k.light, std::pow(0.93f, static_cast<float>(std::min<std::uint32_t>(frames, 600))));

    MenuCanvas& c = k.canvas;
    glViewport(0, 0, width_, height_);
    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_CULL_FACE);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    c.begin(width_, height_, static_cast<float>(k.frame % 2150200u) / kFramesPerSecond);  // ten hours: a float's sixtieths
    float sky_x = 0.0f, sky_y = 0.0f;
    if (m.page == MenuPage::Title && k.title_start) {
        const unsigned elapsed = k.frame - *k.title_start;
        const TitleFight::Camera cam = title_camera(elapsed);
        const unsigned super_loops = elapsed / static_cast<unsigned>(kTitleLength * kTitleLoops);
        const float continuous_yaw = static_cast<float>(super_loops) * 6.2831853f + cam.yaw;
        sky_x = continuous_yaw * 72.0f;
        sky_y = (cam.pitch - 0.25f) * 58.0f;
    }
    c.sky(kClouds, k.light, sky_x, sky_y);
    const float shown = smooth(m.shown);
    if (m.page == MenuPage::None) {
        // A state may open on the clouds alone, with no preceding page.
    } else if (m.page == MenuPage::Bare) {
        c.place(0, 0, 1, m.shown);
        c.panel(20, 40, 200, 80, {0.02f, 0.0f, 0.05f, 0.45f}, {0, 0, 0, 0}, 30, 0);
        c.page(menu_page_pixels(snapshot), snapshot.palette.data());
    } else if (m.page == MenuPage::Switch) {
        c.place(0, 0, 1.0f - 0.05f * (1.0f - m.light), 1.0f);
        menu_switch(m);
    } else if (m.page == MenuPage::Title) {
        c.place(0, 0, 1.0f - 0.03f * (1.0f - m.light), shown);
        menu_title(m);
    } else if (m.page == MenuPage::TitleOptions) {
        c.place(0, 0, 1.0f - 0.04f * (1.0f - m.light), shown);
        menu_title_options(m);
    } else if (m.page == MenuPage::FileSelect) {
        c.place(0, 0, 1.0f - 0.04f * (1.0f - m.light), shown);
        menu_file_select(m);
        if (m.asks) menu_delete_question(m);
    } else {
        // A page leaves to one side while the next comes in from the other.
        const float aside = (m.leaving ? -1.0f : 1.0f) * k.turn * 30.0f * (1.0f - shown);
        c.place(aside, 0, 1.0f - 0.05f * (1.0f - m.light), shown);
        switch (m.page) {
            case MenuPage::Status: menu_status(m); break;
            case MenuPage::Items: menu_items(snapshot, m); break;
            case MenuPage::Journal: menu_journal(m); break;
            case MenuPage::Options: menu_options(m); break;
            default: break;
        }
        c.place(0, 0, 1.0f - 0.05f * (1.0f - m.light), 1);
        menu_headline(m);
        if (m.asks) menu_question(snapshot, m);
    }
    c.place(0, 0, 1, 1);
    if (m.light < 1.0f) c.panel(-400, -400, 1040, 960, {0, 0, 0, 1.0f - m.light}, {0, 0, 0, 0}, 0, 0);
    c.flush();
    gl_check("draw_menu");
    return true;
}

}  // namespace log2v
