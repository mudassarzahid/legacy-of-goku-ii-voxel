#include "gba/FieldChunks.h"

namespace log2v {

namespace {

constexpr std::uint32_t kRomBase = 0x08000000u;
constexpr std::uint32_t kChunkBytes = 0x800u;

// The stream's bits, most significant first, out of little-endian words.
class BitStream {
public:
    BitStream(const std::uint8_t* rom, std::size_t size, std::size_t pos) : rom_(rom), size_(size), pos_(pos) {}

    std::uint32_t take(unsigned n) {
        std::uint32_t v = 0;
        while (n--) {
            if (left_ == 0) {
                if (pos_ + 4 > size_) {
                    ok_ = false;
                    return 0;
                }
                word_ = static_cast<std::uint32_t>(rom_[pos_]) | (static_cast<std::uint32_t>(rom_[pos_ + 1]) << 8) |
                        (static_cast<std::uint32_t>(rom_[pos_ + 2]) << 16) |
                        (static_cast<std::uint32_t>(rom_[pos_ + 3]) << 24);
                pos_ += 4;
                left_ = 32;
            }
            v = (v << 1) | (word_ >> 31);
            word_ <<= 1;
            --left_;
        }
        return v;
    }

    // Interleaved gamma code: a leading 1, then (value bit, more?) pairs.
    std::uint32_t gamma() {
        std::uint32_t v = 1;
        do {
            if (v > 0xFFFFu) ok_ = false;
            v = (v << 1) | take(1);
        } while (ok_ && take(1));
        return v;
    }

