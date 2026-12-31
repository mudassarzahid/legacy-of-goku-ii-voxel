#include "assets/AssetPack.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <map>
#include <sstream>

#include "assets/PackFiles.h"

namespace log2v {
bool AssetPack::load(const std::string& dir, std::string* log) {
    dir_ = dir;
    const std::string path = dir + "/pack.ini";
    mtime_ = file_mtime(path);
    watched_.clear();
    lazy_models_.clear();
    tile_roles_.clear();
    lit_twins_.clear();
    sprites_.clear();
    energies_.clear();
    actors_.clear();
    props_.clear();
    pictures_.clear();
    prop_rules_.clear();
    trees_.clear();
    forests_.clear();
    cliffs_.clear();
    domes_.clear();
    reliefs_.clear();
    models_.clear();
    ++revision_;
    terrain_key_ = 0x5041434b00000001ull;
    parse(path, log);
    for (ForestOverride& f : forests_) {
        for (const auto& a : f.anchors) f.tiles.push_back(a.sig);
        std::sort(f.tiles.begin(), f.tiles.end());
        f.tiles.erase(std::unique(f.tiles.begin(), f.tiles.end()), f.tiles.end());
    }
    for (CliffOverride& c : cliffs_) {
        std::sort(c.tiles.begin(), c.tiles.end());
        c.tiles.erase(std::unique(c.tiles.begin(), c.tiles.end()), c.tiles.end());
    }
    for (DomeOverride& d : domes_) {
        std::sort(d.wall_tiles.begin(), d.wall_tiles.end());
        d.wall_tiles.erase(std::unique(d.wall_tiles.begin(), d.wall_tiles.end()), d.wall_tiles.end());
    }
    // Release the temporary dedup map; loaded entries own the eager models.
    models_.clear();
    return true;
}

const SpriteOverride* AssetPack::ensure_sprite_loaded(SpriteOverride* entry) const {
    if (!entry) return nullptr;
    if (entry->model) return entry;
    if (!entry->energy_name.empty()) {
        if (!entry->energy) entry->energy = energy(entry->energy_name);
        return entry->energy ? entry : nullptr;
    }
    if (entry->model_file.empty()) return nullptr;  // its model did not load
    entry->energy = energy_of(entry->model_file);
    if (const auto it = lazy_models_.find(entry->model_file); it != lazy_models_.end()) {
        entry->model = it->second;
        return entry;
    }
    auto loaded = std::make_shared<VoxModel>();
    std::string error;
    if (!load_vox(entry->model_file, loaded.get(), &error)) {
        std::fprintf(stderr, "[assets] %s\n", error.c_str());
        entry->model_file.clear();
        return nullptr;
    }
    entry->model = lend_model(entry->model_file, std::move(loaded));
    return entry;
}

std::shared_ptr<const VoxModel> AssetPack::lend_model(const std::string& file, std::shared_ptr<const VoxModel> model) const {
    const auto [it, fresh] = lazy_models_.try_emplace(file, std::move(model));
    if (fresh && !models_.contains(file)) watched_.push_back({file, file_mtime(file)});
    return it->second;
}

std::shared_ptr<const VoxModel> AssetPack::model(const std::string& file) const {
    if (std::shared_ptr<const VoxModel> known = lent_model(file)) return known;
    auto loaded = std::make_shared<VoxModel>();
    std::string error;
    return load_vox(file, loaded.get(), &error) ? lend_model(file, std::move(loaded)) : nullptr;
}

std::vector<ActorFrame> AssetPack::actor_frames(std::uint16_t char_id) const {
    std::vector<ActorFrame> frames;
    for (const auto& [key, entry] : actors_) {
        if (key >> 24 != char_id || entry.model_file.empty()) continue;
        frames.push_back({static_cast<std::uint8_t>(key >> 16), static_cast<std::uint8_t>(key >> 8), static_cast<std::uint8_t>(key),
                          entry.model_file, entry.model, entry.scale, entry.facing_deg});
    }
    return frames;
}

const SpriteOverride* AssetPack::sprite(std::uint64_t signature) const {
    const auto it = sprites_.find(signature);
    return it == sprites_.end() ? nullptr : ensure_sprite_loaded(&it->second);
}

const SpriteOverride* AssetPack::actor(std::uint16_t char_id, std::uint8_t anim_idx,
                                       std::uint8_t dir, std::uint8_t frame_idx) const {
    if (char_id == 0) return nullptr;
    const auto it = actors_.find(pack_actor_key(char_id, anim_idx, dir, frame_idx));
    return it == actors_.end() ? nullptr : ensure_sprite_loaded(&it->second);
}

const EnergyStyle* AssetPack::energy(const std::string& name) const {
    const auto it = energies_.find(name);
    return it == energies_.end() ? nullptr : &it->second;
}

const EnergyStyle* AssetPack::energy_of(const std::string& model_file) const {
    const std::size_t file = model_file.rfind('/');
    if (file == std::string::npos || file == 0) return nullptr;
    const std::size_t folder = model_file.rfind('/', file - 1);
    const std::string name = model_file.substr(folder == std::string::npos ? 0 : folder + 1, file - folder - 1);
    // A hero's folder is his name and his clothes; he glows while he changes.
    const bool changes = model_file.compare(file + 1, 10, "transform_") == 0;
    if (changes) {
        const auto it = energies_.find(name.substr(0, name.find('_')));
        return it == energies_.end() || it->second.shape != EnergyStyle::Shape::Aura ? nullptr : &it->second;
    }
    const std::size_t dot = model_file.rfind('.');
    const std::size_t end = (dot == std::string::npos || dot <= file) ? model_file.size() : dot;
    const std::size_t us = model_file.find('_', file + 1);
    const std::string stem = model_file.substr(file + 1, end - file - 1);
    auto it = energies_.find(name + "/" + stem);
    if (it == energies_.end() && us != std::string::npos && us < end) {
        it = energies_.find(name + "/" + model_file.substr(file + 1, us - file - 1));
    }
    if (it == energies_.end()) it = energies_.find(name);
    return it == energies_.end() || it->second.shape == EnergyStyle::Shape::Aura ? nullptr : &it->second;
}

bool AssetPack::reload_if_changed(std::string* log) {
    if (dir_.empty()) return false;
    // Thousands of files once a few characters are loaded: a few at a time, all within seconds.
    constexpr std::size_t kAtOnce = 24;
    bool changed = file_mtime(dir_ + "/pack.ini") != mtime_;
    for (std::size_t i = 0; i < std::min(kAtOnce, watched_.size()) && !changed; ++i) {
        next_watched_ = (next_watched_ + 1) % watched_.size();
        const auto& [file, mtime] = watched_[next_watched_];
        changed = file_mtime(file) != mtime;
    }
    if (!changed) return false;
    return load(dir_, log);
}

}  // namespace log2v
