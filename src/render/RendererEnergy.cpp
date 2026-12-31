// Renderer: which of the actors are energy, and where the beams stand in the world (EnergyShow).
#include <algorithm>
#include <cmath>

#include "assets/Signature.h"
#include "gba/Decode.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"

namespace log2v {
namespace {

constexpr float kHand = 12.5f;   // px a fighter holds his hands above the ground (fallback)
constexpr float kGiant = 18.0f;  // px from his hands down to his feet, in the picture: more than any man has
constexpr float kFeet = 8.0f;    // px a beam's place is above the feet of whom it hits
constexpr float kEdge = 12.0f;   // px from the border of the game's picture
constexpr float kDegToRad = 3.14159265f / 180.0f;

struct Box {
    int x0 = 1 << 20, y0 = 1 << 20, x1 = -1, y1 = -1;
    bool empty() const { return x1 < x0; }
    float width() const { return static_cast<float>(x1 - x0 + 1); }
    float height() const { return static_cast<float>(y1 - y0 + 1); }
};

Box painted(const std::vector<std::uint8_t>& rgba, int w, int h) {
    Box b;
    if (rgba.size() < static_cast<std::size_t>(w * h) * 4) return b;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (rgba[static_cast<std::size_t>(y * w + x) * 4 + 3] == 0) continue;
            b.x0 = std::min(b.x0, x);
            b.x1 = std::max(b.x1, x);
            b.y0 = std::min(b.y0, y);
            b.y1 = std::max(b.y1, y);
        }
    }
    return b;
}

std::string stem_of(const std::string& file) {
    const std::size_t slash = file.rfind('/');
    const std::size_t from = slash == std::string::npos ? 0 : slash + 1;
    const std::size_t dot = file.rfind('.');
    return dot == std::string::npos || dot < from ? file.substr(from) : file.substr(from, dot - from);
}

bool is_firing_pose(const std::string& file) {
    const std::string stem = stem_of(file);
    return stem.rfind("ki_blast_", 0) == 0 || stem.rfind("kame_charge", 0) == 0 ||
           stem.rfind("masenko_charge", 0) == 0 || stem.rfind("bigbang_", 0) == 0 ||
           stem.rfind("solar_flare", 0) == 0 || stem.rfind("beam_", 0) == 0 ||
           stem.rfind("bazooka_fire", 0) == 0;
}

bool is_flying_shot(EnergyStyle::Shape s) {
    using Shape = EnergyStyle::Shape;
    return s == Shape::Ball || s == Shape::Dart || s == Shape::Blade || s == Shape::Star;
}

// Normalised sprite animation stage 0..1 from f0..f3 in the model path, or -1 when unknown.
float stage_of(const std::string& file, EnergyStyle::Shape shape) {
    using Shape = EnergyStyle::Shape;
    if (shape != Shape::Burst && shape != Shape::Shock) return -1.0f;
    const std::string stem = stem_of(file);
    if (stem.size() != 2 || stem[0] != 'f' || stem[1] < '0' || stem[1] > '3') return -1.0f;
    const int frame = stem[1] - '0';
    if (shape == Shape::Shock) {
        static constexpr float kShock[4]{0.00f, 0.30f, 0.62f, 0.90f};
        return kShock[frame];
    }
    if (file.find("explosion_gold") != std::string::npos) {
        static constexpr float kGold[4]{0.00f, 0.42f, 0.78f, 0.92f};
        return kGold[frame];
    }
    static constexpr float kFire[4]{0.00f, 0.24f, 0.54f, 0.80f};
    return kFire[frame];
}

// The way a flying thing points: its model is turned, or its file names a point of the compass
// (fire_e, nne_0).
Vec3 points_to(const std::string& file, float facing_deg) {
    if (!file.empty()) {
        const std::size_t slash = file.rfind('/');
        const std::size_t from = slash == std::string::npos ? 0 : slash + 1;
        const std::size_t end = file.rfind('.');
        for (std::size_t at = from; end != std::string::npos && at < end;) {
            const std::size_t stop = std::min(end, file.find('_', at));
            const std::string word = file.substr(at, stop - at);
            if (!word.empty() && word.size() <= 3 && word.find_first_not_of("nesw") == std::string::npos) {
                Vec3 way{};
                for (const char c : word) way = way + Vec3{c == 'e' ? 1.0f : c == 'w' ? -1.0f : 0.0f, 0, c == 's' ? 1.0f : c == 'n' ? -1.0f : 0.0f};
                return normalize(way);
            }
            at = stop + 1;
        }
    }
    const float turn = facing_deg * kDegToRad;
    return {std::sin(turn), 0, std::cos(turn)};
}

