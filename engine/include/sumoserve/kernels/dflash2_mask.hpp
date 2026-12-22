// Visibility of a key in the speculative block (context masking is separate).
#pragma once

#if defined(__CUDACC__) || defined(__HIPCC__)
#define SUMOSERVE_DF2_MASK_HD __host__ __device__
#else
#define SUMOSERVE_DF2_MASK_HD
#endif
namespace sumoserve::kernels {
SUMOSERVE_DF2_MASK_HD constexpr bool df2_block_key_visible(bool causal, int query_row, int key_row) {
    return !causal || key_row <= query_row;
}
}  // namespace sumoserve::kernels
#undef SUMOSERVE_DF2_MASK_HD
