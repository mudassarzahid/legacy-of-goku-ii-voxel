#include "core/BuildCache.h"

#include <algorithm>
#include <condition_variable>
#include <deque>
#include <fstream>
#include <mutex>
#include <thread>
#include <random>
#include <string>
#include <utility>

#include "core/Hash.h"

namespace log2v {
namespace fs = std::filesystem;

namespace {

void publish(const fs::path& root, std::uint64_t key, const std::vector<std::byte>& bytes) {
    // Multiple captures may build the same sheet at once. Readers only see
    // complete records and never need to wait for another process.
    const std::string name = std::to_string(key);
    const auto tmp = root / (name + "." + std::to_string(std::random_device{}()) + ".tmp");
    std::ofstream out(tmp, std::ios::binary);
    if (!out) return;
    const std::uint64_t checksum = hash_bytes(bytes.data(), bytes.size(), key);
    out.write(reinterpret_cast<const char*>(&checksum), sizeof checksum);
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    out.close();
    std::error_code ec;
    if (out) fs::rename(tmp, root / name, ec);
    if (!out || ec) fs::remove(tmp, ec);
}

bool is_record_name(const fs::path& path) {
    const std::string name = path.filename().string();
    return !name.empty() &&
           std::all_of(name.begin(), name.end(), [](unsigned char c) { return c >= '0' && c <= '9'; });
}

// Down to three quarters of the room, so that not every start has to.
void make_room(const fs::path& root, std::uintmax_t room) {
    struct File {
        fs::file_time_type read;
        std::uintmax_t size;
        fs::path path;
    };
    std::error_code ec;
    std::vector<File> files;
    std::uintmax_t taken = 0;
    for (fs::directory_iterator it(root, ec), end; !ec && it != end; it.increment(ec)) {
        std::error_code gone;  // another process may be at it too
        if (!it->is_regular_file(gone) || gone || !is_record_name(it->path())) continue;
        const std::uintmax_t size = it->file_size(gone);
        const auto read = it->last_write_time(gone);
        if (gone) continue;
        files.push_back({read, size, it->path()});
        taken += size;
    }
    if (taken <= room) return;
    std::sort(files.begin(), files.end(), [](const File& a, const File& b) { return a.read < b.read; });
    for (const File& f : files) {
        if (taken <= room / 4 * 3) return;
        fs::remove(f.path, ec);
        taken -= f.size;
    }
}

}  // namespace

// Disk latency must not hold up the first frame of an area. All the
// atlas and mesh workers share one bounded queue. The final owner drains it.
struct BuildCache::Writer {
    struct Record {
        std::uint64_t key;
        std::vector<std::byte> bytes;
    };
    fs::path root;
    std::mutex mutex;
    std::condition_variable changed;
    std::deque<Record> queue;
    std::size_t pending = 0;
    bool stopping = false;
    std::thread thread;

    Writer(fs::path dir, std::uintmax_t room) : root(std::move(dir)), thread([this, room] {
        make_room(root, room);
        run();
    }) {}
    ~Writer() {
        {
            const std::lock_guard lock(mutex);
            stopping = true;
        }
        changed.notify_all();
        thread.join();
    }
    void run() {
        std::unique_lock lock(mutex);
        for (;;) {
            changed.wait(lock, [&] { return stopping || !queue.empty(); });
            if (queue.empty()) return;
            // Pushing onto a deque keeps this reference valid. A reader
            // can still find the record while its file is being written.
            const Record& record = queue.front();
            lock.unlock();
            publish(root, record.key, record.bytes);
            lock.lock();
            pending -= record.bytes.size();
            queue.pop_front();
            changed.notify_all();
        }
    }
};

BuildCache::BuildCache(fs::path root, std::uintmax_t room) {
    if (root.empty()) return;
    std::error_code ec;
    fs::create_directories(root, ec);
    if (!ec) writer_ = std::make_shared<Writer>(std::move(root), room);
}

bool BuildCache::read(std::uint64_t key, std::size_t limit, std::vector<std::byte>* bytes) const {
    if (!enabled()) return false;
    {
        const std::lock_guard lock(writer_->mutex);
        for (const auto& pending : writer_->queue) {
            if (pending.key != key) continue;
            if (pending.bytes.size() > limit) return false;
            *bytes = pending.bytes;
            return true;
        }
    }
    const fs::path path = writer_->root / std::to_string(key);
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return false;
    std::uint64_t checksum = 0;
    const auto size = static_cast<std::streamoff>(in.tellg()) - static_cast<std::streamoff>(sizeof checksum);
    if (size <= 0 || static_cast<std::uint64_t>(size) > limit) return false;
    bytes->resize(static_cast<std::size_t>(size));
    in.seekg(0);
    std::error_code ec;
    fs::last_write_time(path, fs::file_time_type::clock::now(), ec);  // for make_room()
    return in.read(reinterpret_cast<char*>(&checksum), sizeof checksum) &&
           in.read(reinterpret_cast<char*>(bytes->data()), size) &&
           checksum == hash_bytes(bytes->data(), bytes->size(), key);
}

void BuildCache::write(std::uint64_t key, std::vector<std::byte> bytes) const {
    if (!enabled() || bytes.empty()) return;
    constexpr std::size_t budget = 64 * 1024 * 1024;
    std::unique_lock lock(writer_->mutex);
    writer_->changed.wait(lock, [&] {
        return writer_->queue.empty() || writer_->pending + bytes.size() <= budget;
    });
    writer_->pending += bytes.size();
    writer_->queue.push_back({key, std::move(bytes)});
    writer_->changed.notify_all();
}

}  // namespace log2v