bool of_beam(const FieldBeam& b, const Sprite& s) {
    return s.color256 && s.tile >= b.tile && s.tile < b.tile + b.tile_count;
}

EnergyShow::Beam::Phase shown_phase(FieldBeam::Phase p) {
    using Phase = EnergyShow::Beam::Phase;
    return p == FieldBeam::Gathered ? Phase::Gathered : p == FieldBeam::Fired ? Phase::Fired : Phase::LetGo;
}

bool is_ki_palette_slot(const std::array<std::uint32_t, 256>& pal, int idx) {
    if (idx != 80 && idx != 81 && idx != 82 && idx != 91) return false;
    const std::uint32_t rgba = pal[static_cast<std::size_t>(idx)];
    const int r = static_cast<int>(rgba & 0xFFu);
    const int g = static_cast<int>((rgba >> 8) & 0xFFu);
    const int b = static_cast<int>((rgba >> 16) & 0xFFu);
    if (idx == 80) return r >= 220 && g >= 235 && b >= 220;  // KI_CORE (255,255,238)
    if (idx == 81) return r >= 235 && g >= 200 && b <= 95;   // KI_GOLD (255,232,62)
    if (idx == 82) return r <= 150 && g >= 210 && b >= 240;  // KI_CYAN (126,240,255)
    return r >= 235 && g >= 200 && b <= 140;                 // ARC_GOLD (255,238,118)
}

std::array<int, 4> ki_slot_counts(const VoxModel& model) {
    std::array<int, 4> counts{};  // 80, 81, 82, 91
    for (const auto& v : model.voxels) {
        if (v.color == 80) ++counts[0];
        else if (v.color == 81) ++counts[1];
        else if (v.color == 82) ++counts[2];
        else if (v.color == 91) ++counts[3];
    }
    return counts;
}

bool slot_is_hand_flash(const VoxModel& model, const std::array<int, 4>& counts, int idx) {
    if (!is_ki_palette_slot(model.palette, idx)) return false;
    // Small 2..4 voxel clothing accents (such as a jacket stud in slot 82) are not hand flashes.
    if (idx == 80) return counts[0] >= 4;
    if (idx == 81) return counts[1] >= 12;
    if (idx == 82) return counts[2] >= 12;
    if (idx == 91) return counts[3] >= 12;
    return false;
}

}  // namespace

Renderer::ModelTip Renderer::model_tip(const VoxModel& model, float scale) const {
    if (const auto it = model_tips_.find(&model); it != model_tips_.end()) return it->second;
    ModelTip tip;
    if (model.voxels.empty()) {
        model_tips_[&model] = tip;
        return tip;
    }
    int max_z = 0;
    for (const auto& v : model.voxels) max_z = std::max<int>(max_z, v.z);
    // Baked hand-flash voxels (master palette 80..82, 91) pinpoint the palm directly, including
    // overhead or side-hip charge poses.
    const std::array<int, 4> counts = ki_slot_counts(model);
    double kz = 0.0, ky = 0.0;
    int kn = 0;
    for (const auto& v : model.voxels) {
        if (v.z >= max_z / 4 && slot_is_hand_flash(model, counts, v.color)) {
            kz += v.z;
            ky += v.y;
            ++kn;
        }
    }
    if (kn >= 16) {
        tip.y = static_cast<float>(kz / kn) * scale;
        tip.ahead = std::max(0.0f, (static_cast<float>(model.size_y) * 0.5f - static_cast<float>(ky / kn)) * scale);
        tip.has_flash = true;
        model_tips_[&model] = tip;
        return tip;
    }
    // Otherwise locate the forward-most tip (-y is front) in the mid-body arm/gun band.
    const int z_lo = max_z / 4, z_hi = (max_z * 72) / 100;
    int min_y = model.size_y;
    for (const auto& v : model.voxels) {
        if (v.z >= z_lo && v.z <= z_hi) min_y = std::min<int>(min_y, v.y);
    }
    double tz = 0.0, ty = 0.0;
    int tn = 0;
    for (const auto& v : model.voxels) {
        if (v.z >= z_lo && v.z <= z_hi && v.y <= min_y + 3) {
            tz += v.z;
            ty += v.y;
            ++tn;
        }
    }
    if (tn > 0) {
        tip.y = static_cast<float>(tz / tn) * scale;
        tip.ahead = std::max(0.0f, (static_cast<float>(model.size_y) * 0.5f - static_cast<float>(ty / tn)) * scale);
    }
    model_tips_[&model] = tip;
    return tip;
}

