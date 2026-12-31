#include "gba/FieldPalette.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "core/Env.h"

namespace log2v {
namespace {

constexpr std::uint32_t kEwramHeapHeader = 8u;

inline std::uint16_t read16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (p[1] << 8));
}

inline std::uint32_t read32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

inline bool rom_pointer(std::uint32_t v) { return v >= 0x08000000u && v < 0x0A000000u; }

inline void unpack5(std::uint16_t c, int out[3]) {
    out[0] = c & 31;
    out[1] = (c >> 5) & 31;
    out[2] = (c >> 10) & 31;
}

struct Range5 {
    int min_c[3] = {31, 31, 31};
    int max_c[3] = {0, 0, 0};
    int hi_bit_set = 0;
};

Range5 palette_range(const std::uint8_t* pal512) {
    Range5 r;
    for (int i = 1; i < 256; ++i) {
        const std::uint16_t w = read16(pal512 + i * 2);
        if (w & 0x8000u) ++r.hi_bit_set;
        int c[3];
        unpack5(w, c);
        for (int k = 0; k < 3; ++k) {
            if (c[k] < r.min_c[k]) r.min_c[k] = c[k];
            if (c[k] > r.max_c[k]) r.max_c[k] = c[k];
        }
    }
    return r;
}

bool is_full_range(const Range5& r) {
    return r.hi_bit_set <= 4 &&
           r.min_c[0] <= 2 && r.min_c[1] <= 2 && r.min_c[2] <= 2 &&
           r.max_c[0] >= 29 && r.max_c[1] >= 29 && r.max_c[2] >= 29;
}

int exact_color_matches(const std::uint8_t* a, const std::uint8_t* b) {
    int eq = 0;
    for (int i = 1; i < 256; ++i) {
        if ((read16(a + i * 2) & 0x7FFFu) == (read16(b + i * 2) & 0x7FFFu)) ++eq;
    }
    return eq;
}

struct LinearFit {
    bool ok = false;
    float scale[3] = {1.0f, 1.0f, 1.0f};
    float bias[3] = {0.0f, 0.0f, 0.0f};  // in [0, 1] RGB units
    float mae = 999.0f;                  // in 5-bit [0..31] channel units
};

// Fits per-channel linear transform pram[i] ≈ a * master[i] + b across indices
// 1..255. Returns ok=true iff `pram` is a clean fade/tint of `master`.
LinearFit fit_linear_fade(const std::uint8_t* master512, const std::uint8_t* pram512) {
    LinearFit res;
    double sx[3] = {}, sy[3] = {}, sxx[3] = {}, sxy[3] = {};
    constexpr double kN = 255.0;
    for (int i = 1; i < 256; ++i) {
        int m[3], p[3];
        unpack5(read16(master512 + i * 2), m);
        unpack5(read16(pram512 + i * 2), p);
        for (int k = 0; k < 3; ++k) {
            sx[k] += m[k];
            sy[k] += p[k];
            sxx[k] += m[k] * m[k];
            sxy[k] += m[k] * p[k];
        }
    }
    float a[3], b[3];
    for (int k = 0; k < 3; ++k) {
        const double mx = sx[k] / kN;
        const double my = sy[k] / kN;
        const double vx = sxx[k] - sx[k] * mx;
        if (vx < 25.0) return res;  // degenerate master palette
        const double ak = (sxy[k] - sx[k] * my) / vx;
        const double bk = my - ak * mx;
        if (ak < -0.03 || ak > 1.06 || bk < -1.2 || bk > 32.2) return res;
        a[k] = static_cast<float>(ak);
        b[k] = static_cast<float>(bk);
    }
    double err_sum = 0.0;
    int within = 0;
    for (int i = 1; i < 256; ++i) {
        int m[3], p[3];
        unpack5(read16(master512 + i * 2), m);
        unpack5(read16(pram512 + i * 2), p);
        for (int k = 0; k < 3; ++k) {
            const double pred = std::clamp(static_cast<double>(a[k]) * m[k] + b[k], 0.0, 31.0);
            const double e = std::abs(p[k] - pred);
            err_sum += e;
            if (e <= 1.65) ++within;
        }
    }
    const float mae = static_cast<float>(err_sum / (255.0 * 3.0));
    if (mae > 0.72f || within < 718) return res;  // >= ~94% of 765 channels within 1.65

    res.ok = true;
    res.mae = mae;
    for (int k = 0; k < 3; ++k) {
        res.scale[k] = std::clamp(a[k], 0.0f, 1.0f);
        res.bias[k] = std::clamp(b[k] / 31.0f, 0.0f, 1.0f);
    }
    return res;
}

