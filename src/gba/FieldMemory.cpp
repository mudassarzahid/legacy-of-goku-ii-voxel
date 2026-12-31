#include "gba/FieldMemory.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <unordered_map>

#include "core/Env.h"

namespace log2v {
namespace {

constexpr std::uint32_t kEwramBase = 0x02000000u;
constexpr std::uint32_t kIwramBase = 0x03000000u;
constexpr std::uint32_t kIwramEnd = 0x03008000u;
constexpr std::uint32_t kRomBase = 0x08000000u;
constexpr std::size_t kRomCodeScanLimit = 0x80000u;  // executable Thumb code + vtables live well under 512 KB
constexpr std::uint32_t kLayerStride = 0x2030u;  // header, 4 chunks, heap header
constexpr std::uint32_t kLayerHeader = 0x28u;
constexpr std::uint32_t kChunkBytes = 0x800u;    // 32x32 tilemap entries
constexpr std::uint32_t kHeapHeader = 8u;

std::uint16_t read16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (p[1] << 8));
}

std::uint32_t read32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

std::int32_t read_i32(const std::uint8_t* p) { return static_cast<std::int32_t>(read32(p)); }

bool rom_pointer(std::uint32_t v) { return v >= 0x08000000u && v < 0x0A000000u; }

constexpr int kObjDim[3][4][2] = {
    {{8, 8}, {16, 16}, {32, 32}, {64, 64}},
    {{16, 8}, {32, 8}, {32, 16}, {64, 32}},
    {{8, 16}, {8, 32}, {16, 32}, {32, 64}},
};

bool obj_dims(std::uint16_t a0, std::uint16_t a1, int* w, int* h) {
    const unsigned shape = (a0 >> 14) & 3u;
    if (shape > 2u) return false;
    const unsigned size = (a1 >> 14) & 3u;
    *w = kObjDim[shape][size][0];
    *h = kObjDim[shape][size][1];
    return true;
}

bool rom_pointer_aligned(std::uint32_t v, std::size_t rom_size, std::size_t need = 4u) {
    return rom_pointer(v) && (v & 3u) == 0 && (v - kRomBase) + need <= rom_size;
}

bool valid_piece_record(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t piece) {
    if (!rom_pointer_aligned(piece, rom_size, 12u)) return false;
    const std::size_t po = piece - kRomBase;
    const int pw = rom[po + 2], ph = rom[po + 3];
    const std::uint16_t a0 = read16(rom + po + 4), a1 = read16(rom + po + 6);
    const std::uint32_t rec = read32(rom + po + 8);
    int dw = 0, dh = 0;
    if (!obj_dims(a0, a1, &dw, &dh) || dw != pw || dh != ph) return false;
    if ((a0 & 0x0300u) != 0 || (a1 & 0x01FFu) != 0 || ((a0 >> 10) & 3u) >= 2u) return false;
    if (!rom_pointer_aligned(rec, rom_size, 8u)) return false;
    const std::size_t ro = rec - kRomBase;
    const bool color256 = (a0 & 0x2000u) != 0;
    const std::uint32_t expected = static_cast<std::uint32_t>(color256 ? pw * ph : (pw * ph) / 2);
    return read32(rom + ro) <= 2u && read32(rom + ro + 4) == expected;
}

bool is_char_def_ptr(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t ptr) {
    if (!rom_pointer_aligned(ptr, rom_size, 0x5Cu)) return false;
    const std::size_t off = ptr - kRomBase;
    const std::uint8_t n_anims = rom[off + 2];
    const std::uint32_t w1 = read32(rom + off + 4u);
    const std::uint32_t lut = read32(rom + off + 8u);
    if (n_anims == 0u || n_anims > 24u || (w1 != 0x08u && w1 != 0x10u && w1 != 0x18u)) return false;
    if (lut != 0u && (!rom_pointer(lut) || (lut - kRomBase) + 256u > rom_size)) return false;
    for (int a = 0; a < std::min(2, static_cast<int>(n_anims)); ++a) {
        if (off + 0x4Cu + static_cast<std::size_t>(a + 1) * 16u > rom_size) break;
        for (int d = 0; d < 4; ++d) {
            const std::uint32_t dp = read32(rom + off + 0x4Cu + static_cast<std::size_t>(a * 16 + d * 4));
            if (dp != 0u && valid_piece_record(rom, rom_size, dp)) return true;
        }
    }
    return false;
}

struct RomCharTable {
    const std::uint8_t* rom = nullptr;
    std::size_t rom_size = 0;
    std::unordered_map<std::uint32_t, std::uint16_t> cdef_to_cid;
};

// Structurally discovers the 150-entry Master CharacterDef pointer array
// (cid 7..156), verified identical on ALFE (0x3b4e90) and ALFP (0x692e68).
const RomCharTable& discover_rom_chars(const std::uint8_t* rom, std::size_t rom_size) {
    static RomCharTable cache;
    if (cache.rom == rom && cache.rom_size == rom_size) return cache;
    cache = RomCharTable{};
    cache.rom = rom;
    cache.rom_size = rom_size;
    if (!rom || rom_size < 0x1000u) return cache;

    const std::size_t aligned_end = rom_size & ~std::size_t{3u};
    std::vector<std::uint32_t> best_run;
    std::size_t off = 0;
    while (off + 4u <= aligned_end) {
        const std::uint32_t p = read32(rom + off);
        if (!rom_pointer_aligned(p, rom_size)) {
            off += 4u;
            continue;
        }
        std::size_t end = off;
        while (end + 4u <= aligned_end && rom_pointer_aligned(read32(rom + end), rom_size)) {
            end += 4u;
        }
        if ((end - off) / 4u >= 140u) {
            std::vector<std::uint32_t> cur;
            for (std::size_t pos = off; pos < end; pos += 4u) {
                const std::uint32_t ptr = read32(rom + pos);
                if (is_char_def_ptr(rom, rom_size, ptr)) {
                    cur.push_back(ptr);
                } else if (cur.size() >= 140u) {
                    break;
                } else {
                    cur.clear();
                }
            }
            if (cur.size() >= 140u && cur.size() > best_run.size()) {
                best_run = std::move(cur);
            }
        }
        off = end;
    }
    for (std::size_t i = 0; i < best_run.size(); ++i) {
        cache.cdef_to_cid[best_run[i]] = static_cast<std::uint16_t>(7u + i);
    }
    return cache;
}

bool match_piece_in_anim(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t cdef,
                         int anim_idx, std::uint32_t piece, std::uint8_t facing,
                         const std::vector<std::uint32_t>& all_dirs, std::uint8_t* dir_out,
                         std::uint8_t* frame_out) {
    const std::size_t co = cdef - kRomBase;
    if (co + 0x4Cu + static_cast<std::size_t>(anim_idx + 1) * 16u > rom_size) return false;
    int best_dir = -1;
    std::uint32_t best_frame = 16u;
    for (int d = 0; d < 4; ++d) {
        const std::uint32_t dp = read32(rom + co + 0x4Cu + static_cast<std::size_t>(anim_idx * 16 + d * 4));
        if (dp == 0u || piece < dp || (piece - dp) % 12u != 0u) continue;
        const std::uint32_t frame = (piece - dp) / 12u;
        if (frame >= 16u) continue;
        // Reject matches that cross into a subsequent dir pointer's piece table.
        bool crossed = false;
        for (const std::uint32_t other : all_dirs) {
            if (other > dp && piece >= other) {
                crossed = true;
                break;
            }
        }
        if (crossed) continue;
        if (frame < best_frame || (frame == best_frame && d == facing)) {
            best_frame = frame;
            best_dir = d;
        }
    }
    if (best_dir < 0) return false;
    *dir_out = static_cast<std::uint8_t>(best_dir);
    *frame_out = static_cast<std::uint8_t>(best_frame);
    return true;
}

