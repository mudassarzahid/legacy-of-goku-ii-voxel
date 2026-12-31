// Replay keyframes, playable hero overrides and video export.
#pragma once

#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

#include "replay/ReplayFormat.h"
#include "render/Renderer.h"

namespace log2v {

// Resolves a hero slug (e.g. "goku", "vegeta-ssj", "piccolo") or numeric CID;
// "recorded"/"original"/"none"/"0" -> 0; returns -1 if unknown.
int parse_hero_cid(const std::string& spec);

struct TrailerKeyframe {
    std::uint64_t frame = 0;
    float hour = -1.0f;       // < 0: no time key; [0, 24): smoothly interpolated solar hour
    int hero_cid = -1;        // < 0: no hero key; 0: recorded hero; > 0: playable hero CID
    int voxel = -1;           // -1: no mode key; 0: 2D; 1: 3D
    bool has_camera = false;  // smoothly interpolated yaw/pitch/distance/shift between camera keys
    float yaw = 0.0f;
    float pitch = 45.0f;
    float distance = 200.0f;
    float shift_x = 0.0f, shift_z = 0.0f;  // world px from the game's screen centre, to frame a pair
};

struct TrailerEdit {
    std::string name;
    std::int64_t in_frame = -1;   // < 0: start of session
    std::int64_t out_frame = -1;  // < 0: end of session
    bool hide_hud = false;
    std::vector<TrailerKeyframe> keyframes;  // sorted ascending by frame
};

// Loads `<take_dir>/edit.ini`. Missing file returns false without error.
bool read_trailer_edit(const std::string& path, TrailerEdit* out);

// Inserts or merges a keyframe at `kf.frame` (non-sentinel fields overwrite) and keeps sorted.
void upsert_keyframe(TrailerEdit* edit, const TrailerKeyframe& kf);

// Evaluates `edit` at session `frame` on top of `recorded` view into `out`.
void evaluate_trailer_edit(const TrailerEdit& edit, std::uint64_t frame, const ViewRecord& recorded,
                           bool has_recorded, RenderOptions* out);

// Parses "START..END" where each side is a parse_time_of_day spec (e.g. "10:30..22:30", "morning..night").
bool parse_time_sweep(const std::string& spec, float* start_hour, float* end_hour);

// Pipes top-down RGB24 frames straight to ffmpeg -> H.264 MP4 (59.7275 fps).
class VideoPipe {
public:
    VideoPipe() = default;
    ~VideoPipe();
    VideoPipe(const VideoPipe&) = delete;
    VideoPipe& operator=(const VideoPipe&) = delete;

    bool open(const std::string& mp4_path, int width, int height, std::string* error);
    bool write_frame(const std::uint8_t* rgb24, std::size_t bytes);
    bool close(std::string* error = nullptr);
    bool active() const { return pipe_ != nullptr; }
    std::uint64_t frames_written() const { return frames_; }

private:
    std::FILE* pipe_ = nullptr;
    std::uint64_t frames_ = 0;
    std::string path_;
};

}  // namespace log2v