bool is_meaningful_fade(const float scale[3], const float bias[3]) {
    for (int k = 0; k < 3; ++k) {
        if (std::abs(scale[k] - 1.0f) > 0.015f || std::abs(bias[k]) > 0.012f) return true;
    }
    return false;
}

// A near-solid PRAM (the first frames of a fade from white or to black)
// fits no line through 255 points with any confidence, but it is still that
// line: every channel squeezed into [min, max]. Its range is the fade.
bool fit_flat_fade(const std::uint8_t* pram512, float scale[3], float bias[3]) {
    const Range5 r = palette_range(pram512);
    for (int k = 0; k < 3; ++k) {
        if (r.max_c[k] - r.min_c[k] > 4) return false;
    }
    for (int k = 0; k < 3; ++k) {
        scale[k] = static_cast<float>(r.max_c[k] - r.min_c[k]) / 31.0f;
        bias[k] = static_cast<float>(r.min_c[k]) / 31.0f;
    }
    return true;
}

}  // namespace

bool find_rom_field_palette(const std::uint8_t* rom, std::size_t rom_size,
                            std::size_t* bg_offset, std::size_t* obj_offset) {
    if (!rom || rom_size < 1024) return false;
    // Literal pools are word aligned: [BG ptr][OBJ ptr][0x05000200]. Both
    // targets must be palettes that span the full 5-bit range (an unfaded
    // palette); each build has one such pair, loaded from two places.
    constexpr std::uint32_t kObjPram = 0x05000200u;
    std::size_t best_bg = 0, best_obj = 0;
    int best_hits = 0, other_pairs = 0;
    auto full_palette = [&](std::uint32_t ptr) -> bool {
        const std::size_t off = ptr - 0x08000000u;
        return (ptr & 1u) == 0 && off + 512u <= rom_size && is_full_range(palette_range(rom + off));
    };
    for (std::size_t off = 8; off + 4 <= rom_size; off += 4) {
        if (read32(rom + off) != kObjPram) continue;
        const std::uint32_t bg = read32(rom + off - 8), obj = read32(rom + off - 4);
        if (!rom_pointer(bg) || !rom_pointer(obj)) continue;
        if (!full_palette(bg) || !full_palette(obj)) continue;
        const std::size_t bg_off = bg - 0x08000000u, obj_off = obj - 0x08000000u;
        if (best_hits > 0 && bg_off == best_bg && obj_off == best_obj) {
            ++best_hits;
        } else if (best_hits == 0) {
            best_bg = bg_off;
            best_obj = obj_off;
            best_hits = 1;
        } else {
            ++other_pairs;
        }
    }
    // A second, different pair would make the choice a guess: fall back.
    if (best_hits == 0 || other_pairs > 0) return false;
    *bg_offset = best_bg;
    *obj_offset = best_obj;
    return true;
}

