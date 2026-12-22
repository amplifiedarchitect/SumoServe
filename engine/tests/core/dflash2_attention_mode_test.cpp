#include "sumoserve/core/dflash2_attention_mode.hpp"
#include "sumoserve/kernels/dflash2_mask.hpp"
#include "sumoserve/kernels/dflash2.hpp"

#include <type_traits>

using AttentionSignature = void (*)(const float*, const float*, const float*, const float*, const float*, const int32_t*,
                                    int, int, float*, void*, float*, void*, const int64_t*, const int32_t*, bool);
using AttentionGeomSignature = void (*)(const float*, const float*, const float*, const float*, const float*, const int32_t*,
                                        int, int, int, int, float*, void*, float*, void*, const int64_t*, const int32_t*, bool);
static_assert(std::is_same<decltype(static_cast<AttentionSignature>(&sumoserve::kernels::df2_attention)), AttentionSignature>::value &&
              std::is_same<decltype(static_cast<AttentionGeomSignature>(&sumoserve::kernels::df2_attention)), AttentionGeomSignature>::value,
              "Update the attention call when the shared interface changes");

int main() {
    using sumoserve::core::dflash2_causal_attention;
    using sumoserve::kernels::df2_block_key_visible;
    if (dflash2_causal_attention("", "flash_next") ||
        !dflash2_causal_attention("", "q4_lite") ||
        !dflash2_causal_attention("causal", "flash_next") ||
        dflash2_causal_attention("noncausal", "q4_lite") ||
        dflash2_causal_attention("invalid", "flash_next") ||
        !dflash2_causal_attention("invalid", "q4_lite")) return 1;
    for (int row = 0; row < 8; ++row) {
        for (int key = 0; key < 8; ++key) {
            if (!df2_block_key_visible(false, row, key) ||
                df2_block_key_visible(true, row, key) != (key <= row)) return 1;
        }
    }
}