void resolve_actor_rom_id(const FrameSnapshot& s, const std::uint8_t* obj, std::uint32_t piece,
                          FieldSprite* sp) {
    const RomCharTable& chars = discover_rom_chars(s.rom, s.rom_size);
    const std::uint32_t cdef = read32(obj + 0x48u);
    const auto it = chars.cdef_to_cid.find(cdef);
    if (it == chars.cdef_to_cid.end()) return;

    const std::size_t co = cdef - kRomBase;
    const std::uint8_t n_anims = s.rom[co + 2u];
    if (n_anims == 0u || n_anims > 24u) return;

    std::uint32_t lut = read32(obj + 0x2Cu);
    if (!rom_pointer(lut) || (lut - kRomBase) + 256u > s.rom_size) {
        const std::uint32_t def_lut = read32(s.rom + co + 8u);
        lut = (rom_pointer(def_lut) && (def_lut - kRomBase) + 256u <= s.rom_size) ? def_lut : 0u;
    }

    std::vector<std::uint32_t> all_dirs;
    all_dirs.reserve(static_cast<std::size_t>(n_anims) * 4u);
    for (int a = 0; a < static_cast<int>(n_anims); ++a) {
        if (co + 0x4Cu + static_cast<std::size_t>(a + 1) * 16u > s.rom_size) break;
        for (int d = 0; d < 4; ++d) {
            const std::uint32_t dp =
                read32(s.rom + co + 0x4Cu + static_cast<std::size_t>(a * 16 + d * 4));
            if (dp != 0u) all_dirs.push_back(dp);
        }
    }

    const std::uint32_t anim_ptr = read32(obj + 0x4Cu);
    const std::uint8_t facing = obj[0x10u];
    if (anim_ptr >= cdef + 0x4Cu && (anim_ptr - (cdef + 0x4Cu)) % 16u == 0u) {
        const int a = static_cast<int>((anim_ptr - (cdef + 0x4Cu)) / 16u);
        std::uint8_t d_out = 0, f_out = 0;
        if (a < static_cast<int>(n_anims) &&
            match_piece_in_anim(s.rom, s.rom_size, cdef, a, piece, facing, all_dirs, &d_out, &f_out)) {
            sp->char_id = it->second;
            sp->anim_idx = static_cast<std::uint8_t>(a);
            sp->dir = d_out;
            sp->frame_idx = f_out;
            sp->palette_lut = lut;
            return;
        }
    }
    for (int a = 0; a < static_cast<int>(n_anims); ++a) {
        std::uint8_t d_out = 0, f_out = 0;
        if (match_piece_in_anim(s.rom, s.rom_size, cdef, a, piece, facing, all_dirs, &d_out, &f_out)) {
            sp->char_id = it->second;
            sp->anim_idx = static_cast<std::uint8_t>(a);
            sp->dir = d_out;
            sp->frame_idx = f_out;
            sp->palette_lut = lut;
            return;
        }
    }
}

struct RomMotionInfo {
    const std::uint8_t* rom = nullptr;
    std::size_t rom_size = 0;
    std::uint32_t g_player_iwram = 0;
    std::uint32_t player_vtable = 0;
    std::uint32_t state_walk_iwram = 0;
    std::uint32_t state_run_iwram = 0;
    std::uint32_t state_stand_iwram = 0;
    std::uint32_t state_exit_iwram = 0;
    std::uint32_t last_key_iwram = 0;
    std::uint32_t clock_iwram = 0;
    std::vector<std::uint32_t> proj_update_fns;  // Thumb target | 1 for velocity projectiles
};

// The word a Thumb `ldr rN, [pc, #imm]` at `off` loads.
std::uint32_t pc_literal(const std::uint8_t* rom, std::size_t rom_size, std::size_t off) {
    const std::size_t at = ((off + 4u) & ~std::size_t{3u}) + static_cast<std::size_t>(read16(rom + off) & 0xFFu) * 4u;
    return at + 4u <= rom_size ? read32(rom + at) : 0u;
}

bool iwram_pointer(std::uint32_t v) { return v >= kIwramBase && v < kIwramEnd && (v & 3u) == 0; }

// What a run hangs on, and the state that walks him through an exit. Each is one piece of code on
// either cartridge: Stand's test for a second press, and `player.controlled = 0; set_state(exit)`.
void find_run_keys_and_exit(const std::uint8_t* rom, std::size_t rom_size, std::size_t limit, RomMotionInfo* out) {
    for (std::size_t off = 0; off + 18u <= limit; off += 2u) {
        const auto op = [&](std::size_t i) { return read16(rom + off + 2u * i); };
        if (op(0) == 0x2100u && op(1) == 0x22FFu && op(2) == 0x3269u && op(3) == 0xB508u && op(4) == 0x5011u && (op(5) & 0xFF00u) == 0x4900u) {
            if (const std::uint32_t state = pc_literal(rom, rom_size, off + 10u); iwram_pointer(state)) out->state_exit_iwram = state;
        }
        if ((op(0) & 0xFF00u) == 0x4800u && (op(1) & 0xFF00u) == 0x4F00u && op(2) == 0x6846u && op(3) == 0x6A38u && op(4) == 0x1A30u && op(5) == 0x2814u) {
            const std::uint32_t clock = pc_literal(rom, rom_size, off), key = pc_literal(rom, rom_size, off + 2u);
            if (iwram_pointer(clock) && iwram_pointer(key) && key + FieldPlayerMotion::kPressedAt + 4u <= kIwramEnd) {
                out->clock_iwram = clock + 4u;
                out->last_key_iwram = key;
            }
        }
    }
    if (out->state_exit_iwram == 0 || out->last_key_iwram == 0) out->state_exit_iwram = out->last_key_iwram = 0;
}