const ResolvedPalette& FieldPaletteResolver::resolve(const FrameSnapshot& snapshot) {
    if (last_valid_ && snapshot.rom == last_rom_ && snapshot.rom_size == last_rom_size_ &&
        std::memcmp(snapshot.palette.data(), last_pram_.data(), kPaletteSize) == 0) {
        return last_result_;
    }

    if (snapshot.rom != last_rom_ || snapshot.rom_size != last_rom_size_) {
        rom_offsets_.clear();
        cached_valid_[0] = cached_valid_[1] = false;
        last_rom_ = snapshot.rom;
        last_rom_size_ = snapshot.rom_size;
        rom_field_searched_ = false;
    }
    if (!rom_field_searched_) {
        rom_field_searched_ = true;
        std::size_t bg_off = 0, obj_off = 0;
        rom_field_valid_ = find_rom_field_palette(snapshot.rom, snapshot.rom_size, &bg_off, &obj_off);
        if (rom_field_valid_) {
            std::memcpy(rom_field_.data(), snapshot.rom + bg_off, 512);
            std::memcpy(rom_field_.data() + 512, snapshot.rom + obj_off, 512);
        }
        if (env::profile()) {
            if (rom_field_valid_) {
                std::fprintf(stderr, "[palette] field palette in ROM: BG 0x%zx, OBJ 0x%zx\n",
                             bg_off, obj_off);
            } else {
                std::fprintf(stderr, "[palette] no field palette in ROM: PRAM-based fallback\n");
            }
        }
    }

    ResolvedPalette out;
    out.master = snapshot.palette;
    if (rom_field_valid_) {
        out.from_rom = true;
        resolve_half_rom(snapshot, 0, out.master.data(), &out.bg_faded, out.bg_scale, out.bg_bias);
        resolve_half_rom(snapshot, 1, out.master.data() + 512, &out.obj_faded, out.obj_scale,
                         out.obj_bias);
    } else {
        resolve_half(snapshot, 0, out.master.data(), &out.bg_faded, out.bg_scale, out.bg_bias);
        resolve_half(snapshot, 1, out.master.data() + 512, &out.obj_faded, out.obj_scale,
                     out.obj_bias);
    }

    last_pram_ = snapshot.palette;
    last_result_ = out;
    last_valid_ = true;
    return last_result_;
}

void FieldPaletteResolver::resolve_half_rom(const FrameSnapshot& snapshot, int half,
                                            std::uint8_t* master_out, bool* faded_out,
                                            float scale_out[3], float bias_out[3]) const {
    const std::uint8_t* pram = snapshot.palette.data() + static_cast<std::size_t>(half) * 512;
    const std::uint8_t* field = rom_field_.data() + static_cast<std::size_t>(half) * 512;
    scale_out[0] = scale_out[1] = scale_out[2] = 1.0f;
    bias_out[0] = bias_out[1] = bias_out[2] = 0.0f;
    // Unfaded field frame: copy PRAM directly (entry 0 and bit 15 do not affect signatures).
    if (exact_color_matches(field, pram) == 255) {
        *faded_out = false;
        std::memcpy(master_out, pram, 512);
        return;
    }
    // Faded frame: keep the ROM palette for signatures and fit the model tint.
    *faded_out = true;
    std::memcpy(master_out, field, 512);
    master_out[0] = pram[0];
    master_out[1] = pram[1];
    const LinearFit fit = fit_linear_fade(field, pram);
    if (fit.ok) {
        for (int k = 0; k < 3; ++k) {
            scale_out[k] = fit.scale[k];
            bias_out[k] = fit.bias[k];
        }
    } else if (!fit_flat_fade(pram, scale_out, bias_out)) {
        scale_out[0] = scale_out[1] = scale_out[2] = 1.0f;
        bias_out[0] = bias_out[1] = bias_out[2] = 0.0f;
    }
}

bool FieldPaletteResolver::resolve_half(const FrameSnapshot& snapshot, int half,
                                        std::uint8_t* master_out, bool* faded_out,
                                        float scale_out[3], float bias_out[3]) {
    const std::uint8_t* pram = snapshot.palette.data() + static_cast<std::size_t>(half) * 512;
    *faded_out = false;
    scale_out[0] = scale_out[1] = scale_out[2] = 1.0f;
    bias_out[0] = bias_out[1] = bias_out[2] = 0.0f;

    // 1. Check the cached unfaded master palette first (O(256), handles 99.9%
    //    of frames including every step of fade-in, fade-out and flashes).
    if (cached_valid_[half]) {
        const int eq = exact_color_matches(cached_[half].data(), pram);
        if (eq >= 250) {
            std::memcpy(master_out, pram, 512);
            return true;
        }
        const LinearFit fit = fit_linear_fade(cached_[half].data(), pram);
        if (fit.ok && is_meaningful_fade(fit.scale, fit.bias)) {
            std::memcpy(master_out, cached_[half].data(), 512);
            *faded_out = true;
            for (int k = 0; k < 3; ++k) {
                scale_out[k] = fit.scale[k];
                bias_out[k] = fit.bias[k];
            }
            return true;
        }
    }

    // 2. If PRAM itself spans full dynamic range on all three channels, it is
    //    unfaded: record it as the current master palette.
    const Range5 pr = palette_range(pram);
    if (is_full_range(pr)) {
        std::memcpy(cached_[half].data(), pram, 512);
        cached_valid_[half] = true;
        std::memcpy(master_out, pram, 512);
        return true;
    }

    // 3. Cold-start mid-fade (e.g. resuming a saved state during a fade-in or
    //    white flash): check EWRAM for an active palette fade buffer, then scan
    //    the ROM by structure for the unique palette fading linearly to PRAM.
    if (try_ewram(snapshot, half, master_out, scale_out, bias_out) ||
        try_rom(snapshot, half, master_out, scale_out, bias_out)) {
        std::memcpy(cached_[half].data(), master_out, 512);
        cached_valid_[half] = true;
        *faded_out = is_meaningful_fade(scale_out, bias_out);
        if (!*faded_out) {
            scale_out[0] = scale_out[1] = scale_out[2] = 1.0f;
            bias_out[0] = bias_out[1] = bias_out[2] = 0.0f;
        }
        return true;
    }

    std::memcpy(master_out, pram, 512);
    return false;
}

