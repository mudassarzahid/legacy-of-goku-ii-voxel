#include "input/GbaKeys.h"

#include <cstdlib>

namespace log2v {

std::uint32_t gba_key_from_name(const std::string& name) {
    if (name == "A") return kKeyA;
    if (name == "B") return kKeyB;
    if (name == "START") return kKeyStart;
    if (name == "SELECT") return kKeySelect;
    if (name == "UP") return kKeyUp;
    if (name == "DOWN") return kKeyDown;
    if (name == "LEFT") return kKeyLeft;
    if (name == "RIGHT") return kKeyRight;
    if (name == "L") return kKeyL;
    if (name == "R") return kKeyR;
    return 0;
}

std::vector<std::pair<int, std::uint32_t>> parse_press_spec(const std::string& spec) {
    std::vector<std::pair<int, std::uint32_t>> presses;
    std::size_t start = 0;
    while (start <= spec.size()) {
        const std::size_t comma = spec.find(',', start);
        const std::string item = spec.substr(
            start, comma == std::string::npos ? std::string::npos : comma - start);
        if (!item.empty()) {
            const std::size_t colon = item.find(':');
            if (colon != std::string::npos) {
                const int frame = std::atoi(item.substr(0, colon).c_str());
                const std::uint32_t key = gba_key_from_name(item.substr(colon + 1));
                if (key) presses.emplace_back(frame, key);
            }
        }
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return presses;
}

}  // namespace log2v