// Discovers the IWRAM address of the game's global `Player*` singleton pointer,
// its Walk/Run state singletons (via Player::set_state = vt[10]), and the
// Thumb update entry points of velocity-driven projectiles directly from ROM
// code, with no hard-coded addresses (verified on ALFE and ALFP).
const RomMotionInfo& discover_rom_motion(const std::uint8_t* rom, std::size_t rom_size) {
    static RomMotionInfo cache;
    if (cache.rom == rom && cache.rom_size == rom_size) return cache;
    cache = RomMotionInfo{};
    cache.rom = rom;
    cache.rom_size = rom_size;
    if (!rom || rom_size < 0x100u) return cache;
    const std::size_t limit = std::min(rom_size, kRomCodeScanLimit);

    // 1. Player::~Player() -> Player vtable + g_player IWRAM address.
    std::uint32_t found_gp = 0, found_vt = 0;
    for (std::size_t off = 0; off + 16u <= limit; off += 2u) {
        if (read16(rom + off) != 0xB538u || read16(rom + off + 2u) != 0x1C04u) continue;
        const std::uint16_t i2 = read16(rom + off + 4u);
        const std::uint16_t i3 = read16(rom + off + 6u);
        const std::uint16_t i4 = read16(rom + off + 8u);
        const std::uint16_t i5 = read16(rom + off + 10u);
        const std::uint16_t i6 = read16(rom + off + 12u);
        const std::uint16_t i7 = read16(rom + off + 14u);
        if ((i2 & 0xFF00u) != 0x4800u || i3 != 0x1C0Du || (i4 & 0xFF00u) != 0x4900u ||
            i5 != 0x6020u || i6 != 0x2000u || i7 != 0x6008u) {
            continue;
        }
        const std::size_t lit_vt = ((off + 8u) & ~std::size_t{3u}) + static_cast<std::size_t>(i2 & 0xFFu) * 4u;
        const std::size_t lit_gp = ((off + 12u) & ~std::size_t{3u}) + static_cast<std::size_t>(i4 & 0xFFu) * 4u;
        if (lit_vt + 4u > rom_size || lit_gp + 4u > rom_size) continue;
        const std::uint32_t vt = read32(rom + lit_vt);
        const std::uint32_t gp = read32(rom + lit_gp);
        if (!rom_pointer(vt) || (vt & 3u) != 0) continue;
        const std::size_t vo = vt - kRomBase;
        if (vo + 4u > rom_size) continue;
        // Relative vtable slot 0 must point right back to this Thumb destructor.
        const std::uint32_t vt0 = vt + static_cast<std::uint32_t>(read_i32(rom + vo));
        if (vt0 != ((kRomBase + static_cast<std::uint32_t>(off)) | 1u)) continue;
        if (gp < kIwramBase || gp + 4u > kIwramEnd || (gp & 3u) != 0) continue;
        if (found_gp != 0 && found_gp != gp) {
            found_gp = found_vt = 0;  // ambiguous
            break;
        }
        found_gp = gp;
        found_vt = vt;
    }
    cache.g_player_iwram = found_gp;
    cache.player_vtable = found_vt;

    // 2. Player::set_state (vt[10]) -> state_table[1] (Walk) and state_table[13] (Run).
    if (found_vt != 0) {
        const std::size_t vo = found_vt - kRomBase;
        if (vo + 44u <= rom_size) {
            const std::uint32_t vt10 = (found_vt + static_cast<std::uint32_t>(read_i32(rom + vo + 40u))) & ~1u;
            if (rom_pointer(vt10) && vt10 - kRomBase + 16u <= rom_size) {
                const std::size_t o10 = vt10 - kRomBase;
                const std::uint16_t w0 = read16(rom + o10);
                if ((w0 & 0xFF00u) == 0x4A00u) {  // ldr r2, [pc, #imm]
                    const std::size_t lit = ((o10 + 4u) & ~std::size_t{3u}) +
                                            static_cast<std::size_t>(w0 & 0xFFu) * 4u;
                    if (lit + 4u <= rom_size) {
                        std::uint32_t tbl = read32(rom + lit);
                        bool has_shift = false, has_ldr = false;
                        for (std::size_t k = 1u; k <= 5u && o10 + k * 2u + 2u <= rom_size; ++k) {
                            const std::uint16_t wk = read16(rom + o10 + k * 2u);
                            if (wk == 0x0089u) has_shift = true;        // lsls r1, r1, #2
                            else if ((wk & 0xFF00u) == 0x3200u) tbl += (wk & 0xFFu);  // adds r2, #imm
                            else if (wk == 0x5851u) { has_ldr = true; break; }  // ldr r1, [r2, r1]
                        }
                        if (has_shift && has_ldr && rom_pointer(tbl) && (tbl & 3u) == 0 &&
                            tbl - kRomBase + 14u * 4u <= rom_size) {
                            const std::size_t to = tbl - kRomBase;
                            const std::uint32_t st_walk = read32(rom + to + 1u * 4u);
                            const std::uint32_t st_run = read32(rom + to + 13u * 4u);
                            if (st_walk >= kIwramBase && st_walk < kIwramEnd &&
                                st_run >= kIwramBase && st_run < kIwramEnd) {
                                cache.state_walk_iwram = st_walk;
                                cache.state_run_iwram = st_run;
                                cache.state_stand_iwram = read32(rom + to);
                            }
                        }
                    }
                }
            }
        }
    }

    find_run_keys_and_exit(rom, rom_size, limit, &cache);

    // 3. Velocity-driven projectile update methods (KiBlast & Projectile subclasses):
    // both add 8.8 fixed-point velocity at [+0x40/+0x44] to pos at [+0x20/+0x24].
    const std::size_t proj_limit = std::min(rom_size, std::size_t{0x40000u});
    for (std::size_t off = 0x20u; off + 8u <= proj_limit; off += 2u) {
        const std::uint16_t w0 = read16(rom + off);
        const std::uint16_t w1 = read16(rom + off + 2u);
        const std::uint16_t w2 = read16(rom + off + 4u);
        const std::uint16_t w3 = read16(rom + off + 6u);
        std::size_t scan_back = 0;
        if (w0 == 0x6A21u && w1 == 0x6C22u && w2 == 0x1889u && w3 == 0x6221u) {
            scan_back = 0x40u;  // KiBlast::update: pos_x += vx
        } else if (w0 == 0x3040u && w2 == 0x6A21u && w3 == 0xC804u) {
            scan_back = 0x20u;  // Projectile::update: adds r0, #0x40; ...; ldr r1,[r4,#0x20]; ldmia r0!,{r2}
        }
        if (scan_back == 0) continue;
        for (std::size_t b = 2u; b <= scan_back && b <= off; b += 2u) {
            if ((read16(rom + off - b) & 0xFF00u) == 0xB500u) {  // push {..., lr}
                const std::uint32_t fn = (kRomBase + static_cast<std::uint32_t>(off - b)) | 1u;
                if (std::find(cache.proj_update_fns.begin(), cache.proj_update_fns.end(), fn) ==
                    cache.proj_update_fns.end()) {
                    cache.proj_update_fns.push_back(fn);
                }
                break;
            }
        }
    }
    return cache;
}

// Reads the live player actor directly from `*g_player` in IWRAM -> EWRAM.
void read_player_actor(const FrameSnapshot& s, FieldMemory* out) {
    if (!s.rom || s.rom_size < 0x100u) return;
    const RomMotionInfo& info = discover_rom_motion(s.rom, s.rom_size);
    if (info.g_player_iwram == 0) return;
    const std::uint32_t player_addr = read32(s.iwram.data() + (info.g_player_iwram - kIwramBase));
    if (player_addr < kEwramBase || player_addr + 0x48u > kEwramBase + kEwramSize || (player_addr & 3u) != 0) {
        return;
    }
    const std::uint8_t* obj = s.ewram.data() + (player_addr - kEwramBase);
    if (!rom_pointer(read32(obj))) return;
    const std::uint32_t piece = read32(obj + 0x3Cu);
    if (!rom_pointer(piece) || (piece & 3u) != 0) return;
    const std::size_t po = piece - kRomBase;
    if (po + 12u > s.rom_size) return;
    const int pw = s.rom[po + 2], ph = s.rom[po + 3];
    const std::uint16_t a0 = read16(s.rom + po + 4);
    const std::uint16_t a1 = read16(s.rom + po + 6);
    const std::uint32_t rec = read32(s.rom + po + 8);
    int dw = 0, dh = 0;
    if (!obj_dims(a0, a1, &dw, &dh) || dw != pw || dh != ph) return;
    if ((a0 & 0x0300u) != 0 || (a1 & 0x01FFu) != 0) return;
    const unsigned obj_mode = (a0 >> 10) & 3u;
    if (obj_mode >= 2u) return;
    if (!rom_pointer(rec) || (rec & 3u) != 0) return;
    const std::size_t ro = rec - kRomBase;
    if (ro + 8u > s.rom_size) return;
    const bool color256 = (a0 & 0x2000u) != 0;
    const std::uint32_t expected = static_cast<std::uint32_t>(color256 ? pw * ph : (pw * ph) / 2);
    const std::uint32_t kind = read32(s.rom + ro);
    const std::uint32_t dsz = read32(s.rom + ro + 4);
    if (kind > 2u || dsz != expected) return;

    const int sx = read_i32(obj + 0x40u);
    const int sy = read_i32(obj + 0x44u);
    const int ysort = read_i32(obj + 0x04u);
    if (std::abs((out->walk_y + sy + ph) - ysort) > 16) return;

    FieldSprite sp;
    sp.x = sx;
    sp.y = sy;
    sp.w = pw;
    sp.h = ph;
    sp.color256 = color256;
    sp.hflip = (a1 & 0x1000u) != 0;
    sp.vflip = (a1 & 0x2000u) != 0;
    sp.semi_transparent = obj_mode == 1u;
    sp.rom_record = rec;
    resolve_actor_rom_id(s, obj, piece, &sp);
    out->player = sp;
    out->has_player = true;

    if (info.state_walk_iwram != 0 && info.state_run_iwram != 0 &&
        player_addr + 0x190u <= kEwramBase + kEwramSize) {
        const std::uint8_t facing = obj[0x10u];
        const std::uint32_t st = read32(obj + 0x18u);
        const std::uint8_t sw = obj[0x154u], sh = obj[0x155u];
        const std::int32_t px = read_i32(obj + 0x158u);
        const std::int32_t py = read_i32(obj + 0x15Cu);
        const std::int32_t ws = read_i32(obj + 0x188u);
        const std::int32_t rs = read_i32(obj + 0x18Cu);
        if (facing < 4u && st >= kIwramBase && st < kIwramEnd &&
            sw >= 4u && sw <= 64u && sh >= 4u && sh <= 64u &&
            ws >= 0x40 && ws <= 0x800 && rs >= 0x80 && rs <= 0x1000) {
            out->motion.valid = true;
            out->motion.addr = player_addr;
            out->motion.state = st;
            out->motion.state_walk = info.state_walk_iwram;
            out->motion.state_run = info.state_run_iwram;
            out->motion.state_stand = info.state_stand_iwram;
            out->motion.state_exit = info.state_exit_iwram;
            out->motion.last_key = info.last_key_iwram;
            if (info.clock_iwram != 0) out->motion.clock = read32(s.iwram.data() + (info.clock_iwram - kIwramBase));
            out->motion.stride = read16(obj + 0x12u);
            out->motion.facing = facing;
            out->motion.size_w = sw;
            out->motion.size_h = sh;
            out->motion.pos_x = px;
            out->motion.pos_y = py;
            out->motion.walk_speed = ws;
            out->motion.run_speed = rs;
        }
    }
}

