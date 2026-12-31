#include "replay/ReplayFormat.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>

#include "core/Path.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

constexpr char kMagic[4] = {'L', '2', 'V', 'R'};
constexpr std::uint16_t kVersion = 2;  // 2: intent, view and steer-write ops
// Op bytes: GuestOpKind values, then these.
constexpr std::uint8_t kOpSteerRam32 = 3;
constexpr std::uint8_t kOpIntent = 16;
constexpr std::uint8_t kOpView = 17;
constexpr std::uint8_t kIntentWalkRelative = 1u << 0, kIntentVoxel = 1u << 1;
constexpr std::uint8_t kViewVoxel = 1u << 0, kViewFollow = 1u << 1;
constexpr std::size_t kHeaderBytes = 4 + 2 + 2 + 4 + 8 + 4;  // magic, version, flags, seq, first frame, ops
constexpr std::uint16_t kFlagLoadCut = 1u << 0;

void put(std::vector<std::uint8_t>* out, std::uint64_t value, int bytes) {
    for (int i = 0; i < bytes; ++i) out->push_back(static_cast<std::uint8_t>(value >> (8 * i)));
}

std::uint64_t get(const std::uint8_t* p, int bytes) {
    std::uint64_t value = 0;
    for (int i = 0; i < bytes; ++i) value |= static_cast<std::uint64_t>(p[i]) << (8 * i);
    return value;
}

void put_float(std::vector<std::uint8_t>* out, float value) {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof bits);
    put(out, bits, 4);
}

float get_float(const std::uint8_t* p) {
    const auto bits = static_cast<std::uint32_t>(get(p, 4));
    float value = 0.0f;
    std::memcpy(&value, &bits, sizeof value);
    return value;
}

bool read_bytes(const std::string& path, std::vector<std::uint8_t>* out) {
    std::FILE* f = open_file(path, "rb");
    if (!f) return false;
    std::fseek(f, 0, SEEK_END);
    const long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    out->assign(size > 0 ? static_cast<std::size_t>(size) : 0u, 0);
    const bool ok = size >= 0 && std::fread(out->data(), 1, out->size(), f) == out->size();
    std::fclose(f);
    return ok;
}

bool write_bytes(const std::string& path, const std::vector<std::uint8_t>& bytes) {
    // Written aside and renamed, so a reader (or a crash) never sees half a file.
    const std::string tmp = path + ".tmp";
    std::FILE* f = open_file(tmp, "wb");
    if (!f) return false;
    const bool ok = std::fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
    if (std::fclose(f) != 0 || !ok) return false;
    std::error_code ec;
    fs::rename(fs_path(tmp), fs_path(path), ec);
    return !ec;
}

std::string ini_value(const std::string& text, const char* key) {
    const std::string prefix = std::string(key) + "=";
    std::size_t at = 0;
    while (at < text.size()) {
        const std::size_t end = text.find('\n', at);
        const std::string line = text.substr(at, end == std::string::npos ? std::string::npos : end - at);
        if (line.rfind(prefix, 0) == 0) return line.substr(prefix.size());
        if (end == std::string::npos) break;
        at = end + 1;
    }
    return {};
}

std::string read_text(const std::string& path) {
    std::vector<std::uint8_t> bytes;
    if (!read_bytes(path, &bytes)) return {};
    return {bytes.begin(), bytes.end()};
}

bool write_text(const std::string& path, const std::string& text) {
    return write_bytes(path, std::vector<std::uint8_t>(text.begin(), text.end()));
}

}  // namespace

void encode_intent(const IntentRecord& intent, std::vector<std::uint8_t>* out) {
    out->push_back(kOpIntent);
    put(out, intent.keys, 2);
    put_float(out, intent.input_yaw);
    out->push_back(static_cast<std::uint8_t>((intent.walk_relative ? kIntentWalkRelative : 0) |
                                             (intent.voxel ? kIntentVoxel : 0)));
}

void encode_view(const ViewRecord& view, std::vector<std::uint8_t>* out) {
    out->push_back(kOpView);
    put_float(out, view.yaw);
    put_float(out, view.pitch);
    put_float(out, view.distance);
    put_float(out, view.hour);
    out->push_back(static_cast<std::uint8_t>((view.voxel ? kViewVoxel : 0) | (view.follow ? kViewFollow : 0)));
}

void encode_op(const GuestOp& op, bool steer, std::vector<std::uint8_t>* out) {
    out->push_back(steer && op.kind == GuestOpKind::Ram32 ? kOpSteerRam32 : static_cast<std::uint8_t>(op.kind));
    switch (op.kind) {
        case GuestOpKind::Frame:
            put(out, op.value, 2);
            put(out, op.fingerprint, 8);
            break;
        case GuestOpKind::Ram32:
        case GuestOpKind::Rom32:
            put(out, op.address, 4);
            put(out, op.value, 4);
            break;
        case GuestOpKind::LoadState: break;
    }
}

