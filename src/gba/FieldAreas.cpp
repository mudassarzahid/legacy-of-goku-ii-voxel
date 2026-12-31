#include "gba/FieldAreas.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <unordered_set>

namespace log2v {
namespace {

constexpr std::uint32_t kRomBase = 0x08000000u;
constexpr std::uint32_t kAreaEntryStride = 0x38u;
constexpr std::uint32_t kTileBankBytes = 0x4000u;

bool is_rom_ptr(std::uint32_t addr, std::size_t rom_size) {
    return addr >= kRomBase && (addr & 3u) == 0 && (addr - kRomBase) + 4u <= rom_size;
}

std::uint32_t read32(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t addr) {
    if (!is_rom_ptr(addr, rom_size)) return 0;
    const std::size_t o = addr - kRomBase;
    return static_cast<std::uint32_t>(rom[o]) | (static_cast<std::uint32_t>(rom[o + 1]) << 8) |
           (static_cast<std::uint32_t>(rom[o + 2]) << 16) |
           (static_cast<std::uint32_t>(rom[o + 3]) << 24);
}

std::uint16_t read16(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t addr) {
    if (addr < kRomBase || (addr - kRomBase) + 2u > rom_size) return 0;
    const std::size_t o = addr - kRomBase;
    return static_cast<std::uint16_t>(rom[o] | (rom[o + 1] << 8));
}

bool looks_like_fmap(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t fm) {
    if (!is_rom_ptr(fm, rom_size) || (fm - kRomBase) + 0x50u > rom_size) return false;
    const std::uint32_t p34 = read32(rom, rom_size, fm + 0x34u);
    const std::uint32_t p38 = read32(rom, rom_size, fm + 0x38u);
    const std::uint32_t p48 = read32(rom, rom_size, fm + 0x48u);
    const std::uint32_t p4c = read32(rom, rom_size, fm + 0x4Cu);
    if (!is_rom_ptr(p34, rom_size) || !is_rom_ptr(p38, rom_size) ||
        !is_rom_ptr(p48, rom_size) || !is_rom_ptr(p4c, rom_size)) {
        return false;
    }
    if (read32(rom, rom_size, p34) > 2u || read32(rom, rom_size, p34 + 4u) != kWalkBytes) return false;
    if (read32(rom, rom_size, p38) > 2u || read32(rom, rom_size, p38 + 4u) != kWalkBytes) return false;
    const std::uint32_t k48 = read32(rom, rom_size, p48);
    const std::uint32_t s48 = read32(rom, rom_size, p48 + 4u);
    if (k48 > 2u || s48 == 0u || (s48 & 1u) != 0u || s48 > 2048u) return false;
    const std::uint32_t b0 = read32(rom, rom_size, p4c);
    if (!is_rom_ptr(b0, rom_size) || read32(rom, rom_size, b0) > 2u ||
        read32(rom, rom_size, b0 + 4u) != kTileBankBytes) {
        return false;
    }
    // BG0..BG3 priorities at +0x04 must each be 0..3.
    const std::size_t fo = fm - kRomBase;
    for (int bg = 0; bg < 4; ++bg) {
        if (rom[fo + 4u + static_cast<std::size_t>(bg)] > 3u) return false;
    }
    return true;
}

std::uint32_t region_sub_key(int region, int sub) {
    return (static_cast<std::uint32_t>(region & 0xFF) << 8) | static_cast<std::uint32_t>(sub & 0xFF);
}

bool exit_on_edge(const AreaExit& e, int mw, int mh) {
    switch (e.dir) {
        case 0: return e.y1 >= mh - 24;  // South
        case 1: return e.y0 <= 24;       // North
        case 2: return e.x0 <= 24;       // West
        case 3: return e.x1 >= mw - 24;  // East
        default: return false;
    }
}

int round8(int px) {
    return static_cast<int>(std::lround(static_cast<double>(px) / 8.0)) * 8;
}

// True when `ex` and its facing return exit `rex` span the same length and
// land at the start of `rex`, keeping the walker's offset along the seam
// (for example, ALFE 6/1 west and 4/6 east, 177 px each).
bool slides(const AreaExit& ex, const AreaExit& rex) {
    return ex.handler == rex.handler &&
           (ex.dir >= 2 ? ((ex.y1 - ex.y0) == (rex.y1 - rex.y0) && ex.dest_y == rex.y0)
                        : ((ex.x1 - ex.x0) == (rex.x1 - rex.x0) && ex.dest_x == rex.x0));
}

AreaSpec parse_area(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t fm,
                    int region, int sub, int variant) {
    AreaSpec a;
    a.fmap_addr = fm;
    a.region = region;
    a.sub = sub;
    a.variant = variant;
    const std::uint32_t w00 = read32(rom, rom_size, fm);
    a.bldcnt = static_cast<std::uint16_t>(w00 & 0xFFFFu);
    a.blend_eva = static_cast<std::uint8_t>((w00 >> 16) & 0x1Fu);
    a.blend_evb = static_cast<std::uint8_t>((w00 >> 24) & 0x1Fu);
    const std::uint32_t w08 = read32(rom, rom_size, fm + 0x08u);
    a.map_w = static_cast<int>(((w08 & 0xFFFFu) + 240u) & ~7u);
    a.map_h = static_cast<int>(((w08 >> 16) + 160u) & ~7u);
    a.anim_count = read32(rom, rom_size, fm + 0x0Cu);
    a.anim_table_rom = read32(rom, rom_size, fm + 0x10u);
    a.walk_rom = read32(rom, rom_size, fm + 0x34u);
    a.blast_rom = read32(rom, rom_size, fm + 0x38u);
    a.tileset_rom = read32(rom, rom_size, fm + 0x48u);
    a.tilebanks_rom = read32(rom, rom_size, fm + 0x4Cu);

    const bool alpha_mode = ((a.bldcnt >> 6) & 3u) == 1u;
    const std::size_t fo = fm - kRomBase;
    for (int bg = 0; bg < 4; ++bg) {
        AreaLayerSpec& l = a.layers[static_cast<std::size_t>(bg)];
        l.priority = rom[fo + 4u + static_cast<std::size_t>(bg)];
        l.blended = alpha_mode && ((a.bldcnt & (1u << bg)) != 0);
        const std::uint32_t lr = read32(rom, rom_size, fm + 0x14u + static_cast<std::size_t>(bg) * 4u);
        if (!is_rom_ptr(lr, rom_size) || (lr - kRomBase) + 0x18u > rom_size) continue;
        l.resource = lr;
        const std::size_t ro = lr - kRomBase;
        const int cols = rom[ro + 0x14u];
        const int rows = rom[ro + 0x15u];
        if (cols <= 0 || rows <= 0 || cols * rows > 256 ||
            ro + 0x18u + static_cast<std::size_t>(cols * rows) * 4u > rom_size) {
            continue;
        }
        // Scroll rates (+0x04/+0x08) are 0x400 (1:1) for terrain layers; other
        // rates are parallax backdrops (clouds, distant mountains, weather).
        l.parallax = read32(rom, rom_size, lr + 0x04u) != 0x400u ||
                     read32(rom, rom_size, lr + 0x08u) != 0x400u;
        // Layer offset in ROM descriptor (+0x0C/+0x10) is stored in 1/1024 px units
        // (0x10000 = 64 px per BG index, matching FieldMemory.cpp).
        l.off_x = static_cast<int>(read32(rom, rom_size, lr + 0x0Cu) >> 10);
        l.off_y = static_cast<int>(read32(rom, rom_size, lr + 0x10u) >> 10);
        l.cols = cols;
        l.rows = rows;
        l.chunks.reserve(static_cast<std::size_t>(cols * rows));
        for (int i = 0; i < cols * rows; ++i) {
            const std::uint32_t cp =
                read32(rom, rom_size, lr + 0x18u + static_cast<std::size_t>(i) * 4u);
            l.chunks.push_back(is_rom_ptr(cp, rom_size) ? cp : 0u);
        }
    }

    const std::uint32_t ecnt = read32(rom, rom_size, fm + 0x40u);
    const std::uint32_t eptr = read32(rom, rom_size, fm + 0x44u);
    if (ecnt <= 64u && is_rom_ptr(eptr, rom_size)) {
        for (std::uint32_t k = 0; k < ecnt; ++k) {
            const std::uint32_t ep = read32(rom, rom_size, eptr + k * 4u);
            if (!is_rom_ptr(ep, rom_size) || (ep - kRomBase) + 0x18u > rom_size) continue;
            AreaExit ex;
            ex.record = ep;
            ex.handler = read32(rom, rom_size, ep);
            ex.x0 = read16(rom, rom_size, ep + 0x08u);
            ex.y0 = read16(rom, rom_size, ep + 0x0Au);
            ex.x1 = read16(rom, rom_size, ep + 0x0Cu);
            ex.y1 = read16(rom, rom_size, ep + 0x0Eu);
            const std::uint32_t w10 = read32(rom, rom_size, ep + 0x10u);
            ex.dir = static_cast<int>(w10 & 0xFFu);
            ex.dest_region = static_cast<int>((w10 >> 8) & 0xFFu);
            ex.dest_sub = static_cast<int>((w10 >> 16) & 0xFFu);
            ex.dest_x = read16(rom, rom_size, ep + 0x14u);
            ex.dest_y = read16(rom, rom_size, ep + 0x16u);
            a.exits.push_back(ex);
        }
    }
    return a;
}

}  // namespace

bool FieldAreaIndex::init(const std::uint8_t* rom, std::size_t rom_size) {
    if (rom == rom_ && rom_size == rom_size_ && !areas_.empty()) return true;
    rom_ = rom;
    rom_size_ = rom_size;
    areas_.clear();
    by_fmap_.clear();
    by_layer_res_.clear();
    by_region_sub_.clear();
    tilebanks_.clear();
    edge_cells_.clear();
    if (!rom || rom_size < 0x1000u) return false;

    // Pass 1: find all valid FieldMap structs in the ROM.
    std::unordered_set<std::uint32_t> fmaps;
    fmaps.reserve(512);
    for (std::size_t off = 0; off + 0x50u <= rom_size; off += 4u) {
        const std::uint32_t addr = kRomBase + static_cast<std::uint32_t>(off);
        if (looks_like_fmap(rom, rom_size, addr)) fmaps.insert(addr);
    }
    if (fmaps.empty()) return false;

    // Pass 2: find wrapper arrays whose word 0 points to a FieldMap.
    std::unordered_set<std::uint32_t> wrappers;
    wrappers.reserve(512);
    for (std::size_t off = 0; off + 4u <= rom_size; off += 4u) {
        const std::uint32_t v = read32(rom, rom_size, kRomBase + static_cast<std::uint32_t>(off));
        if (is_rom_ptr(v, rom_size) && fmaps.count(v)) wrappers.insert(kRomBase + static_cast<std::uint32_t>(off));
    }

    // Pass 3: find the dominant stride-0x38 global area table pointing to those wrappers.
    std::vector<std::uint32_t> hits;
    std::array<int, kAreaEntryStride> mod_counts{};
    for (std::size_t off = 0; off + 4u <= rom_size; off += 4u) {
        const std::uint32_t addr = kRomBase + static_cast<std::uint32_t>(off);
        const std::uint32_t v = read32(rom, rom_size, addr);
        if (is_rom_ptr(v, rom_size) && wrappers.count(v)) {
            hits.push_back(addr);
            ++mod_counts[addr % kAreaEntryStride];
        }
    }
    if (hits.empty()) return false;

    std::uint32_t best_mod = 0;
    for (std::uint32_t m = 1; m < kAreaEntryStride; ++m) {
        if (mod_counts[m] > mod_counts[best_mod]) best_mod = m;
    }
    std::vector<std::uint32_t> aligned;
    for (const std::uint32_t h : hits) {
        if (h % kAreaEntryStride == best_mod) aligned.push_back(h);
    }
    std::sort(aligned.begin(), aligned.end());

    // Pick the largest contiguous cluster (allowing tiny gaps for non-field slots).
    std::size_t best_begin = 0, best_len = 0;
    std::size_t cur_begin = 0;
    for (std::size_t i = 0; i < aligned.size(); ++i) {
        if (i > 0 && aligned[i] - aligned[i - 1] > 6u * kAreaEntryStride) {
            cur_begin = i;
        }
        const std::size_t len = i - cur_begin + 1;
        if (len > best_len) {
            best_len = len;
            best_begin = cur_begin;
        }
    }
    if (best_len < 16u) return false;

    for (std::size_t i = best_begin; i < best_begin + best_len; ++i) {
        const std::uint32_t entry = aligned[i];
        const std::uint32_t p0 = read32(rom, rom_size, entry);
        const std::uint32_t w3 = read32(rom, rom_size, entry + 0x0Cu);
        const int region = static_cast<int>(w3 & 0xFFu);
        const int sub = static_cast<int>((w3 >> 8) & 0xFFu) - 1;
        if (sub < 0) continue;
        std::vector<std::size_t>& variants = by_region_sub_[region_sub_key(region, sub)];
        for (int v = 0; v < 4; ++v) {
            const std::uint32_t fm = read32(rom, rom_size, p0 + static_cast<std::uint32_t>(v) * 4u);
            if (!fmaps.count(fm)) break;
            if (by_fmap_.count(fm)) {
                variants.push_back(by_fmap_[fm]);
                continue;
            }
            const std::size_t idx = areas_.size();
            areas_.push_back(parse_area(rom, rom_size, fm, region, sub, v));
            by_fmap_[fm] = idx;
            variants.push_back(idx);
            const AreaSpec& spec = areas_.back();
            for (const AreaLayerSpec& l : spec.layers) {
                if (l.resource && l.cols > 0 && l.rows > 0) {
                    by_layer_res_[l.resource] = idx;
                }
            }
        }
    }
    slide_handlers_.clear();
    for (const AreaSpec& area : areas_) {
        for (const AreaExit& ex : area.exits) {
            if (ex.dir < 0 || ex.dir > 3 || !exit_on_edge(ex, area.map_w, area.map_h)) continue;
            const AreaSpec* nb = find(ex.dest_region, ex.dest_sub, area.variant);
            if (!nb || nb->fmap_addr == area.fmap_addr) continue;
            for (const AreaExit& rex : nb->exits) {
                if (rex.dest_region == area.region && rex.dest_sub == area.sub && rex.dir == (ex.dir ^ 1) &&
                    slides(ex, rex)) {
                    slide_handlers_.insert(ex.handler);
                }
            }
        }
    }
    return !areas_.empty();
}

const AreaSpec* FieldAreaIndex::identify(const FieldMemory& mem) const {
    if (!mem.found || areas_.empty()) return nullptr;
    for (int bg = 3; bg >= 0; --bg) {
        const std::uint32_t res = mem.layers[static_cast<std::size_t>(bg)].resource;
        if (!res) continue;
        const auto it = by_layer_res_.find(res);
        if (it != by_layer_res_.end()) return &areas_[it->second];
    }
    return nullptr;
}

const AreaSpec* FieldAreaIndex::find(std::uint32_t fmap_addr) const {
    const auto it = by_fmap_.find(fmap_addr);
    return it != by_fmap_.end() ? &areas_[it->second] : nullptr;
}

bool FieldAreaIndex::places_prop(std::uint32_t fmap_addr, std::uint32_t record) const {
    constexpr std::uint32_t kList = 0x24, kLine = 24;  // {count, lines} in the FieldMap, bytes a line
    const std::uint32_t count = read32(rom_, rom_size_, fmap_addr + kList);
    const std::uint32_t lines = read32(rom_, rom_size_, fmap_addr + kList + 4);
    return record >= lines && record < lines + count * kLine;
}

const AreaSpec* FieldAreaIndex::find(int region, int sub, int variant) const {
    const auto it = by_region_sub_.find(region_sub_key(region, sub));
    if (it == by_region_sub_.end() || it->second.empty()) return nullptr;
    const std::size_t pick = std::min<std::size_t>(static_cast<std::size_t>(std::max(variant, 0)),
                                                   it->second.size() - 1);
    return &areas_[it->second[pick]];
}

namespace {

// An exit on a map's outer edge lands up to two tiles in from the facing
// edge of its destination when it is a walk across a map seam; a door lands
// mid-map.
bool lands_on_facing_edge(const AreaExit& ex, const AreaSpec& dest) {
    constexpr int kLandSlack = 32;
    switch (ex.dir) {
        case 0: return ex.dest_y <= kLandSlack;
        case 1: return ex.dest_y >= dest.map_h - kLandSlack;
        case 2: return ex.dest_x >= dest.map_w - kLandSlack;
        case 3: return ex.dest_x <= kLandSlack;
        default: return false;
    }
}

// The link to `nb`, lying across `area`'s edge `dir`, with `nb`'s walk-space
// origin `along` px down that edge (y for east/west, x for north/south) and
// the passage `box` (area walk px) the walker crosses by.
NeighborLink make_link(const AreaSpec& area, const AreaSpec& nb, int dir, int along, bool sliding,
                       bool outgoing, const std::array<int, 4>& box) {
    NeighborLink link;
    link.neighbor_fmap = nb.fmap_addr;
    link.dir = dir;
    link.sliding = sliding;
    link.outgoing = outgoing;
    link.trig_x0 = box[0];
    link.trig_y0 = box[1];
    link.trig_x1 = box[2];
    link.trig_y1 = box[3];
    const int mid_x = (box[0] + box[2]) / 2;
    const int mid_y = (box[1] + box[3]) / 2;
    if (dir >= 2) {  // east / west: the neighbour sits beside the map
        link.off_x_px = dir == 3 ? area.map_w : -nb.map_w;
        link.off_y_px = along;
        link.seam_ax = dir == 3 ? std::max(8, area.map_w - 16) : 8;
        link.seam_ay = mid_y;
        link.seam_bx = dir == 3 ? 8 : std::max(8, nb.map_w - 16);
        link.seam_by = std::clamp(mid_y - link.off_y_px, 8, std::max(8, nb.map_h - 16));
    } else {  // south / north: above or below it
        link.off_x_px = along;
        link.off_y_px = dir == 0 ? area.map_h : -nb.map_h;
        link.seam_ax = mid_x;
        link.seam_ay = dir == 0 ? std::max(8, area.map_h - 16) : 8;
        link.seam_bx = std::clamp(mid_x - link.off_x_px, 8, std::max(8, nb.map_w - 16));
        link.seam_by = dir == 0 ? 8 : std::max(8, nb.map_h - 16);
    }
    return link;
}

// Adds `link`, or merges it into the one already there for the same
// neighbour and edge: a sliding (exact span) link wins, trigger boxes merge.
void add_link(std::vector<NeighborLink>* out, const NeighborLink& link) {
    for (NeighborLink& existing : *out) {
        if (existing.neighbor_fmap != link.neighbor_fmap || existing.dir != link.dir) continue;
        const int ux0 = std::min(existing.trig_x0, link.trig_x0);
        const int uy0 = std::min(existing.trig_y0, link.trig_y0);
        const int ux1 = std::max(existing.trig_x1, link.trig_x1);
        const int uy1 = std::max(existing.trig_y1, link.trig_y1);
        if ((link.outgoing && !existing.outgoing) ||
            (link.outgoing == existing.outgoing && link.sliding && !existing.sliding)) {
            existing = link;
        }
        existing.trig_x0 = ux0;
        existing.trig_y0 = uy0;
        existing.trig_x1 = ux1;
        existing.trig_y1 = uy1;
        return;
    }
    out->push_back(link);
}

bool link_footprint_overlaps(const FieldAreaIndex& index, const NeighborLink& a,
                             const NeighborLink& b) {
    if (a.dir != b.dir) return false;
    const AreaSpec* sa = index.find(a.neighbor_fmap);
    const AreaSpec* sb = index.find(b.neighbor_fmap);
    if (!sa || !sb) return false;
    const int ox = std::min(a.off_x_px + sa->map_w, b.off_x_px + sb->map_w) -
                   std::max(a.off_x_px, b.off_x_px);
    const int oy = std::min(a.off_y_px + sa->map_h, b.off_y_px + sb->map_h) -
                   std::max(a.off_y_px, b.off_y_px);
    return ox > 32 && oy > 32;
}

// Two links on one edge placed apart along it, whose passages (trigger
// spans along it) do not meet: different maps side by side, not variants of
// one (those share a place: ALFE 4/53 and 4/54 south of 4/51).
bool passages_apart(const NeighborLink& a, const NeighborLink& b) {
    if (a.dir != b.dir) return true;
    if (a.dir >= 2) {
        return std::abs(a.off_y_px - b.off_y_px) > 32 && (a.trig_y1 <= b.trig_y0 || b.trig_y1 <= a.trig_y0);
    }
    return std::abs(a.off_x_px - b.off_x_px) > 32 && (a.trig_x1 <= b.trig_x0 || b.trig_x1 <= a.trig_x0);
}

using WalkBits = std::array<std::uint8_t, kWalkBytes>;

bool walk_open(const WalkBits& w, int cx, int cy) {
    if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return false;
    return ((w[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1u) != 0;
}

// How well `nb`, its walk origin `along` px down `area`'s edge `dir`, meets
// it: walk cells two in from each side's edge, open on both less open on
// one only (a gap in one wall must meet a gap in the other).
int seam_fit(const AreaSpec& area, const WalkBits& wa, const AreaSpec& nb, const WalkBits& wb, int dir,
             int along) {
    const bool ew = dir >= 2;
    const int len = (ew ? area.map_h : area.map_w) / 8;
    const int nb_len = (ew ? nb.map_h : nb.map_w) / 8;
    const int shift = along / 8;
    const int a_in = (dir == 3) ? area.map_w / 8 - 3 : (dir == 0) ? area.map_h / 8 - 3 : 2;
    const int b_in = (dir == 2) ? nb.map_w / 8 - 3 : (dir == 1) ? nb.map_h / 8 - 3 : 2;
    int fit = 0;
    for (int i = 0; i < len; ++i) {
        const int j = i - shift;
        if (j < 0 || j >= nb_len) continue;
        const bool a = ew ? walk_open(wa, a_in, i) : walk_open(wa, i, a_in);
        const bool b = ew ? walk_open(wb, b_in, j) : walk_open(wb, j, b_in);
        fit += (a && b) ? 1 : (a != b) ? -1 : 0;
    }
    return fit;
}

bool link_beats(const NeighborLink& cand, const NeighborLink& kept, std::uint32_t preferred_fmap) {
    const bool cp = preferred_fmap != 0 && cand.neighbor_fmap == preferred_fmap;
    const bool kp = preferred_fmap != 0 && kept.neighbor_fmap == preferred_fmap;
    if (cp != kp) return cp;
    if (cand.outgoing != kept.outgoing) return cand.outgoing;
    if (cand.sliding != kept.sliding) return cand.sliding;
    return false;
}

}  // namespace

bool FieldAreaIndex::has_edge_passage(const AreaSpec& area) const {
    if (area.map_w <= 0 || area.map_h <= 0) return false;
    for (const AreaExit& ex : area.exits) {
        if (!exit_on_edge(ex, area.map_w, area.map_h)) continue;
        const AreaSpec* nb = find(ex.dest_region, ex.dest_sub, area.variant);
        if (!nb || nb->fmap_addr == area.fmap_addr || nb->map_w <= 0 || nb->map_h <= 0) continue;
        if (lands_on_facing_edge(ex, *nb)) return true;
    }
    return false;
}

std::vector<NeighborLink> FieldAreaIndex::neighbors(const AreaSpec& area,
                                                    std::uint32_t preferred_fmap) const {
    std::vector<NeighborLink> raw;
    if (area.map_w <= 0 || area.map_h <= 0) return raw;
    // Walk maps, decoded only where a link's placement is in doubt.
    std::unique_ptr<WalkBits> own_walk;
    auto seam_fit_of = [this](const AreaSpec& a, std::unique_ptr<WalkBits>* wa, const AreaSpec& nb, int dir,
                              int along) {
        if (!*wa) {
            *wa = std::make_unique<WalkBits>();
            if (!decode_walk_map(a, wa->get())) (*wa)->fill(0);
        }
        WalkBits wb{};
        if (!decode_walk_map(nb, &wb)) return 0;
        return seam_fit(a, **wa, nb, wb, dir, along);
    };
    for (const AreaExit& ex : area.exits) {
        if (ex.dir < 0 || ex.dir > 3) continue;
        if (!exit_on_edge(ex, area.map_w, area.map_h)) continue;
        const AreaSpec* found = find(ex.dest_region, ex.dest_sub, area.variant);
        if (!found) continue;
        const AreaSpec& nb = *found;
        if (nb.fmap_addr == area.fmap_addr || nb.map_w <= 0 || nb.map_h <= 0) continue;

        // Prefer a reciprocal exit on the facing edge; fall back to one that
        // lands on that edge when the return trip is scripted (for example 2/3 -> 2/2).
        const AreaExit* recip = nullptr;
        bool is_sliding = false;
        for (const AreaExit& rex : nb.exits) {
            if (rex.dest_region != area.region || rex.dest_sub != area.sub) continue;
            if (rex.dir != (ex.dir ^ 1)) continue;
            if (!exit_on_edge(rex, nb.map_w, nb.map_h)) continue;
            const bool slide = slides(ex, rex);
            if (!recip || (slide && !is_sliding)) {
                recip = &rex;
                is_sliding = slide;
            }
        }
        if (!recip && !lands_on_facing_edge(ex, nb)) continue;

        // Sliding exits preserve the walker's offset along the edge; other exits
        // land at one point, aligned to the trigger's midpoint.
        const int slide_along = round8(ex.dir >= 2 ? ex.y0 - ex.dest_y : ex.x0 - ex.dest_x);
        const int mid_along =
            round8(ex.dir >= 2 ? (ex.y0 + ex.y1) / 2 - ex.dest_y : (ex.x0 + ex.x1) / 2 - ex.dest_x);
        // When this handler slides elsewhere (one-way seams, or mismatched return
        // spans like 4/72 <-> 4/79 and 4/77 <-> 4/76), prefer sliding if the return
        // exit agrees or the walk-map seam fit ties or wins.
        if (!is_sliding && slide_handlers_.count(ex.handler)) {
            const bool recip_agrees =
                recip && ex.handler == recip->handler &&
                slide_along == round8(ex.dir >= 2 ? recip->dest_y - recip->y0
                                                  : recip->dest_x - recip->x0);
            is_sliding = recip_agrees ||
                         seam_fit_of(area, &own_walk, nb, ex.dir, slide_along) >=
                             seam_fit_of(area, &own_walk, nb, ex.dir, mid_along);
        }
        const int along = fit_seam(area, nb, ex.dir, is_sliding ? slide_along : mid_along);
        add_link(&raw, make_link(area, nb, ex.dir, along, is_sliding, true, {ex.x0, ex.y0, ex.x1, ex.y1}));
    }

    // Seams crossed into this map with no exit record back (the walk back
    // is a script): the map whose edge exit lands on this map's facing edge
    // lies beyond it all the same.
    for (const AreaSpec& other : areas_) {
        if (other.fmap_addr == area.fmap_addr || other.map_w <= 0 || other.map_h <= 0) continue;
        if (other.region == area.region && other.sub == area.sub) continue;
        for (const AreaExit& ex : other.exits) {
            if (ex.dest_region != area.region || ex.dest_sub != area.sub || ex.dir < 0 || ex.dir > 3) {
                continue;
            }
            // The variant that leads into this one, and leads here itself.
            const AreaSpec* lands = find(area.region, area.sub, other.variant);
            const AreaSpec* back = find(other.region, other.sub, area.variant);
            if (!lands || lands->fmap_addr != area.fmap_addr || !back || back->fmap_addr != other.fmap_addr) {
                continue;
            }
            if (!exit_on_edge(ex, other.map_w, other.map_h) || !lands_on_facing_edge(ex, area)) continue;
            const int dir = ex.dir ^ 1;
            bool known = false;
            for (const NeighborLink& l : raw) known = known || (l.neighbor_fmap == other.fmap_addr && l.dir == dir);
            if (known) continue;
            // The passage on this side. A sliding exit's span starts at its
            // landing point; any other is at least 48 px wide about it so
            // wide script exits still arm seamless crossings.
            const int slide_along = round8(dir >= 2 ? ex.dest_y - ex.y0 : ex.dest_x - ex.x0);
            const int mid_along = round8(dir >= 2 ? ex.dest_y - (ex.y0 + ex.y1) / 2 : ex.dest_x - (ex.x0 + ex.x1) / 2);
            const bool slide = slide_handlers_.count(ex.handler) != 0 &&
                               seam_fit_of(area, &own_walk, other, dir, slide_along) >=
                                   seam_fit_of(area, &own_walk, other, dir, mid_along);
            const int span_x = ex.x1 - ex.x0, span_y = ex.y1 - ex.y0;
            const int lo_x = slide ? ex.dest_x : ex.dest_x - std::max(24, span_x / 2);
            const int hi_x = slide ? ex.dest_x + span_x : ex.dest_x + std::max(24, span_x / 2);
            const int lo_y = slide ? ex.dest_y : ex.dest_y - std::max(24, span_y / 2);
            const int hi_y = slide ? ex.dest_y + span_y : ex.dest_y + std::max(24, span_y / 2);
            std::array<int, 4> box{};
            switch (dir) {
                case 3: box = {area.map_w - 9, std::max(0, lo_y), area.map_w, std::min(area.map_h, hi_y)}; break;
                case 2: box = {0, std::max(0, lo_y), 9, std::min(area.map_h, hi_y)}; break;
                case 0: box = {std::max(0, lo_x), area.map_h - 17, std::min(area.map_w, hi_x), area.map_h}; break;
                default: box = {std::max(0, lo_x), 0, std::min(area.map_w, hi_x), 17}; break;
            }
            const int along = fit_seam(area, other, dir, slide ? slide_along : mid_along);
            add_link(&raw, make_link(area, other, dir, along, slide, false, box));
        }
    }

    // Keep one story variant per shared footprint (8/43 vs 8/59 south of 8/44),
    // preferring the area just left. Separate maps behind different passages
    // whose footprints overlap (6/22 and 4/6 west of 6/1) both stay and clip at
    // the midpoint between their passages.
    std::vector<NeighborLink> out;
    out.reserve(raw.size());
    for (const NeighborLink& cand : raw) {
        int hit = -1;
        for (std::size_t i = 0; i < out.size(); ++i) {
            if (link_footprint_overlaps(*this, out[i], cand) && !passages_apart(out[i], cand)) {
                hit = static_cast<int>(i);
                break;
            }
        }
        if (hit < 0) {
            out.push_back(cand);
        } else if (link_beats(cand, out[static_cast<std::size_t>(hit)], preferred_fmap)) {
            out[static_cast<std::size_t>(hit)] = cand;
        }
    }
    for (std::size_t i = 0; i < out.size(); ++i) {
        for (std::size_t j = i + 1; j < out.size(); ++j) {
            if (!link_footprint_overlaps(*this, out[i], out[j])) continue;
            NeighborLink& a = out[i];
            NeighborLink& b = out[j];
            const bool ew = a.dir >= 2;
            const int a1 = ew ? a.trig_y1 : a.trig_x1, b0 = ew ? b.trig_y0 : b.trig_x0;
            const int b1 = ew ? b.trig_y1 : b.trig_x1, a0 = ew ? a.trig_y0 : a.trig_x0;
            NeighborLink& lo = a1 <= b0 ? a : b;
            NeighborLink& hi = a1 <= b0 ? b : a;
            const int split = round8(a1 <= b0 ? (a1 + b0) / 2 : (b1 + a0) / 2);
            lo.clip_hi = std::min(lo.clip_hi, split);
            hi.clip_lo = std::max(hi.clip_lo, split);
        }
    }
    return out;
}

const std::vector<EdgeCell>& FieldAreaIndex::edge_cells(const AreaSpec& area, int dir) const {
    const auto [it, fresh] = edge_cells_.try_emplace(static_cast<std::uint64_t>(area.fmap_addr) << 2 | static_cast<unsigned>(dir));
    std::vector<EdgeCell>& cells = it->second;
    std::array<std::uint8_t, 64 * 1024> tiles{};
    if (!fresh || !decode_tileset(area, &tiles, nullptr)) return cells;
    const int w = area.map_w / 8, h = area.map_h / 8;
    std::array<int, 4> front{0, 1, 2, 3};  // the layers from the one drawn over all others down
    std::stable_sort(front.begin(), front.end(), [&](int a, int b) { return area.layers[static_cast<std::size_t>(a)].priority < area.layers[static_cast<std::size_t>(b)].priority; });
    const auto entry_at = [&](const AreaLayerSpec& l, int x, int y) -> std::uint16_t {
        const int mx = x + l.off_x / 8, my = y + l.off_y / 8;
        if (mx < 0 || my < 0 || mx >= l.cols * 32 || my >= l.rows * 32) return 0;
        const std::uint32_t chunk = l.chunks[static_cast<std::size_t>(my / 32 * l.cols + mx / 32)];
        const FieldChunk* cells_there = chunk ? decode_chunk(chunk) : nullptr;
        return cells_there ? (*cells_there)[static_cast<std::size_t>(my % 32 * 32 + mx % 32)] : std::uint16_t{0};
    };
    for (int k = 0; k < (dir >= 2 ? h : w); ++k) {
        const int x = dir == 3 ? w - 1 : dir == 2 ? 0 : k, y = dir == 0 ? h - 1 : dir == 1 ? 0 : k;
        std::array<std::uint8_t, 64> shown{};
        for (const int bg : front) {
            const AreaLayerSpec& l = area.layers[static_cast<std::size_t>(bg)];
            if (l.parallax || l.blended || l.chunks.size() != static_cast<std::size_t>(l.cols * l.rows)) continue;
            const std::uint16_t entry = entry_at(l, x, y);
            if (entry == 0) continue;
            for (std::size_t p = 0; p < 64; ++p) {
                const std::size_t px = (entry & 0x400u) != 0 ? p ^ 7u : p, at = (entry & 0x800u) != 0 ? px ^ 56u : px;
                if (shown[p] == 0) shown[p] = tiles[static_cast<std::size_t>(entry & 0x3FFu) * 64 + at];
            }
        }
        EdgeCell cell{};
        for (const std::uint8_t entry : shown) ++cell[entry];
        cells.push_back(cell);
    }
    return cells;
}

int FieldAreaIndex::fit_seam(const AreaSpec& area, const AreaSpec& nb, int dir, int along) const {
    return along + 8 * seam_shift(edge_cells(area, dir), edge_cells(nb, dir ^ 1), along / 8);
}

bool FieldAreaIndex::decode_tileset(const AreaSpec& area,
                                    std::array<std::uint8_t, 64 * 1024>* vram_out,
                                    std::bitset<1024>* animated_out,
                                    std::vector<AreaTileAnim>* anims_out) const {
    if (!rom_ || !vram_out || !area.tileset_rom || !area.tilebanks_rom) return false;
    vram_out->fill(0);
    if (animated_out) animated_out->reset();
    if (anims_out) anims_out->clear();

    const std::uint32_t manifest_sz = read32(rom_, rom_size_, area.tileset_rom + 4u);
    if (manifest_sz == 0u || (manifest_sz & 1u) != 0u || manifest_sz > 2048u) return false;
    std::vector<std::uint8_t> manifest;
    if (!decode_rom_record(rom_, rom_size_, area.tileset_rom, manifest_sz, &manifest)) return false;

    const std::size_t n_slots = std::min<std::size_t>(manifest.size() / 2u, 1024u);
    std::uint32_t gid = 0;
    for (std::size_t slot = 0; slot < n_slots; ++slot) {
        const std::uint32_t delta =
            static_cast<std::uint32_t>(manifest[slot * 2u]) |
            (static_cast<std::uint32_t>(manifest[slot * 2u + 1u]) << 8);
        gid = (slot == 0) ? delta : (gid + delta + 1u);
        const std::uint32_t bank_idx = gid >> 8;
        const std::uint32_t tile_in_bank = gid & 0xFFu;
        const std::uint32_t bank_ptr =
            read32(rom_, rom_size_, area.tilebanks_rom + bank_idx * 4u);
        if (!is_rom_ptr(bank_ptr, rom_size_)) continue;
        auto it = tilebanks_.find(bank_ptr);
        if (it == tilebanks_.end()) {
            // The ROM's last bank holds only the tiles it needs.
            std::vector<std::uint8_t> bank_data;
            const std::uint32_t bytes = read32(rom_, rom_size_, bank_ptr + 4u);
            if (bytes == 0u || bytes > kTileBankBytes ||
                !decode_rom_record(rom_, rom_size_, bank_ptr, bytes, &bank_data)) {
                continue;
            }
            bank_data.resize(kTileBankBytes, 0);
            it = tilebanks_.emplace(bank_ptr, std::make_shared<const std::vector<std::uint8_t>>(std::move(bank_data))).first;
        }
        std::memcpy(vram_out->data() + slot * 64u,
                    it->second->data() + static_cast<std::size_t>(tile_in_bank) * 64u, 64u);
    }

    // Load frame 0 of each animated BG tile into VRAM and mark its slots flat.
    if (area.anim_count > 0u && area.anim_count <= 32u &&
        is_rom_ptr(area.anim_table_rom, rom_size_)) {
        for (std::uint32_t k = 0; k < area.anim_count; ++k) {
            const std::uint32_t ap = read32(rom_, rom_size_, area.anim_table_rom + k * 4u);
            if (!is_rom_ptr(ap, rom_size_) || (ap - kRomBase) + 8u > rom_size_) continue;
            const std::uint32_t hdr = read32(rom_, rom_size_, ap);
            const std::uint32_t nframes = hdr & 0xFFu;
            const std::uint32_t ntiles = (hdr >> 8) & 0xFFu;
            const std::uint32_t vram_slot = hdr >> 16;
            if (ntiles == 0u || vram_slot + ntiles > 1024u) continue;
            if (animated_out) {
                for (std::uint32_t t = 0; t < ntiles; ++t) {
                    animated_out->set(static_cast<std::size_t>(vram_slot + t));
                }
            }
            const std::size_t byte_len = static_cast<std::size_t>(ntiles) * 64u;
            const std::uint32_t fp0 = read32(rom_, rom_size_, ap + 4u);
            if (!is_rom_ptr(fp0, rom_size_) || (fp0 - kRomBase) + 8u > rom_size_) continue;
            std::vector<std::uint8_t> frame0;
            if (decode_rom_lz_stream(rom_, rom_size_, (fp0 - kRomBase) + 4u, 1u, byte_len, &frame0)) {
                std::memcpy(vram_out->data() + static_cast<std::size_t>(vram_slot) * 64u,
                            frame0.data(), frame0.size());
            }
            if (anims_out && nframes >= 2u && nframes <= 64u &&
                (ap - kRomBase) + 4u + nframes * 4u <= rom_size_) {
                AreaTileAnim seq;
                seq.vram_slot = static_cast<std::uint16_t>(vram_slot);
                seq.ntiles = static_cast<std::uint16_t>(ntiles);
                seq.frames.reserve(nframes);
                bool ok = true;
                for (std::uint32_t fi = 0; fi < nframes; ++fi) {
                    const std::uint32_t fpi = read32(rom_, rom_size_, ap + 4u + fi * 4u);
                    if (!is_rom_ptr(fpi, rom_size_) || (fpi - kRomBase) + 8u > rom_size_) {
                        ok = false;
                        break;
                    }
                    AreaTileAnim::Frame fr;
                    const std::uint32_t dur = read32(rom_, rom_size_, fpi);
                    fr.duration = (dur >= 1u && dur <= 240u) ? dur : 10u;
                    if (fi == 0u && frame0.size() == byte_len) {
                        fr.pixels = frame0;
                    } else if (!decode_rom_lz_stream(rom_, rom_size_, (fpi - kRomBase) + 4u, 1u,
                                                     byte_len, &fr.pixels) ||
                               fr.pixels.size() != byte_len) {
                        ok = false;
                        break;
                    }
                    seq.frames.push_back(std::move(fr));
                }
                if (ok && seq.frames.size() >= 2u) anims_out->push_back(std::move(seq));
            }
        }
    }
    return true;
}

bool FieldAreaIndex::decode_cell_bits(std::uint32_t record, std::array<std::uint8_t, kWalkBytes>* out) const {
    if (!rom_ || !out || !record) return false;
    std::vector<std::uint8_t> raw;
    if (!decode_rom_record(rom_, rom_size_, record, kWalkBytes, &raw)) return false;
    std::memcpy(out->data(), raw.data(), kWalkBytes);
    return true;
}

const FieldChunk* FieldAreaIndex::decode_chunk(std::uint32_t addr) const {
    return chunks_.get(rom_, rom_size_, addr);
}

}  // namespace log2v
