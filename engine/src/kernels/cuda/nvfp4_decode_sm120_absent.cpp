// src/kernels/cuda/nvfp4_decode_sm120_absent.cpp - Fallback stub when sm_120a/sm_121a is not in CUDA_ARCHITECTURES.
//
// MIT License
// MIT License, see notices/ENGINE-MIT.txt
#include "sumoserve/kernels/nvfp4_decode_sm120.hpp"

namespace sumoserve::kernels {

void nvfp4_decode_sm120_set_override(int) noexcept {}

bool nvfp4_decode_sm120_available() noexcept { return false; }

bool nvfp4_decode_sm120_grouped(const NativeExpertLayout&, const unsigned long long*, const int32_t*,
                                const int32_t*, const int32_t*, const int32_t*, int64_t, int64_t,
                                const void*, void*, float*, void*) {
    return false;
}

}  // namespace sumoserve::kernels
