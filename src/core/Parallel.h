// A few threads through one list, in its order.
#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <thread>
#include <vector>

namespace log2v {

// Calls work(i) for every i below `count` on at most `threads` threads, the caller's among them.
template <class Work>
void parallel_for(std::size_t count, std::size_t threads, const Work& work) {
    std::atomic<std::size_t> next{0};
    const auto run = [&] {
        for (std::size_t i = next++; i < count; i = next++) work(i);
    };
    std::vector<std::jthread> others;
    for (std::size_t t = 1; t < std::min({threads, count, std::size_t{std::thread::hardware_concurrency()}}); ++t) others.emplace_back(run);
    run();
}

}  // namespace log2v