// A beam in the heap block at `at`: a class of the cartridge's, a place that agrees with the one on
// the screen beside it, one step along an axis, and the three pictures it is drawn with. Its owner
// is the last word that points into work RAM.
std::optional<FieldBeam> read_beam(const FrameSnapshot& s, std::uint32_t at, std::uint32_t size, const FieldMemory& m) {
    constexpr std::uint32_t kSmallest = 0x48, kLargest = 0x5C;
    constexpr int kScrolls = 12, kFarthest = 1024;  // px: a frame's scrolling, the longest beam
    if (size < kSmallest || size > kLargest) return std::nullopt;
    const std::uint8_t* o = s.ewram.data() + at;
    const auto word = [o](std::uint32_t w) { return read_i32(o + w); };
    const std::uint32_t pictures = read32(o + 0x0Cu), phase = o[0x10u];
    if (!rom_pointer(read32(o)) || pictures >> 16 != FieldBeam::kTiles * 32u || (pictures & 0xFFFFu) + FieldBeam::kTiles > 1024u || phase > 2u) return std::nullopt;
    if (o[0x08u] != 0x27u && o[0x08u] != 0x28u) return std::nullopt;
    FieldBeam b;
    b.addr = kEwramBase + at;
    b.vtable = read32(o);
    b.phase = static_cast<FieldBeam::Phase>(phase);
    b.stopped = o[0x11u] != 0;
    b.age = word(0x18u);
    b.x = word(0x1Cu);
    b.y = word(0x20u);
    if (b.x < 0 || b.y < 0 || b.x > 4096 || b.y > 4096 || b.age < 0) return std::nullopt;
    if (std::abs(b.x - word(0x24u) - m.walk_x) > kScrolls || std::abs(b.y - word(0x28u) - m.walk_y) > kScrolls) return std::nullopt;
    if (b.phase != FieldBeam::Gathered) {
        b.step_x = word(0x2Cu);
        b.step_y = word(0x30u);
        b.length = word(0x34u);
        if (std::abs(b.step_x) + std::abs(b.step_y) > 1 || b.length < -3 || b.length > kFarthest) return std::nullopt;
    }
    b.tile = static_cast<std::uint16_t>(pictures);
    b.kind_word = read32(o + 0x08u);
    b.phase_word = read32(o + 0x10u);
    int tables = 0;
    for (std::uint32_t w = 0x3Cu; w + 4u <= size && b.owner == 0; w += 4u) {
        const std::uint32_t p = read32(o + w);
        if (rom_pointer(p)) ++tables;
        else if (tables >= 2 && p >= kEwramBase && p < kEwramBase + kEwramSize && (p & 3u) == 0) b.owner = p;
    }
    if (b.owner == 0) return std::nullopt;
    return b;
}

// An 8x8 crackling lightning bolt (flying robot attack): four 8x8 256-colour tiles laid along one
// cardinal axis at 8 px intervals. Identified strictly by heap block structure on both ROMs.
std::optional<FieldBeam> read_bolt(const FrameSnapshot& s, std::uint32_t at, std::uint32_t size) {
    constexpr std::uint32_t kSmallest = 0x34, kLargest = 0x44;
    constexpr int kFarthest = 256;
    if (size < kSmallest || size > kLargest) return std::nullopt;
    const std::uint8_t* o = s.ewram.data() + at;
    const auto word = [o](std::uint32_t w) { return read_i32(o + w); };
    const std::uint32_t pictures = read32(o + 0x0Cu);
    if (!rom_pointer(read32(o)) || o[0x08u] != 0x28u) return std::nullopt;
    if (pictures >> 16 != FieldBeam::kBoltTiles * 32u || (pictures & 0xFFFFu) + FieldBeam::kBoltTiles > 1024u) return std::nullopt;
    const int bx = word(0x14u), by = word(0x18u);
    const int sx = word(0x1Cu), sy = word(0x20u);
    const int len = word(0x24u), max_len = word(0x30u);
    if (bx < 0 || by < 0 || bx > 4096 || by > 4096) return std::nullopt;
    if (std::abs(sx) + std::abs(sy) != 8 || (sx != 0 && sy != 0)) return std::nullopt;
    if (len < 8 || len > kFarthest || (len & 7) != 0 || max_len < len || max_len > kFarthest) return std::nullopt;
    if (!rom_pointer(read32(o + 0x28u))) return std::nullopt;
    const std::uint32_t owner = read32(o + 0x2Cu);
    if (owner < kEwramBase || owner >= kEwramBase + kEwramSize || (owner & 3u) != 0) return std::nullopt;
    const int y_sort = word(0x04u);
    const int y_end = by + (sy / 8) * len;
    if (y_sort < std::min(by, y_end) - 16 || y_sort > std::max(by, y_end) + 16) return std::nullopt;
    FieldBeam b;
    b.addr = kEwramBase + at;
    b.vtable = read32(o);
    b.owner = owner;
    b.bolt = true;
    b.piece_px = 8;
    b.tile = static_cast<std::uint16_t>(pictures);
    b.tile_count = FieldBeam::kBoltTiles;
    const std::uint16_t state = read16(o + 0x12u);
    b.phase = state == 0 ? FieldBeam::Fired : FieldBeam::LetGo;
    b.age = read16(o + 0x10u);
    // Piece coordinates in EWRAM are top-left of the first 8x8 tile; align the start along the
    // tile span and centre it across the bolt's thickness in all four directions.
    b.step_x = sx / 8;
    b.step_y = sy / 8;
    b.x = bx + (b.step_x == 0 ? 4 : (b.step_x < 0 ? 8 : 0));
    b.y = by + (b.step_y == 0 ? 4 : (b.step_y < 0 ? 8 : 0));
    b.length = len;
    return b;
}

// The game's heap, block by block.
struct FieldHeap {
    const FrameSnapshot& s;
    FieldMemory* out;
    const std::uint8_t* ram = s.ewram.data();
    const bool debug = env::flag("LOG2V_DEBUG_ACTORS");
    static constexpr int kObjVramBase = 0x10000;

    struct Block {
        std::uint32_t addr;  // offset inside EWRAM
        std::uint32_t size;
    };
    std::vector<Block> blocks{};
    std::unordered_map<std::uint32_t, std::uint32_t> alloc_size{};
    struct OamBox {
        int x, y, w, h;
    };
    std::vector<OamBox> live_oam{};  // the field's sprites on the screen

    // Every allocated block (header byte 6 == 1).
    void read_blocks(std::uint32_t layer_offset) {
        const auto ram_size = static_cast<std::uint32_t>(kEwramSize);
        // Walk backward from the known field-layer heap header to the heap start.
        std::uint32_t head = layer_offset - kHeapHeader;
        for (int step = 0; step < 2048; ++step) {
            const std::uint32_t prev = (read32(ram + head + 4) & 0xFFFFu) * 4u;
            if (prev == 0 || prev >= head) break;
            head = prev;
        }
        std::uint32_t p = head;
        for (int step = 0; step < 4096 && p + kHeapHeader < ram_size; ++step) {
            const std::uint32_t w0 = read32(ram + p);
            const std::uint32_t w1 = read32(ram + p + 4);
            const std::uint32_t next = (w0 & 0xFFFFu) * 4u;
            if (next <= p || next >= ram_size) break;
            const std::uint32_t sz = next - p - kHeapHeader;
            if ((w1 & 0x00FF0000u) == 0x00010000u && sz >= 4u) {
                blocks.push_back({p + kHeapHeader, sz});
                alloc_size[kEwramBase + p + kHeapHeader] = sz;
            }
            p = next;
        }
    }