    bool ok() const { return ok_; }

private:
    const std::uint8_t* rom_;
    std::size_t size_, pos_;
    std::uint32_t word_ = 0;
    unsigned left_ = 0;
    bool ok_ = true;
};

}  // namespace

bool decode_rom_lz_stream(const std::uint8_t* rom, std::size_t rom_size, std::size_t stream_offset,
                          unsigned kind, std::size_t expected_size,
                          std::vector<std::uint8_t>* out) {
    if (!rom || !out || expected_size == 0 || expected_size > 0x4000u ||
        stream_offset >= rom_size || (kind != 1u && kind != 2u)) {
        return false;
    }
    out->assign(expected_size, 0);
    std::uint8_t* bytes = out->data();
    BitStream in(rom, rom_size, stream_offset);
    std::size_t n = 0;                // bytes written
    unsigned literal_bits = kind;     // a literal is this wide...
    std::uint32_t literal_base = 0;   // ...plus this
    unsigned far_bits = 8;            // low bits of a long match's distance
    std::uint32_t last = 1;           // the previous match's distance
    auto put = [&](std::uint32_t v) {
        if (n >= expected_size) return false;
        bytes[n++] = static_cast<std::uint8_t>(v);
        return true;
    };
    auto repeat = [&](std::uint32_t distance, std::uint32_t length) {
        if (distance == 0 || distance > n || length > expected_size - n) return false;
        for (; length; --length, ++n) bytes[n] = bytes[n - distance];
        return true;
    };
    bool done = false;
    while (!done && in.ok()) {
        bool good = true;
        if (in.take(1)) {                                   // 1: literal
            good = put(in.take(literal_bits) + literal_base);
        } else if (in.take(1)) {                            // 01: match
            const std::uint32_t code = in.gamma();
            if (code == 2) {                                // again from the last distance
                good = repeat(last, in.gamma());
            } else if (code < 3) {
                good = false;
            } else {
                last = ((code - 3) << far_bits) + in.take(far_bits);
                std::uint32_t length = in.gamma();
                // Near and far matches carry a longer minimum length.
                if (last >= 0x10000u) length += 3;
                else if (last >= 0x37FFu) length += 2;
                else if (last >= 0x27Fu) length += 1;
                else if (last <= 0x7Fu) length += 4;
                good = repeat(last, length);
            }
        } else if (!in.take(1)) {                           // 000: short match or control
            const std::uint32_t distance = in.take(7);
            if (distance) {
                last = distance;
                good = repeat(distance, in.take(2) + 2);
            } else {
                const unsigned code = in.take(2);
                if (code == 0) done = true;                 // end of stream
                else far_bits = in.take(code + 3);
            }
        } else {                                            // 001
            const std::uint32_t code = in.take(4);
            if (code == 1) {
                good = put(0);
            } else if (code > 1) {                          // one byte from up to 14 back
                good = repeat(code - 1, 1);
            } else if (in.take(1)) {                        // raw runs of 256 bytes
                do {
                    for (int i = 0; i < 256 && good; ++i) good = put(in.take(8));
                } while (good && in.ok() && in.take(1));
            } else {                                        // literal width (and base)
                literal_bits = 7 + in.take(1);
                literal_base = literal_bits == 7 ? in.take(8) : 0;
            }
        }
        if (!good) return false;
    }
    return done && in.ok() && n == expected_size;
}

bool decode_rom_record(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address,
                       std::size_t expected_size, std::vector<std::uint8_t>* out) {
    if (!rom || !out || address < kRomBase || expected_size == 0 || expected_size > 0x4000u) {
        return false;
    }
    const std::size_t at = address - kRomBase;
    if (at + 8 > rom_size) return false;
    auto word = [&](std::size_t o) {
        return static_cast<std::uint32_t>(rom[o]) | (static_cast<std::uint32_t>(rom[o + 1]) << 8) |
               (static_cast<std::uint32_t>(rom[o + 2]) << 16) | (static_cast<std::uint32_t>(rom[o + 3]) << 24);
    };
    const std::uint32_t kind = word(at), size = word(at + 4);
    if (size != expected_size) return false;
    if (kind == 0) {
        if (at + 8 + expected_size > rom_size) return false;
        out->assign(rom + at + 8, rom + at + 8 + expected_size);
        return true;
    }
    return decode_rom_lz_stream(rom, rom_size, at + 8, kind, expected_size, out);
}

bool decode_field_chunk(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address, FieldChunk* out) {
    std::vector<std::uint8_t> bytes;
    if (!decode_rom_record(rom, rom_size, address, kChunkBytes, &bytes)) return false;
    for (std::size_t i = 0; i < out->size(); ++i) {
        (*out)[i] = static_cast<std::uint16_t>(bytes[2 * i] | (bytes[2 * i + 1] << 8));
    }
    return true;
}

const std::vector<std::uint8_t>* RomRecordCache::get(const std::uint8_t* rom, std::size_t rom_size,
                                                     std::uint32_t address, std::size_t expected_size) {
    if (rom != rom_) {
        decoded_.clear();
        failed_.clear();
        rom_ = rom;
    }
    if (!rom || address < kRomBase) return nullptr;
    if (const auto it = decoded_.find(address); it != decoded_.end()) {
        return it->second.size() == expected_size ? &it->second : nullptr;
    }
    if (failed_.count(address)) return nullptr;
    std::vector<std::uint8_t> data;
    if (!decode_rom_record(rom, rom_size, address, expected_size, &data)) {
        failed_[address] = true;
        return nullptr;
    }
    auto [it, _] = decoded_.emplace(address, std::move(data));
    return &it->second;
}

const FieldChunk* FieldChunkCache::get(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address) {
    if (rom != rom_) {
        decoded_.clear();
        failed_.clear();
        rom_ = rom;
    }
    if (const auto it = decoded_.find(address); it != decoded_.end()) return &it->second;
    if (failed_.count(address)) return nullptr;
    FieldChunk chunk;
    if (!decode_field_chunk(rom, rom_size, address, &chunk)) {
        failed_[address] = true;
        return nullptr;
    }
    return &decoded_.emplace(address, chunk).first->second;
}

}  // namespace log2v
