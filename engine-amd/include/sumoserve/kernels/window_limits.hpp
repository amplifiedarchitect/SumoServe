// include/sumoserve/kernels/window_limits.hpp - how many rows one verify / batch window can hold.
//
// Until 0.2.7 a window held at most 8 rows.  The CUDA and HIP engines now hold up to 16 (four pipelined groups of 16
// slots = 64 slots on a four-card split: docs/BATCHING.md), so every compile-time maximum that follows the window
// (the verifier's per-row arrays, the expert pool's per-token tables, the resident plan's one-thread-per-entry block)
// is derived from ONE number.  It is a macro because the SYCL and Metal builds compile the same shared headers and
// must not change: they get the default, 8.  The CUDA / HIP CMake sets SUMOSERVE_VERIFY_MAX_T from the cache variable
// SUMOSERVE_WINDOW_MAX_T (8 or 16; -DSUMOSERVE_WINDOW_MAX_T=8 builds an engine whose windows are the 0.2.7 ones).
//
// The rule every user of the number follows: a window of up to kVerifyNarrowT rows runs EXACTLY the code it ran at 8
// (the same kernel instantiations, the same buffer sizes); the wider code is reached only by a window of 9..16 rows.
#pragma once

#ifndef SUMOSERVE_VERIFY_MAX_T
#define SUMOSERVE_VERIFY_MAX_T 8
#endif

namespace sumoserve::kernels {

/// The window every 0.2.7 kernel was built for: windows of up to this many rows keep their instantiations.
inline constexpr int kVerifyNarrowT = 8;
/// The most rows one window can hold in this build (8 or 16).
inline constexpr int kWindowMaxT = SUMOSERVE_VERIFY_MAX_T;
/// The most batch slots a single Strix Halo engine may hold under SUMOSERVE_HALO_Q4=1 (rotated in kWindowMaxT windows).
inline constexpr int kBatchMaxSlots = 64;

static_assert(kWindowMaxT == 8 || kWindowMaxT == 12 || kWindowMaxT == 16 || kWindowMaxT == 32 || kWindowMaxT == 64 || kWindowMaxT == 128, "SUMOSERVE_VERIFY_MAX_T is 8, 12, 16, 32, 64 or 128");

}  // namespace sumoserve::kernels