bool FieldPaletteResolver::try_ewram(const FrameSnapshot& snapshot, int half,
                                     std::uint8_t* master_out, float scale_out[3],
                                     float bias_out[3]) {
    // Active fade/flash objects (for example ruined-city lightning) live on the
    // EWRAM heap as a ~0x414-byte block: 8B header + 4B vtable + 512B BG + 512B OBJ.
    const std::uint8_t* ram = snapshot.ewram.data();
    const std::uint8_t* pram = snapshot.palette.data() + static_cast<std::size_t>(half) * 512;
    const std::uint32_t nwords = static_cast<std::uint32_t>(kEwramSize) / 4u;
    float best_mae = 999.0f;
    std::uint32_t best_off = 0;
    LinearFit best_fit;
    for (std::uint32_t w = 0; w + 0x105u < nwords; ++w) {
        const std::uint32_t w0 = read32(ram + w * 4u);
        const std::uint32_t nxt = w0 & 0xFFFFu;
        if (nxt <= w || nxt + 1u >= nwords) continue;
        const std::uint32_t sz = (nxt - w) * 4u;
        if (sz < 0x40Cu || sz > 0x440u) continue;
        const std::uint32_t w1 = read32(ram + w * 4u + 4u);
        if ((w1 & 0x00FF0000u) != 0x00010000u) continue;  // allocated heap block
        if ((read32(ram + nxt * 4u + 4u) & 0xFFFFu) != w) continue;
        if (!rom_pointer(read32(ram + w * 4u + kEwramHeapHeader))) continue;
        const std::uint32_t poff = w * 4u + kEwramHeapHeader + 4u + static_cast<std::uint32_t>(half) * 512u;
        if (poff + 512u > static_cast<std::uint32_t>(kEwramSize)) continue;
        const std::uint8_t* cand = ram + poff;
        if (!is_full_range(palette_range(cand))) continue;
        const LinearFit fit = fit_linear_fade(cand, pram);
        if (fit.ok && fit.mae < best_mae) {
            best_mae = fit.mae;
            best_off = poff;
            best_fit = fit;
        }
    }
    if (!best_fit.ok) return false;
    std::memcpy(master_out, ram + best_off, 512);
    for (int k = 0; k < 3; ++k) {
        scale_out[k] = best_fit.scale[k];
        bias_out[k] = best_fit.bias[k];
    }
    return true;
}

