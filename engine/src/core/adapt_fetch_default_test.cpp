// src/core/adapt_fetch_default_test.cpp - SUMOSERVE_ADAPT_FETCH=2 as the default of a compute capability 12.x card with at most 16 GiB of memory
// (0.2.17, owner yes 11-19; BW-9 in phaseA-tests/bw/RESULTS-BW-F.md): which cards, the off switches, the user's own value, the start-up flag.
// No GPU needed.  Its own program (not nv_defaults_test) because apply_nv_defaults reads sumoserve::qwen_defaults_026(), which caches
// SUMOSERVE_DEFAULTS at its first call; this test never sets it.
#include "sumoserve/core/nv_defaults.hpp"

#include <cstdio>
#include <cstdlib>
#include <string>

static int fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++fails; } } while (0)

static void unset(const char* k) {
#if defined(_WIN32)
    _putenv_s(k, "");
#else
    unsetenv(k);
#endif
}
static void put(const char* k, const char* v) {
#if defined(_WIN32)
    _putenv_s(k, v);
#else
    setenv(k, v, 1);
#endif
}

static const char* val(const char* k) { return std::getenv(k); }
static bool has(const std::vector<std::pair<std::string, std::string>>& t, const char* k, const char* v) {
    for (const auto& kv : t)
        if (kv.first == k) return kv.second == v;
    return false;
}
static bool lacks(const std::vector<std::pair<std::string, std::string>>& t, const char* k) {
    for (const auto& kv : t)
        if (kv.first == k) return false;
    return true;
}
static bool in(const std::vector<std::string>& v, const char* k) {
    for (const auto& s : v)
        if (s == k) return true;
    return false;
}

