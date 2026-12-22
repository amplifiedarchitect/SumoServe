// metal/src/engine/stubs_0291.cpp - the 0.2.9 entry points the Metal engine does not implement: the QSA prompt-layer fusions of
// f-042-strix-pf (SUMOSERVE_QSA_FUSE_NR, SUMOSERVE_QSA_FUSE_GATE).  The gated attention answers "not taken" (its documented contract:
// nothing is launched on false, the caller runs the two-step path); the fused norm + rope stops the engine with its name like the
// other QSA prompt kernels (stubs.cpp) - no Metal model has a QSA prompt layer.

#include <cstdint>

#include "sumoserve/kernels/qsa_prompt_attn.hpp"
#include "sumoserve/kernels/rope_scaling.hpp"
#include "sumoserve/prefill/kernels.hpp"

namespace sumoserve::metal_engine { void missing(const char* name); }

namespace sumoserve::kernels {
bool qsa_prompt_attn_batch_gated(const float*, const QsaAttnPools&, const int32_t*, const int32_t*, int64_t, const QsaShapes&,
                                 const float*, uint16_t*, int64_t, int64_t, void*, bool* out_bf16) {
    if (out_bf16 != nullptr) *out_bf16 = false;
    return false;
}
}  // namespace sumoserve::kernels

namespace sumoserve::prefill {
void rms_rope_rows(const float*, int64_t, int64_t, float*, int64_t, const float*, int64_t, int64_t, int64_t, float, int64_t,
                   const sumoserve::kernels::RopeScaling&, void*) {
    sumoserve::metal_engine::missing("sumoserve::prefill::rms_rope_rows");
}
}  // namespace sumoserve::prefill