    void read_beams() {
        for (const Block& b : blocks) {
            if (std::optional<FieldBeam> beam = read_beam(s, b.addr, b.size, *out)) {
                const auto owner = alloc_size.find(beam->owner);
                if (owner != alloc_size.end() && owner->second >= 0x100u) out->beams.push_back(*beam);
            } else if (std::optional<FieldBeam> bolt = read_bolt(s, b.addr, b.size)) {
                const auto owner = alloc_size.find(bolt->owner);
                if (owner != alloc_size.end() && owner->second >= 0x100u) out->beams.push_back(*bolt);
            }
        }
    }

    // Newly spawned player-owned velocity projectiles (KiBlast, scatter/energy balls).
    void read_thrown() {
        if (!out->motion.valid) return;
        const RomMotionInfo& info = discover_rom_motion(s.rom, s.rom_size);
        if (info.proj_update_fns.empty()) return;
        for (const Block& b : blocks) {
            if (b.size < 0x50u || b.size > 0xC0u) continue;
            const std::uint8_t* obj = ram + b.addr;
            if (obj[0x08u] != 0x28u && obj[0x08u] != 0x27u) continue;  // 0x27: a ball he lobs
            if (read32(obj + 0x1Cu) != out->motion.addr) continue;
            const std::uint8_t dir = obj[0x14u];
            if (dir >= 4u) continue;
            const std::uint32_t vt = read32(obj);
            if (!rom_pointer(vt) || (vt & 3u) != 0) continue;
            const std::size_t vo = vt - kRomBase;
            if (vo + 44u > s.rom_size) continue;
            const std::uint32_t vt10 = vt + static_cast<std::uint32_t>(read_i32(s.rom + vo + 40u));
            if (std::find(info.proj_update_fns.begin(), info.proj_update_fns.end(), vt10) ==
                info.proj_update_fns.end()) {
                if (!rom_pointer(vt10)) continue;
                FieldAttack& a = out->attacks.emplace_back();
                a.addr = kEwramBase + b.addr;
                a.vtable = vt;
                a.dir = dir;
                a.pos_x = read_i32(obj + 0x20u);
                a.pos_y = read_i32(obj + 0x24u);
                for (std::size_t w = 0; w < a.words.size() && 0x44u + 4u * w <= b.size; ++w) a.words[w] = read_i32(obj + 0x40u + 4u * w);
                continue;
            }
            if (obj[0x08u] != 0x28u) continue;
            const std::int32_t age = read_i32(obj + 0x48u);
            if (age < 0 || age > 2) continue;
            const std::int32_t vx = read_i32(obj + 0x40u);
            const std::int32_t vy = read_i32(obj + 0x44u);
            const std::int64_t spd2 =
                static_cast<std::int64_t>(vx) * vx + static_cast<std::int64_t>(vy) * vy;
            if (spd2 < 0x80LL * 0x80LL || spd2 > 0x1000LL * 0x1000LL) continue;
            FieldProjectile fp;
            fp.addr = kEwramBase + b.addr;
            fp.dir = dir;
            fp.pos_x = read_i32(obj + 0x20u);
            fp.pos_y = read_i32(obj + 0x24u);
            fp.vx = vx;
            fp.vy = vy;
            fp.age = age;
            out->projectiles.push_back(fp);
        }
    }

    // For deduplication and learning the live field manager pointer (+0x1C) without
    // hard-coding any IWRAM address.
    void read_live_oam() {
        for (int i = 0; i < 128; ++i) {
            const std::uint8_t* o = s.oam.data() + i * 8;
            const std::uint16_t a0 = read16(o), a1 = read16(o + 2), a2 = read16(o + 4);
            const bool affine = (a0 & 0x0100u) != 0;
            const bool bit9 = (a0 & 0x0200u) != 0;
            if (!affine && bit9) continue;
            if (((a0 >> 10) & 3u) >= 2u) continue;
            if (((a2 >> 10) & 3u) == 0u) continue;  // HUD/dialogue priority 0
            int w = 0, h = 0;
            if (!obj_dims(a0, a1, &w, &h)) continue;
            int x = a1 & 0x1FFu;
            if (x >= 256) x -= 512;
            int y = a0 & 0xFFu;
            if (y >= kScreenHeight) y -= 256;
            if (x + w <= 0 || x >= kScreenWidth || y + h <= 0 || y >= kScreenHeight) continue;
            live_oam.push_back({x, y, w, h});
        }
    }

    bool matches_oam(int sx, int sy, int w, int h) const {
            for (const OamBox& ob : live_oam) {
                if (ob.w == w && ob.h == h && std::abs(ob.x - sx) <= 4 && std::abs(ob.y - sy) <= 4) {
                    return true;
                }
            }
            return false;
    }

    static bool inside_screen(int sx, int sy, int w, int h) {
            return sx >= 0 && sx + w <= kScreenWidth && sy >= 0 && sy + h <= kScreenHeight;
    }

    void read_actors() {
        struct ActorCand {
            FieldSprite sp;
            std::uint32_t mgr = 0;
            bool ewram_fx = false;
            bool in_oam = false;
        };
        std::vector<ActorCand> cands;
        std::uint32_t live_mgr = 0;
        for (const Block& b : blocks) {
            if (b.size < 0x50u || b.size >= 0x1000u || b.size == 0x400u) continue;
            const std::uint8_t* obj = ram + b.addr;
            if (!rom_pointer(read32(obj))) continue;
            if ((read32(obj + 0x08u) & 0xFFu) != 0x28u) continue;
            // Normal actors point +0x1C at an IWRAM renderer singleton; while taking
            // damage (red hit-flash) the engine swaps +0x1C to a small EWRAM effect
            // wrapper object whose first word is a ROM vtable pointer.
            const std::uint32_t mgr = read32(obj + 0x1Cu);
            const bool iwram_mgr = (mgr >= kIwramBase && mgr < kIwramEnd);
            const bool ewram_fx =
                !iwram_mgr && mgr >= kEwramBase && mgr < kEwramBase + kEwramSize - 4u &&
                alloc_size.find(mgr) != alloc_size.end() &&
                rom_pointer(read32(ram + (mgr - kEwramBase)));
            if (!iwram_mgr && !ewram_fx) continue;
            const std::uint32_t buf = read32(obj + 0x30u);
            if (buf == kEwramBase + b.addr) continue;
            const auto bit = alloc_size.find(buf);
            if (bit == alloc_size.end() || bit->second < 0x40u || bit->second > 0x1000u) continue;

            const std::uint32_t piece = read32(obj + 0x3Cu);
            if (!rom_pointer(piece) || (piece & 3u) != 0) continue;
            const std::size_t po = piece - kRomBase;
            if (po + 12u > s.rom_size) continue;
            const int pw = s.rom[po + 2], ph = s.rom[po + 3];
            const std::uint16_t a0 = read16(s.rom + po + 4);
            const std::uint16_t a1 = read16(s.rom + po + 6);
            const std::uint32_t rec = read32(s.rom + po + 8);
            int dw = 0, dh = 0;
            if (!obj_dims(a0, a1, &dw, &dh) || dw != pw || dh != ph) continue;
            if ((a0 & 0x0300u) != 0 || (a1 & 0x01FFu) != 0) continue;
            const unsigned obj_mode = (a0 >> 10) & 3u;
            if (obj_mode >= 2u) continue;
            if (!rom_pointer(rec) || (rec & 3u) != 0) continue;
            const std::size_t ro = rec - kRomBase;
            if (ro + 8u > s.rom_size) continue;
            const bool color256 = (a0 & 0x2000u) != 0;
            const std::uint32_t expected = static_cast<std::uint32_t>(color256 ? pw * ph : (pw * ph) / 2);
            const std::uint32_t kind = read32(s.rom + ro);
            const std::uint32_t dsz = read32(s.rom + ro + 4);
            if (kind > 2u || dsz != expected) continue;

            const int sx = read_i32(obj + 0x40u);
            const int sy = read_i32(obj + 0x44u);
            const int ysort = read_i32(obj + 0x04u);
            if (std::abs((out->walk_y + sy + ph) - ysort) > 32) continue;

            ActorCand c;
            c.sp.x = sx;
            c.sp.y = sy;
            c.sp.w = pw;
            c.sp.h = ph;
            c.sp.color256 = color256;
            c.sp.hflip = (a1 & 0x1000u) != 0;
            c.sp.vflip = (a1 & 0x2000u) != 0;
            c.sp.semi_transparent = obj_mode == 1u;
            c.sp.rom_record = rec;
            c.sp.hit_flash = ewram_fx;
            resolve_actor_rom_id(s, obj, piece, &c.sp);
            c.mgr = iwram_mgr ? mgr : 0u;
            c.ewram_fx = ewram_fx;
            c.in_oam = matches_oam(sx, sy, pw, ph);
            if (c.in_oam && iwram_mgr) live_mgr = mgr;
            cands.push_back(c);
        }
        for (const ActorCand& c : cands) {
            const bool live =
                (live_mgr != 0 && c.mgr == live_mgr) || (c.ewram_fx && c.sp.char_id != 0);
            if (!live) continue;
            if (c.sp.char_id != 0) out->live_actors.push_back(c.sp);
            if (c.in_oam || inside_screen(c.sp.x, c.sp.y, c.sp.w, c.sp.h)) continue;
            out->field_sprites.push_back(c.sp);
            if (debug) {
                std::fprintf(stderr, "[actors] offscreen actor %dx%d at scr (%d,%d) rec=0x%08x\n",
                             c.sp.w, c.sp.h, c.sp.x, c.sp.y, c.sp.rom_record);
            }
        }
    }

