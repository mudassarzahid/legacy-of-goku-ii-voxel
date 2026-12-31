// Where a slow frame spent its time (LOG2V_PROFILE=1).
#pragma once

#include <chrono>
#include <cstdio>
#include <utility>
#include <vector>

#include "core/Env.h"

namespace log2v {

class StageClock {
public:
    using Clock = std::chrono::steady_clock;

    // Prints when what it measured took longer than this.
    explicit StageClock(const char* what, double limit_ms = 1000.0 / 59.7275) : what_(what), limit_ms_(limit_ms) {
        if (env::profile()) start_ = last_ = Clock::now();
    }
    StageClock(const StageClock&) = delete;
    StageClock& operator=(const StageClock&) = delete;
    ~StageClock() {
        if (!env::profile() || ms(start_, last_) < limit_ms_) return;
        std::fprintf(stderr, "[profile] slow %s %.1f ms:", what_, ms(start_, last_));
        for (const auto& [name, took] : stages_) {
            if (took >= 0.5) std::fprintf(stderr, " %s %.1f", name, took);
        }
        std::fprintf(stderr, "\n");
    }
    // Ends the stage that began at the last mark.
    void mark(const char* name) {
        if (!env::profile()) return;
        const auto now = Clock::now();
        stages_.emplace_back(name, ms(last_, now));
        last_ = now;
    }

private:
    static double ms(Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double, std::milli>(b - a).count(); }

    const char* what_;
    double limit_ms_;
    Clock::time_point start_{}, last_{};
    std::vector<std::pair<const char*, double>> stages_;
};

}  // namespace log2v
