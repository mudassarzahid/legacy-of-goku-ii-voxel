// Reads pack.ini and the files it includes into an AssetPack. The syntax: AssetPack.h.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <initializer_list>
#include <map>
#include <sstream>

#include "assets/AssetPack.h"
#include "assets/PackFiles.h"
#include "assets/Signature.h"
#include "core/Hash.h"
#include "core/Path.h"

namespace log2v {
namespace {

std::vector<std::string> split(const std::string& text, char separator) {
    std::vector<std::string> parts;
    std::istringstream in(text);
    for (std::string part; std::getline(in, part, separator);) {
        if (!part.empty()) parts.push_back(part);
    }
    return parts;
}

bool parse_actor_key(const std::string& s, std::uint64_t* key) {
    unsigned cid = 0, anim = 0, dir = 0, frame = 0;
    if (std::sscanf(s.c_str(), "%u:%u:%u:%u", &cid, &anim, &dir, &frame) != 4) return false;
    if (cid == 0 || cid > 0xFFFFu || anim > 0xFFu || dir > 0xFFu || frame > 0xFFu) return false;
    *key = pack_actor_key(static_cast<std::uint16_t>(cid), static_cast<std::uint8_t>(anim),
                          static_cast<std::uint8_t>(dir), static_cast<std::uint8_t>(frame));
    return true;
}

// <signature>@<dx>,<dy>
bool parse_tile_at(const std::string& text, std::uint64_t* signature, int* dx, int* dy) {
    const auto at = text.find('@');
    return at != std::string::npos && parse_signature(text.substr(0, at), signature) &&
           std::sscanf(text.c_str() + at + 1, "%d,%d", dx, dy) == 2;
}

// One entry of a pack file: its kind, its name (a signature or a list) and its key=value fields.
struct Line {
    std::string kind, name;
    std::uint64_t signature = 0;
    std::map<std::string, std::string> fields;
    std::string error;  // what is wrong with it

    bool fail(const std::string& message) {
        error = message;
        return false;
    }
    const std::string* find(const char* key) const {
        const auto it = fields.find(key);
        return it == fields.end() ? nullptr : &it->second;
    }
    bool has(const char* key) const { return fields.count(key) != 0; }
    std::string text(const char* key) const { return has(key) ? *find(key) : std::string(); }

    void read(const char* key, bool* out) const {
        if (has(key)) *out = std::atoi(text(key).c_str()) != 0;
    }
    void read(const char* key, int* out) const {
        if (has(key)) *out = std::atoi(text(key).c_str());
    }
    void read(const char* key, float* out) const {
        if (has(key)) *out = static_cast<float>(std::atof(text(key).c_str()));
    }
    void read_xyz(const char* key, float (&out)[3]) const {
        if (has(key)) std::sscanf(text(key).c_str(), "%f,%f,%f", &out[0], &out[1], &out[2]);
    }
    // All of `out`, separated by commas; true too when the key is not there.
    bool read_all(const char* key, std::initializer_list<int*> out) const {
        if (!has(key)) return true;
        const std::vector<std::string> parts = split(text(key), ',');
        if (parts.size() < out.size()) return false;
        std::size_t i = 0;
        for (int* v : out) {
            if (std::sscanf(parts[i++].c_str(), "%d", v) != 1) return false;
        }
        return true;
    }
    // A list of signatures, appended to `out`.
    bool read_signatures(const std::string& list, const char* what, std::vector<std::uint64_t>* out) {
        for (const std::string& part : split(list, ',')) {
            std::uint64_t signature_of = 0;
            if (!parse_signature(part, &signature_of)) return fail(std::string("bad ") + what + " '" + part + "'");
            out->push_back(signature_of);
        }
        return true;
    }
};

}  // namespace

class PackParser {
public:
    PackParser(AssetPack& pack, std::string* log) : pack_(pack), log_(log) {}