unsigned Renderer::hand_flash_palette_tex(const VoxModel& model, const EnergyStyle::Colour& core,
                                          const EnergyStyle::Colour& glow) {
    std::array<std::uint32_t, 256> pal = model.palette;
    auto pack = [](const EnergyStyle::Colour& c) {
        const auto ch = [](float v) { return static_cast<std::uint32_t>(std::clamp(std::lround(v * 255.0f), 0l, 255l)); };
        return ch(c[0]) | (ch(c[1]) << 8) | (ch(c[2]) << 16) | 0xFF000000u;
    };
    // Boost the outer flash shell to full saturation and luminance so directional shading on the
    // model keeps the hand flash vivid (not muted khaki/dark) beside the glowing attack.
    const float peak = std::max({glow[0], glow[1], glow[2], 0.01f});
    const EnergyStyle::Colour sat{glow[0] / peak, glow[1] / peak, glow[2] / peak};
    const EnergyStyle::Colour bright_glow{
        sat[0] + (core[0] - sat[0]) * 0.16f,
        sat[1] + (core[1] - sat[1]) * 0.16f,
        sat[2] + (core[2] - sat[2]) * 0.16f,
    };
    const std::array<int, 4> counts = ki_slot_counts(model);
    bool changed = false;
    for (const int idx : {80, 81, 82, 91}) {
        if (!slot_is_hand_flash(model, counts, idx)) continue;
        pal[static_cast<std::size_t>(idx)] = pack(idx == 80 ? core : bright_glow);
        changed = true;
    }
    return changed ? ensure_palette_tex(pal, nullptr) : 0u;
}

// What a fighter still has in his hands is before him, not in him; let go, it leaves on the line of his hand.
void Renderer::hold_ahead(const std::vector<ActorDraw>& actors, EnergyShow::Body* body) const {
    constexpr float kBeside = 10.0f;
    for (const ActorDraw& a : actors) {
        if (a.energy || !a.model || !a.model->model) continue;
        const float turn = (a.facing_deg + a.turn_deg) * kDegToRad;
        const Vec3 ahead{std::sin(turn), 0, std::cos(turn)}, off{body->at.x - a.x, 0, body->at.z - a.z};
        const float on = dot(off, ahead);
        const Vec3 beside = off - ahead * on;
        const ModelTip tip = model_tip(*a.model->model, a.model->scale);
        if (body->at.y > a.y + tip.y + 8.0f) continue;  // held overhead (Spirit Bomb)
        const float reach = std::max(11.0f, tip.ahead + 2.5f);
        if (on < -kBeside || on >= reach || dot(beside, beside) > kBeside * kBeside) continue;
        body->at = body->at + ahead * (reach - on);
        body->at.y = a.y + tip.y;
        body->ahead = ahead;
        return;
    }
}

bool Renderer::note_beam_piece(const Scene& scene, const Sprite& sprite, const SpriteOverride* replacement) {
    for (const FieldBeam& b : scene.memory.beams) {
        if (!of_beam(b, sprite)) continue;
        if (replacement && replacement->energy) beams_[b.addr].style = replacement->energy;
        return true;
    }
    return false;
}

// A beam or bolt the game does not draw, beyond its picture: its pictures are in OBJ tiles all the same.
const EnergyStyle* Renderer::beam_style(const FrameSnapshot& snapshot, const FieldBeam& beam, const ResolvedPalette& pal) {
    std::vector<std::uint8_t> rgba;
    const int px = beam.piece_px;
    const int step = px == 8 ? 2 : 8;
    for (int k = 0; k < beam.tile_count; k += step) {
        Sprite s;
        s.w = s.h = s.art_w = s.art_h = px;
        s.color256 = true;
        s.tile = static_cast<std::uint16_t>(beam.tile + k);
        for (int flips = 0; flips < 4; ++flips) {
            s.hflip = (flips & 1) != 0;
            s.vflip = (flips & 2) != 0;
            compose_sprite(snapshot, s, &rgba, pal.obj_faded ? pal.master.data() : nullptr);
            const SpriteOverride* o = assets_->sprite(pixel_signature(rgba.data(), px, px));
            if (o && o->energy) return o->energy;
        }
    }
    return nullptr;
}

