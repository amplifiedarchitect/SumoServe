// metal/src/engine/stubs_0145.cpp - the kernel-library entry points the 0.1.45 sources added and Metal does not implement yet.
// Same job and shape as stubs.cpp (each stops the engine with its name, metal/src/engine/missing.cpp). Written from the linker's
// undefined-symbol report because tools/gen_stubs.py reads an older clang AST dump format than macOS 27's clang prints.
// A symbol that gets a Metal implementation is deleted from here. fused_gr_persist_init / fused_gr_read_persist / f16_range_read /
// gemm_f16_range_read are opt-in features of the HIP and Turing builds: off on Metal, so they answer "nothing to do" instead of stopping the engine.

#include "sumoserve/kernels/bf16_bits.hpp"
#include "sumoserve/kernels/bf16_gemv.hpp"
#include "sumoserve/kernels/cvec.hpp"
#include "sumoserve/kernels/dequant_bf16.hpp"
#include "sumoserve/kernels/dequant_s2.hpp"
#include "sumoserve/kernels/elementwise.hpp"
#include "sumoserve/kernels/f16_bits.hpp"
#include "sumoserve/kernels/fused_gdn.hpp"
#include "sumoserve/kernels/fused_gr.hpp"
#include "sumoserve/kernels/gdn.hpp"
#include "sumoserve/kernels/gfx_arch.hpp"
#include "sumoserve/kernels/gr.hpp"
#include "sumoserve/kernels/iq_kernels.hpp"
#include "sumoserve/kernels/kv_q4.hpp"
#include "sumoserve/kernels/kv_q8.hpp"
#include "sumoserve/kernels/kv_stream.hpp"
#include "sumoserve/kernels/mrope.hpp"
#include "sumoserve/kernels/native_flash_attn.hpp"
#include "sumoserve/kernels/native_gdn.hpp"
#include "sumoserve/kernels/native_gdn_preprocess.hpp"
#include "sumoserve/kernels/native_gr_norm.hpp"
#include "sumoserve/kernels/native_gr_postops.hpp"
#include "sumoserve/kernels/native_mmvq.hpp"
#include "sumoserve/kernels/native_moe.hpp"
#include "sumoserve/kernels/native_ple_postops.hpp"
#include "sumoserve/kernels/native_qsa.hpp"
#include "sumoserve/kernels/native_qsa_indexer.hpp"
#include "sumoserve/kernels/native_qsa_score.hpp"
#include "sumoserve/kernels/native_rope.hpp"
#include "sumoserve/kernels/native_router.hpp"
#include "sumoserve/kernels/ngram.hpp"
#include "sumoserve/kernels/pdl.hpp"
#include "sumoserve/kernels/ple.hpp"
#include "sumoserve/kernels/qsa.hpp"
#include "sumoserve/kernels/qsa_decode_attn.hpp"
#include "sumoserve/kernels/qsa_prompt_attn.hpp"
#include "sumoserve/kernels/qsa_select.hpp"
#include "sumoserve/kernels/quantize_act.hpp"
#include "sumoserve/kernels/rope.hpp"
#include "sumoserve/kernels/rope_scaling.hpp"
#include "sumoserve/kernels/route_prior.hpp"
#include "sumoserve/kernels/router_top10.hpp"
#include "sumoserve/kernels/s2_expert_grouped.hpp"
#include "sumoserve/kernels/s2_gemv.hpp"
#include "sumoserve/kernels/s2_gemv_q8.hpp"
#include "sumoserve/kernels/s_gemv.hpp"
#include "sumoserve/kernels/sampler.hpp"
#include "sumoserve/kernels/shared_expert.hpp"
#include "sumoserve/kernels/verify_kernels.hpp"
#include "sumoserve/kernels/cpu/expert.hpp"
#include "sumoserve/kernels/cpu/expert_layout.hpp"
#include "sumoserve/kernels/cpu/iq_avx1.hpp"
#include "sumoserve/kernels/cpu/iq_avx2.hpp"
#include "sumoserve/kernels/cpu/iq_avx512.hpp"
#include "sumoserve/kernels/cpu/kq_avx1.hpp"
#include "sumoserve/kernels/cpu/kq_avx2.hpp"
#include "sumoserve/kernels/cpu/native_expert.hpp"
#include "sumoserve/kernels/cpu/pool.hpp"
#include "sumoserve/prefill/gemm.hpp"
#include "sumoserve/prefill/kernels.hpp"
#include "sumoserve/prefill/moe_fused.hpp"
#include "sumoserve/prefill/moe_fused_iq.hpp"
#include "sumoserve/prefill/moe_mmq.hpp"
#include "sumoserve/prefill/prefill.hpp"
#include "sumoserve/prefill/share_rules.hpp"
#include "sumoserve/prefill/xmx_moe.hpp"
#include "sumoserve/core/arch_defaults.hpp"
#include "sumoserve/core/batch_rows.hpp"
#include "sumoserve/core/conversation_buffer.hpp"
#include "sumoserve/core/conversation_cache.hpp"
#include "sumoserve/core/conversation_file.hpp"
#include "sumoserve/core/conversation_memory.hpp"
#include "sumoserve/core/conversation_snapshot.hpp"
#include "sumoserve/core/coupled_draft.hpp"
#include "sumoserve/core/device.hpp"
#include "sumoserve/core/dma_batch.hpp"
#include "sumoserve/core/emulate.hpp"
#include "sumoserve/core/exchange_storage.hpp"
#include "sumoserve/core/expert_cache.hpp"
#include "sumoserve/core/expert_source.hpp"
#include "sumoserve/core/foresight_swap.hpp"
#include "sumoserve/core/graph.hpp"
#include "sumoserve/core/hit_hook.hpp"
#include "sumoserve/core/layer.hpp"
#include "sumoserve/core/layout.hpp"
#include "sumoserve/core/logit_bias.hpp"
#include "sumoserve/core/mtp.hpp"
#include "sumoserve/core/native_dense.hpp"
#include "sumoserve/core/native_head.hpp"
#include "sumoserve/core/on_device.hpp"
#include "sumoserve/core/peer_experts.hpp"
#include "sumoserve/core/pinned.hpp"
#include "sumoserve/core/pinned_ring.hpp"
#include "sumoserve/core/progress.hpp"
#include "sumoserve/core/remote_expert_opt.hpp"
#include "sumoserve/core/remote_experts.hpp"
#include "sumoserve/core/session.hpp"
#include "sumoserve/core/session_save_reclaim.hpp"
#include "sumoserve/core/spec_prob.hpp"
#include "sumoserve/core/verify.hpp"
#include "sumoserve/core/vmm.hpp"
#include "sumoserve/core/weights.hpp"
#include "sumoserve/platform/aux_cpus.hpp"
#include "sumoserve/platform/direct_file.hpp"
#include "sumoserve/platform/host_limits.hpp"
#include "sumoserve/platform/memory.hpp"
#include "sumoserve/ngram/ple_reader.hpp"
#include "sumoserve/spec/controller.hpp"
#include "sumoserve/spec/draft_policy.hpp"
#include "sumoserve/spec/draft_source.hpp"
#include "sumoserve/spec/suffix_drafter.hpp"
#include <type_traits>