    void read(const std::string& path, int depth) {
        // An include may name a file that is not there yet: it is watched, so the pack reloads once it is.
        if (depth > 0) pack_.watched_.push_back({path, file_mtime(path)});
        std::ifstream in(fs_path(path));
        if (!in) return;
        const std::string dir = dir_of(path);
        std::string text;
        for (int number = 1; std::getline(in, text); ++number) {
            if (const auto hash = text.find('#'); hash != std::string::npos) text.resize(hash);
            path_ = path;
            dir_ = dir;
            number_ = number;
            Line line;
            std::istringstream words(text);
            if (!(words >> line.kind)) continue;
            // The terrain depends on these lines, not on how figures look.
            if (line.kind != "actor" && line.kind != "sprite" && line.kind != "energy" && line.kind != "aura") {
                pack_.terrain_key_ = hash_bytes(text.data(), text.size(), pack_.terrain_key_);
            }
            if (!(words >> line.name)) {
                report(line.kind == "include" ? "include needs a file" : "missing signature");
            } else if (line.kind == "include") {
                if (depth >= 4) report("includes nested too deep");
                else read(line.name.front() == '/' ? line.name : dir + "/" + line.name, depth + 1);
            } else if (!read_fields(words, &line) || !enter(line)) {
                if (!line.error.empty()) report(line.error);
            }
        }
    }

private:
    using Enter = bool (PackParser::*)(Line&);
    struct Kind {
        Enter enter;
        bool by_signature;  // its name is one tile's or sprite's signature
    };

    void report(const std::string& message) {
        if (log_) *log_ += path_ + ":" + std::to_string(number_) + ": " + message + "\n";
    }

    static const std::map<std::string, Kind>& kinds() {
        static const std::map<std::string, Kind> all{
            {"tile", {&PackParser::tile, true}},       {"sprite", {&PackParser::figure, true}},
            {"actor", {&PackParser::figure, false}},   {"energy", {&PackParser::energy, false}},
            {"aura", {&PackParser::energy, false}},    {"prop", {&PackParser::prop, true}},
            {"picture", {&PackParser::picture, true}},
            {"tree", {&PackParser::tree, false}},      {"forest", {&PackParser::forest, false}},
            {"cliff", {&PackParser::cliff, false}},    {"dome", {&PackParser::dome, false}},
            {"relief", {&PackParser::relief, true}},   {"forest_tiles", {&PackParser::forest_tiles, false}},
            {"cliff_tiles", {&PackParser::cliff_tiles, false}}};
        return all;
    }

    bool read_fields(std::istringstream& words, Line* line) {
        const auto kind = kinds().find(line->kind);
        if (kind != kinds().end() && kind->second.by_signature && !parse_signature(line->name, &line->signature)) {
            return line->fail("bad signature '" + line->name + "'");
        }
        const auto field = [&](const std::string& word) {
            const auto eq = word.find('=');
            if (eq == std::string::npos) return false;
            line->fields[word.substr(0, eq)] = word.substr(eq + 1);
            return true;
        };
        // A cliff has no name: its first word is a field already.
        if (line->kind == "cliff" && !field(line->name)) return line->fail("expected key=value, got '" + line->name + "'");
        for (std::string word; words >> word;) {
            if (!field(word)) report("expected key=value, got '" + word + "'");
        }
        return true;
    }

    bool enter(Line& line) {
        const auto kind = kinds().find(line.kind);
        if (kind != kinds().end()) return (this->*kind->second.enter)(line);
        std::string known;
        for (const auto& [name, _] : kinds()) known += name + ", ";
        return line.fail("unknown entry '" + line.kind + "' (" + known + "include)");
    }

    std::string file_of(const std::string& name) const {
        if (fs_path(name).is_absolute()) return name;
        const std::string local = dir_ + "/" + name;
        return dir_ == pack_.dir_ || file_mtime(local) >= 0 ? local : pack_.dir_ + "/" + name;
    }

    bool load_model(const std::string& name, Line& line, std::shared_ptr<const VoxModel>* out) {
        const std::string file = file_of(name);
        auto& model = pack_.models_[file];
        if (!model) {
            auto loaded = std::make_shared<VoxModel>();
            std::string error;
            if (!load_vox(file, loaded.get(), &error)) return line.fail(error);
            // The plan uses the footprints of models as well as the rules.
            std::uint64_t& key = pack_.terrain_key_;
            const std::array dims{loaded->size_x, loaded->size_y, loaded->size_z};
            key = hash_bytes(dims.data(), sizeof dims, key);
            key = hash_bytes(loaded->voxels.data(), loaded->voxels.size() * sizeof(VoxModel::Voxel), key);
            key = hash_bytes(loaded->palette.data(), sizeof loaded->palette, key);
            if (std::ranges::none_of(pack_.watched_, [&](const auto& w) { return w.first == file; })) {
                pack_.watched_.push_back({file, file_mtime(file)});
            }
            model = loaded;
        }
        pack_.terrain_key_ = hash_bytes(file.data(), file.size(), pack_.terrain_key_);
        *out = model;
        return true;
    }

