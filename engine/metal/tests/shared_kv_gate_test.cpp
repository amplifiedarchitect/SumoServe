// The shared host references the pool, but Metal windows own their KV layout.
#include "sumoserve/core/shared_kv_pool.hpp"

#include <cstdio>

int main() {
    if (sumoserve::core::shared_kv_pool_enabled()) {
        std::fprintf(stderr, "Metal must not enable the shared paged KV allocator\n");
        return 1;
    }
    return 0;
}
