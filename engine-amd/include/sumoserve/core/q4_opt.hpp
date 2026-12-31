// include/sumoserve/core/q4_opt.hpp - the Qwen4-35B-A3B (q4_lite shape) decode / prefill speed-ups ported from alesha-pro/SumoServe qwen4-opt (0d42d69f1a).
//
// SUMOSERVE_Q4_OPT is defined by cmake/sumoserve_geometry.cmake for the q4_lite shape only.  Every other build (Flash-Next, Qwen3.6, Ling, Hy4, Inkling, SYCL ...)
// leaves it undefined and compiles the text it had before: the changes sit inside #ifdef SUMOSERVE_Q4_OPT, and `q4_opt_enabled()` is a constant false there.
// In a q4_lite build SUMOSERVE_Q4_OPT=0 in the environment switches the changes off again (the unpatched engine's paths, for an A/B on the same binary).
//
// On HIP the paths are OFF at run time except on the cards that switch them on: the SUMOSERVE_RDNA23 cards (rdna23_active(), sumoserve/core/rdna23_opt.hpp), the
// RX 7900 XTX with SUMOSERVE_XTX_Q4=1 (gfx1100, 96 CUs: sumoserve/core/xtx_q4.hpp) and, in a build
// with -DSUMOSERVE_HALO_Q4_BUILD=ON (off by default), the Strix Halo with SUMOSERVE_HALO_Q4=1 (gfx1151, 40 CUs, integrated: sumoserve/core/halo_q4.hpp).  Any other
// card, and these cards without their switch, take the paths they took before.  SUMOSERVE_HALO_Q4_EXACT=1 keeps the bitwise parts only (the 256 x 8 router on the
// logits rounds its weights differently from router_top10: q4_router_fast is false there).
#pragma once

#include "sumoserve/core/q4_arch_switch.hpp"

#include <cstdlib>

#if defined(SUMOSERVE_USE_HIP) || defined(__HIPCC__)
#include "sumoserve/core/rdna23_opt.hpp"
#include "sumoserve/core/r9700_q4.hpp"
#if defined(SUMOSERVE_Q4_OPT)
#include "sumoserve/core/xtx_q4.hpp"
#endif
#if defined(SUMOSERVE_Q4_OPT) && defined(SUMOSERVE_HALO_Q4_BUILD)
#include "sumoserve/core/halo_q4.hpp"
#endif
#endif

namespace sumoserve::core {

#if defined(SUMOSERVE_Q4_OPT)
inline bool q4_opt_enabled() {
#if defined(SUMOSERVE_USE_HIP) || defined(__HIPCC__)
    // The HIP q4_lite build defines SUMOSERVE_Q4_OPT only so the SUMOSERVE_RDNA23 cards (RX 7900 XT; RX 6700 XT, RX 6750 XT, RX 6700, RX 6800 XT)
    // and the RX 7900 XTX (SUMOSERVE_XTX_Q4=1) can take these paths: on HIP they are on only where rdna23_active() / xtx_q4_active() say so,
    // and SUMOSERVE_Q4_OPT=0 switches them off there. Every other AMD card runs what a build without the macro ran (0.1.75.1), whatever
    // SUMOSERVE_Q4_OPT says; the compile-time-only sites (native_bf16.cu, verify_kernels.cu) ask this through their `fast` bits.
    static const bool env_off = [] {
        const char* v = std::getenv("SUMOSERVE_Q4_OPT");
        return v != nullptr && v[0] == '0';
    }();
    if (env_off) return false;
    if (sumoserve::core::rdna23_active()) return true;
    if (sumoserve::core::r9700_q4_active() && !sumoserve::core::r9700_q4_exact()) return true;
    if (sumoserve::core::xtx_q4_active()) return true;
    if (sumoserve::core::q4_arch_enabled()) return true;
#if defined(SUMOSERVE_HALO_Q4_BUILD)
    return sumoserve::core::halo_q4_active();   // the Strix Halo (SUMOSERVE_HALO_Q4=1 on a gfx1151, 40 CUs, integrated); a build without SUMOSERVE_HALO_Q4_BUILD never asks
#else
    return false;
#endif
#else
    static const bool on = [] { const char* v = std::getenv("SUMOSERVE_Q4_OPT"); return v == nullptr || v[0] != '0'; }();
    return on;
#endif
}
#else
constexpr bool q4_opt_enabled() { return false; }
#endif

/// a q4_lite speed-up that does not round exactly as the path it replaces: on CUDA whenever q4_opt_enabled() (as before); on the HIP Strix Halo build
/// not under SUMOSERVE_HALO_Q4_EXACT=1, and under SUMOSERVE_Q4_ARCH=1 not under SUMOSERVE_Q4_ARCH_EXACT=1 / SUMOSERVE_EXACT=1
#if defined(SUMOSERVE_Q4_OPT) && defined(SUMOSERVE_HALO_Q4_BUILD)
inline bool q4_opt_lossy() { return q4_opt_enabled() && !halo_q4_exact() && !r9700_q4_exact() && !(q4_arch_enabled() && q4_arch_exact()); }
#elif defined(SUMOSERVE_USE_HIP) || defined(__HIPCC__)
inline bool q4_opt_lossy() { return q4_opt_enabled() && !r9700_q4_exact() && !(q4_arch_enabled() && q4_arch_exact()); }
#else
inline bool q4_opt_lossy() { return q4_opt_enabled() && !(q4_arch_enabled() && q4_arch_exact()); }
#endif

/// the 256 experts / top-8 router shape of Qwen4-35B-A3B (the fused router and plan kernels exist for this shape only).  The router on the logits
/// picks the same experts as router_top10 but its weights are within fp32 rounding of it: a lossy part.
inline bool q4_router_fast(long long n_expert, long long k) { return q4_opt_lossy() && n_expert == 256 && k == 8; }

}  // namespace sumoserve::core
