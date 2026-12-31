// src/core/nv_defaults.cpp - see include/sumoserve/core/nv_defaults.hpp.
#include "sumoserve/core/nv_defaults.hpp"

#include "sumoserve/core/defaults_026.hpp"
#include "sumoserve/core/emulate.hpp"
#include "sumoserve/core/nv_arch_class.hpp"
#include "sumoserve/core/q4_arch_switch.hpp"
#include "sumoserve/core/q4_opt.hpp"
#ifdef SUMOSERVE_RTX30_CUDA
#include "sumoserve/core/rtx30_q4.hpp"
#endif  // SUMOSERVE_RTX30_CUDA
#include "sumoserve/core/sm120_series.hpp"
#include "sumoserve/prefill/fused_tile_rule.hpp"

#include <cstdio>
#include <cstdlib>

namespace sumoserve::core {

namespace {
bool off(const char* name) {
    const char* v = std::getenv(name);
    return v != nullptr && v[0] == '0';
}

constexpr bool is_hip_build() {
#if defined(SUMOSERVE_USE_HIP) || defined(SUMOSERVE_HIP_GFX906)
    return true;
#else
    return false;
#endif
}

bool icontains(const char* hay, const char* needle) {
    if (hay == nullptr || needle == nullptr || needle[0] == '\0') return false;
    for (const char* p = hay; *p; ++p) {
        size_t i = 0;
        for (; needle[i] && p[i]; ++i) {
            char a = p[i], b = needle[i];
            if (a >= 'A' && a <= 'Z') a = (char) (a - 'A' + 'a');
            if (b >= 'A' && b <= 'Z') b = (char) (b - 'A' + 'a');
            if (a != b) break;
        }
        if (needle[i] == '\0') return true;
    }
    return false;
}
}  // namespace

bool adapt_fetch_default_card(int major, int minor, uint64_t vram_bytes) {
    const int cc = sumoserve::cc_of(major, minor);
    if (vram_bytes == 0) return false;
    if ((cc / 10) == 12) return vram_bytes <= kAdaptFetchMaxVramBytes;
    if (cc == 86 || cc == 89) return vram_bytes <= kAdaptFetchLowVramBytes;
    return false;
}

bool sm75_tensor_core_card(const char* name) {
    // Allowlist only: an unknown sm_75 name keeps the pre-0.2.34 path rather than take a table measured on RTX 20.
    return icontains(name, "RTX 20") || icontains(name, "TITAN RTX") || icontains(name, "Quadro RTX") ||
           icontains(name, "Tesla T");
}

std::vector<std::pair<std::string, std::string>> nv_default_env(int major, int minor) {
    return nv_default_env(major, minor, sumoserve::qwen_defaults_026());
}

std::vector<std::pair<std::string, std::string>> nv_default_env(int major, int minor, bool defaults026) {
    return nv_default_env(major, minor, defaults026, 0);
}

std::vector<std::pair<std::string, std::string>> nv_default_env(int major, int minor, bool defaults026, uint64_t main_vram_bytes) {
    return nv_default_env(major, minor, defaults026, main_vram_bytes, 0, true, 0);
}

std::vector<std::pair<std::string, std::string>> nv_default_env(int major, int minor, bool defaults026, uint64_t main_vram_bytes, int cudart_version) {
    return nv_default_env(major, minor, defaults026, main_vram_bytes, cudart_version, true, 0);
}

std::vector<std::pair<std::string, std::string>> nv_default_env(int major, int minor, bool defaults026, uint64_t main_vram_bytes, int cudart_version, bool sm75_tensor_cores, int main_sm_count) {
    std::vector<std::pair<std::string, std::string>> t;
    constexpr uint64_t kVheadMinVramBytes = 22ull << 30;
    const NvArchClass ac = classify_nv_arch(major, minor, main_sm_count);
    if (ac == NvArchClass::AmpereDc) {
        // Ampere datacenter (NVIDIA A100 / A30 / CMP 170HX, sm_80).
        if (off("SUMOSERVE_SM80_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_ADAPT_LAG", "2"},
            {"SUMOSERVE_ATTN_DAILY", "1"},
            {"SUMOSERVE_GR_UP75", "1"},
            {"SUMOSERVE_GU_SWIGLU", "1"},
            {"SUMOSERVE_QSA_ROWS", "1"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PF_FUSED_KQD", "1"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PF_GEMM_W8A8", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
            t.push_back({"SUMOSERVE_QFUSE", "1"});
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (main_vram_bytes >= kVheadMinVramBytes) t.push_back({"SUMOSERVE_VHEAD_BITPLANE", "1"});
        if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    } else if (ac == NvArchClass::Ampere) {
        if (off("SUMOSERVE_SM86_PERF")) return t;
        t = {
            {"SUMOSERVE_ADAPT_LAG", "2"},
            {"SUMOSERVE_CPU_IQ_ALL_EXACT1", "1"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_ATTN_DAILY", "1"},
            {"SUMOSERVE_GR_UP75", "1"},
            {"SUMOSERVE_GU_SWIGLU", "1"},
            {"SUMOSERVE_QSA_ROWS", "1"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
            t.push_back({"SUMOSERVE_QFUSE", "1"});
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (!defaults026) {
            t.push_back({"SUMOSERVE_KQP_CUDA", "1"});
            t.push_back({"SUMOSERVE_KQP_CUDA_FAST", "1"});
            t.push_back({"SUMOSERVE_HC_BF16TC", "1"});
            t.push_back({"SUMOSERVE_K256_CPASYNC", "1"});
            // #10804: SUMOSERVE_PF_GEMM_W8A8=1 breaks 128K deep-context needle recall on sm_86 (4/5 vs 5/5); keep opt-in only.
            t.push_back({"SUMOSERVE_PF_FUSE_COMBINE_WRITE", "1"});
            t.push_back({"SUMOSERVE_PF_FUSE_INJECT", "1"});
            t.push_back({"SUMOSERVE_PA_I8_TR", "1"});
            t.push_back({"SUMOSERVE_DQ_FAST", "1"});
            t.push_back({"SUMOSERVE_Q8_V70", "1"});
            t.push_back({"SUMOSERVE_MMVQ_IL_86Q", "1"});
            t.push_back({"SUMOSERVE_ATTN_PF", "1"});
            t.push_back({"SUMOSERVE_UC_SWZ", "1"});
            // D2 (v0.2.45): cost-aware adaptive MTP window (+2.6..+9.8% measured on Ampere sm_86).
            t.push_back({"SUMOSERVE_SPEC_COST", "1"});
#if defined(_WIN32)
            // R3: bring Windows CUDA >=64-SM cards (RTX 3080/3090/A6000) to Linux GDN_TC parity (+4.4..+5.7%, R2 20/20 needles).
            if (main_sm_count >= 64) {
                t.push_back({"SUMOSERVE_GDN_TC", "1"});
                t.push_back({"SUMOSERVE_GDN_CONVL2", "2"});
            }
#endif
            if (main_vram_bytes >= kVheadMinVramBytes) t.push_back({"SUMOSERVE_VHEAD_BITPLANE", "1"});
#ifdef SUMOSERVE_Q4_LITE
            // #12062 (B4): calibrated DFlash2 Tree-16 (+20.6% on RTX 3090 sm_86, lossless parity).
            // Scoped to >= 20 GiB Ampere/Ada (sm_120 Blackwell stays on native BW_DEEP_SPEC linear DFlash2).
            if (main_vram_bytes >= (20ull << 30)) t.push_back({"SUMOSERVE_DF2_TREE16_CAL", "1"});
#endif
        }
        if (!defaults026 && adapt_fetch_default_card(major, minor, main_vram_bytes)) t.push_back({"SUMOSERVE_ADAPT_FETCH", "2"});
#ifdef SUMOSERVE_RTX30_CUDA
        else if (main_vram_bytes > kAdaptFetchMaxVramBytes ||
                 (!defaults026 && main_vram_bytes > kAdaptFetchLowVramBytes &&
                  sumoserve::core::rtx30_q4_request().mode == 2 &&
                  sumoserve::core::rtx30_q4_env_sub("SUMOSERVE_RTX30_Q4_DEVHITS", true))) {
            t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
        }
#else  // not SUMOSERVE_RTX30_CUDA: the base text
        else if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
#endif  // SUMOSERVE_RTX30_CUDA
    } else if (ac == NvArchClass::Ada) {
        // RTX 40 / Ada Lovelace (sm_89: RTX 4090 / 4080 / 4070 / 4060 / L40S / RTX 6000 Ada).
        if (off("SUMOSERVE_SM89_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_ADAPT_LAG", "2"},
            {"SUMOSERVE_ATTN_DAILY", "1"},
            {"SUMOSERVE_GR_UP75", "1"},
            {"SUMOSERVE_GU_SWIGLU", "1"},
            {"SUMOSERVE_QSA_ROWS", "1"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_MAX", "6144"},
            {"SUMOSERVE_KQP_CUDA", "1"},
            {"SUMOSERVE_KQP_CUDA_FAST", "1"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PF_GEMM_W8A8", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_AD102_QSA", "1"},
            {"SUMOSERVE_AD102_OPT", "1"},
            {"SUMOSERVE_NV8211", "1"},
            // D2 (v0.2.45): cost-aware adaptive MTP window (+1.3% s3, +5.3% vs s4_cost0) & 2-tier draft vocab (+4.3..+5.4%, 0 MiB VRAM) on sm_89 Ada.
            {"SUMOSERVE_SPEC_COST", "1"},
            {"SUMOSERVE_MTP_2TIER_VOCAB", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
            t.push_back({"SUMOSERVE_QFUSE", "1"});
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (main_vram_bytes >= kVheadMinVramBytes) t.push_back({"SUMOSERVE_VHEAD_BITPLANE", "1"});
#ifdef SUMOSERVE_Q4_LITE
        // #12062 (B4): calibrated DFlash2 Tree-16 (+17.3% on RTX 4090 sm_89, lossless parity).
        if (main_vram_bytes >= (20ull << 30)) t.push_back({"SUMOSERVE_DF2_TREE16_CAL", "1"});
#endif
#if defined(_WIN32)
        // R3: bring Windows CUDA >=64-SM Ada cards (RTX 4080/4090/L40S; excludes <64-SM 4060/4070) to Linux GDN_TC parity.
        if (main_sm_count >= 64) {
            t.push_back({"SUMOSERVE_GDN_TC", "1"});
            t.push_back({"SUMOSERVE_GDN_CONVL2", "2"});
        }
#endif
        if (adapt_fetch_default_card(major, minor, main_vram_bytes)) t.push_back({"SUMOSERVE_ADAPT_FETCH", "2"});
        else if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    } else if (ac == NvArchClass::Hopper) {
        // Hopper datacenter (NVIDIA H100 / H200 / GH200, sm_90).
        if (off("SUMOSERVE_SM90_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_QFUSE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PF_FUSED_KQD", "1"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PF_GEMM_W8A8", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
#ifndef SUMOSERVE_Q4_LITE
            t.push_back({"SUMOSERVE_Q4_D_PDL", "1"});
#endif
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (main_vram_bytes >= kVheadMinVramBytes) t.push_back({"SUMOSERVE_VHEAD_BITPLANE", "1"});
        if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    } else if (ac == NvArchClass::BwDc) {
        // Datacenter Blackwell (NVIDIA B200 / B300 / GB200, sm_100 / sm_103).
        if (off("SUMOSERVE_SM100_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_QFUSE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PF_GEMM_W8A8", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
#ifndef SUMOSERVE_Q4_LITE
            t.push_back({"SUMOSERVE_Q4_D_PDL", "1"});
#endif
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (main_vram_bytes >= kVheadMinVramBytes) t.push_back({"SUMOSERVE_VHEAD_BITPLANE", "1"});
        if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    } else if (ac == NvArchClass::BwBig || ac == NvArchClass::BwSmall) {
        // RTX 50 / PRO Blackwell (sm_120): strict separation between BW_BIG (>= 160 SMs: 5090 / PRO 6000)
        // and BW_SMALL (< 160 SMs: 5080 / 5070 Ti / 5070 / 5060 Ti / PRO 5000).
        if (off("SUMOSERVE_SM120_PERF") || defaults026) return t;
        const bool bw_big = (ac == NvArchClass::BwBig);
        t = {
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_QFUSE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PREFILL_CPU_SHARE_NT", "32"},
            {"SUMOSERVE_PREFILL_NVFP4", "w4a4"},
            {"SUMOSERVE_KQP_CUDA", "1"},
            {"SUMOSERVE_KQP_CUDA_FAST", "1"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PF_GEMM_W8A8", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_NV8211", "1"},
            {"SUMOSERVE_HC_Q8_FAST", "2"},
            {"SUMOSERVE_MMVQ_WIDE_EXACT", "1"},
            // D2 (v0.2.45): cost-aware adaptive MTP window (+2.6..+9.8%) & 2-tier draft vocab (+2.4..+3.6%) on sm_120.
            {"SUMOSERVE_SPEC_COST", "1"},
            {"SUMOSERVE_MTP_2TIER_VOCAB", "1"},
        };
        if (bw_big && main_vram_bytes > kAdaptFetchMaxVramBytes) {
            // BW_BIG (RTX 5090 / RTX PRO 6000, >= 160 SMs, > 16 GiB): Golden-36-verified MXFP8 prefill + fused combine-write + PDL.
            t.push_back({"SUMOSERVE_PF_MXFP8", "1"});
            t.push_back({"SUMOSERVE_PF_MXFP8_MOE", "1"});
            t.push_back({"SUMOSERVE_PF_MXFP8_IQD", "1"});
            t.push_back({"SUMOSERVE_PF_R16", "1"});
            t.push_back({"SUMOSERVE_PF_FUSE_INJECT", "1"});
            t.push_back({"SUMOSERVE_PF_MXFP8_HCDOWN", "1"});
            t.push_back({"SUMOSERVE_PF_DM16", "1"});
            t.push_back({"SUMOSERVE_PF_FUSE_COMBINE_WRITE", "1"});
            t.push_back({"SUMOSERVE_DF_PDL", "1"});
            // Full-VRAM BW_BIG without --expert-profile: raise owned prefill chunk from 2048 to 8192 (headroom-checked, >= 4 GiB kept free).
            t.push_back({"SUMOSERVE_PF_OWN_CHUNK", "8192"});
            // v0.2.45 (#11014) RTX 5090 silicon-verified 0-ULP winners (128/128 bit-exact, net-faster prefill + decode):
            t.push_back({"SUMOSERVE_HC_BF16TC_PDL", "1"});
#ifdef SUMOSERVE_Q4_LITE
            // F15: fix live reader env var names (SUMOSERVE_HC_BF16TC_NG4, SUMOSERVE_PF_PRUNE_L39) and remove dead SUMOSERVE_PF_GDN_PIPE.
            t.push_back({"SUMOSERVE_HC_BF16TC_NG4", "1"});
            // v0.2.45 PRO 6000 Blackwell BW_BIG silicon-verified 0-ULP winner (+1.65% Plain TG, +1.25% DFlash-2 TG, 64/64 exact):
            t.push_back({"SUMOSERVE_HC_BF16TC_SM120", "1"});
            t.push_back({"SUMOSERVE_PF_PRUNE_L39", "1"});
#else
            t.push_back({"SUMOSERVE_HC_BF16TC_NG", "4"});
            // v0.2.45 PRO 6000 Blackwell BW_BIG silicon-verified 0-ULP winner (+1.65% Plain TG, +1.25% DFlash-2 TG, 64/64 exact):
            t.push_back({"SUMOSERVE_HC_BF16TC_SM120", "1"});
            t.push_back({"SUMOSERVE_PF_GDN_PIPE", "1"});
            t.push_back({"SUMOSERVE_PF_PRUNE_39", "1"});
#endif
            // CUDA 13.0 sm_120 (170 SMs): double-stage fused GDN conv+scan (strictly guarded by qualify_schedule).
            if (cudart_version >= 13000) t.push_back({"SUMOSERVE_PF_GDN_DOUBLE_STAGE", "1"});
        } else if (!bw_big) {
            // BW_SMALL (RTX 5080 / 5070 Ti / 5070 / 5060 Ti / PRO 5000, < 160 SMs): strictly separate from BW_BIG.
            // R3 RTX 5080 silicon-verified (+3.6..+4.3% at 4K/16K on Q3_K_XXS and UD-IQ4_XS, lower KL vs FP16, 0 extra VRAM);
            // PF_MXFP8 / PF_MXFP8_MOE stay OFF on BW_SMALL (slower at 4K + 3 GiB VRAM cost on 16 GB cards).
            t.push_back({"SUMOSERVE_PF_R16", "1"});
            t.push_back({"SUMOSERVE_PF_FUSE_COMBINE_WRITE", "1"});
            t.push_back({"SUMOSERVE_PF_FUSE_INJECT", "1"});
        }
#if defined(_WIN32)
        // R3: bring Windows CUDA >=64-SM Blackwell cards (RTX 5070 Ti/5080/5090/PRO 5000/6000) to Linux GDN_TC parity.
        if (main_sm_count >= 64) {
            t.push_back({"SUMOSERVE_GDN_TC", "1"});
            t.push_back({"SUMOSERVE_GDN_CONVL2", "2"});
        }
#endif
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
#ifndef SUMOSERVE_Q4_LITE
            t.push_back({"SUMOSERVE_Q4_D_PDL", "1"});
#endif
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
            if (main_vram_bytes > kAdaptFetchMaxVramBytes || nv8211_main_card_flag() != 0) {
                t.push_back({"SUMOSERVE_GRAPH_PRIO", "1"});
                t.push_back({"SUMOSERVE_LFUSE_PAIR", "0"});
                t.push_back({"SUMOSERVE_BATCH_SIDE_MIXER", "1"});
                t.push_back({"SUMOSERVE_BATCH_QSA_STREAM_OPT", "1"});
                t.push_back({"SUMOSERVE_BATCH_SLOT_RUNS", "1"});
            }
        }
#endif
        if (sumoserve::df_ple_default(cudart_version, is_hip_build(), major, minor)) {
            t.push_back({"SUMOSERVE_DF_PLE", "1"});
        }
        // Blackwell sm_120: direct Q8_0/Q6_K/Q5_K LM head beats SUMOSERVE_VHEAD_BITPLANE=1 across T=1, 3, 8
        // (+1.4% to +3.1% greedy, 100% bit-exact) and keeps 286 MiB of VRAM free; keep bit-plane opt-in on sm_120.
        if (adapt_fetch_default_card(major, minor, main_vram_bytes)) t.push_back({"SUMOSERVE_ADAPT_FETCH", "2"});
        else if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    } else if (ac == NvArchClass::Turing) {
        // Turing with FP16/INT8 tensor cores (RTX 20 / TITAN RTX / Quadro RTX / Tesla T; sm_75, excludes GTX 16).
        // R4: #9285 fused IMMA downs (+16% @ 4K / +5.4% @ 16K vs FP16 TC and +38..+40% vs int8 on UD-IQ3_XXS, lower KL);
        // Q2_K/Q3_K stay on HMMA_GROUPED FP16 TC (EXPERT_I8_KQUANTS=2 measured 2.2x slower at 16K on RTX 2080 Ti).
        if (!sm75_tensor_cores || off("SUMOSERVE_SM75_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_BF16_TC", "1"},
            {"SUMOSERVE_SELECT_SIMT", "1"},
            {"SUMOSERVE_PA_V2T", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_Q8_V70", "1"},
            {"SUMOSERVE_HMMA_GROUPED", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_PF_FUSED", "1"},
            {"SUMOSERVE_PF_FUSED_SM75", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        // #9116 (Q4-26): 13 parity-verified decode/prefill switches for Qwen4 on RTX 20 / Quadro RTX (sm_75).
        // Guarded under SUMOSERVE_Q4_OPT so Qwen3.8-Flash-Next stays untouched.
        if (sumoserve::core::q4_opt_enabled()) {
            t.push_back({"SUMOSERVE_ADAPT_LAG", "2"});
            t.push_back({"SUMOSERVE_CPU_IQ_ALL_EXACT1", "1"});
            t.push_back({"SUMOSERVE_SIDE_MIXER", "2"});
            t.push_back({"SUMOSERVE_ATTN_DAILY", "1"});
            t.push_back({"SUMOSERVE_GR_UP75", "1"});
            t.push_back({"SUMOSERVE_GU_SWIGLU", "1"});
            t.push_back({"SUMOSERVE_QSA_ROWS", "1"});
            t.push_back({"SUMOSERVE_DEQUANT_SIDE", "1"});
            t.push_back({"SUMOSERVE_LFUSE", "1"});
            t.push_back({"SUMOSERVE_PLE_COMPACT", "1"});
            t.push_back({"SUMOSERVE_PLE_COPY_STREAM", "1"});
            t.push_back({"SUMOSERVE_HC_UPMIX", "1"});
            t.push_back({"SUMOSERVE_Q80_ROWS1", "1"});
        }
#endif
    } else if (ac == NvArchClass::Volta) {
        // Volta (Tesla V100 / Titan V / Quadro GV100, sm_70).
        if (off("SUMOSERVE_SM70_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_ADAPT_OVERLAP", "1"},
            {"SUMOSERVE_SM70_TABLE", "1"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_TSUM", "1"},
            {"SUMOSERVE_SMALL_UNR", "3"},
            {"SUMOSERVE_GR_NORM_FAST", "1"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_ARGMAX_ROWS_SM70", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_GDN_SPLIT", "1"},
            {"SUMOSERVE_SH_STREAM", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_NO_MMVQ_ROWS2", "1"},
            {"SUMOSERVE_CPU_IQ_ALL_EXACT1", "1"},
            {"SUMOSERVE_GR_Q8_DOWN_MODE", "2"},
            {"SUMOSERVE_GR_Q8_UP_COLS", "16"},
            {"SUMOSERVE_GR_Q8_UP_MODE", "2"},
            {"SUMOSERVE_SCORES_HALVE", "1"},
            {"SUMOSERVE_SCORES_THREAD", "1"},
            {"SUMOSERVE_TOPK_SAMPLE", "1"},
            {"SUMOSERVE_SELECT_LONG", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_HMMA_GROUPED", "1"},
        };
    } else if (ac == NvArchClass::PascalGp100) {
        if (off("SUMOSERVE_SM60_PERF")) return t;
        t = {
            {"SUMOSERVE_ADAPT_NOWAIT", "1"},
            {"SUMOSERVE_ADAPT_LAG", "2"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_FUSE_WAIT", "2"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_FUSE_DECODE", "1"},
            {"SUMOSERVE_GR_UP75", "1"},
        };
        if (!defaults026) {
            t.push_back({"SUMOSERVE_Q8_SM60_EXACT", "1"});
            t.push_back({"SUMOSERVE_PASCAL_DP4A", "1"});
        }
    } else if (ac == NvArchClass::PascalGp102) {
        // Pascal GP102/GP104/GP106 (Tesla P40 / GTX 1080 Ti / 1070 / 1060, sm_61 with hardware __dp4a).
        if (off("SUMOSERVE_SM61_PERF") || off("SUMOSERVE_SM60_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_ADAPT_LAG", "2"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_B6_MMVQ_ROWS", "1"},
            {"SUMOSERVE_GR_UP75", "1"},
            {"SUMOSERVE_Q80_ROWS1", "1"},
            {"SUMOSERVE_EXP_MODE", "8"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PASCAL_DP4A", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_EXPERT_I8_KQUANTS", "2"},
        };
    } else if (ac == NvArchClass::Gb10) {
        // GB10 (NVIDIA DGX Spark, 48 SMs, unified memory, sm_121): strictly separate from BW_BIG/BW_SMALL.
        // U5 + R5: tile-3 int8 experts (bit-exact +2%) and fused KQ downs (Q4_K/Q5_K/Q6_K + R5c IQ3_S/Q4_K, IQ4_XS/Q5_K).
        // EXPERT_I8_KQUANTS=2 and PF_GEMM_W8A8=1 stay opt-in (FP16 TC beat dp4a at 16K on Blackwell without KQP; R2 KL gate on W8A8).
        if (off("SUMOSERVE_SM121_PERF") || defaults026) return t;
        t = {
            {"SUMOSERVE_PF_FUSED", "1"},
            {"SUMOSERVE_PF_FUSED_KQ", "1"},
            {"SUMOSERVE_PF_FUSED_KQD", "1"},
            {"SUMOSERVE_I8_TM", "3"},
            {"SUMOSERVE_HC_UPMIX", "1"},
            {"SUMOSERVE_SIDE_MIXER", "2"},
            {"SUMOSERVE_SPEC_COST", "1"},
            {"SUMOSERVE_DEQUANT_SIDE", "1"},
            {"SUMOSERVE_QFUSE", "1"},
            {"SUMOSERVE_LFUSE", "1"},
            {"SUMOSERVE_PLE_COMPACT", "1"},
            {"SUMOSERVE_PLE_COPY_STREAM", "1"},
            {"SUMOSERVE_PREFILL_NVFP4", "w4a4"},
            {"SUMOSERVE_HC_BF16TC", "1"},
            {"SUMOSERVE_K256_CPASYNC", "1"},
            {"SUMOSERVE_PA_I8_TR", "1"},
            {"SUMOSERVE_DQ_FAST", "1"},
            {"SUMOSERVE_Q6_PACKED", "1"},
            {"SUMOSERVE_Q45_PACKED", "1"},
        };
#ifdef SUMOSERVE_Q4_OPT
        if (sumoserve::core::q4_opt_enabled()) {
#ifndef SUMOSERVE_Q4_LITE
            t.push_back({"SUMOSERVE_Q4_D_PDL", "1"});
#endif
            t.push_back({"SUMOSERVE_SMALL_UNR", "3"});
        }
#endif
        if (adapt_fetch_default_card(major, minor, main_vram_bytes)) t.push_back({"SUMOSERVE_ADAPT_FETCH", "2"});
        else if (main_vram_bytes > kAdaptFetchMaxVramBytes) t.push_back({"SUMOSERVE_VERIFY_DEVICE_HITS", "1"});
    }
    return t;
}

std::vector<std::string> apply_nv_defaults(int major, int minor, uint64_t main_vram_bytes, int cudart_version, bool sm75_tensor_cores, int main_sm_count) {
    const NvArchClass ac = classify_nv_arch(major, minor, main_sm_count);
    std::vector<std::string> set;
    bool fetch_set = false, split_set = false;
#ifdef SUMOSERVE_Q4_LITE
    bool spec_cost_set = false;
#endif
    for (const auto& kv : nv_default_env(major, minor, sumoserve::qwen_defaults_026(), main_vram_bytes, cudart_version, sm75_tensor_cores, main_sm_count)) {
        if (std::getenv(kv.first.c_str()) != nullptr) continue;   // the user's setting wins, whatever it is
#if defined(_WIN32)
        _putenv_s(kv.first.c_str(), kv.second.c_str());
#else
        setenv(kv.first.c_str(), kv.second.c_str(), 0);
#endif
        set.push_back(kv.first);
        if (kv.first == "SUMOSERVE_ADAPT_FETCH") fetch_set = true;
        if (kv.first == "SUMOSERVE_GDN_SPLIT") split_set = true;
#ifdef SUMOSERVE_Q4_LITE
        if (kv.first == "SUMOSERVE_SPEC_COST") spec_cost_set = true;
#endif
    }
    adapt_fetch_default_flag() = fetch_set;
    gdn_split_default_flag() = split_set;
#ifdef SUMOSERVE_Q4_LITE
    spec_cost_default_flag() = spec_cost_set;
#endif
    if (!set.empty()) {
        const char* arch_label = nv_arch_class_name(ac);
        const char* perf_env   = ac == NvArchClass::AmpereDc ? "SUMOSERVE_SM80_PERF"
                               : ac == NvArchClass::Ampere ? "SUMOSERVE_SM86_PERF"
                               : ac == NvArchClass::Ada ? "SUMOSERVE_SM89_PERF"
                               : ac == NvArchClass::Hopper ? "SUMOSERVE_SM90_PERF"
                               : ac == NvArchClass::BwDc ? "SUMOSERVE_SM100_PERF"
                               : ac == NvArchClass::Gb10 ? "SUMOSERVE_SM121_PERF"
                               : (ac == NvArchClass::BwBig || ac == NvArchClass::BwSmall) ? "SUMOSERVE_SM120_PERF"
                               : ac == NvArchClass::Turing ? "SUMOSERVE_SM75_PERF"
                               : ac == NvArchClass::Volta ? "SUMOSERVE_SM70_PERF"
                               : ac == NvArchClass::PascalGp102 ? "SUMOSERVE_SM61_PERF"
                               : "SUMOSERVE_SM60_PERF";
        const bool has_026     = ac != NvArchClass::Ampere && ac != NvArchClass::PascalGp100;
        const bool non_exact   = ac == NvArchClass::BwDc || ac == NvArchClass::Gb10 || ac == NvArchClass::Turing ||
                                 ac == NvArchClass::BwBig || ac == NvArchClass::BwSmall || ac == NvArchClass::Ada ||
                                 ac == NvArchClass::Ampere || fetch_set;
        std::fprintf(stderr, "sumoserve: %s: %zu %sspeed switches on by default (%s=0 turns them off%s; a switch you set is kept%s): ",
                     arch_label, set.size(), non_exact ? "" : "exact ",
                     perf_env, has_026 ? ", as does SUMOSERVE_DEFAULTS=026" : "",
                     fetch_set ? "; ADAPT_FETCH is on because this card has 16 GiB of memory or less, it does not give bit-for-bit the same text, SUMOSERVE_ADAPT_FETCH=0 turns it off" : "");
        for (size_t i = 0; i < set.size(); ++i) std::fprintf(stderr, "%s%s", i ? " " : "", set[i].c_str() + 7);
        std::fprintf(stderr, "\n");
    }
    return set;
}

std::vector<std::pair<std::string, std::string>> nv_kq_default_env(int min_major, int min_minor) {
    return nv_kq_default_env(min_major, min_minor, sumoserve::qwen_defaults_026());
}

std::vector<std::pair<std::string, std::string>> nv_kq_default_env(int min_major, int min_minor, bool defaults026) {
    std::vector<std::pair<std::string, std::string>> t;
    if (defaults026) return t;
    if (sumoserve::cc_of(min_major, min_minor) / 10 < 8) return t;   // Volta / Turing / Pascal: not measured, keep the FP16 prompt path
    const char* sw = std::getenv("SUMOSERVE_NV_KQ_DEFAULT");
    if (sw != nullptr && sw[0] == '0') return t;
    if (!kNvKqDefaultOn && !(sw != nullptr && sw[0] == '1')) return t;
    t.push_back({"SUMOSERVE_MMQ_KQ", "1"});
    (void) min_minor;
    return t;
}

bool nv_kq_fused_here(int major, int minor, int sms) {
    namespace ft = sumoserve::prefill::fused_tile;
    if (ft::pf_env(std::getenv("SUMOSERVE_PF_FUSED")) == 0) return false;
    const ft::Card c{sumoserve::sm120_default(major, minor), sumoserve::is_sm121(major, minor), sms, ft::s86_class(major, minor, off("SUMOSERVE_PF_FUSED_SM86"))};
    return ft::kq_takes(ft::pf_env(std::getenv("SUMOSERVE_PF_FUSED_KQ")), c, ft::sm40_env_of(std::getenv("SUMOSERVE_PF_FUSED_SM40")));
}

std::string nv_kq_default_line(bool fused_here) {
    return nv_kq_default_line(fused_here, true);
}

std::string nv_kq_default_line(bool fused_here, bool mmq_built) {
    if (!mmq_built) {   // a build without MMQ: SumoServe's own kernels read every K-quant layer
        if (fused_here)
            return "sumoserve: a model with K-quant experts (Unsloth UD-Q4/Q5/Q6_K_XL) reads its prompt on SumoServe's own kernels "
                   "(Q4_K and Q5_K gate/up with a Q5_1 or Q8_0 down); the 'prompt kernels' line below gives the counts";
        return "sumoserve: a model with K-quant experts (Unsloth UD-Q4/Q5/Q6_K_XL) reads its prompt on SumoServe's own int8 kernels (this engine has no MMQ kernels)";
    }
    if (fused_here)
        return "sumoserve: a model with K-quant experts (Unsloth UD-Q4/Q5/Q6_K_XL) reads its prompt on SumoServe's own kernels where they cover the layer "
               "(Q4_K and Q5_K gate/up with a Q5_1 or Q8_0 down) and on llama.cpp's MMQ kernels for the rest (SUMOSERVE_PF_FUSED_KQ=0 gives all of them back to MMQ)";
    return "sumoserve: a model with K-quant experts (Unsloth UD-Q4/Q5/Q6_K_XL) reads its prompt on llama.cpp's MMQ kernels "
           "(SUMOSERVE_MMQ_KQ=0 or SUMOSERVE_NV_KQ_DEFAULT=0 turns it off)";
}

bool nv_kq_expert_type(int ggml_type) {
    // ggml type ids: Q5_1 = 7, Q4_K = 12, Q5_K = 13, Q6_K = 14 (the cases of prefill::mmq::supported() behind kq_ok())
    return ggml_type == 7 || ggml_type == 12 || ggml_type == 13 || ggml_type == 14;
}

bool nv_kq_line_wanted(const std::vector<std::pair<int, int>>& layer_gate_up_down_types) {
    for (const auto& l : layer_gate_up_down_types)
        if (nv_kq_expert_type(l.first) || nv_kq_expert_type(l.second)) return true;
    return false;
}

std::vector<std::string> apply_nv_kq_default(int min_major, int min_minor, bool fused_here, bool say) {
    std::vector<std::string> set;
    for (const auto& kv : nv_kq_default_env(min_major, min_minor)) {
        if (std::getenv(kv.first.c_str()) != nullptr) continue;   // the user's setting wins, whatever it is
#if defined(_WIN32)
        _putenv_s(kv.first.c_str(), kv.second.c_str());
#else
        setenv(kv.first.c_str(), kv.second.c_str(), 0);
#endif
        set.push_back(kv.first);
    }
    if (say && !set.empty())   // the engine passes say = false and prints the line after the expert layout is loaded, only for a set with K-quant experts (nv_kq_line_wanted)
        std::fprintf(stderr, "%s\n", nv_kq_default_line(fused_here).c_str());
    return set;
}

void apply_spec_adapt_default(int major, int minor) {
    const int cc = sumoserve::cc_of(major, minor);
    const int mj = cc / 10, mn = cc % 10;
    // sm_86 only: the P100 (sm_60) gained 4-16% on JSON/code/chat/tool calls but lost 3% on the 4K agent transcript (5/5 pairs), so there it stays opt-in
    // Owner round 9 (2026-10-22): on the z440 A4000s the 5-pair A/B against 0.2.2 was 0.995 (code 0.996, json 1.019, tool 0.973,
    // agent 0.991) and the 3060 was length-confounded, so the earlier +9..17% did not reproduce: opt-in (SUMOSERVE_SPEC_ADAPT_SM86=1)
    // until a clean A/B shows it.
    const bool sm86 = mj == 8 && mn == 6;
    if (!sm86) return;
    if (const char* v = std::getenv("SUMOSERVE_SPEC_ADAPT_SM86"); v == nullptr || v[0] != '1') return;
    if (off("SUMOSERVE_SM86_PERF")) return;
    const std::pair<const char*, const char*> kv[2] = {{"SUMOSERVE_SPEC_ADAPT_EVERY", "2"}, {"SUMOSERVE_SPEC_ADAPT_WARM", "200"}};
    for (const auto& p : kv) {
        if (std::getenv(p.first) != nullptr) continue;
#if defined(_WIN32)
        _putenv_s(p.first, p.second);
#else
        setenv(p.first, p.second, 0);
#endif
    }
}

}  // namespace sumoserve::core
