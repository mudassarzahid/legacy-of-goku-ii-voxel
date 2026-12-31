#include "replay/Trailer.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>

#include "core/Path.h"
#include "render/DayCycle.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

std::string lower_trim(const std::string& in) {
    std::size_t a = 0;
    while (a < in.size() && std::isspace(static_cast<unsigned char>(in[a]))) ++a;
    std::size_t b = in.size();
    while (b > a && std::isspace(static_cast<unsigned char>(in[b - 1]))) --b;
    std::string out;
    out.reserve(b - a);
    for (std::size_t i = a; i < b; ++i) {
        out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(in[i]))));
    }
    return out;
}

float smoothstep(float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

float lerp_angle_deg(float a, float b, float t) {
    float d = std::fmod(b - a + 540.0f, 360.0f) - 180.0f;
    return a + d * t;
}

// Forward-moving clock interpolation when end >= start; wraps across midnight if
// a user intentionally goes e.g. 22:00 -> 06:00 (night -> sunrise).
float lerp_hour(float a, float b, float t) {
    float span = b - a;
    if (span < -12.0f) span += 24.0f;
    float h = std::fmod(a + span * t, 24.0f);
    if (h < 0.0f) h += 24.0f;
    return h;
}

std::string shell_quote(const std::string& s) {
#if defined(_WIN32)
    std::string out = "\"";
    for (char c : s) {
        if (c == '"') out += "\\\"";
        else out.push_back(c);
    }
    out.push_back('"');
    return out;
#else
    std::string out = "'";
    for (char c : s) {
        if (c == '\'') {
            out += "'\\''";
        } else {
            out.push_back(c);
        }
    }
    out.push_back('\'');
    return out;
#endif
}

std::string find_ffmpeg() {
#if defined(_WIN32)
    return "ffmpeg";
#else
    for (const char* candidate : {"/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"}) {
        std::error_code ec;
        if (fs::exists(candidate, ec)) return candidate;
    }
    return "ffmpeg";
#endif
}

}  // namespace

int parse_hero_cid(const std::string& spec) {
    struct Hero {
        int cid;
        const char* slug;
    };
    static constexpr Hero kHeroes[] = {
        {0, "recorded"},
        {60, "goku"},
        {61, "goku-ssj"},
        {62, "goku-yardrat"},
        {137, "vegeta"},
        {139, "vegeta-ssj"},
        {128, "trunks"},
        {134, "trunks-ssj"},
        {129, "trunks-armor"},
        {130, "trunks-armor-ssj"},
        {131, "trunks-long"},
        {103, "piccolo"},
        {104, "piccolo-nocape"},
        {53, "gohan"},
        {57, "gohan-overalls"},
        {56, "gohan-armor"},
        {59, "gohan-ssj"},
        {58, "gohan-ssj2"},
        {54, "gohan-future-ssj"},
    };
    const std::string s = lower_trim(spec);
    if (s.empty() || s == "recorded" || s == "original" || s == "none" || s == "default") return 0;
    for (const Hero& h : kHeroes) {
        if (s == h.slug) return h.cid;
    }
    char* end = nullptr;
    const long v = std::strtol(s.c_str(), &end, 10);
    if (end && *end == '\0' && v >= 0 && v < 1024) return static_cast<int>(v);
    return -1;
}

void upsert_keyframe(TrailerEdit* edit, const TrailerKeyframe& kf) {
    if (!edit) return;
    for (TrailerKeyframe& existing : edit->keyframes) {
        if (existing.frame == kf.frame) {
            if (kf.hour >= 0.0f) existing.hour = kf.hour;
            if (kf.hero_cid >= 0) existing.hero_cid = kf.hero_cid;
            if (kf.voxel >= 0) existing.voxel = kf.voxel;
            if (kf.has_camera) {
                existing.has_camera = true;
                existing.yaw = kf.yaw;
                existing.pitch = kf.pitch;
                existing.distance = kf.distance;
                existing.shift_x = kf.shift_x;
                existing.shift_z = kf.shift_z;
            }
            return;
        }
    }
    edit->keyframes.push_back(kf);
    std::sort(edit->keyframes.begin(), edit->keyframes.end(),
              [](const TrailerKeyframe& a, const TrailerKeyframe& b) { return a.frame < b.frame; });
}

