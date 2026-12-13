// Build as a private Linux shared library with c++ -std=c++17 -O2 -shared -fPIC -pthread.
// PyTorch's native MemPool owns stream/event safety. This library only lends
// segments from a single process-lifetime allocation on each CUDA device.
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iterator>
#include <map>
#include <mutex>
#include <utility>

#ifdef _WIN32
#define PTCG_EXPORT extern "C" __declspec(dllexport)
#else
#define PTCG_EXPORT extern "C"
#endif

namespace {
constexpr std::size_t alignment = 512;
struct Arena {
    std::uintptr_t base = 0;
    std::map<std::size_t, std::size_t> available;
    std::map<std::size_t, std::size_t> lent;
};
std::array<Arena, 4> arenas;
std::mutex mutex;
bool valid(int device) { return device >= 0 && device < static_cast<int>(arenas.size()); }
}

PTCG_EXPORT int ptcg_arena_register(int device, void* base, std::size_t size) noexcept {
    try {
        std::lock_guard<std::mutex> guard(mutex);
        if (!valid(device) || !base || !size || size % alignment || arenas[device].base) return 0;
        auto& arena = arenas[device];
        arena.available.emplace(0, size);
        arena.base = reinterpret_cast<std::uintptr_t>(base);
        return 1;
    } catch (...) { return 0; }
}

PTCG_EXPORT void* ptcg_arena_alloc(std::ptrdiff_t request, int device, void*) noexcept {
    try {
        std::lock_guard<std::mutex> guard(mutex);
        if (!valid(device) || request <= 0 || !arenas[device].base) return nullptr;
        auto& arena = arenas[device];
        const auto size = (static_cast<std::size_t>(request) + alignment - 1) / alignment * alignment;
        auto best = arena.available.end();
        for (auto it = arena.available.begin(); it != arena.available.end(); ++it)
            if (it->second >= size && (best == arena.available.end() || it->second < best->second)) best = it;
        if (best == arena.available.end()) return nullptr;
        const auto offset = best->first;
        const auto space = best->second;
        arena.lent.emplace(offset, size);
        try {
            if (space > size) arena.available.emplace(offset + size, space - size);
        } catch (...) {
            arena.lent.erase(offset);
            return nullptr;
        }
        arena.available.erase(best);
        return reinterpret_cast<void*>(arena.base + offset);
    } catch (...) { return nullptr; }
}

PTCG_EXPORT void ptcg_arena_free(void* pointer, std::size_t, int device, void*) noexcept {
    if (!pointer) return;
    std::lock_guard<std::mutex> guard(mutex);
    if (!valid(device)) std::abort();
    auto& arena = arenas[device];
    auto offset = reinterpret_cast<std::uintptr_t>(pointer) - arena.base;
    auto segment = arena.lent.extract(offset);
    if (segment.empty()) std::abort();
    auto after = arena.available.lower_bound(offset);
    if (after != arena.available.end() && offset + segment.mapped() == after->first) {
        segment.mapped() += after->second;
        after = arena.available.erase(after);
    }
    if (after != arena.available.begin()) {
        auto before = std::prev(after);
        if (before->first + before->second == offset) {
            before->second += segment.mapped();
            return;
        }
    }
    arena.available.insert(std::move(segment));
}
