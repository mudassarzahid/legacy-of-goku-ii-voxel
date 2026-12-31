// Per-stage frame profiler for the interactive loop (enabled via LOG2V_PROFILE=1).
#pragma once

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <vector>

#include "render/GlCommon.h"

namespace log2v {

class FrameProfile {
public:
    enum Stage { kEvents, kEmulate, kWorld, kLoad, kDraw, kDesk, kOverlay, kSwap, kPace, kStages };

    explicit FrameProfile(bool on) : on_(on) {
        if (!on_) return;
        gpu_timer_ = has_gpu_timer();
        if (gpu_timer_) glGenQueries(2, queries_);
        last_ = window_start_ = std::chrono::steady_clock::now();
    }
    void begin_frame() {
        if (!on_) return;
        last_ = std::chrono::steady_clock::now();
        frame_start_ = last_;
    }
    void mark(Stage stage) {
        if (!on_) return;
        const auto now = std::chrono::steady_clock::now();
        const double ms = std::chrono::duration<double, std::milli>(now - last_).count();
        sum_[stage] += ms;
        now_[stage] += ms;
        max_[stage] = std::max(max_[stage], ms);
        last_ = now;
    }
    // GPU draw time: a query per frame, read one frame later to avoid stalls.
    void gpu_begin() {
        if (!on_ || !gpu_timer_) return;
        glBeginQuery(GL_TIME_ELAPSED, queries_[frames_ & 1]);
    }
    void gpu_end() {
        if (!on_ || !gpu_timer_) return;
        glEndQuery(GL_TIME_ELAPSED);
        if (frames_ > 0) {
            GLuint64 ns = 0;
            glGetQueryObjectui64v(queries_[(frames_ + 1) & 1], GL_QUERY_RESULT, &ns);
            const double ms = static_cast<double>(ns) / 1e6;
            gpu_sum_ += ms;
            gpu_max_ = std::max(gpu_max_, ms);
        }
    }
    void ran(int game_frames) {
        if (!on_) return;
        game_frames_ += game_frames;
        if (game_frames == 0) ++repeated_;
        if (game_frames > 1) ++caught_up_;
    }
    void end_frame(double rebuild_ms) {
        if (!on_) return;
        const double ms = std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - frame_start_).count();
        frame_ms_.push_back(ms);
        if (rebuild_ms > 0.0) {
            ++rebuilds_;
            rebuild_sum_ += rebuild_ms;
        }
        static const char* names[kStages] = {"events", "emulate", "world", "load", "draw", "desk",
                                             "overlay", "swap", "pace"};
        if (ms > kSlowMs) {
            std::fprintf(stderr, "[frame] slow, no. %llu: %.1f ms:", static_cast<unsigned long long>(frames_), ms);
            for (int st = 0; st < kStages; ++st) {
                if (now_[st] >= 0.5) std::fprintf(stderr, " %s %.1f", names[st], now_[st]);
            }
            std::fprintf(stderr, "\n");
        }
        now_.fill(0.0);
        if (++frames_ % 300 != 0) return;
        std::vector<double> sorted = frame_ms_;
        std::sort(sorted.begin(), sorted.end());
        double total = 0.0;
        int late = 0;
        for (const double f : frame_ms_) {
            total += f;
            if (f > 1000.0 / 59.7275 + 1.0) ++late;
        }
        const double n = static_cast<double>(frame_ms_.size());
        std::fprintf(stderr, "[frame] %zu frames %.1f fps: frame mean %.2f p95 %.2f max %.2f ms,"
                     " %d over a GBA frame; gpu mean %.2f max %.2f; rebuilt %d x %.2f ms |",
                     frame_ms_.size(), 1000.0 * n / total, total / n,
                     sorted[sorted.size() * 95 / 100], sorted.back(), late, gpu_sum_ / (n - 1),
                     gpu_max_, rebuilds_, rebuilds_ ? rebuild_sum_ / rebuilds_ : 0.0);
        for (int s = 0; s < kStages; ++s) {
            std::fprintf(stderr, " %s %.2f/%.1f", names[s], sum_[s] / n, max_[s]);
        }
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - window_start_).count();
        std::fprintf(stderr, " | game %d frames %.2f Hz, %d repeated, %d caught up\n", game_frames_,
                     game_frames_ / seconds, repeated_, caught_up_);
        window_start_ = std::chrono::steady_clock::now();
        game_frames_ = repeated_ = caught_up_ = 0;
        frame_ms_.clear();
        sum_.fill(0.0);
        max_.fill(0.0);
        gpu_sum_ = gpu_max_ = rebuild_sum_ = 0.0;
        rebuilds_ = 0;
    }

private:
    static bool has_gpu_timer() {
#if defined(__APPLE__)
        return true;
#else
        return ::log2v::gl::GenQueries && ::log2v::gl::BeginQuery && ::log2v::gl::EndQuery &&
               ::log2v::gl::GetQueryObjectui64v;
#endif
    }

    bool on_ = false;
    bool gpu_timer_ = false;
    GLuint queries_[2] = {0, 0};
    std::uint64_t frames_ = 0;
    std::chrono::steady_clock::time_point last_, frame_start_;
    static constexpr double kSlowMs = 25.0;  // a refresh of 60 Hz missed
    std::array<double, kStages> sum_{}, max_{}, now_{};
    std::vector<double> frame_ms_;
    double gpu_sum_ = 0.0, gpu_max_ = 0.0, rebuild_sum_ = 0.0;
    int rebuilds_ = 0;
    int game_frames_ = 0, repeated_ = 0, caught_up_ = 0;
    std::chrono::steady_clock::time_point window_start_{};
};

}  // namespace log2v