int main() {
    using namespace sumoserve::core;
    const uint64_t GiB = 1ull << 30;
    unset("SUMOSERVE_SM120_PERF"); unset("SUMOSERVE_SM121_PERF"); unset("SUMOSERVE_SM100_PERF"); unset("SUMOSERVE_SM90_PERF"); unset("SUMOSERVE_SM89_PERF"); unset("SUMOSERVE_SM86_PERF"); unset("SUMOSERVE_SM80_PERF"); unset("SUMOSERVE_SM70_PERF"); unset("SUMOSERVE_SM60_PERF");
    unset("SUMOSERVE_DEFAULTS"); unset("SUMOSERVE_EMULATE_CC"); unset("SUMOSERVE_ADAPT_FETCH"); unset("SUMOSERVE_Q4_OPT"); unset("SUMOSERVE_Q4_ARCH");

    // the card rule: compute capability 12.x, 0 < memory <= 16 GiB
    CHECK(kAdaptFetchMaxVramBytes == 16 * GiB);
    CHECK(adapt_fetch_default_card(12, 0, 12 * GiB));                    // RTX 5070 12 GB (the owner PC)
    CHECK(adapt_fetch_default_card(12, 0, 16 * GiB - (1ull << 20)));     // RTX 5060 Ti / 5070 Ti / 5080 16 GB: about 15.9 GiB reported
    CHECK(adapt_fetch_default_card(12, 0, 16 * GiB));                    // exactly 16 GiB
    CHECK(adapt_fetch_default_card(12, 0, 8 * GiB));                     // RTX 5060 8 GB, laptop parts
    CHECK(adapt_fetch_default_card(12, 0, 5 * GiB));
    CHECK(adapt_fetch_default_card(12, 1, 16 * GiB));                    // 12.x, the rule does not look at the minor
    CHECK(!adapt_fetch_default_card(12, 0, 16 * GiB + 1));               // over 16 GiB
    CHECK(!adapt_fetch_default_card(12, 0, 24 * GiB));                   // RTX PRO 4000 24 GB
    CHECK(!adapt_fetch_default_card(12, 0, 32 * GiB));                   // RTX 5090
    CHECK(!adapt_fetch_default_card(12, 0, 72 * GiB));                   // RTX PRO 5000 72 GB
    CHECK(!adapt_fetch_default_card(12, 1, 121 * GiB));                  // GB10, unified memory
    CHECK(!adapt_fetch_default_card(12, 0, 0));                          // memory unknown: no
    CHECK(adapt_fetch_default_card(8, 6, 8 * GiB));                      // RTX 3070 8 GB (Track 6A)
    CHECK(adapt_fetch_default_card(8, 6, 12 * GiB));                     // RTX 3060 12 GB (Track 6A)
    CHECK(!adapt_fetch_default_card(8, 6, 16 * GiB));                    // RTX A4000 16 GB (> 13 GiB)
    CHECK(adapt_fetch_default_card(8, 9, 8 * GiB));                      // RTX 4060 8 GB (Track 6A)
    CHECK(adapt_fetch_default_card(8, 9, 12 * GiB));                     // RTX 4070 / 4070 Ti 12 GB (Track 6A)
    CHECK(!adapt_fetch_default_card(8, 9, 16 * GiB));                    // RTX 4080 16 GB (> 13 GiB)
    CHECK(!adapt_fetch_default_card(9, 0, 16 * GiB));
    CHECK(!adapt_fetch_default_card(10, 0, 16 * GiB));
    CHECK(!adapt_fetch_default_card(6, 0, 16 * GiB));                    // P100 16 GB

    auto unset_sm120 = [] {
        for (const char* k : {
                 "SUMOSERVE_ADAPT_FETCH", "SUMOSERVE_VERIFY_DEVICE_HITS", "SUMOSERVE_L2_PF", "SUMOSERVE_HC_UPMIX",
                 "SUMOSERVE_Q80_ROWS1", "SUMOSERVE_EXP_MODE", "SUMOSERVE_SIDE_MIXER", "SUMOSERVE_DEQUANT_SIDE",
                 "SUMOSERVE_QFUSE", "SUMOSERVE_LFUSE", "SUMOSERVE_PLE_COMPACT", "SUMOSERVE_PLE_COPY_STREAM",
                 "SUMOSERVE_PF_FUSED_KQ", "SUMOSERVE_HC_Q8", "SUMOSERVE_PREFILL_CPU_SHARE_NT", "SUMOSERVE_PREFILL_NVFP4",
                 "SUMOSERVE_GRAPH_PRIO", "SUMOSERVE_LFUSE_PAIR", "SUMOSERVE_BATCH_SIDE_MIXER", "SUMOSERVE_BATCH_QSA_STREAM_OPT",
                 "SUMOSERVE_BATCH_SLOT_RUNS", "SUMOSERVE_DF_PLE"}) {
            unset(k);
        }
    };

#ifdef SUMOSERVE_Q4_OPT
    constexpr size_t kSm120Base = 17;
#else
    constexpr size_t kSm120Base = 12;
#endif
    // the table: the sm_120 entries (kSm120Base, #6431: L2_PF opt-in), + ADAPT_FETCH for <= 16 GiB or + VERIFY_DEVICE_HITS for > 16 GiB
    {
        const auto t = nv_default_env(12, 0, false, 12 * GiB);
        CHECK(t.size() == kSm120Base + 1 && has(t, "SUMOSERVE_ADAPT_FETCH", "2") && has(t, "SUMOSERVE_HC_UPMIX", "1") && has(t, "SUMOSERVE_EXP_MODE", "8"));
        CHECK(nv_default_env(12, 0, false, 16 * GiB).size() == kSm120Base + 1);
        CHECK(nv_default_env(12, 0, false, 32 * GiB).size() == kSm120Base + 1 &&
              has(nv_default_env(12, 0, false, 32 * GiB), "SUMOSERVE_VERIFY_DEVICE_HITS", "1") &&
              lacks(nv_default_env(12, 0, false, 32 * GiB), "SUMOSERVE_ADAPT_FETCH"));
        CHECK(nv_default_env(12, 0, false, 0).size() == kSm120Base);      // no memory given: the base sm_120 table
        CHECK(nv_default_env(12, 0, false).size() == kSm120Base);
        CHECK(nv_default_env(12, 0, true, 12 * GiB).empty());           // SUMOSERVE_DEFAULTS=026
        put("SUMOSERVE_SM120_PERF", "0");
        CHECK(nv_default_env(12, 0, false, 12 * GiB).empty());          // SUMOSERVE_SM120_PERF=0 leaves the whole table out, the switch with it
        unset("SUMOSERVE_SM120_PERF");
        CHECK(nv_default_env(12, 1, false, 12 * GiB).size() == 12);     // a 12.1 part: 11 base + ADAPT_FETCH when <= 16 GiB
        CHECK(nv_default_env(12, 1, false, 121 * GiB).size() == 12 &&
              has(nv_default_env(12, 1, false, 121 * GiB), "SUMOSERVE_VERIFY_DEVICE_HITS", "1") &&
              lacks(nv_default_env(12, 1, false, 121 * GiB), "SUMOSERVE_ADAPT_FETCH"));
    }
    // sm_86 & sm_89 <= 13 GiB get ADAPT_FETCH=2; > 13 GiB and older architectures do not
    CHECK(has(nv_default_env(8, 6, false, 12 * GiB), "SUMOSERVE_ADAPT_FETCH", "2"));
    CHECK(has(nv_default_env(8, 9, false, 12 * GiB), "SUMOSERVE_ADAPT_FETCH", "2"));
    CHECK(lacks(nv_default_env(8, 6, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
    CHECK(lacks(nv_default_env(8, 9, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
    CHECK(lacks(nv_default_env(7, 0, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
    CHECK(lacks(nv_default_env(6, 0, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
    CHECK(nv_default_env(10, 0, false, 16 * GiB).empty());
    {
        put("SUMOSERVE_Q4_ARCH", "1");
        CHECK(lacks(nv_default_env(8, 0, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
        CHECK(lacks(nv_default_env(9, 0, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
        CHECK(lacks(nv_default_env(10, 0, false, 16 * GiB), "SUMOSERVE_ADAPT_FETCH"));
        CHECK(has(nv_default_env(10, 0, false, 32 * GiB), "SUMOSERVE_VERIFY_DEVICE_HITS", "1"));
        unset("SUMOSERVE_Q4_ARCH");
    }

    // apply_nv_defaults: sets the environment where the user has not
    {
        unset_sm120();
        const auto set = apply_nv_defaults(12, 0, 12 * GiB);
        CHECK(in(set, "SUMOSERVE_ADAPT_FETCH") && set.size() == kSm120Base + 1);
        const char* v = val("SUMOSERVE_ADAPT_FETCH");
        CHECK(v != nullptr && std::string(v) == "2");
        CHECK(adapt_fetch_is_default());
    }
    {   // a card over 16 GiB: the 12 base entries + VERIFY_DEVICE_HITS, ADAPT_FETCH stays unset, the flag is false
        unset_sm120();
        const auto set = apply_nv_defaults(12, 0, 32 * GiB);
        CHECK(!in(set, "SUMOSERVE_ADAPT_FETCH") && in(set, "SUMOSERVE_VERIFY_DEVICE_HITS") && set.size() == kSm120Base + 1);
        CHECK(val("SUMOSERVE_ADAPT_FETCH") == nullptr);
        CHECK(!adapt_fetch_is_default());
    }
    {   // the user's own value wins, 0 included (the way back), and then the flag is false: the value is not the default's
        for (const char* mine : {"0", "1", "2"}) {
            unset_sm120();
            put("SUMOSERVE_ADAPT_FETCH", mine);
            const auto set = apply_nv_defaults(12, 0, 12 * GiB);
            CHECK(!in(set, "SUMOSERVE_ADAPT_FETCH") && set.size() == kSm120Base);
            const char* v = val("SUMOSERVE_ADAPT_FETCH");
            CHECK(v != nullptr && std::string(v) == mine);
            CHECK(!adapt_fetch_is_default());
        }
        unset_sm120();
    }
    {   // SUMOSERVE_SM120_PERF=0: nothing of the table is set, so no switch either
        unset_sm120();
        put("SUMOSERVE_SM120_PERF", "0");
        const auto set = apply_nv_defaults(12, 0, 12 * GiB);
        CHECK(set.empty() && val("SUMOSERVE_ADAPT_FETCH") == nullptr && !adapt_fetch_is_default());
        unset("SUMOSERVE_SM120_PERF");
    }
    {   // sm_86 with 12 GiB gets ADAPT_FETCH=2 (Track 6A); 16 GiB sm_86 does not
        unset_sm120();
        const auto set12 = apply_nv_defaults(8, 6, 12 * GiB);
        CHECK(in(set12, "SUMOSERVE_ADAPT_FETCH") && val("SUMOSERVE_ADAPT_FETCH") != nullptr &&
              std::string(val("SUMOSERVE_ADAPT_FETCH")) == "2" && adapt_fetch_is_default());
        unset_sm120();
        const auto set16 = apply_nv_defaults(8, 6, 16 * GiB);
        CHECK(!in(set16, "SUMOSERVE_ADAPT_FETCH") && val("SUMOSERVE_ADAPT_FETCH") == nullptr && !adapt_fetch_is_default());
    }
    {   // no memory given (the two-argument call of the other callers): as before (12 base entries)
        unset_sm120();
        const auto set = apply_nv_defaults(12, 0);
        CHECK(set.size() == kSm120Base && val("SUMOSERVE_ADAPT_FETCH") == nullptr && !adapt_fetch_is_default());
    }
    {   // sm_120 CUDA 13.0+ enables SUMOSERVE_DF_PLE=1 unless user set it
        unset_sm120();
        const auto s128 = apply_nv_defaults(12, 0, 32 * GiB, 12080);
        CHECK(!in(s128, "SUMOSERVE_DF_PLE") && s128.size() == kSm120Base + 1 && val("SUMOSERVE_DF_PLE") == nullptr);
        unset_sm120();
        const auto s130 = apply_nv_defaults(12, 0, 32 * GiB, 13000);
        CHECK(in(s130, "SUMOSERVE_DF_PLE") && s130.size() == kSm120Base + 2 && val("SUMOSERVE_DF_PLE") != nullptr &&
              std::string(val("SUMOSERVE_DF_PLE")) == "1");
        unset_sm120();
        put("SUMOSERVE_DF_PLE", "0");
        const auto s_user = apply_nv_defaults(12, 0, 32 * GiB, 13000);
        CHECK(!in(s_user, "SUMOSERVE_DF_PLE") && s_user.size() == kSm120Base + 1 && val("SUMOSERVE_DF_PLE") != nullptr &&
              std::string(val("SUMOSERVE_DF_PLE")) == "0");
    }
    unset_sm120();
    if (fails == 0) std::printf("adapt_fetch_default_test: ok\n");
    return fails == 0 ? 0 : 1;
}
