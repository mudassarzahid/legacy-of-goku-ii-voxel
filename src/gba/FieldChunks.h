// Decodes the field engine's compressed ROM records and 32x32-tile map chunks.
//
// Layer ROM resource format (docs/game-format.md, verified by tools/probe/field_chunks.py):
//   +0x14, +0x15  map width and height in 32x32-tile chunks (bytes)
//   +0x18         row-major chunk pointers; 0 = empty chunk
// Each record starts with u32 kind (0 raw, 1/2 bit-packed LZ) and u32 decoded
// size (0x800 bytes for a map chunk). Format learnt from
// DragonBallZLegacyofGokuIIRecomp (documentation only); reimplemented here.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <unordered_map>
#include <vector>

namespace log2v {

using FieldChunk = std::array<std::uint16_t, 32 * 32>;

// Decodes a ROM record at `address` (0x08xxxxxx): u32 kind, u32 decoded_size, payload.
bool decode_rom_record(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address,
                       std::size_t expected_size, std::vector<std::uint8_t>* out);

// Decodes a headerless bit-LZ stream at `stream_offset` (used by animated BG frames
// that store a u32 delay before a kind-1 stream).
bool decode_rom_lz_stream(const std::uint8_t* rom, std::size_t rom_size, std::size_t stream_offset,
                          unsigned kind, std::size_t expected_size,
                          std::vector<std::uint8_t>* out);

// Decodes a 32x32 tilemap chunk at `address` (0x08xxxxxx).
bool decode_field_chunk(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address, FieldChunk* out);

// Decoded variable-size ROM records (e.g. off-screen sprite frames) by address.
class RomRecordCache {
public:
    const std::vector<std::uint8_t>* get(const std::uint8_t* rom, std::size_t rom_size,
                                         std::uint32_t address, std::size_t expected_size);

private:
    const std::uint8_t* rom_ = nullptr;
    std::unordered_map<std::uint32_t, std::vector<std::uint8_t>> decoded_;
    std::unordered_map<std::uint32_t, bool> failed_;
};

// Decoded chunks by ROM address: chunks repeat within a map (a plain grass
// chunk) and areas are revisited, and decoding is bit by bit.
class FieldChunkCache {
public:
    // The chunk at `address`, or null if it cannot be decoded.
    const FieldChunk* get(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t address);

private:
    const std::uint8_t* rom_ = nullptr;
    std::unordered_map<std::uint32_t, FieldChunk> decoded_;
    std::unordered_map<std::uint32_t, bool> failed_;
};

}  // namespace log2v