    // One model or more, separated by commas.
    bool load_models(const char* key, Line& line, std::vector<std::shared_ptr<const VoxModel>>* out) {
        if (!line.has(key)) return line.fail(line.kind + " needs " + key + "=");
        for (const std::string& name : split(line.text(key), ',')) {
            if (!load_model(name, line, &out->emplace_back())) return false;
        }
        return !out->empty();
    }

    bool tile(Line& line) {
        if (line.has("lit")) {
            std::uint64_t lit = 0;
            if (!parse_signature(line.text("lit"), &lit)) return line.fail("bad lit signature '" + line.text("lit") + "'");
            pack_.lit_twins_[line.signature] = lit;
            if (!line.has("role")) return true;
        }
        static const std::map<std::string, TileRole> roles{
            {"ground", TileRole::Ground}, {"wall", TileRole::Wall}, {"void", TileRole::Void}, {"auto", TileRole::Auto}};
        const auto role = roles.find(line.text("role"));
        if (role == roles.end()) return line.fail("tile role must be ground, wall, void or auto");
        pack_.tile_roles_[line.signature] = role->second;
        return true;
    }

    // `sprite` and `actor`: the first line naming a picture wins.
    bool figure(Line& line) {
        const bool actor = line.kind == "actor";
        if (actor && !parse_actor_key(line.name, &line.signature)) {
            return line.fail("actor key must be cid:anim:dir:frame, got '" + line.name + "'");
        }
        SpriteOverride entry;
        if (line.has("menu")) entry.menu_file = file_of(line.text("menu"));
        if (line.has("model")) entry.model_file = file_of(line.text("model"));
        else if (line.has("energy")) entry.energy_name = line.text("energy");
        else return line.fail(line.kind + " needs model= or energy=");
        if (line.has("facing")) entry.facing_deg = facing_from(line.text("facing"));
        line.read("scale", &entry.scale);
        line.read_xyz("offset", entry.offset);
        line.read("ground", &entry.ground_height);
        entry.solid = line.text("solid") == "1";
        (actor ? pack_.actors_ : pack_.sprites_).emplace(line.signature, std::move(entry));
        return true;
    }

    bool energy(Line& line) {
        using Shape = EnergyStyle::Shape;
        static const std::map<std::string, Shape> shapes{
            {"beam", Shape::Beam},   {"coil", Shape::Coil}, {"bolt", Shape::Bolt},   {"ball", Shape::Ball},
            {"dart", Shape::Dart},   {"blade", Shape::Blade}, {"star", Shape::Star}, {"burst", Shape::Burst},
            {"ring", Shape::Ring},   {"shock", Shape::Shock}, {"spark", Shape::Spark}};
        const bool aura = line.kind == "aura";
        EnergyStyle style;
        if (aura) style.shape = Shape::Aura;
        const std::map<std::string, EnergyStyle::Colour*> colours{
            {"glow", &style.glow}, {"core", &style.core}, {"coil", &style.coil}, {"smoke", &style.smoke}};
        const std::map<std::string, float*> amounts{{"size", &style.size}, {"light", &style.light}};
        for (const auto& [key, text] : line.fields) {
            bool ok = false;
            if (const auto colour = colours.find(key); colour != colours.end()) {
                EnergyStyle::Colour& c = *colour->second;
                ok = std::sscanf(text.c_str(), "%f,%f,%f", &c[0], &c[1], &c[2]) == 3;
                for (float& v : c) v /= 255.0f;
            } else if (const auto amount = amounts.find(key); amount != amounts.end()) {
                ok = (*amount->second = std::strtof(text.c_str(), nullptr)) > 0.0f;
            } else if (const auto shape = shapes.find(text); key == "shape" && !aura && shape != shapes.end()) {
                style.shape = shape->second;
                ok = true;
            }
            if (!ok) return line.fail(line.kind + " needs shape=, colours r,g,b, size and light above 0");
        }
        pack_.energies_[line.name] = style;
        return true;
    }