EnergyShow::Beam Renderer::place_beam(const FieldBeam& b, const WorldMap& world, const std::vector<ActorDraw>& actors, ShownBeam* shown) const {
    EnergyShow::Beam out;
    out.id = b.addr;
    out.phase = shown_phase(b.phase);
    out.stopped = b.stopped;
    out.age = b.age;
    const FieldBeam::Line line = b.line();
    Vec3 way{line.x1 - line.x0, 0, line.y1 - line.y0};
    const float length = std::sqrt(dot(way, way));
    way = length > 0 ? way * (1.0f / length) : Vec3{};

    if (b.bolt) {
        // Electric bolt: EWRAM keeps both ends live every frame; match the hovering shooter's gun height.
        if (!shown->placed) {
            const ActorDraw* his = nullptr;
            float nearest = 36.0f;
            for (const ActorDraw& a : actors) {
                if (a.energy || !a.model || !a.model->model) continue;
                const float off = std::hypot(a.x - line.x0, a.z - (line.y0 + kHand));
                if (off < nearest) {
                    nearest = off;
                    his = &a;
                }
            }
            shown->hand_y = his ? model_tip(*his->model->model, his->model->scale).y : kHand;
            shown->placed = true;
        }
        const float h = shown->hand_y;
        const auto ground = [&](float at) { return heights_.actor_stand_point(line.x0 + way.x * at, line.y0 + h + way.z * at); };
        constexpr float kStep = 4.0f, kWall = 11.0f;
        float reach = length;
        StandPoint under = ground(0.0f);
        const StandPoint start = under;
        for (float at = kStep; at <= length + kStep; at += kStep) {
            const float here = std::min(at, length);
            const StandPoint p = ground(here);
            if (p.y > under.y + kWall) {
                reach = here - kStep;
                out.stopped = true;
                break;
            }
            const int cell_x = floor_div(static_cast<int>(line.x0 + way.x * here), 8);
            const int cell_y = floor_div(static_cast<int>(line.y0 + h + way.z * here) - 1, 8);
            if (!world.has_walk() || world.walk(cell_x, cell_y) == Walk::Open) under.y = p.y;
        }
        out.from = {line.x0, start.y + h, start.z};
        out.to = {line.x0 + way.x * reach, under.y + h, ground(reach).z};
        return out;
    }

    // A beam he swings starts anew at his hands, which turn with it.
    if (b.phase == FieldBeam::Fired && length > 0 && dot(way, shown->way) < 0.99999f) shown->placed = false;
    if (length > 0) shown->way = way;
    if (b.phase == FieldBeam::Gathered || !shown->placed) {
        // Whose hands: the fighter who has them where it starts.
        const auto before = b.phase == FieldBeam::Gathered ? 0.0f : static_cast<float>(FieldBeam::kLaunch);
        const float hands_x = line.x0 - way.x * before, hands_y = line.y0 - way.z * before;
        const ActorDraw* his = nullptr;
        float nearest = 40.0f;
        for (const ActorDraw& a : actors) {
            const float above = a.seen_y + static_cast<float>(world.camera_y()) - hands_y;
            const float off = std::abs(a.x - hands_x) + 0.5f * std::abs(above - 0.45f * static_cast<float>(a.art_h));
            if (a.energy || !a.baked_shadow || above < -4.0f || above > 56.0f || off >= nearest) continue;
            nearest = off;
            his = &a;
        }
        if (his) {
            const ModelTip tip = his->model && his->model->model
                                     ? model_tip(*his->model->model, his->model->scale)
                                     : ModelTip{kHand, 0.36f * static_cast<float>(his->art_h), false};
            const float turn = (his->facing_deg + his->turn_deg) * kDegToRad;
            const bool holds = b.phase == FieldBeam::Gathered;
            const Vec3 ahead = holds ? Vec3{std::sin(turn), 0, std::cos(turn)} * std::min(tip.ahead, 7.0f)
                                     : way * std::max(tip.ahead, 0.32f * static_cast<float>(his->art_h));
            shown->hand_y = tip.y;
            shown->hands = Vec3{holds ? hands_x : his->x, his->y + tip.y, his->z} + ahead;
            // How far below his hands' picture his feet are: more than a man's where he is a giant.
            const float below = his->z - hands_y;
            shown->over_feet = below > kGiant ? below : kFeet;
        } else {
            shown->hand_y = kHand;
            shown->over_feet = kFeet;
            const StandPoint p = heights_.actor_stand_point(line.x0, line.y0 + kFeet);
            shown->hands = {line.x0, p.y + kHand, p.z};
        }
    }
    if (b.phase == FieldBeam::Gathered) {
        out.from = out.to = shown->hands;
        return out;
    }
    if (!shown->placed) {
        shown->placed = true;
        shown->start_x = line.x0;
        shown->start_y = line.y0;
    }
    // It runs over the ground until that rises before it: the game's own map for shots lets it some
    // way into the picture of a cliff.
    const auto ground = [&](float at) { return heights_.actor_stand_point(line.x0 + way.x * at, line.y0 + shown->over_feet + way.z * at); };
    constexpr float kStep = 3.0f, kWall = 11.0f;  // px
    float reach = length;
    StandPoint under = ground(0);
    for (float at = kStep; at <= length + kStep; at += kStep) {
        const float here = std::min(at, length);
        const StandPoint p = ground(here);
        if (p.y > under.y + kWall) {
            reach = here - kStep;
            out.stopped = true;
            break;
        }
        const int cell_x = floor_div(static_cast<int>(line.x0 + way.x * here), 8), cell_y = floor_div(static_cast<int>(line.y0 + shown->over_feet + way.z * here) - 1, 8);
        if (!world.has_walk() || world.walk(cell_x, cell_y) == Walk::Open) under.y = p.y;  // not down into a pond or a drop
    }
    const Vec3 end{line.x0 + way.x * reach, under.y + shown->hand_y, ground(reach).z};
    const float whole = std::hypot(line.x0 + way.x * reach - shown->start_x, line.y0 + way.z * reach - shown->start_y);
    const float gone = std::hypot(line.x0 - shown->start_x, line.y0 - shown->start_y);
    out.from = shown->hands + (end - shown->hands) * (b.phase == FieldBeam::LetGo && whole > 1 ? std::min(1.0f, gone / whole) : 0.0f);
    out.to = end;
    return out;
}