bool FieldPaletteResolver::try_rom(const FrameSnapshot& snapshot, int half,
                                   std::uint8_t* master_out, float scale_out[3],
                                   float bias_out[3]) {
    if (!snapshot.rom || snapshot.rom_size < 1024) return false;
    const std::uint8_t* rom = snapshot.rom;
    const std::size_t rom_size = snapshot.rom_size;
    const std::uint8_t* pram = snapshot.palette.data() + static_cast<std::size_t>(half) * 512;

    auto record_offset = [&](std::size_t off) {
        for (const std::size_t existing : rom_offsets_) {
            if (existing == off) return;
        }
        rom_offsets_.push_back(off);
    };

    // Check cached ROM offsets and their +/-0x200, +/-0x400 siblings
    // (ALFE lays BG+OBJ 0x200 apart, ALFP 0x400 apart).
    for (const std::size_t base : rom_offsets_) {
        const std::ptrdiff_t deltas[] = {0, 0x200, -0x200, 0x400, -0x400};
        for (const std::ptrdiff_t d : deltas) {
            const std::ptrdiff_t off = static_cast<std::ptrdiff_t>(base) + d;
            if (off < 0 || static_cast<std::size_t>(off) + 512u > rom_size) continue;
            const std::uint8_t* cand = rom + off;
            if (!is_full_range(palette_range(cand))) continue;
            const LinearFit fit = fit_linear_fade(cand, pram);
            if (fit.ok) {
                std::memcpy(master_out, cand, 512);
                for (int k = 0; k < 3; ++k) {
                    scale_out[k] = fit.scale[k];
                    bias_out[k] = fit.bias[k];
                }
                record_offset(static_cast<std::size_t>(off));
                return true;
            }
        }
    }

    // Estimate the fade slope/offset from PRAM's dynamic range so we can
    // prefilter 4 high-contrast entries in a single fast ROM pass.
    const Range5 pr = palette_range(pram);
    float est_a[3], est_b[3];
    int tol[3];
    for (int k = 0; k < 3; ++k) {
        const int span = pr.max_c[k] - pr.min_c[k];
        if (span < 3) return false;  // too close to flat solid black/white to invert uniquely
        est_b[k] = static_cast<float>(pr.min_c[k]);
        est_a[k] = static_cast<float>(span) / 31.0f;
        tol[k] = std::max(3, static_cast<int>(std::ceil(2.0f / est_a[k])));
    }

    // Pick 4 distinct indices spanning red, green, blue and bright extremes.
    int probes[4] = {1, 2, 3, 4};
    int best_score[4] = {-1000, -1000, -1000, -1000};
    for (int i = 1; i < 256; ++i) {
        int c[3];
        unpack5(read16(pram + i * 2), c);
        const int scores[4] = {
            c[0] + c[1] + c[2],
            c[0] * 2 - c[1] - c[2],
            c[1] * 2 - c[0] - c[2],
            c[2] * 2 - c[0] - c[1],
        };
        for (int s = 0; s < 4; ++s) {
            if (scores[s] > best_score[s]) {
                bool dup = false;
                for (int prev = 0; prev < s; ++prev) {
                    if (probes[prev] == i) dup = true;
                }
                if (!dup) {
                    best_score[s] = scores[s];
                    probes[s] = i;
                }
            }
        }
    }
    int target[4][3];
    for (int s = 0; s < 4; ++s) {
        int c[3];
        unpack5(read16(pram + probes[s] * 2), c);
        for (int k = 0; k < 3; ++k) {
            target[s][k] = std::clamp(
                static_cast<int>(std::lround((static_cast<float>(c[k]) - est_b[k]) / est_a[k])),
                0, 31);
        }
    }

    float best_mae = 999.0f;
    std::size_t best_off = 0;
    LinearFit best_fit;
    const std::size_t limit = rom_size - 512u;
    for (std::size_t off = 0; off <= limit; off += 4u) {
        bool pass = true;
        for (int s = 0; s < 4; ++s) {
            const std::uint16_t w = read16(rom + off + static_cast<std::size_t>(probes[s]) * 2u);
            if (w & 0x8000u) {
                pass = false;
                break;
            }
            const int r = w & 31;
            const int g = (w >> 5) & 31;
            const int b = (w >> 10) & 31;
            if (std::abs(r - target[s][0]) > tol[0] || std::abs(g - target[s][1]) > tol[1] ||
                std::abs(b - target[s][2]) > tol[2]) {
                pass = false;
                break;
            }
        }
        if (!pass) continue;
        const std::uint8_t* cand = rom + off;
        if (!is_full_range(palette_range(cand))) continue;
        const LinearFit fit = fit_linear_fade(cand, pram);
        if (fit.ok && fit.mae < best_mae) {
            best_mae = fit.mae;
            best_off = off;
            best_fit = fit;
        }
    }
    if (!best_fit.ok) return false;

    std::memcpy(master_out, rom + best_off, 512);
    for (int k = 0; k < 3; ++k) {
        scale_out[k] = best_fit.scale[k];
        bias_out[k] = best_fit.bias[k];
    }
    record_offset(best_off);
    return true;
}

}  // namespace log2v