    bool picture(Line& line) {
        PropOverride entry;
        entry.anchor = line.signature;
        if (!line.has("model")) return line.fail("picture needs model=");
        if (!prop_match(line, &entry) || !prop_model(line, &entry) || !prop_place(line, &entry)) return false;
        pack_.pictures_.push_back(std::move(entry));
        return true;
    }

    bool prop(Line& line) {
        PropOverride entry;
        entry.anchor = line.signature;
        if (!prop_match(line, &entry) || !prop_model(line, &entry) || !prop_place(line, &entry) || !prop_clear(line, &entry) ||
            !prop_screens(line, &entry)) {
            return false;
        }
        const std::size_t index = pack_.props_.size();
        pack_.prop_rules_[entry.anchor].push_back(index);
        for (const auto signature : entry.extra_anchors) pack_.prop_rules_[signature].push_back(index);
        pack_.props_.push_back(std::move(entry));
        return true;
    }

    // Which tiles make it a match.
    bool prop_match(Line& line, PropOverride* entry) {
        if (line.has("fragment")) {
            using Fragment = PropOverride::Fragment;
            static const std::map<std::string, Fragment> edges{
                {"north", Fragment::North}, {"south", Fragment::South}, {"west", Fragment::West}, {"east", Fragment::East}};
            const auto edge = edges.find(line.text("fragment"));
            if (edge == edges.end() || !line.has("confirm")) {
                return line.fail("prop fragment needs north, south, west or east and a confirm tile");
            }
            entry->fragment = edge->second;
        } else if (!line.has("model")) {
            return line.fail("prop needs model=");
        }
        if (line.has("confirm") && !parse_tile_at(line.text("confirm"), &entry->confirm, &entry->confirm_dx, &entry->confirm_dy)) {
            return line.fail("prop confirm must be <signature>@<dx>,<dy>");
        }
        for (const std::string& part : split(line.text("alt"), ',')) {
            std::uint64_t signature = 0;
            if (parse_signature(part, &signature)) entry->extra_anchors.push_back(signature);
        }
        line.read("light", &entry->match_light);
        line.read("under", &entry->under);
        line.read("blocked", &entry->require_blocked);
        line.read("open_back", &entry->open_back);
        line.read("exclusive", &entry->exclusive);
        entry->exclusive_anchor = std::atoi(line.text("exclusive").c_str()) == 2;
        return true;
    }

    // What it looks like.
    bool prop_model(Line& line, PropOverride* entry) {
        if (line.has("model") && !load_model(line.text("model"), line, &entry->model)) return false;
        if (line.has("frames") && !load_models("frames", line, &entry->anim_frames)) return false;
        line.read("ticks", &entry->anim_ticks);
        entry->anim_ticks = std::max(1, entry->anim_ticks);
        line.read("shadow", &entry->shaded);
        line.read("roof", &entry->roof);
        for (const std::string& part : split(line.text("windows"), ',')) {  // palette indices, a-b for several
            int first = 0, last = 0;
            if (std::sscanf(part.c_str(), "%d-%d", &first, &last) != 2) last = first;
            for (int i = std::clamp(first, 1, 255); i <= std::clamp(last, 1, 255); ++i) {
                entry->window_colors.set(static_cast<std::size_t>(i));
                entry->has_windows = true;
            }
        }
        if (line.has("glow")) {
            PropOverride::Glow& glow = entry->glow;
            const int read = std::sscanf(line.text("glow").c_str(), "%f,%f,%f,%f,%f,%f,%f", &glow.r, &glow.g, &glow.b, &glow.reach,
                                         &glow.up, &glow.east, &glow.south);
            if ((read != 5 && read != 7) || glow.reach <= 0) {
                return line.fail("prop glow needs r,g,b,reach,up[,east,south] with a positive reach");
            }
        }
        if (line.has("jet") && (std::sscanf(line.text("jet").c_str(), "%d,%d,%f,%f", &entry->jet_dx, &entry->jet_dy, &entry->jet_height,
                                            &entry->jet_reach) != 4 ||
                                !(entry->jet_height > 0 && entry->jet_reach > 0))) {
            return line.fail("prop jet needs dx,dy,height,reach with positive height and reach");
        }
        return true;
    }

