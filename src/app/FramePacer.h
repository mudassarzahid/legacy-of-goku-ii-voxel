#pragma once

#include <algorithm>
#include <chrono>
#include <cmath>

namespace log2v {

// How many game frames to run before the next present, by the clock: a present that misses its
// refresh makes the next one run the frames it missed, so neither the game nor its sound slows down.
//
// The GBA draws 59.7275 frames a second (228 lines of 1232 cycles at 2^24 Hz). On a display within 2%
// of a whole multiple of that (60 Hz, 120 Hz) one game frame comes every n refreshes, so each stays
// on screen equally long. Whole refreshes are counted there, so neither the display's rounded rate
// (59.94 Hz reads 60) nor the jitter of waking up adds up. Elsewhere (75 Hz, 144 Hz, a present that
// does not wait) frames come at the GBA's rate and some stay one refresh longer.
class FramePacer {
public:
    using Clock = std::chrono::steady_clock;
    static constexpr double kGbaFrameSeconds = 228.0 * 1232.0 / 16777216.0;
    // A stall longer than this (a window drag, a first tree build) is not
    // caught up: the game pauses through it instead of jumping ahead.
    static constexpr int kMaxCatchUp = 6;

    void set_refresh(double hz) {
        refresh_s_ = hz > 1.0 ? 1.0 / hz : 1.0 / 60.0;
        const double gba_hz = 1.0 / kGbaFrameSeconds;
        const int n = hz > 1.0 ? std::max(1, static_cast<int>(std::lround(hz / gba_hz))) : 0;
        locked_ = n > 0 && std::fabs(hz / n - gba_hz) <= 0.02 * gba_hz;
        unit_s_ = locked_ ? refresh_s_ : kGbaFrameSeconds;
        per_frame_ = locked_ ? n : 1;
    }

    // Starts the count again: after a pause, a dialog, fast forward.
    void reset(Clock::time_point now) {
        last_ = now;
        due_ = 0.0;
    }

    // The frames due now (0 when this present comes before the next one).
    // on_vsync: the last present waited for a refresh.
    int frames(Clock::time_point now, bool on_vsync) {
        const double e = std::chrono::duration<double>(now - last_).count() / unit_s_;
        last_ = now;
        const double whole = std::round(e);
        if (locked_ && on_vsync && whole >= 1.0 && std::fabs(e - whole) < 0.25) {
            // Whole refreshes have passed since the last present, so the
            // count is whole too: what a late wake left over goes.
            due_ = std::round(due_ + whole);
        } else {
            due_ += e;
        }
        // Due at half a frame: a vsync-paced count sits on whole numbers, as
        // far as it can be from where a frame changes.
        int k = static_cast<int>(std::floor((due_ + 0.5) / per_frame_));
        if (k > kMaxCatchUp) {
            due_ = 0.0;
            return kMaxCatchUp;
        }
        due_ -= k * per_frame_;
        return std::max(k, 0);
    }

    // Seconds from now until the next frame is due. Where the present does
    // not wait for vsync (macOS does not for an occluded window) the loop
    // sleeps that long instead of drawing the same frame over and over.
    double until_due(Clock::time_point now) const {
        const double since = std::chrono::duration<double>(now - last_).count() / unit_s_;
        return std::max(0.0, (per_frame_ - 0.5 - due_ - since) * unit_s_);
    }

    double refresh_seconds() const { return refresh_s_; }

private:
    Clock::time_point last_ = Clock::now();
    double refresh_s_ = 1.0 / 60.0;
    double unit_s_ = kGbaFrameSeconds;
    double due_ = 0.0;
    int per_frame_ = 1;
    bool locked_ = false;
};

}  // namespace log2v