bool read_trailer_edit(const std::string& path, TrailerEdit* out) {
    if (!out) return false;
    std::ifstream in(fs_path(path));
    if (!in) return false;
    TrailerEdit edit;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        const std::size_t eq = line.find('=');
        if (eq == std::string::npos) continue;
        const std::string key = line.substr(0, eq);
        const std::string val = line.substr(eq + 1);
        if (key == "name") {
            edit.name = val;
        } else if (key == "in_frame") {
            edit.in_frame = std::strtoll(val.c_str(), nullptr, 10);
        } else if (key == "out_frame") {
            edit.out_frame = std::strtoll(val.c_str(), nullptr, 10);
        } else if (key == "hide_hud") {
            edit.hide_hud = (val == "1" || val == "true");
        } else if (key == "keyframe") {
            // keyframe=FRAME [hour=H] [hero=SLUG] [voxel=0|1] [cam=YAW,PITCH,DIST[,SHIFT_X,SHIFT_Z]]
            std::istringstream ss(val);
            TrailerKeyframe kf;
            if (!(ss >> kf.frame)) continue;
            std::string tok;
            while (ss >> tok) {
                const std::size_t teq = tok.find('=');
                if (teq == std::string::npos) continue;
                const std::string tk = tok.substr(0, teq);
                const std::string tv = tok.substr(teq + 1);
                if (tk == "hour") {
                    kf.hour = std::strtof(tv.c_str(), nullptr);
                } else if (tk == "hero") {
                    const int cid = parse_hero_cid(tv);
                    if (cid >= 0) kf.hero_cid = cid;
                } else if (tk == "voxel") {
                    kf.voxel = (tv == "1" || tv == "true") ? 1 : 0;
                } else if (tk == "cam") {
                    float y = 0, p = 45, d = 200, sx = 0, sz = 0;
                    const int n = std::sscanf(tv.c_str(), "%f,%f,%f,%f,%f", &y, &p, &d, &sx, &sz);
                    if (n == 3 || n == 5) {
                        kf.has_camera = true;
                        kf.yaw = y;
                        kf.pitch = p;
                        kf.distance = d;
                        kf.shift_x = sx;
                        kf.shift_z = sz;
                    }
                }
            }
            upsert_keyframe(&edit, kf);
        }
    }
    *out = std::move(edit);
    return true;
}

void evaluate_trailer_edit(const TrailerEdit& edit, std::uint64_t frame, const ViewRecord& recorded,
                           bool has_recorded, RenderOptions* out) {
    if (!out) return;
    if (has_recorded) {
        out->auto_camera = false;
        out->follow_player = recorded.follow;
        out->voxel = recorded.voxel;
        out->camera.yaw_deg = recorded.yaw;
        out->camera.pitch_deg = recorded.pitch;
        out->camera.distance = recorded.distance;
        out->time_of_day = recorded.hour;
    }
    out->hide_hud = edit.hide_hud;
    out->hero_cid = 0;

    // Evaluate each independent track from the sorted keyframes:
    // - hour: smooth interpolation between surrounding hour keyframes
    // - camera: smoothstep interpolation between surrounding camera keyframes
    // - hero_cid & voxel: step-held from the latest keyframe <= frame
    const TrailerKeyframe* prev_hour = nullptr;
    const TrailerKeyframe* next_hour = nullptr;
    const TrailerKeyframe* prev_cam = nullptr;
    const TrailerKeyframe* next_cam = nullptr;
    for (const TrailerKeyframe& kf : edit.keyframes) {
        if (kf.hour >= 0.0f) {
            if (kf.frame <= frame) {
                prev_hour = &kf;
            } else if (!next_hour) {
                next_hour = &kf;
            }
        }
        if (kf.has_camera) {
            if (kf.frame <= frame) {
                prev_cam = &kf;
            } else if (!next_cam) {
                next_cam = &kf;
            }
        }
        if (kf.frame <= frame) {
            if (kf.hero_cid >= 0) out->hero_cid = kf.hero_cid;
            if (kf.voxel >= 0) out->voxel = (kf.voxel != 0);
        }
    }

    if (prev_hour && next_hour && next_hour->frame > prev_hour->frame) {
        const float t = static_cast<float>(frame - prev_hour->frame) /
                        static_cast<float>(next_hour->frame - prev_hour->frame);
        out->time_of_day = lerp_hour(prev_hour->hour, next_hour->hour, t);
    } else if (prev_hour) {
        out->time_of_day = prev_hour->hour;
    } else if (next_hour) {
        out->time_of_day = next_hour->hour;
    }

    const TrailerKeyframe* from = prev_cam ? prev_cam : next_cam;
    const TrailerKeyframe* to = next_cam ? next_cam : prev_cam;
    if (from) {
        const float t = to->frame > from->frame ? smoothstep(static_cast<float>(frame - from->frame) /
                                                             static_cast<float>(to->frame - from->frame))
                                                : 0.0f;
        const auto between = [t](float a, float b) { return a + (b - a) * t; };
        out->camera.yaw_deg = lerp_angle_deg(from->yaw, to->yaw, t);
        out->camera.pitch_deg = between(from->pitch, to->pitch);
        out->camera.distance = between(from->distance, to->distance);
        out->shift_x = between(from->shift_x, to->shift_x);
        out->shift_z = between(from->shift_z, to->shift_z);
    }
}