    // Where it stands, and on what.
    bool prop_place(Line& line, PropOverride* entry) {
        if (line.has("facing")) entry->facing_deg = facing_from(line.text("facing"));
        line.read("scale", &entry->scale);
        line.read_xyz("origin", entry->origin);
        entry->has_light_z = line.has("light_z");
        line.read("light_z", &entry->light_z);
        line.read("on_top", &entry->on_top);
        line.read("ground", &entry->ground_height);
        entry->solid = line.text("solid") == "1";
        if (!line.read_all("foot", {&entry->foot_dx, &entry->foot_dy})) entry->foot_dx = entry->foot_dy = 0;
        auto& light = entry->light_clear;
        if (line.has("clear_light") && (!line.read_all("clear_light", {&light.x0, &light.y0, &light.x1, &light.y1}) ||
                                        light.x0 > light.x1 || light.y0 > light.y1)) {
            return line.fail("prop clear_light needs x0,y0,x1,y1");
        }
        auto& base = entry->foundation;
        if (!line.read_all("foundation", {&base.x0, &base.y0, &base.x1, &base.y1}) || base.x0 > base.x1 || base.y0 > base.y1) {
            if (line.has("foundation")) return line.fail("prop foundation must be x0,y0,x1,y1");
        }
        entry->has_foundation = line.has("foundation");
        if (!line.read_all("span", {&entry->span_x0, &entry->span_y0, &entry->span_x1, &entry->span_y1})) {
            return line.fail("prop span must be x0,y0,x1,y1");
        }
        entry->has_span = line.has("span");
        return true;
    }

    // Which of the drawn object, and of what surrounds it, gives way.
    bool prop_clear(Line& line, PropOverride* entry) {
        for (const std::string& part : split(line.text("clear"), ';')) {
            PropOverride::ClearBox box;
            if (std::sscanf(part.c_str(), "%d,%d,%d,%d", &box.x0, &box.y0, &box.x1, &box.y1) != 4) {
                entry->clears.clear();
                break;
            }
            const bool first = entry->clears.empty();
            entry->clear_x0 = first ? box.x0 : std::min(entry->clear_x0, box.x0);
            entry->clear_y0 = first ? box.y0 : std::min(entry->clear_y0, box.y0);
            entry->clear_x1 = first ? box.x1 : std::max(entry->clear_x1, box.x1);
            entry->clear_y1 = first ? box.y1 : std::max(entry->clear_y1, box.y1);
            entry->clears.push_back(box);
        }
        if (entry->clears.empty()) return line.fail("prop needs clear=x0,y0,x1,y1[;...]");
        line.read("clear_floor", &entry->clear_floor);
        if (line.text("clear_floor") == "all") entry->clear_floor = entry->clear_floor_all = true;
        if (!line.read_all("clear_wall", {&entry->clear_wall_x0, &entry->clear_wall_y0, &entry->clear_wall_x1, &entry->clear_wall_y1})) {
            return line.fail("prop clear_wall must be x0,y0,x1,y1");
        }
        entry->has_clear_wall = line.has("clear_wall");
        if (!line.read_all("plain_cliffs", {&entry->plain_x0, &entry->plain_y0, &entry->plain_x1, &entry->plain_y1})) {
            return line.fail("prop plain_cliffs must be x0,y0,x1,y1");
        }
        entry->has_plain_cliffs = line.has("plain_cliffs");
        auto& paved = entry->paving;
        if (line.has("paving") && (!line.read_all("paving", {&paved.x0, &paved.y0, &paved.x1, &paved.y1, &entry->sample_x, &entry->sample_y}) ||
                                   paved.x0 > paved.x1 || paved.y0 > paved.y1)) {
            return line.fail("prop paving needs x0,y0,x1,y1,sample_x,sample_y");
        }
        using Backdrop = PropOverride::Backdrop;
        static const std::map<std::string, Backdrop> backdrops{
            {"room", Backdrop::Room}, {"clouds", Backdrop::Clouds}, {"ground", Backdrop::Ground}};
        if (const auto it = backdrops.find(line.text("backdrop")); it != backdrops.end()) entry->backdrop = it->second;
        entry->replace_surface = line.text("replace_surface") == "1";
        line.read("drop_blocked", &entry->drop_blocked);
        if (line.has("verge")) {  // <x>,<z>, a - for none
            const std::string lines = line.text("verge");
            const auto comma = lines.find(',');
            if (comma == std::string::npos) return line.fail("verge needs x,z");
            if (lines[0] != '-') entry->verge_x = std::atoi(lines.c_str());
            if (lines[comma + 1] != '-') entry->verge_z = std::atoi(lines.c_str() + comma + 1);
        }
        return true;
    }