std::vector<std::uint8_t> encode_segment(const SegmentHeader& header, const std::vector<std::uint8_t>& body,
                                         std::uint32_t op_count) {
    std::vector<std::uint8_t> out(kMagic, kMagic + 4);
    out.reserve(kHeaderBytes + body.size());
    put(&out, kVersion, 2);
    put(&out, header.load_cut ? kFlagLoadCut : 0u, 2);
    put(&out, header.seq, 4);
    put(&out, header.first_frame, 8);
    put(&out, op_count, 4);
    out.insert(out.end(), body.begin(), body.end());
    return out;
}

bool read_segment(const std::string& path, SegmentHeader* header, std::vector<ReplayOp>* ops,
                  std::string* error) {
    auto fail = [&](const std::string& why) {
        if (error) *error = path + ": " + why;
        return false;
    };
    std::vector<std::uint8_t> bytes;
    if (!read_bytes(path, &bytes)) return fail("cannot read");
    if (bytes.size() < kHeaderBytes || std::memcmp(bytes.data(), kMagic, 4) != 0) return fail("not a segment");
    const std::uint64_t version = get(bytes.data() + 4, 2);
    if (version < 1 || version > kVersion) return fail("unknown segment version");
    header->load_cut = (get(bytes.data() + 6, 2) & kFlagLoadCut) != 0;
    header->seq = static_cast<std::uint32_t>(get(bytes.data() + 8, 4));
    header->first_frame = get(bytes.data() + 12, 8);
    const std::uint64_t count = get(bytes.data() + 20, 4);
    if (!ops) return true;
    ops->clear();
    ops->reserve(static_cast<std::size_t>(count));
    std::size_t at = kHeaderBytes;
    for (std::uint64_t i = 0; i < count; ++i) {
        if (at >= bytes.size()) return fail("truncated");
        ReplayOp entry;
        std::uint8_t kind = bytes[at++];
        if (kind == kOpIntent) {
            if (at + 7 > bytes.size()) return fail("truncated intent");
            entry.kind = ReplayOpKind::Intent;
            entry.intent.keys = static_cast<std::uint32_t>(get(bytes.data() + at, 2));
            entry.intent.input_yaw = get_float(bytes.data() + at + 2);
            entry.intent.walk_relative = (bytes[at + 6] & kIntentWalkRelative) != 0;
            entry.intent.voxel = (bytes[at + 6] & kIntentVoxel) != 0;
            at += 7;
            ops->push_back(entry);
            continue;
        }
        if (kind == kOpView) {
            if (at + 17 > bytes.size()) return fail("truncated view");
            entry.kind = ReplayOpKind::View;
            entry.view.yaw = get_float(bytes.data() + at);
            entry.view.pitch = get_float(bytes.data() + at + 4);
            entry.view.distance = get_float(bytes.data() + at + 8);
            entry.view.hour = get_float(bytes.data() + at + 12);
            entry.view.voxel = (bytes[at + 16] & kViewVoxel) != 0;
            entry.view.follow = (bytes[at + 16] & kViewFollow) != 0;
            at += 17;
            ops->push_back(entry);
            continue;
        }
        if (kind == kOpSteerRam32) {
            entry.steer = true;
            kind = static_cast<std::uint8_t>(GuestOpKind::Ram32);
        }
        if (kind > static_cast<std::uint8_t>(GuestOpKind::LoadState)) return fail("unknown op");
        GuestOp& op = entry.guest;
        op.kind = static_cast<GuestOpKind>(kind);
        switch (op.kind) {
            case GuestOpKind::Frame:
                if (at + 10 > bytes.size()) return fail("truncated frame");
                op.value = static_cast<std::uint32_t>(get(bytes.data() + at, 2));
                op.fingerprint = get(bytes.data() + at + 2, 8);
                at += 10;
                break;
            case GuestOpKind::Ram32:
            case GuestOpKind::Rom32:
                if (at + 8 > bytes.size()) return fail("truncated write");
                op.address = static_cast<std::uint32_t>(get(bytes.data() + at, 4));
                op.value = static_cast<std::uint32_t>(get(bytes.data() + at + 4, 4));
                at += 8;
                break;
            case GuestOpKind::LoadState: break;
        }
        ops->push_back(entry);
    }
    return at == bytes.size() || fail("trailing bytes");
}

