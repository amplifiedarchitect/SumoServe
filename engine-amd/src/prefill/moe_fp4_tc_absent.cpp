// src/prefill/moe_fp4_tc_absent.cpp - stub for builds without sm_120a / sm_121a CUDA mxf4nvf4 kernels (HIP, older CUDA, non-Blackwell archs).
//
// MIT License
// MIT License, see LICENSE
#include "sumoserve/prefill/moe_fp4_tc.hpp"

#include <cstdio>
#include <cstdlib>

namespace sumoserve::prefill::fp4_tc {

bool built() { return false; }
bool available() { return false; }
bool wanted() { return false; }
void set_model_has_input_scale(bool) {}
bool model_has_input_scale() { return true; }
void want_dm_f16(bool) {}
bool dm_f16_used() { return false; }
void set_row_scale_override(int) {}
void set_v5_override(int) {}

void quantize_act(const float*, int64_t, int64_t, void*, void*) {
    std::fprintf(stderr, "sumoserve: fp4_tc::quantize_act called in a build without sm_120a/sm_121a kernels\n");
    std::exit(1);
}

void experts(const sumoserve::prefill::fused::Batch&, const sumoserve::prefill::fused::NativeGeom&, int, int64_t, const void*,
             const void*, const int32_t*, void*, float*, void*, bool, bool* dm16_out) {
    if (dm16_out != nullptr) *dm16_out = false;
    std::fprintf(stderr, "sumoserve: fp4_tc::experts called in a build without sm_120a/sm_121a kernels\n");
    std::exit(1);
}

}  // namespace sumoserve::prefill::fp4_tc
