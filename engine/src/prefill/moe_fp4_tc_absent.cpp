// src/prefill/moe_fp4_tc_absent.cpp - stub for builds without sm_120a / sm_121a CUDA mxf4nvf4 kernels (HIP, older CUDA, non-Blackwell archs).
//
// MIT License
// MIT License, see notices/ENGINE-MIT.txt
#include "sumoserve/prefill/moe_fp4_tc.hpp"

#include <cstdio>
#include <cstdlib>

namespace sumoserve::prefill::fp4_tc {

bool built() { return false; }
bool available() { return false; }
bool wanted() { return false; }
void set_model_has_input_scale(bool) {}
bool model_has_input_scale() { return true; }

void quantize_act(const float*, int64_t, int64_t, void*, void*) {
    std::fprintf(stderr, "sumoserve: fp4_tc::quantize_act called in a build without sm_120a/sm_121a kernels\n");
    std::exit(1);
}

void experts(const sumoserve::prefill::fused::Batch&, const sumoserve::prefill::fused::NativeGeom&, int, int64_t, const void*,
             const void*, const int32_t*, void*, float*, void*) {
    std::fprintf(stderr, "sumoserve: fp4_tc::experts called in a build without sm_120a/sm_121a kernels\n");
    std::exit(1);
}

}  // namespace sumoserve::prefill::fp4_tc