    // Pickups keep their OBJ tile while OAM clips them. Both the graphic descriptor and
    // the placement must still agree with the live object's box.
    void read_pickups() {
        for (const Block& b : blocks) {
            if (b.size < 0x34u || b.size >= 0x100u) continue;
            const auto* obj = ram + b.addr;
            if (!rom_pointer(read32(obj)) || obj[8] != 0x28) continue;
            const auto tile = read16(obj + 0x0C);
            const auto graphic = read32(obj + 0x14), placement = read32(obj + 0x30);
            if (tile >= 1024 || !rom_pointer_aligned(graphic, s.rom_size, 16) ||
                !rom_pointer_aligned(placement, s.rom_size, 16)) continue;
            const auto* art = s.rom + (graphic - kRomBase);
            const auto* place = s.rom + (placement - kRomBase);
            const auto a0 = read16(obj + 0x10), a1 = read16(obj + 0x12);
            FieldSprite sp;
            if (read32(art + 8) != read32(obj + 0x10) || (a0 & 0x3F00u) != 0x2000u ||
                !obj_dims(a0, a1, &sp.w, &sp.h) || read_i32(art) != sp.w || read_i32(art + 4) != sp.h) continue;
            const int x = read_i32(obj + 0x18), y = read_i32(obj + 0x1C);
            if (x < 0 || y < 0 || x > 2048 - sp.w || y > 2048 - sp.h ||
                read_i32(place + 8) != x || read_i32(place + 12) != y ||
                read_i32(obj + 0x20) != x + sp.w || read_i32(obj + 0x24) != y + sp.h ||
                read_i32(obj + 4) != y + sp.h) continue;
            sp.x = x - out->walk_x;
            sp.y = y - out->walk_y;
            // The cached screen position can lead the displayed scroll during a step.
            if (matches_oam(sp.x, sp.y, sp.w, sp.h) || inside_screen(sp.x, sp.y, sp.w, sp.h)) continue;
            sp.vram_tile = tile;
            sp.hflip = (a1 & 0x1000u) != 0;
            sp.vflip = (a1 & 0x2000u) != 0;
            out->field_sprites.push_back(sp);
        }
    }

    // Boulders, save points, doors.
    void read_props() {
        for (const Block& b : blocks) {
            if (b.size < 0x28u || b.size >= 0x100u) continue;
            const std::uint8_t* obj = ram + b.addr;
            if (!rom_pointer(read32(obj))) continue;
            const int ysort = read_i32(obj + 0x04u);
            const std::uint32_t w0c = read32(obj + 0x0Cu);
            const std::uint32_t tile = w0c >> 16;
            if (tile >= 1024u) continue;
            const std::uint32_t cnt = read32(obj + 0x10u);
            if (cnt < 1u || cnt > 16u) continue;
            const std::uint32_t rptr = read32(obj + 0x14u);
            if (!rom_pointer(rptr) || (rptr & 3u) != 0) continue;
            const std::size_t ro = rptr - kRomBase;
            if (ro + 24u > s.rom_size) continue;
            const int x0 = read_i32(obj + 0x18u);
            const int y0 = read_i32(obj + 0x1Cu);
            const int x1 = read_i32(obj + 0x20u);
            const int y1 = read_i32(obj + 0x24u);
            if (x0 < 0 || y0 < 0 || x1 <= x0 || y1 <= y0 || x1 > 2048 || y1 > 2048 || y1 != ysort) {
                continue;
            }
            const int rx0 = read_i32(s.rom + ro);
            const int ry0 = read_i32(s.rom + ro + 4);
            const int rx1 = read_i32(s.rom + ro + 8);
            const int ry1 = read_i32(s.rom + ro + 12);
            const int w = x1 - x0, h = y1 - y0;
            if (rx1 - rx0 != w || ry1 - ry0 != h) continue;
            const std::uint16_t a0 = read16(s.rom + ro + 16);
            const std::uint16_t a1 = read16(s.rom + ro + 18);
            int dw = 0, dh = 0;
            if (!obj_dims(a0, a1, &dw, &dh) || dw != w || dh != h) continue;
            if ((a0 & 0x0300u) != 0) continue;
            const unsigned obj_mode = (a0 >> 10) & 3u;
            if (obj_mode >= 2u) continue;

            const int sx = x0 - out->walk_x;
            const int sy = y0 - out->walk_y;
            if (matches_oam(sx, sy, w, h) || inside_screen(sx, sy, w, h)) continue;

            const bool color256 = (a0 & 0x2000u) != 0;
            const int nbytes = color256 ? w * h : (w * h) / 2;
            const int base_off = static_cast<int>(tile) * 32;
            bool any_px = false;
            for (int k = 0; k < nbytes; ++k) {
                if (s.vram[kObjVramBase + ((base_off + k) & 0x7FFF)] != 0) {
                    any_px = true;
                    break;
                }
            }
            if (!any_px) continue;

            FieldSprite sp;
            sp.x = sx;
            sp.y = sy;
            sp.w = w;
            sp.h = h;
            sp.color256 = color256;
            sp.hflip = (a1 & 0x1000u) != 0;
            sp.vflip = (a1 & 0x2000u) != 0;
            sp.semi_transparent = obj_mode == 1u;
            sp.vram_tile = static_cast<std::uint16_t>(tile);
            sp.prop_record = rptr;
            out->field_sprites.push_back(sp);
            if (debug) {
                std::fprintf(stderr, "[actors] offscreen prop %dx%d at scr (%d,%d) vram=0x%03x\n",
                             sp.w, sp.h, sp.x, sp.y, sp.vram_tile);
            }
        }
    }