    // Pictures of the map itself that move on the model.
    bool prop_screens(Line& line, PropOverride* entry) {
        const auto framed = [](const PropOverride::Screen& s) { return s.x0 < s.x1 && s.y0 < s.y1; };
        const std::string screens = line.text("screen");
        bool valid = !line.has("screen") || (!screens.empty() && screens.back() != ';');
        for (const std::string& part : split(screens, ';')) {
            auto& s = entry->screens.emplace_back();
            char extra = 0;
            valid = valid && std::sscanf(part.c_str(), "%d,%d,%d,%d,%f,%f,%f%c", &s.x0, &s.y0, &s.x1, &s.y1, &s.x, &s.y, &s.z, &extra) == 7 && framed(s);
        }
        if (!valid) return line.fail("prop screen needs x0,y0,x1,y1,x,y,z[;...]");
        if (!line.has("overlay")) return true;
        PropOverride::Screen s;
        char digits[8] = "";
        const int read = std::sscanf(line.text("overlay").c_str(), "%4[0-3],%d,%d,%d,%d,%f,%f,%f", digits, &s.x0, &s.y0, &s.x1, &s.y1,
                                     &s.x, &s.y, &s.z);
        for (const char* bg = digits; *bg; ++bg) s.layers |= 1 << (*bg - '0');
        if (!entry->screens.empty() || read != 8 || !framed(s)) {
            return line.fail("prop overlay needs its layers (a digit each),x0,y0,x1,y1,x,y,z and excludes screen");
        }
        entry->screens.push_back(s);
        return true;
    }

    // What trees and forests have in common.
    template <typename Entry>
    bool read_woods(Line& line, Entry* entry) {
        if (!load_models("model", line, &entry->models)) return false;
        line.read("scale", &entry->scale);
        line.read_xyz("origin", entry->origin);
        int variants = entry->rotate_variants ? 4 : 1;
        line.read("rotate", &variants);
        entry->rotate_variants = variants > 1;
        line.read("clear_radius", &entry->clear_radius);
        return line.read_signatures(line.text("clear_ground"), "clear_ground signature", &entry->clear_ground);
    }

    bool tree(Line& line) {
        TreeOverride entry;
        if (!line.read_signatures(line.name, "signature", &entry.match) || entry.match.empty() || !read_woods(line, &entry)) return false;
        line.read_all("min_size", {&entry.min_w, &entry.min_h});
        line.read("min_cells", &entry.min_cells);
        pack_.trees_.push_back(std::move(entry));
        return true;
    }

    bool forest(Line& line) {
        ForestOverride entry;
        auto& [x0, y0, x1, y1] = entry.crown;
        x0 = y0 = x1 = y1 = 0;
        for (const std::string& part : split(line.name, ';')) {
            ForestOverride::Anchor a;
            if (!parse_tile_at(part, &a.sig, &a.dx, &a.dy)) return line.fail("forest anchor must be <signature>@<dx>,<dy>");
            entry.anchors.push_back(a);
            x0 = std::min(x0, a.dx);
            y0 = std::min(y0, a.dy);
            x1 = std::max(x1, a.dx);
            y1 = std::max(y1, a.dy);
        }
        if (entry.anchors.empty() || !read_woods(line, &entry)) return false;
        line.read("foot_dy", &entry.foot_dy);
        line.read("foot_walk", &entry.foot_walk);
        line.read("min_votes", &entry.min_votes);
        if (line.has("foot_walk")) entry.foot_walk = std::max(0, entry.foot_walk);
        if (line.has("min_votes")) entry.min_votes = std::max(1, entry.min_votes);
        if (!line.read_all("crown", {&x0, &y0, &x1, &y1})) return line.fail("forest crown must be <x0>,<y0>,<x1>,<y1>");
        if (!line.read_signatures(line.text("tiles"), "forest tiles signature", &entry.tiles)) return false;
        pack_.forests_.push_back(std::move(entry));
        return true;
    }