#include <type_traits>

namespace sumoserve::metal_engine { void missing(const char* name); }

namespace sumoserve::kernels { void copy_rows_from_mapped_after(unsigned int const* p0, unsigned int p1, float* p2, float const* p3, long long p4, long long p5, int const* p6, int const* p7, void* p8) { sumoserve::metal_engine::missing("sumoserve::kernels::copy_rows_from_mapped_after"); } }
namespace sumoserve::kernels::cpu { void iq256_gu_rows_exact_one(int p0, unsigned char const* p1, unsigned long p2, unsigned long p3, int p4, void const* p5, float* p6, int p7, int p8) { sumoserve::metal_engine::missing("sumoserve::kernels::cpu::iq256_gu_rows_exact_one"); } }
namespace sumoserve::kernels { void fused_gr_persist_init() {  } }
namespace sumoserve::kernels { bool fused_gr_read_persist(sumoserve::kernels::FusedGrArgs const* p0, int p1, void* p2) {  return false; } }
namespace sumoserve::kernels { void gdn_step_norm_groups(sumoserve::kernels::GdnGroups const& p0, float const* p1, int p2, float const* p3, float const* p4, float const* p5, float const* p6, float p7, float* p8, int p9, int p10, bool p11, void* p12, bool p13) { sumoserve::metal_engine::missing("sumoserve::kernels::gdn_step_norm_groups"); } }
namespace sumoserve::kernels { void handoff_publish(float* p0, float const* p1, long long p2, float const* p3, long long p4, float const* p5, long long p6, unsigned int* p7, unsigned int* p8, void* p9, unsigned int const* p10) { sumoserve::metal_engine::missing("sumoserve::kernels::handoff_publish"); } }
namespace sumoserve::kernels { void hc_q8_to_bf16(void const* p0, float const* p1, unsigned short* p2, long long p3, void* p4) { sumoserve::metal_engine::missing("sumoserve::kernels::hc_q8_to_bf16"); } }
namespace sumoserve::kernels { void native_quantize_q8_1_il(float const* p0, void* p1, void* p2, int p3, int p4, void* p5) { sumoserve::metal_engine::missing("sumoserve::kernels::native_quantize_q8_1_il"); } }
namespace sumoserve::kernels { void qsa_block_scores_rows(sumoserve::kernels::QsaScoreRows const& p0, float const* p1, int const* p2, long long p3, long long p4, sumoserve::kernels::QsaShapes const& p5, float* p6, void* p7) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_block_scores_rows"); } }
namespace sumoserve::kernels { void qsa_decode_attn_batch_rows(float const* p0, sumoserve::kernels::QsaAttnPoolsRows const& p1, int const* p2, int const* p3, long long p4, sumoserve::kernels::QsaShapes const& p5, float* p6, float* p7, long long p8, void* p9) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_decode_attn_batch_rows"); } }
namespace sumoserve::kernels { bool qsa_decode_attn_split(float const* p0, sumoserve::kernels::QsaAttnPools const& p1, int const* p2, int const* p3, long long p4, sumoserve::kernels::QsaShapes const& p5, float* p6, unsigned long long p7, float* p8, long long p9, void* p10) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_decode_attn_split"); return {}; } }
namespace sumoserve::kernels { bool qsa_decode_attn_split_gated_q8(float const* p0, sumoserve::kernels::QsaAttnPools const& p1, int const* p2, int const* p3, long long p4, sumoserve::kernels::QsaShapes const& p5, float* p6, unsigned long long p7, float const* p8, void* p9, long long p10, void* p11) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_decode_attn_split_gated_q8"); return {}; } }
namespace sumoserve::kernels { void res_patch(int* p0, int const* p1, int p2, void* p3) { sumoserve::metal_engine::missing("sumoserve::kernels::res_patch"); } }
namespace sumoserve::kernels { void wait_copy_i32_from_mapped(unsigned int const* p0, unsigned int p1, int* p2, int const* p3, long long p4, void* p5) { sumoserve::metal_engine::missing("sumoserve::kernels::wait_copy_i32_from_mapped"); } }
namespace sumoserve::kernels { void wait_flag_ge_stamped(unsigned int const* p0, unsigned int p1, unsigned long long* p2, unsigned long long* p3, void* p4) { sumoserve::metal_engine::missing("sumoserve::kernels::wait_flag_ge_stamped"); } }
namespace sumoserve::kernels { void wait_handoff(unsigned int const* p0, unsigned int p1, unsigned int* p2, unsigned long long p3, void* p4) { sumoserve::metal_engine::missing("sumoserve::kernels::wait_handoff"); } }
namespace sumoserve::prefill { void moe_scatter_add(float const* p0, int const* p1, int const* p2, int const* p3, float const* p4, long long p5, float* p6, void* p7) { sumoserve::metal_engine::missing("sumoserve::prefill::moe_scatter_add"); } }
namespace sumoserve::prefill { void moe_shared_init(float const* p0, float const* p1, float* p2, long long p3, void* p4) { sumoserve::metal_engine::missing("sumoserve::prefill::moe_shared_init"); } }
namespace sumoserve::prefill { bool f16_range_read(float& p0, unsigned long long& p1, bool p2) {  return false; } }
namespace sumoserve::prefill { bool gemm_f16_range_read(float* p0, unsigned long long* p1, bool p2) {  return false; } }
namespace sumoserve::prefill { void gr_norm(float const* p0, float const* p1, float p2, float* p3, unsigned short* p4, long long p5, void* p6, unsigned short* p7, bool p8) { sumoserve::metal_engine::missing("sumoserve::prefill::gr_norm"); } }
namespace sumoserve::prefill { void gr_norm_rs(float const* p0, float const* p1, float p2, float* p3, unsigned short* p4, long long p5, void* p6, unsigned short* p7, long long p8, bool p9) { sumoserve::metal_engine::missing("sumoserve::prefill::gr_norm_rs"); } }
namespace sumoserve::prefill { void gr_write_cvec_norm_rs(float* p0, float const* p1, float const* p2, long long p3, float const* p4, float const* p5, int const* p6, int p7, float const* p8, float p9, float* p10, unsigned short* p11, long long p12, void* p13, unsigned short* p14, long long p15, bool p16) { sumoserve::metal_engine::missing("sumoserve::prefill::gr_write_cvec_norm_rs"); } }
namespace sumoserve::prefill { void gr_write_norm_rs(float* p0, float const* p1, float const* p2, long long p3, float const* p4, float p5, float* p6, unsigned short* p7, long long p8, void* p9, unsigned short* p10, long long p11, bool p12) { sumoserve::metal_engine::missing("sumoserve::prefill::gr_write_norm_rs"); } }
// pf_wmma (SUMOSERVE_PF_WMMA=1, Volta prompt experts) is CUDA only; the prefill code of 148/149 references it, so the Metal link needs the entry point. Off on Metal: "not launched".
namespace sumoserve::kernels { bool gemm_iq_f16_grouped(int p0, void const* p1, unsigned long p2, int p3, int p4, void const* p5, int p6, int const* p7, int p8, int p9, float* p10, int p11, void* p12) { return false; } }
// SUMOSERVE_Q8_SM60 (Pascal GP100, opt-in): a no-op on Metal; NativeHead::load()/unload() call these for a Q8_0 head, so they must exist and answer "nothing packed".
namespace sumoserve::kernels { bool native_q8_0_sm60_pack(void const* p0, int p1, int p2, char const* p3) { return false; } }
namespace sumoserve::kernels { void native_q8_0_sm60_release(void const* p0) { } }
// the MTP drafter's SUMOSERVE_MTP_Q8_SM60 packing (mtp.cpp): nothing packed on Metal
namespace sumoserve::kernels { bool native_q8_0_sm60_pack_quiet(void const* p0, int p1, int p2, char const* p3) { return false; } }
namespace sumoserve::kernels { bool native_q8_0_sm60_pack_in_place(void* p0, int p1, int p2, char const* p3) { return false; } }
namespace sumoserve::kernels { bool native_q8_0_inplace_enabled() { return false; } }
namespace sumoserve::kernels { bool native_q8_0_inplace_eligible(int, int) { return false; } }
namespace sumoserve::kernels { bool native_q8_0_packed_lookup(const void*, const int8_t*&, const void*&) { return false; } }
// SUMOSERVE_SELECT_LONG (verify.cpp's long-context decode select): CUDA only; never reached on Metal (no scratch asked for)
namespace sumoserve::kernels { long long qsa_topk_multi_scratch_ints(long long p0) { return 0; } }
namespace sumoserve::kernels { void qsa_block_topk_long(float const* p0, int const* p1, long long p2, long long p3, long long p4, sumoserve::kernels::QsaShapes const& p5, int* p6, void* p7, long long p8, int* p9) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_block_topk_long"); } }
namespace sumoserve::kernels { void qsa_block_scores_long(float const* p0, float const* p1, float const* p2, int const* p3, long long p4, long long p5, sumoserve::kernels::QsaShapes const& p6, float* p7, void* p8, long long p9) { sumoserve::metal_engine::missing("sumoserve::kernels::qsa_block_scores_long"); } }
// only reached with pf_wmma (off on Metal)
namespace sumoserve::prefill { void swiglu_split_f16(float const* p0, unsigned short* p1, long long p2, int p3, bool p4, void* p5) { } }
// SUMOSERVE_PLE_COMPACT (opt-in, CUDA / HIP prompt path): prefill.cpp references it; the Metal prompt runs through its window and never reaches it.
namespace sumoserve::kernels { void ple_iq4nl_dequant(const uint8_t* p0, int64_t p1, float* p2, void* p3) { sumoserve::metal_engine::missing("sumoserve::kernels::ple_iq4nl_dequant"); } }
namespace sumoserve::kernels { void ple_q8_0_dequant(const uint8_t* p0, int64_t p1, float* p2, void* p3) { sumoserve::metal_engine::missing("sumoserve::kernels::ple_q8_0_dequant"); } }
namespace sumoserve::kernels { void ple_bf16_dequant(const uint8_t* p0, int64_t p1, float* p2, void* p3) { sumoserve::metal_engine::missing("sumoserve::kernels::ple_bf16_dequant"); } }
// SUMOSERVE_DEQUANT_SIDE (opt-in, CUDA only): off on Metal; the prompt path takes no second scratch and set_dequant_side(nullptr) keeps the serial form.
namespace sumoserve::prefill { bool gemm_dequant_side() { return false; } }
auto sumoserve::prefill::Gemm::set_dequant_side(uint16_t* p0, std::string& p1) -> bool { if (p0 == nullptr) return true; sumoserve::metal_engine::missing("sumoserve::prefill::Gemm::set_dequant_side"); return false; }
namespace sumoserve::kernels { void argmax_rows_val_idx(const float* p0, int p1, int p2, int p3, void* p4, float* p5, int32_t* p6, void* p7) { sumoserve::metal_engine::missing("sumoserve::kernels::argmax_rows_val_idx"); } }
namespace sumoserve::kernels { void argmax_merge_halves(const float* p0, const int32_t* p1, const float* p2, const int32_t* p3, int p4, int32_t* p5, void* p6) { sumoserve::metal_engine::missing("sumoserve::kernels::argmax_merge_halves"); } }
namespace sumoserve::kernels { void or_u32_rows(uint32_t* p0, const uint32_t* p1, int p2, void* p3) { sumoserve::metal_engine::missing("sumoserve::kernels::or_u32_rows"); } }