bool write_checkpoint(const std::string& dir, const Checkpoint& checkpoint) {
    std::error_code ec;
    fs::create_directories(dir, ec);
    if (ec) return false;
    std::string patches;
    for (const auto& [address, value] : checkpoint.rom_patches) {
        char line[32];
        std::snprintf(line, sizeof line, "%08x\t%08x\n", address, value);
        patches += line;
    }
    char info[160];
    std::snprintf(info, sizeof info, "seq=%u\nframe=%llu\ncut=%s\n", checkpoint.seq,
                  static_cast<unsigned long long>(checkpoint.frame), checkpoint.load_cut ? "load" : "segment");
    // checkpoint.ini last: its presence says the rest is complete.
    return write_bytes(dir + "/state.ss", checkpoint.state) && write_bytes(dir + "/game.sav", checkpoint.save) &&
           write_text(dir + "/rom_patches.tsv", patches) && write_text(dir + "/checkpoint.ini", info);
}

bool read_checkpoint(const std::string& dir, Checkpoint* checkpoint, std::string* error) {
    const std::string info = read_text(dir + "/checkpoint.ini");
    if (info.empty()) {
        if (error) *error = dir + ": incomplete checkpoint";
        return false;
    }
    checkpoint->seq = static_cast<std::uint32_t>(std::strtoul(ini_value(info, "seq").c_str(), nullptr, 10));
    checkpoint->frame = std::strtoull(ini_value(info, "frame").c_str(), nullptr, 10);
    checkpoint->load_cut = ini_value(info, "cut") == "load";
    if (!read_bytes(dir + "/state.ss", &checkpoint->state) || checkpoint->state.empty()) {
        if (error) *error = dir + ": no state.ss";
        return false;
    }
    if (!read_bytes(dir + "/game.sav", &checkpoint->save)) checkpoint->save.clear();
    checkpoint->rom_patches.clear();
    const std::string patches = read_text(dir + "/rom_patches.tsv");
    std::size_t at = 0;
    while (at < patches.size()) {
        unsigned address = 0, value = 0;
        if (std::sscanf(patches.c_str() + at, "%x\t%x", &address, &value) == 2) {
            checkpoint->rom_patches.emplace_back(address, value);
        }
        const std::size_t end = patches.find('\n', at);
        if (end == std::string::npos) break;
        at = end + 1;
    }
    return true;
}

bool write_session_info(const std::string& path, const SessionInfo& info) {
    char crc[16];
    std::snprintf(crc, sizeof crc, "%08X", info.rom_crc32);
    return write_text(path, "format=1\nrom=" + info.rom_code + "\nrom_crc32=" + crc + "\nstarted=" + info.started +
                                "\nprevious=" + info.previous + "\nargs=" + info.args + "\n");
}

bool read_session_info(const std::string& path, SessionInfo* info) {
    const std::string text = read_text(path);
    if (text.empty() || ini_value(text, "format") != "1") return false;
    info->rom_code = ini_value(text, "rom");
    info->rom_crc32 = static_cast<std::uint32_t>(std::strtoul(ini_value(text, "rom_crc32").c_str(), nullptr, 16));
    info->started = ini_value(text, "started");
    info->previous = ini_value(text, "previous");
    info->args = ini_value(text, "args");
    return true;
}

std::string segment_name(std::uint32_t seq) {
    char name[32];
    std::snprintf(name, sizeof name, "seg-%06u.rec", seq);
    return name;
}

std::string checkpoint_name(std::uint32_t seq) {
    char name[32];
    std::snprintf(name, sizeof name, "ckpt-%06u", seq);
    return name;
}

std::vector<SessionEntry> list_session(const std::string& dir) {
    std::vector<SessionEntry> entries;
    std::error_code ec;
    for (const fs::directory_entry& e : fs::directory_iterator(fs_path(dir), ec)) {
        const std::string name = utf8_string(e.path().filename());
        if (name.rfind("seg-", 0) != 0 || e.path().extension() != ".rec") continue;
        SessionEntry entry;
        const std::string seg_path = utf8_string(e.path());
        if (!read_segment(seg_path, &entry.header, nullptr, nullptr)) continue;
        entry.segment_path = seg_path;
        const std::string ckpt = dir + "/" + checkpoint_name(entry.header.seq);
        if (fs::exists(fs_path(ckpt + "/checkpoint.ini"), ec)) entry.checkpoint_dir = ckpt;
        entries.push_back(std::move(entry));
    }
    std::sort(entries.begin(), entries.end(),
              [](const SessionEntry& a, const SessionEntry& b) { return a.header.seq < b.header.seq; });
    return entries;
}

}  // namespace log2v