    bool forest_tiles(Line& line) {
        if (pack_.forests_.empty()) return line.fail("forest_tiles must follow a forest entry");
        return line.read_signatures(line.name, "forest_tiles signature", &pack_.forests_.back().tiles);
    }

    bool cliff(Line& line) {
        CliffOverride entry;
        if (!load_models("wall", line, &entry.walls)) return false;
        if (line.has("cap_grass") && !load_model(line.text("cap_grass"), line, &entry.cap_grass)) return false;
        if (line.has("cap_sand") && !load_model(line.text("cap_sand"), line, &entry.cap_sand)) return false;
        if (line.has("cap_cave") && !load_model(line.text("cap_cave"), line, &entry.cap_cave)) return false;
        entry.cave = line.has("cap_cave");
        line.read("cave", &entry.cave);
        if (!line.read_signatures(line.text("tiles"), "cliff tiles signature", &entry.tiles)) return false;
        pack_.cliffs_.push_back(std::move(entry));
        return true;
    }

    bool cliff_tiles(Line& line) {
        if (pack_.cliffs_.empty()) return line.fail("cliff_tiles must follow a cliff entry");
        return line.read_signatures(line.name, "cliff_tiles signature", &pack_.cliffs_.back().tiles);
    }

    bool relief(Line& line) {
        using Kind = ReliefBox::Kind;
        struct Letter {
            Kind kind;
            bool has_foot;
        };
        static const std::map<char, Letter> letters{{'f', {Kind::Floor, false}}, {'c', {Kind::Coping, false}}, {'x', {Kind::Gone, false}}, {'d', {Kind::Deck, false}},
                                                    {'w', {Kind::Wall, true}},   {'l', {Kind::Lintel, true}},  {'s', {Kind::Stairs, true}}};
        ReliefOverride entry;
        entry.anchor = line.signature;
        if (line.has("confirm") && !parse_tile_at(line.text("confirm"), &entry.confirm, &entry.confirm_dx, &entry.confirm_dy)) {
            return line.fail("relief confirm needs signature@dx,dy");
        }
        bool ok = true;
        for (const std::string& part : split(line.text("cells"), ';')) {
            ReliefBox b;
            char how = 0;
            const int read = std::sscanf(part.c_str(), "%d,%d,%d,%d:%c%d/%d", &b.x0, &b.y0, &b.x1, &b.y1, &how, &b.top, &b.foot);
            const auto letter = letters.find(how);
            ok = ok && letter != letters.end() && b.x1 >= b.x0 && b.y1 >= b.y0 &&
                 (letter->second.has_foot ? read == 7 && b.top > b.foot : read == 6);
            if (ok) b.kind = letter->second.kind;
            entry.boxes.push_back(b);
        }
        if (!ok || entry.boxes.empty()) {
            return line.fail("relief needs cells=x0,y0,x1,y1:f<level>|w<top>/<foot>|l<top>/<foot>|s<top>/<foot>|c<level>|d<level>|x<level>[;...]");
        }
        pack_.reliefs_.push_back(std::move(entry));
        return true;
    }

    bool dome(Line& line) {
        DomeOverride entry;
        if (!line.read_signatures(line.name, "dome signature", &entry.wall_tiles) || entry.wall_tiles.empty()) return false;
        const auto colour = [&](const char* key, std::uint8_t (&out)[3]) {
            int rgb[3];
            if (!line.has(key) || !line.read_all(key, {&rgb[0], &rgb[1], &rgb[2]})) return;
            for (int i = 0; i < 3; ++i) out[i] = static_cast<std::uint8_t>(std::clamp(rgb[i], 0, 255));
        };
        colour("wall_rgb", entry.wall_rgb);
        colour("rim_rgb", entry.rim_rgb);
        pack_.domes_.push_back(std::move(entry));
        return true;
    }

    AssetPack& pack_;
    std::string* log_;
    std::string path_, dir_;  // of the file being read
    int number_ = 0;          // and the line in it
};

void AssetPack::parse(const std::string& path, std::string* log) { PackParser(*this, log).read(path, 0); }

}  // namespace log2v