void Renderer::show_energy(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const ResolvedPalette& pal,
                           const Vec3& eye, bool own_eyes, std::vector<ActorDraw>* actors) {
    using Shape = EnergyStyle::Shape;
    static const EnergyStyle kPlain{Shape::Beam, {0.40f, 0.72f, 1.0f}, {0.95f, 0.98f, 1.0f}, {0.75f, 0.92f, 1.0f}, {0.58f, 0.39f, 0.21f}, 3.2f, 46.0f};
    static const EnergyStyle kPlainBolt{Shape::Bolt, {0.18f, 0.57f, 1.0f}, {0.88f, 0.96f, 1.0f}, {0.35f, 0.71f, 1.0f}, {0.58f, 0.39f, 0.21f}, 0.85f, 32.0f};
    const std::uint64_t pack_rev = assets_ ? assets_->revision() : 0;
    if (energy_area_ != world.area() || energy_pack_ != pack_rev) {
        energy_.reset();
        beams_.clear();
        hand_glows_.clear();
        shot_heights_.clear();
        if (energy_pack_ != pack_rev) model_tips_.clear();
        energy_area_ = world.area();
        energy_pack_ = pack_rev;
    }

    std::vector<EnergyShow::Beam> beams;
    for (const FieldBeam& b : scene.memory.beams) {
        ShownBeam& shown = beams_[b.addr];
        if (!b.bolt && shown.phase > b.phase) shown = {};  // the next one, in the same place of memory
        // Re-anchor to the firing hands when a beam transitions from hip/side charge to release.
        if (!b.bolt && shown.phase == FieldBeam::Gathered && b.phase == FieldBeam::Fired) shown.placed = false;
        shown.phase = b.phase;
        shown.tick = snapshot.frame;
        if (!shown.style && assets_) shown.style = beam_style(snapshot, b, pal);
        beams.push_back(place_beam(b, world, *actors, &shown));
        beams.back().style = shown.style ? shown.style : (b.bolt ? &kPlainBolt : &kPlain);
    }
    std::erase_if(beams_, [&](const auto& b) { return b.second.tick != snapshot.frame; });

    std::vector<EnergyShow::Body> bodies;
    std::vector<EnergyShow::Change> changes;
    std::vector<ShotHeight> next_shots;
    std::vector<std::pair<const EnergyStyle*, Vec3>> loose_bolts;

    for (ActorDraw& a : *actors) {
        const bool super = a.model && a.model->model_file.find("_ssj") != std::string::npos;
        if (!a.energy && !super) continue;
        const Box box = painted(a.pixels, a.pixels_w, a.pixels_h);
        if (box.empty() && !super) continue;
        if (super || a.energy->shape == Shape::Aura) {
            const bool changing = a.energy && a.energy->shape == Shape::Aura;
            changes.push_back({a.energy, {a.x, a.y, a.z}, box.empty() ? 28.0f : box.height(), !changing});
            continue;
        }
        const float middle_x = static_cast<float>(box.x0) + box.width() * 0.5f;
        const float middle_y = static_cast<float>(box.y0) + box.height() * 0.5f;
        const float cx = a.x + middle_x - static_cast<float>(a.art_w) * 0.5f;
        const float cy = a.seen_y + static_cast<float>(world.camera_y()) - static_cast<float>(a.feet) + middle_y;
        if (a.energy->shape == Shape::Bolt) {
            // Fallback when FieldMemory was unavailable: stitch stray 8x8 bolt sprites into one bolt.
            const StandPoint sp = heights_.actor_stand_point(cx, cy + kHand);
            loose_bolts.push_back({a.energy, {cx, sp.y + kHand, sp.z}});
            a.unseen = true;
            continue;
        }

        const bool round = a.energy->shape == Shape::Ball || a.energy->shape == Shape::Dart;  // the rest of a comet is its tail
        EnergyShow::Body body;
        body.style = a.energy;
        body.radius = 0.5f * (round ? std::min(box.width(), box.height()) : std::max(box.width(), box.height()));
        body.stage = a.model ? stage_of(a.model->model_file, a.energy->shape) : -1.0f;
        body.ahead = points_to(a.model ? a.model->model_file : std::string{}, a.facing_deg);

        if (is_flying_shot(a.energy->shape)) {
            // Lift flying shots along the GBA oblique projection ray so they leave and travel at
            // the shooter's hand height instead of scraping near the ground. Once launched, keep
            // the shot's height steady even after the fighter returns to idle.
            const float min_h = std::max(2.0f, static_cast<float>(a.feet) - middle_y);
            float fly_h = kHand;
            float fallback_ground = a.ground_y;
            bool has_height = false;
            float best_prev_d = 18.0f;
            for (const ShotHeight& prev : shot_heights_) {
                if (snapshot.frame > prev.tick + 4u || snapshot.frame < prev.tick) continue;
                const float d = std::hypot(cx - prev.x, (cy + prev.hand_y) - prev.z);
                if (d < best_prev_d) {
                    best_prev_d = d;
                    fly_h = std::max(prev.hand_y, min_h);
                    fallback_ground = prev.ground_y;
                    has_height = true;
                }
            }
            if (!has_height) {
                const ActorDraw* shooter = nullptr;
                float best_score = 1e9f;
                for (const ActorDraw& s : *actors) {
                    if (s.energy || !s.model || !s.model->model) continue;
                    const float turn = (s.facing_deg + s.turn_deg) * kDegToRad;
                    const Vec3 sa{std::sin(turn), 0, std::cos(turn)};
                    const ModelTip tip = model_tip(*s.model->model, s.model->scale);
                    const float est_z = cy + tip.y;
                    const Vec3 off{cx - s.x, 0, est_z - s.z};
                    const float on = dot(off, sa);
                    const Vec3 beside = off - sa * on;
                    const float lat = std::sqrt(dot(beside, beside));
                    // Held overhead (Spirit Bomb) or fired ahead within launch range.
                    const bool overhead = std::abs(cx - s.x) < 12.0f && s.seen_y - (cy - static_cast<float>(world.camera_y())) > tip.y + 8.0f;
                    const bool in_front = on >= -6.0f && on <= 56.0f && lat <= 18.0f;
                    if (!overhead && !in_front) continue;
                    const float score = (is_firing_pose(s.model->model_file) ? 0.0f : 24.0f) + std::abs(on) + lat * 2.0f;
                    if (score < best_score) {
                        best_score = score;
                        shooter = &s;
                    }
                }
                if (shooter) {
                    const ModelTip tip = model_tip(*shooter->model->model, shooter->model->scale);
                    const float above_feet = shooter->seen_y - (cy - static_cast<float>(world.camera_y()));
                    if (std::abs(cx - shooter->x) < 12.0f && above_feet > tip.y + 8.0f) {
                        fly_h = above_feet;
                    } else {
                        fly_h = std::max(tip.y, min_h);
                    }
                    fallback_ground = shooter->y;
                    has_height = true;
                }
            }
            if (!has_height) fly_h = std::max(kHand, min_h);
            const float fy_ground = cy + fly_h;
            StandPoint stand = heights_.actor_stand_point(cx, fy_ground);
            const int cell_x = floor_div(static_cast<int>(cx), 8);
            const int cell_y = floor_div(static_cast<int>(fy_ground) - 1, 8);
            if (world.has_walk() && world.walk(cell_x, cell_y) != Walk::Open && stand.y < fallback_ground - 4.0f) {
                stand.y = fallback_ground;
            }
            body.at = {cx, stand.y + fly_h, stand.z};
            body.ground = stand.y;
            hold_ahead(*actors, &body);
            next_shots.push_back({body.at.x, body.at.z, std::max(2.0f, body.at.y - body.ground), body.ground, snapshot.frame});
        } else {
            body.at = {cx, a.y + static_cast<float>(a.feet) - middle_y, a.z};
            body.ground = a.ground_y;
        }
        body.at_edge = a.seen_x < kEdge || a.seen_x > static_cast<float>(kScreenWidth) - kEdge || a.seen_y < kEdge ||
                       a.seen_y - static_cast<float>(a.feet) > static_cast<float>(kScreenHeight) - kEdge;
        bodies.push_back(body);
        if (a.energy->replaces_model()) a.unseen = true;
    }
    shot_heights_ = std::move(next_shots);

    if (!loose_bolts.empty()) {
        // Stitch contiguous stray bolt sprites into one bolt per cluster.
        std::vector<bool> used(loose_bolts.size(), false);
        for (std::size_t i = 0; i < loose_bolts.size(); ++i) {
            if (used[i]) continue;
            used[i] = true;
            Vec3 lo = loose_bolts[i].second, hi = lo;
            bool grew = true;
            while (grew) {
                grew = false;
                for (std::size_t j = 0; j < loose_bolts.size(); ++j) {
                    if (used[j]) continue;
                    const Vec3& p = loose_bolts[j].second;
                    if (p.x >= lo.x - 10.0f && p.x <= hi.x + 10.0f && p.z >= lo.z - 10.0f && p.z <= hi.z + 10.0f) {
                        used[j] = true;
                        lo.x = std::min(lo.x, p.x);
                        lo.z = std::min(lo.z, p.z);
                        hi.x = std::max(hi.x, p.x);
                        hi.z = std::max(hi.z, p.z);
                        grew = true;
                    }
                }
            }
            EnergyShow::Beam fb;
            fb.id = 0xB0170000u + static_cast<std::uint32_t>(i);
            fb.style = loose_bolts[i].first;
            fb.from = lo;
            fb.to = hi;
            if (std::hypot(hi.x - lo.x, hi.z - lo.z) < 2.0f) fb.to = hi + Vec3{0, 0, 8.0f};
            beams.push_back(fb);
        }
    }

    // Match each firing/charging fighter's hand flash colour to the attack he is firing.
    palm_lights_.clear();
    std::size_t flash_slot = 0;
    std::erase_if(hand_glows_, [&](const HandGlow& h) { return snapshot.frame > h.tick + 24u || snapshot.frame < h.tick; });
    for (ActorDraw& a : *actors) {
        if (a.energy || !a.model || !a.model->model || !is_firing_pose(a.model->model_file)) continue;
        const float turn = (a.facing_deg + a.turn_deg) * kDegToRad;
        const Vec3 ahead{std::sin(turn), 0, std::cos(turn)};
        const ModelTip tip = model_tip(*a.model->model, a.model->scale);
        const EnergyStyle* matched = nullptr;
        float nearest_shot = 1e9f;

        for (const EnergyShow::Beam& b : beams) {
            if (!b.style || b.style->shape == Shape::Bolt) continue;
            if (std::hypot(b.from.x - a.x, b.from.z - a.z) < 30.0f) {
                matched = b.style;
                break;
            }
        }
        if (!matched) {
            float best = 1e9f;
            for (const EnergyShow::Body& body : bodies) {
                if (!body.style || !is_flying_shot(body.style->shape)) continue;
                const Vec3 off{body.at.x - a.x, 0, body.at.z - a.z};
                const float on = dot(off, ahead);
                const Vec3 beside = off - ahead * on;
                const float lat = std::sqrt(dot(beside, beside));
                const bool overhead = std::abs(off.x) < 12.0f && std::abs(off.z) < 12.0f && body.at.y > a.y + 16.0f;
                if (!overhead && (on < -6.0f || on > 72.0f || lat > 18.0f)) continue;
                const float score = std::abs(on) + lat * 2.0f;
                if (score < best) {
                    best = score;
                    matched = body.style;
                    nearest_shot = on;
                }
            }
        }
        const std::string stem = stem_of(a.model->model_file);
        if (!matched && assets_) {
            // Dedicated charge poses name their own attack colour even before the shot spawns.
            if (stem.rfind("kame_charge", 0) == 0) matched = assets_->energy("beam_cyan");
            else if (stem.rfind("bigbang_", 0) == 0) matched = assets_->energy("orb_cyan");
            else if (stem.rfind("masenko_charge", 0) == 0) matched = assets_->energy("beam_gold_pink");
            else if (stem.rfind("solar_flare", 0) == 0) matched = assets_->energy("shockwave_white");
        }
        if (matched) {
            auto it = std::find_if(hand_glows_.begin(), hand_glows_.end(), [&](const HandGlow& h) {
                return (a.player && h.player) || std::hypot(h.x - a.x, h.z - a.z) < 18.0f;
            });
            if (it == hand_glows_.end()) hand_glows_.push_back({a.x, a.z, a.player, matched, tip.y, snapshot.frame});
            else *it = {a.x, a.z, a.player, matched, tip.y, snapshot.frame};
        } else {
            for (const HandGlow& h : hand_glows_) {
                if ((a.player && h.player) || std::hypot(h.x - a.x, h.z - a.z) < 18.0f) {
                    matched = h.style;
                    break;
                }
            }
        }
        if (!matched && assets_) matched = assets_->energy("ki_blast");
        a.hand_style = matched;
        // Self-illuminate baked hand-flash voxels in the attack's colour so the shaded side of the
        // model stays bright even after the shot has flown ahead.
        if (matched && tip.has_flash) {
            const Vec3 palm = Vec3{a.x, a.y + tip.y, a.z} + ahead * tip.ahead;
            palm_lights_.push_back({palm, palm, 13.0f, 0.85f, matched->glow});
        }
        // Fighters whose firing pose has bare palms (no baked flash voxels) still get a compact
        // matching flash right at the hand when a shot launches.
        if (matched && !tip.has_flash && nearest_shot < 32.0f && flash_slot < hand_flash_styles_.size() &&
            stem_of(a.model->model_file) == "ki_blast_1") {
            EnergyStyle& fs = hand_flash_styles_[flash_slot++];
            fs = *matched;
            fs.shape = Shape::Spark;
            fs.size = 1.0f;
            fs.light = std::min(matched->light, 22.0f);
            EnergyShow::Body muzzle;
            muzzle.style = &fs;
            muzzle.at = Vec3{a.x, a.y + tip.y, a.z} + ahead * (tip.ahead + 1.0f);
            muzzle.ground = a.ground_y;
            muzzle.radius = 2.8f;
            muzzle.ahead = ahead;
            bodies.push_back(muzzle);
        }
    }

    if (own_eyes) {
        // His hands are before his eyes there (draw_own_body), and what leaves them sinks to where
        // the game has it on its way. Explosions and rings stay on the ground where they happen.
        constexpr float kHands = 5.0f, kClose = 12.0f, kFar = 80.0f;  // px under the eye, and from it
        const auto rise = [&eye](Vec3* p) {
            const float t = std::clamp((kFar - std::hypot(p->x - eye.x, p->z - eye.z)) / (kFar - kClose), 0.0f, 1.0f);
            p->y += (eye.y - kHands - p->y) * t * t * (3.0f - 2.0f * t);
        };
        for (EnergyShow::Beam& b : beams) {
            if (b.style && b.style->shape == Shape::Bolt) continue;
            rise(&b.from);
            rise(&b.to);
        }
        for (EnergyShow::Body& b : bodies) {
            if (b.style && is_flying_shot(b.style->shape)) rise(&b.at);
        }
    }
    energy_.show(snapshot.frame, eye, beams, bodies, changes);
}

