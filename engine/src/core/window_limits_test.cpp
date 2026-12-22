// The window limits (include/sumoserve/kernels/window_limits.hpp) and the pipelined-window probe
// (include/sumoserve/program/pipe_probe.hpp): CPU only, header-only.
#include "sumoserve/kernels/cpu/expert.hpp"
#include "sumoserve/kernels/fused_gr.hpp"
#include "sumoserve/kernels/verify_kernels.hpp"
#include "sumoserve/program/pipe_probe.hpp"

#include <cstdio>
#include <cstdlib>

namespace {
#if defined(_WIN32)
void setenv(const char* k, const char* v, int) { _putenv_s(k, v); }   // MSVC has _putenv_s only; an empty value unsets it
void unsetenv(const char* k) { _putenv_s(k, ""); }
#endif
int checks = 0;
void check(bool ok, const char* label) {
    ++checks;
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", label); std::exit(1); }
}
}  // namespace

int main() {
    using namespace sumoserve::kernels;
    check(kVerifyNarrowT == 8, "the narrow window is the 0.2.7 one: 8 rows");
    check(kWindowMaxT == 8 || kWindowMaxT == 12 || kWindowMaxT == 16 || kWindowMaxT == 32 || kWindowMaxT == 64, "a window holds 8, 12, 16, 32 or 64 rows");
    check(kVerifyMaxT == kWindowMaxT, "kVerifyMaxT is the window limit");
    check(kVerifyMaxT >= kVerifyNarrowT, "the wide window is not narrower than the narrow one");
    check(cpu::MAXT == 8, "the CPU kernels' tokens per job stay 8 (a wider window is split into jobs)");
    check(kFusedGrMaxT == 8, "the hyper-connection kernels are built for 8 tokens (a wider window is read in slices)");
    check(kFusedGrWideT == kWindowMaxT, "the caller's token arrays follow the window");
    const int plan_block_cap = kWindowMaxT <= 8 ? 128 : (kWindowMaxT <= 16 ? 256 : (kWindowMaxT <= 32 ? 512 : 1024));
    check(kVerifyMaxT * 10 <= plan_block_cap, "the resident plan's block holds a full window of 10 routed experts a row");

    // the probe: off without the environment (no clock read), and a full cycle of events does not fail when it is on
    unsetenv("SUMOSERVE_P4_TIMING");
    unsetenv("SUMOSERVE_P4_TRACE");
    {
        sumoserve::program::PipeProbe off(4, 4);
        check(!off.on() && !off.timing(), "the probe is off by default");
        check(off.now() == sumoserve::program::PipeProbe::Time{}, "an off probe reads no clock");
        { sumoserve::program::PipeProbe::PumpScope s(off); }
        off.launched(0, 1, off.now());
        off.done(0, 1);
        off.flush();
    }
    setenv("SUMOSERVE_P4_TIMING", "1", 1);
    {
        sumoserve::program::PipeProbe on(4, 4);
        check(on.timing(), "SUMOSERVE_P4_TIMING turns the timing on");
        on.span_start(on.now());
        for (int w = 0; w < 3; ++w)
            for (int k = 0; k < 4; ++k) {
                sumoserve::program::PipeProbe::PumpScope s(on);
                on.busy(2, 3);
                on.free_stage(1, k % 2 == 0);
                const auto before = on.now();
                on.launched(k, w, before);
                on.polled(before);
                on.done(k, w);
                sumoserve::program::PipeProbe::VerdictScope v(on);
            }
        on.span_end(10.0);
        on.flush();
    }
    unsetenv("SUMOSERVE_P4_TIMING");
    std::printf("window_limits_test: %d checks passed (window %d rows)\n", checks, (int) kVerifyMaxT);
    return 0;
}
