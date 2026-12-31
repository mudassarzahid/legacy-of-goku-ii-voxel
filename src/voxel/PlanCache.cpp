// Cache the expensive solve of a whole stitched sheet. Placement, changes
// made by the guest and the current camera window stay outside this cache.
#include "voxel/PlanLand.h"

#include <array>
#include <cmath>
#include <cstring>
#include <utility>

#include "core/BuildCache.h"
#include "core/Hash.h"

namespace log2v {
namespace {

// Keep the sheet fingerprint and the source map record in the same order.
void channels(auto& map, const auto& add) {
    add(map.cells);
    for (auto* field : {&map.behind, &map.blast, &map.fall, &map.wet, &map.over_pool,
                        &map.rim, &map.wood, &map.model, &map.sunk, &map.basin, &map.dark, &map.lit,
                        &map.specks, &map.paved, &map.hidden, &map.mouth, &map.air, &map.of_map}) {
        add(*field);
    }
    add(map.below);
    add(map.drawn);
    add(map.known);
}

// Hash the decoder input after reading the cartridge and applying the pack.
// Unrelated model edits do not invalidate a sheet. The solved heights of
// older neighbours are inputs too, including after a sheet joins two lands.
std::uint64_t sheet_key(const PlanMap& map) {
    std::uint64_t key = 0x504C414E00000007ull;
    const auto add = [&](const auto& data) {
        key = hash_bytes(data.data(), data.size() * sizeof(data[0]), key);
    };
    add(std::array{map.w, map.h});
    channels(map, add);
    return key;
}

// No native bool representation or uninitialized padding on disk.
struct Cell {
    float height, terrace, under;
    std::int16_t lend_x, lend_y;
    std::int8_t level, deck, from_x, from_y;
    std::uint8_t kind, sheer;
    std::uint16_t flags;

    explicit Cell(const PlanCell& c)
        : height(c.height), terrace(c.terrace), under(c.under), lend_x(c.lend_x), lend_y(c.lend_y),
          level(c.level), deck(c.deck), from_x(c.from_x), from_y(c.from_y),
          kind(static_cast<std::uint8_t>(c.kind)), sheer(c.sheer),
          flags(c.ramp | c.sunken << 1 | c.object << 2 | c.crest << 3 | c.borrowed << 4 |
                c.brow << 5 | c.painted << 6 | c.vault << 7) {}

    bool unpack(PlanCell& c) const {
        if (kind > static_cast<unsigned>(PlanCell::Kind::Rock) || !std::isfinite(height) ||
            !std::isfinite(terrace) || !std::isfinite(under)) return false;
        c.kind = static_cast<PlanCell::Kind>(kind);
        c.height = height;
        c.terrace = terrace;
        c.under = under;
        c.lend_x = lend_x;
        c.lend_y = lend_y;
        c.level = level;
        c.deck = deck;
        c.from_x = from_x;
        c.from_y = from_y;
        c.sheer = sheer;
        c.ramp = flags & 1;
        c.sunken = flags & 2;
        c.object = flags & 4;
        c.crest = flags & 8;
        c.borrowed = flags & 16;
        c.brow = flags & 32;
        c.painted = flags & 64;
        c.vault = flags & 128;
        return true;
    }
};
static_assert(sizeof(Cell) == 24 && sizeof(PlanMap::Below) == 4);

}  // namespace

// Each channel is either absent or one value per cell. Check the size
// against the area supplied by the index before allocating any channels.
bool read_plan_map(const BuildCache& cache, std::uint64_t key, int w, int h, PlanMap* map) {
    const auto n = static_cast<std::size_t>(w) * h;
    std::vector<std::byte> bytes;
    if (!cache.read(key, (n + 1) * 32, &bytes)) return false;
    PlanMap data;
    data.resize(w, h);
    std::size_t offset = 0;
    bool valid = true;
    channels(data, [&](auto& field) {
        if (!valid || offset == bytes.size()) {
            valid = false;
            return;
        }
        const auto present = bytes[offset++];
        if (present == std::byte{0}) {
            valid = field.empty();
            return;
        }
        const auto size = n * sizeof(field[0]);
        if (present != std::byte{1} || size > bytes.size() - offset) {
            valid = false;
            return;
        }
        field.resize(n);
        std::memcpy(field.data(), bytes.data() + offset, size);
        offset += size;
    });
    if (!valid || offset != bytes.size() || data.cells.size() != n) return false;
    *map = std::move(data);
    return true;
}

void write_plan_map(const BuildCache& cache, std::uint64_t key, const PlanMap& map) {
    std::vector<std::byte> bytes;
    bytes.reserve((map.cells.size() + 1) * 32);
    channels(map, [&](const auto& field) {
        bytes.push_back(field.empty() ? std::byte{0} : std::byte{1});
        if (field.empty()) return;
        const auto size = field.size() * sizeof(field[0]);
        const auto offset = bytes.size();
        bytes.resize(offset + size);
        std::memcpy(bytes.data() + offset, field.data(), size);
    });
    cache.write(key, std::move(bytes));
}

TerrainPlan solve_sheet(const PlanMap& map, const BuildCache& cache) {
    if (!cache.enabled()) return decode_terrain_plan(map);
    const auto key = sheet_key(map);
    const auto size = sizeof(int) + map.cells.size() * sizeof(Cell);
    std::vector<std::byte> bytes;
    if (cache.read(key, size, &bytes) && bytes.size() == size) {
        TerrainPlan plan;
        plan.w = map.w;
        plan.h = map.h;
        std::memcpy(&plan.zero, bytes.data(), sizeof(int));
        plan.cells.resize(map.cells.size());
        bool valid = true;
        for (std::size_t i = 0; i < plan.cells.size() && valid; ++i) {
            Cell cell{PlanCell{}};
            std::memcpy(&cell, bytes.data() + sizeof(int) + i * sizeof(Cell), sizeof(Cell));
            valid = cell.unpack(plan.cells[i]);
        }
        if (valid) return plan;
    }
    TerrainPlan plan = decode_terrain_plan(map);
    bytes.resize(size);
    std::memcpy(bytes.data(), &plan.zero, sizeof(int));
    for (std::size_t i = 0; i < plan.cells.size(); ++i) {
        const Cell cell(plan.cells[i]);
        std::memcpy(bytes.data() + sizeof(int) + i * sizeof(Cell), &cell, sizeof(Cell));
    }
    cache.write(key, std::move(bytes));
    return plan;
}

}  // namespace log2v