void Renderer::light_energy(float origin_x, float origin_z, const Vec3& focus, float daylight, PointLightSet* lights) const {
    // In the sun it shows less than by night.
    const float gain = 1.15f - 0.35f * std::clamp(daylight, 0.0f, 1.0f);
    std::vector<EnergyLight> near;
    for (const EnergyLight& l : energy_.lights()) near.push_back({l.a - Vec3{origin_x, 0, origin_z}, l.b - Vec3{origin_x, 0, origin_z}, l.reach, l.strength * gain, l.colour});
    for (const EnergyLight& l : palm_lights_) near.push_back({l.a - Vec3{origin_x, 0, origin_z}, l.b - Vec3{origin_x, 0, origin_z}, l.reach, l.strength * gain, l.colour});
    // The lamps of the map (PropOverride::glow).
    for (const PropDraw& lamp : prop_draws_) {
        if (lamp.glow.reach <= 0) continue;
        const Vec3 at{lamp.x - origin_x + lamp.glow.east, lamp.y + lamp.glow.up, lamp.z - origin_z + lamp.glow.south};
        near.push_back({at, at, lamp.glow.reach, 1.0f, {lamp.glow.r, lamp.glow.g, lamp.glow.b}});
    }
    const auto away = [&focus](const EnergyLight& l) {
        const Vec3 off = (l.a + l.b) * 0.5f - focus;
        return dot(off, off);
    };
    std::sort(near.begin(), near.end(), [&](const EnergyLight& a, const EnergyLight& b) { return away(a) < away(b); });
    lights->blazes = std::min<int>(static_cast<int>(near.size()), PointLightSet::kBlazes);
    for (int i = 0; i < lights->blazes; ++i) {
        const EnergyLight& l = near[static_cast<std::size_t>(i)];
        const std::array<float, 4> a{l.a.x, l.a.y, l.a.z, l.reach}, b{l.b.x, l.b.y, l.b.z, 0};
        std::copy(a.begin(), a.end(), lights->blaze_a + i * 4);
        std::copy(b.begin(), b.end(), lights->blaze_b + i * 4);
        for (int c = 0; c < 3; ++c) lights->blaze_colour[i * 3 + c] = l.colour[static_cast<std::size_t>(c)] * l.strength;
    }
}

}  // namespace log2v