    // The bobbing numbers of level gates. No own coordinates in EWRAM: +0x10 points
    // to the gate prop, +0x14 to a ROM record with its centre, +0x0C holds its OBJ
    // tile, and it sorts at gate y1 + 1 (verified on areas 4/5, 4/51, 8/15, 10/1, 13/5).
    void read_gate_numbers() {
        for (const Block& b : blocks) {
            if (b.size < 0x18u || b.size >= 0x40u) continue;
            const std::uint8_t* obj = ram + b.addr;
            const std::uint32_t gate_at = read32(obj + 0x10u), rec = read32(obj + 0x14u);
            if (!rom_pointer(read32(obj)) || (read32(obj + 0x08u) & 0xFFu) != 0x28u || !rom_pointer(rec) || (rec & 3u) != 0) continue;
            const auto gate_block = alloc_size.find(gate_at);
            if (gate_block == alloc_size.end() || gate_block->second < 0x28u) continue;
            const std::uint8_t* gate = ram + (gate_at - kEwramBase);
            // The number delegates visibility to its gate, which keeps its work RAM
            // block after breaking with +0x10 cleared to 0 (and tile 0xFFFF unloaded).
            const std::uint32_t gate_cnt = read32(gate + 0x10u);
            if (gate_cnt < 1u || gate_cnt > 16u || (read32(gate + 0x0Cu) >> 16) >= 1024u) continue;
            const int x0 = read_i32(gate + 0x18u), y0 = read_i32(gate + 0x1Cu);
            const int x1 = read_i32(gate + 0x20u), y1 = read_i32(gate + 0x24u);
            if (!rom_pointer(read32(gate)) || read_i32(gate + 0x04u) != y1 || read_i32(obj + 0x04u) != y1 + 1) continue;
            const std::size_t ro = rec - kRomBase;
            if (ro + 4u > s.rom_size) continue;
            const int cx = read16(s.rom + ro), cy = read16(s.rom + ro + 2);
            if (std::abs(2 * cx - x0 - x1) > 4 || cy <= y0 || cy >= y1) continue;
            const std::uint32_t num_tile = read16(obj + 0x0Cu);
            if (num_tile >= 1024u) continue;

            constexpr int kSwing = 4;           // px to either side
            constexpr double kPeriod = 216.0;   // frames
            FieldSprite sp;
            sp.w = 32;
            sp.h = 16;
            sp.x = cx - sp.w / 2 - out->walk_x;
            sp.y = cy - sp.h / 2 - out->walk_y;
            const bool drawn = std::any_of(live_oam.begin(), live_oam.end(), [&](const OamBox& o) {
                return o.w == sp.w && o.h == sp.h && std::abs(o.x - sp.x) <= 2 && std::abs(o.y - sp.y) <= 2 * kSwing;
            });
            if (drawn || inside_screen(sp.x, sp.y, sp.w, sp.h)) continue;
            const int base_off = static_cast<int>(num_tile) * 32;
            bool any_px = false;
            for (int k = 0; k < sp.w * sp.h; ++k) {
                if (s.vram[kObjVramBase + ((base_off + k) & 0x7FFF)] != 0) {
                    any_px = true;
                    break;
                }
            }
            if (!any_px) continue;
            sp.y += static_cast<int>(std::lround(kSwing * std::sin(6.283185307179586 * static_cast<double>(s.frame % 216u) / kPeriod)));
            sp.color256 = true;
            sp.vram_tile = static_cast<std::uint16_t>(num_tile);
            sp.prop_record = read32(gate + 0x14u);
            out->field_sprites.push_back(sp);
            if (debug) std::fprintf(stderr, "[actors] offscreen number at scr (%d,%d) vram=0x%03x\n", sp.x, sp.y, sp.vram_tile);
        }
    }
};

// Reads off-screen actors and static props from the EWRAM heap on both ROMs:
//   - Dynamic actors: block 0x50..0xFFF (!= 0x400), ROM vtable, +0x08 == 0x28,
//     IWRAM manager (or EWRAM hit-flash wrapper) at +0x1C, sprite buffer at
//     +0x30, 12-byte ROM piece at +0x3C, screen (x,y) at +0x40/+0x44 matching ysort.
//   - Static props: block 0x28..0xFF, ROM vtable, OBJ tile in (+0x0C >> 16),
//     count 1..16 at +0x10, ROM table at +0x14 matching world box (+0x18..+0x24).
// On-screen and live-OAM sprites are skipped so GBA OAM stays authoritative.
void read_field_sprites(const FrameSnapshot& s, std::uint32_t layer_offset, FieldMemory* out) {
    if (!s.rom || s.rom_size < 0x100) return;
    FieldHeap heap{s, out};
    heap.read_blocks(layer_offset);
    heap.read_beams();
    heap.read_thrown();
    if (env::flag("LOG2V_NO_OFFSCREEN_ACTORS")) return;
    heap.read_live_oam();
    heap.read_actors();
    heap.read_props();
    heap.read_pickups();
    heap.read_gate_numbers();
}

// The object at `at` looks like one of the field's layers, for a BG not in
// `seen` (which it joins).
bool layer_at(const std::uint8_t* ram, std::uint32_t at, unsigned* seen) {
    const std::uint8_t bg = ram[at + 4];
    if (bg > 3 || (*seen & (1u << bg)) != 0) return false;
    for (std::uint32_t slot = 0; slot < 4; ++slot) {
        const std::uint32_t p = read32(ram + at + 0x0C + slot * 4);
        if (rom_pointer(p)) continue;
        const std::uint32_t cache = kEwramBase + at + kLayerHeader;
        if (p < cache || p >= cache + 4 * kChunkBytes || (p - cache) % kChunkBytes != 0) {
            return false;
        }
    }
    for (const std::uint32_t field : {0x20u, 0x24u}) {
        const auto origin = static_cast<std::int32_t>(read32(ram + at + field));
        if (origin < -1 || origin > kWalkCells / 32) return false;
    }
    *seen |= 1u << bg;
    return true;
}

// The copy of a 9-bit scroll register whose 512 px chunk window, starting at
// chunk `origin`, holds the whole screen.
bool unwrap_scroll(int reg, int origin, int screen, int* out) {
    for (int k = -1; k <= kWalkCells / 64; ++k) {
        const int v = (reg & 0x1FF) + 512 * k;
        if (v >= origin * 256 && v + screen <= origin * 256 + 512) {
            *out = v;
            return true;
        }
    }
    return false;
}

// Walk map origin equals BG0's position. Each BG sits 0 or 64 px per index from
// it (docs/game-format.md: ROM layer descriptor holds 0x10000 per offset axis);
// when BG0 is absent, derive the step from the other valid layers.
bool walk_position(const FieldMemory& m, unsigned present, int* x, int* y) {
    if ((present & 1u) != 0) {
        if (!m.layers[0].valid) return false;
        *x = m.layers[0].map_x;
        *y = m.layers[0].map_y;
        return true;
    }
    int first = -1, step_x = 0, step_y = 0;
    bool stepped = false;
    for (int bg = 1; bg < 4; ++bg) {
        const FieldLayer& l = m.layers[static_cast<std::size_t>(bg)];
        if (!l.valid) continue;
        if (first < 0) {
            first = bg;
            continue;
        }
        const FieldLayer& f = m.layers[static_cast<std::size_t>(first)];
        const int dx = l.map_x - f.map_x, dy = l.map_y - f.map_y, n = bg - first;
        if (dx % n != 0 || dy % n != 0) return false;
        if (stepped && (dx / n != step_x || dy / n != step_y)) return false;
        step_x = dx / n;
        step_y = dy / n;
        stepped = true;
    }
    for (const int step : {step_x, step_y}) {
        if (step != 0 && step != 64) return false;
    }
    if (!stepped) return false;
    const FieldLayer& f = m.layers[static_cast<std::size_t>(first)];
    *x = f.map_x - first * step_x;
    *y = f.map_y - first * step_y;
    return true;
}

}  // namespace

// Finds the live walk map in EWRAM via the three consecutive 0x2000-byte map
// pointers in IWRAM (loaded, auxiliary, live). Needed when a cutscene plays on
// another map while the field's layer objects wait on the heap.
std::uint32_t live_walk_map(const FrameSnapshot& s) {
    const auto map_block = [&s](std::uint32_t p) {
        if (p < kEwramBase + kHeapHeader || p > kEwramBase + kEwramSize - kWalkBytes || (p & 3u) != 0) return false;
        const std::uint32_t at = p - kEwramBase;
        const std::uint8_t* header = s.ewram.data() + at - kHeapHeader;
        return (read32(header) & 0xFFFFu) * 4u == at + kWalkBytes && (read32(header + 4) & 0x00FF0000u) == 0x00010000u;
    };
    for (std::size_t o = 0; o + 12 <= s.iwram.size(); o += 4) {
        const std::uint32_t live = read32(s.iwram.data() + o + 8);
        if (map_block(live) && map_block(read32(s.iwram.data() + o)) && map_block(read32(s.iwram.data() + o + 4))) {
            return live - kEwramBase;
        }
    }
    return 0;
}

