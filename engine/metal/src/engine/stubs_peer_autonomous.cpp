// metal/src/engine/stubs_peer_autonomous.cpp - the kernel-library entry points PR #7310 (SUMOSERVE_PEER_DIRECT_SIGNAL / SUMOSERVE_PEER_AUTONOMOUS)
// added, and the wider resident_plan, which Metal does not implement (it has no second GPU tier). Same job and shape as stubs.cpp: each stops
// the engine with its name (metal/src/engine/missing.cpp). Written by hand from the headers, not from a link log: not built on a Mac yet.
// A symbol that gets a Metal implementation is deleted from here.

#include "sumoserve/kernels/elementwise.hpp"
#include "sumoserve/kernels/verify_kernels.hpp"

namespace sumoserve::metal_engine {
void missing(const char* name);
}

namespace sumoserve::kernels {
void resident_plan(const int32_t* p0, int p1, int p2, const int32_t* p3, int p4, const uint8_t* p5, const unsigned long long* p6,
                   long long p7, int32_t* p8, long long p9, uint32_t* p10, uint32_t p11, void* p12, uint32_t* p13, bool p14) {
    sumoserve::metal_engine::missing("sumoserve::kernels::resident_plan");
}
void scatter_rows_and_signal_f32(const float* p0, float* p1, const int32_t* p2, int64_t p3, int64_t p4, uint32_t* p5, uint32_t p6, int* p7,
                                 void* p8, uint32_t* p9, uint32_t p10) {
    sumoserve::metal_engine::missing("sumoserve::kernels::scatter_rows_and_signal_f32");
}
void scatter_rows_and_signal_fixed_f32(const float* p0, float* p1, const int32_t* p2, const int32_t* p3, int64_t p4, int64_t p5, int* p6,
                                       void* p7, uint32_t* p8, uint32_t p9) {
    sumoserve::metal_engine::missing("sumoserve::kernels::scatter_rows_and_signal_fixed_f32");
}
void peer_plan(const int32_t* p0, int p1, int p2, const int32_t* p3, int p4, const uint8_t* p5, const unsigned long long* p6, long long p7,
               unsigned long long* p8, int32_t* p9, int32_t* p10, int32_t* p11, int32_t* p12, int32_t* p13, void* p14) {
    sumoserve::metal_engine::missing("sumoserve::kernels::peer_plan");
}
void signal_stream_done(uint32_t* p0, uint32_t p1, void* p2) { sumoserve::metal_engine::missing("sumoserve::kernels::signal_stream_done"); }
}  // namespace sumoserve::kernels