bool parse_time_sweep(const std::string& spec, float* start_hour, float* end_hour) {
    const std::size_t sep = spec.find("..");
    if (sep == std::string::npos) return false;
    float a = -1.0f, b = -1.0f;
    if (!parse_time_of_day(spec.substr(0, sep), &a) || a < 0.0f) return false;
    if (!parse_time_of_day(spec.substr(sep + 2), &b) || b < 0.0f) return false;
    if (start_hour) *start_hour = a;
    if (end_hour) *end_hour = b;
    return true;
}

VideoPipe::~VideoPipe() {
    if (pipe_) close(nullptr);
}

bool VideoPipe::open(const std::string& mp4_path, int width, int height, std::string* error) {
    if (pipe_) close(nullptr);
    if (width <= 0 || height <= 0 || (width % 2) != 0 || (height % 2) != 0) {
        if (error) *error = "video dimensions must be positive even integers";
        return false;
    }
    std::error_code ec;
    const fs::path p = fs_path(mp4_path);
    if (p.has_parent_path()) fs::create_directories(p.parent_path(), ec);
    const std::string ffmpeg = find_ffmpeg();
    char cmd[2048];
    std::snprintf(cmd, sizeof cmd,
                  "%s -y -loglevel error -f rawvideo -pix_fmt rgb24 -s %dx%d -r 59.7275 -i - "
                  "-c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p -movflags +faststart %s",
                  shell_quote(ffmpeg).c_str(), width, height, shell_quote(mp4_path).c_str());
#if defined(_WIN32)
    pipe_ = ::_popen(cmd, "wb");
#else
    pipe_ = ::popen(cmd, "w");
#endif
    if (!pipe_) {
        if (error) *error = "failed to spawn ffmpeg (" + ffmpeg + ")";
        return false;
    }
    path_ = mp4_path;
    frames_ = 0;
    return true;
}

bool VideoPipe::write_frame(const std::uint8_t* rgb24, std::size_t bytes) {
    if (!pipe_ || !rgb24 || bytes == 0) return false;
    if (std::fwrite(rgb24, 1, bytes, pipe_) != bytes) return false;
    ++frames_;
    return true;
}

bool VideoPipe::close(std::string* error) {
    if (!pipe_) return true;
#if defined(_WIN32)
    const int rc = ::_pclose(pipe_);
#else
    const int rc = ::pclose(pipe_);
#endif
    pipe_ = nullptr;
    if (rc != 0) {
        if (error) *error = "ffmpeg exited with status " + std::to_string(rc);
        return false;
    }
    return true;
}

}  // namespace log2v