FieldBeam::Line FieldBeam::line() const {
    const auto reach = static_cast<float>(std::max(length, 0));
    const auto px = static_cast<float>(x), py = static_cast<float>(y);
    if (!turned()) {
        const auto dx = static_cast<float>(step_x), dy = static_cast<float>(step_y);
        return {px, py, px + dx * reach, py + dy * reach};
    }
    const float dx = std::cos(angle()), dy = std::sin(angle());
    // Fired, its near end stays; let go, its far end.
    const float back = phase == LetGo ? reach - static_cast<float>(short_of()) : static_cast<float>(along());
    const Line near{px - dx * back, py - dy * back, 0, 0};
    return {near.x0, near.y0, near.x0 + dx * reach, near.y0 + dy * reach};
}

std::uint16_t rom_char_id(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t cdef_ptr) {
    const RomCharTable& chars = discover_rom_chars(rom, rom_size);
    const auto it = chars.cdef_to_cid.find(cdef_ptr);
    return it == chars.cdef_to_cid.end() ? 0u : it->second;
}

void read_field_memory(const FrameSnapshot& s, FieldMemory* out) {
    out->found = false;
    out->live_actors.clear();
    out->field_sprites.clear();
    out->beams.clear();
    out->projectiles.clear();
    out->attacks.clear();
    out->motion = {};
    out->has_player = false;
    for (FieldLayer& layer : out->layers) layer.valid = false;
    const std::uint8_t* ram = s.ewram.data();
    const auto ram_size = static_cast<std::uint32_t>(kEwramSize);
    for (std::uint32_t o = kHeapHeader; o + kLayerStride + kWalkBytes <= ram_size; o += 4) {
        const std::uint32_t cls = read32(ram + o);
        if (!rom_pointer(cls)) continue;
        // Each BG layer is an allocated kLayerStride block; heap fragmentation
        // after transitions can separate layers, so anchor on the layer before
        // the walk map and walk the heap backward to gather the rest.
        const std::uint32_t lw0 = read32(ram + o - kHeapHeader);
        const std::uint32_t lw1 = read32(ram + o - kHeapHeader + 4);
        const std::uint32_t lnext = (lw0 & 0xFFFFu) * 4u;
        if ((lw1 & 0x00FF0000u) != 0x00010000u || lnext != o + kLayerStride - kHeapHeader) {
            continue;
        }
        unsigned seen = 0;
        if (!layer_at(ram, o, &seen)) continue;

        // Walk forward along the heap to the 0x2000-byte walk map, skipping
        // fragmented blocks in between; stop if another layer of this class appears.
        std::uint32_t walk = o + kLayerStride;
        std::uint32_t linked_to = o - kHeapHeader;
        bool linked = false;
        for (int block = 0; block < 256 && walk + kWalkBytes <= ram_size; ++block) {
            const std::uint32_t ww0 = read32(ram + walk - kHeapHeader);
            const std::uint32_t ww1 = read32(ram + walk - kHeapHeader + 4);
            const std::uint32_t next = (ww0 & 0xFFFFu) * 4u;
            const std::uint32_t prev = (ww1 & 0xFFFFu) * 4u;
            const bool alloc = (ww1 & 0x00FF0000u) == 0x00010000u;
            if (prev != linked_to || next <= walk || next > ram_size) break;
            if (alloc && next == walk + kWalkBytes) {
                linked = true;
                break;
            }
            if (alloc && next == walk + kLayerStride - kHeapHeader && read32(ram + walk) == cls) {
                break;
            }
            linked_to = walk - kHeapHeader;
            walk = next + kHeapHeader;
        }
        if (!linked) continue;

        std::vector<std::uint32_t> layer_addrs;
        layer_addrs.push_back(o);
        std::uint32_t cur = o - kHeapHeader;
        for (int step = 0; step < 256 && layer_addrs.size() < 4; ++step) {
            const std::uint32_t prev = (read32(ram + cur + 4) & 0xFFFFu) * 4u;
            if (prev == 0 || prev >= cur) break;
            cur = prev;
            const std::uint32_t pw0 = read32(ram + cur);
            const std::uint32_t pw1 = read32(ram + cur + 4);
            const std::uint32_t pnext = (pw0 & 0xFFFFu) * 4u;
            const std::uint32_t addr = cur + kHeapHeader;
            if ((pw1 & 0x00FF0000u) == 0x00010000u && pnext == addr + kLayerStride - kHeapHeader &&
                read32(ram + addr) == cls && layer_at(ram, addr, &seen)) {
                layer_addrs.push_back(addr);
            }
        }

        bool bg0_lost = false;
        for (const std::uint32_t at : layer_addrs) {
            const int bg = ram[at + 4];
            FieldLayer& layer = out->layers[static_cast<std::size_t>(bg)];
            const auto ox = static_cast<std::int32_t>(read32(ram + at + 0x20));
            const auto oy = static_cast<std::int32_t>(read32(ram + at + 0x24));
            if (!unwrap_scroll(s.bg[bg].hofs, ox, kScreenWidth, &layer.map_x) ||
                !unwrap_scroll(s.bg[bg].vofs, oy, kScreenHeight, &layer.map_y)) {
                bg0_lost = bg0_lost || bg == 0;  // mid-transition: the window does not hold the screen
                continue;
            }
            layer.origin_x = ox;
            layer.origin_y = oy;
            // The resource naming the whole map (+0x14/+0x15 its size in
            // chunks, +0x18 the chunks: FieldChunks.h).
            layer.resource = read32(ram + at + 0x08);
            layer.parallax = false;
            layer.map_cols = layer.map_rows = 0;
            layer.map_chunks.clear();
            if (s.rom && rom_pointer(layer.resource) && layer.resource - kRomBase + 0x18 <= s.rom_size) {
                const std::size_t r = layer.resource - kRomBase;
                const int cols = s.rom[r + 0x14], rows = s.rom[r + 0x15];
                if (cols > 0 && rows > 0 && cols * rows <= 256 &&
                    r + 0x18 + static_cast<std::size_t>(cols * rows) * 4 <= s.rom_size) {
                    // Scroll rates (+0x04/+0x08) are 0x400 (1:1) on terrain layers;
                    // other rates are parallax backdrops or static overlays.
                    layer.parallax = read32(s.rom + r + 0x04) != 0x400u ||
                                     read32(s.rom + r + 0x08) != 0x400u;
                    layer.map_cols = cols;
                    layer.map_rows = rows;
                    for (int i = 0; i < cols * rows; ++i) {
                        const std::uint32_t p = read32(s.rom + r + 0x18 + static_cast<std::size_t>(i) * 4);
                        layer.map_chunks.push_back(rom_pointer(p) ? p : 0);
                    }
                }
            }
            for (std::uint32_t slot = 0; slot < 4; ++slot) {
                const std::uint32_t p = read32(ram + at + 0x0C + slot * 4);
                auto& chunk = layer.chunks[slot];
                if (rom_pointer(p)) {
                    chunk.fill(0);
                    continue;
                }
                const std::uint8_t* src = ram + (p - kEwramBase);
                for (int i = 0; i < kChunkEntries; ++i) {
                    chunk[static_cast<std::size_t>(i)] = static_cast<std::uint16_t>(src[2 * i] | (src[2 * i + 1] << 8));
                }
            }
            layer.valid = true;
        }
        if (bg0_lost || !walk_position(*out, seen, &out->walk_x, &out->walk_y)) {
            for (FieldLayer& layer : out->layers) layer.valid = false;
            return;
        }
        const std::uint32_t live = live_walk_map(s);
        std::memcpy(out->walk.data(), ram + (live ? live : walk), kWalkBytes);
        out->rom = s.rom;
        out->rom_size = s.rom_size;
        out->found = true;
        read_player_actor(s, out);
        read_field_sprites(s, o, out);
        return;
    }
}

}  // namespace log2v
