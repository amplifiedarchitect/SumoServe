// metal/src/engine/stubs_144.cpp - the 0.1.44 PC entry points the Metal engine does not implement (merge of the Mac branch
// with the PC release): new overloads / new functions that stubs.cpp (generated) does not know.  Each either stops the engine
// with its name (like stubs.cpp) or, where the caller has a documented fallback, answers "not available".  None is reached
// with the Metal defaults: SUMOSERVE_COMMIT_BATCH is off on Metal, the NVFP4 CPU rows need AVX2 / AVX-512, and the K-quant /
// NVFP4 prompt paths are CUDA / HIP only.

#include <cstddef>
#include <cstdint>

#include "sumoserve/kernels/cpu/nvfp4_avx2.hpp"
#include "sumoserve/kernels/cpu/nvfp4_avx512.hpp"
#include "sumoserve/kernels/iq_kernels.hpp"
#include "sumoserve/kernels/native_qsa_indexer.hpp"
#include "sumoserve/kernels/qsa_decode_attn.hpp"
#include "sumoserve/kernels/qsa_select.hpp"
#include "sumoserve/kernels/verify_kernels.hpp"
#include "sumoserve/prefill/kernels.hpp"

namespace sumoserve::metal_engine {
void missing(const char* name);
}

namespace sumoserve::kernels {
void iq_dequant_f16(int, const void*, int64_t, uint16_t*, void*, const float*) { sumoserve::metal_engine::missing("sumoserve::kernels::iq_dequant_f16(scale)"); }
void iq_dequant_gu_f16(int, const void*, const void*, int64_t, int64_t, uint16_t*, void*, const float*) { sumoserve::metal_engine::missing("sumoserve::kernels::iq_dequant_gu_f16(tail)"); }
bool gdn_commit_layers(float*, int64_t, int64_t, const float*, int64_t, const float*, int64_t, const float*, const float*, int64_t,
                       int, int, int, int, int, const int32_t*, void*) { return false; }   // "nothing launched: keep the per-layer loop"
void native_qsa_indexer_append_steps_layers(const float*, int64_t, const int32_t*, int, int, int32_t, float, const QsaIndexerLayers&, int,
                                            const QsaShapes&, int64_t, const RopeScaling&, void*) {
    sumoserve::metal_engine::missing("sumoserve::kernels::native_qsa_indexer_append_steps_layers");
}
}  // namespace sumoserve::kernels

namespace sumoserve::prefill {
void moe_combine(const float*, const int32_t*, const float*, const float*, const float*, float*, int64_t, void*, const float*) {
    sumoserve::metal_engine::missing("sumoserve::prefill::moe_combine(row_sd)");
}
}  // namespace sumoserve::prefill

namespace sumoserve::kernels::cpu {
bool nvfp4_256_fits(int) { return false; }
bool nvfp4_512_fits(int) { return false; }
void nvfp4_256_gu_rows(const uint8_t*, size_t, size_t, int, const void* const*, int, float* const*, int, int, float, float) {
    sumoserve::metal_engine::missing("sumoserve::kernels::cpu::nvfp4_256_gu_rows");
}
void nvfp4_256_rows(const uint8_t*, size_t, int, const void* const*, int, float* const*, int, int, float) {
    sumoserve::metal_engine::missing("sumoserve::kernels::cpu::nvfp4_256_rows");
}
void nvfp4_512_gu_rows(const uint8_t*, size_t, size_t, int, const void* const*, int, float* const*, int, int, float, float) {
    sumoserve::metal_engine::missing("sumoserve::kernels::cpu::nvfp4_512_gu_rows");
}
void nvfp4_512_rows(const uint8_t*, size_t, int, const void* const*, int, float* const*, int, int, float) {
    sumoserve::metal_engine::missing("sumoserve::kernels::cpu::nvfp4_512_rows");
}
}  // namespace sumoserve::kernels::cpu

// SUMOSERVE_QSA_SLOTS (PR #2364): the one-launch-over-the-rows QSA launchers have no Metal kernel; false = "run the per-row calls",
// which is what Verifier::record_window does on a decline.
namespace sumoserve::kernels {
bool qsa_block_scores_slots(const float* const*, const float* const*, const float*, const int32_t*, int64_t, int64_t,
                            const QsaShapes&, float*, void*) { return false; }
bool qsa_decode_attn_slots(const float*, const QsaAttnSlotPools&, const int32_t*, const int32_t*, int64_t, const QsaShapes&,
                           float*, float*, int64_t, void*) { return false; }
void resident_hits_plan(const int32_t*, int, int, const int32_t*, int, const uint8_t*, const unsigned long long*,
                        long long, int32_t*, long long, void*) {
    sumoserve::metal_engine::missing("sumoserve::kernels::resident_hits_plan");
}
void route_tail_renorm(const int32_t*, float*, const int32_t*, int, int, int, int, void*) {
    sumoserve::metal_engine::missing("sumoserve::kernels::route_tail_renorm");
}
}  // namespace sumoserve::kernels
