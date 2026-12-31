#pragma once
#include "sumoserve/execution/runtime_policy.hpp"
#include "sumoserve/spec/window_rule.hpp"
#include "sumoserve/prefill/routed_stream.hpp"
#include "sumoserve/kernels/e12_decode_contract.hpp"
#include <atomic>
#include <map>
#include <mutex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string_view>
#include <memory>
#if defined(__APPLE__)
#include <crt_externs.h>
#elif !defined(_WIN32)
#include <unistd.h>
#endif
namespace sumoserve::program {
class RuntimeConfig {
    mutable std::mutex mu_;
    mutable std::map<std::string,std::string,std::less<>> values_;
    inline static std::atomic<const RuntimeConfig*> bound_{nullptr};
    static bool tracked(std::string_view k){
        return k.starts_with("SUMOSERVE_") || k=="CUDA_LAUNCH_BLOCKING" ||
               k=="DEBUG_HIP_DYNAMIC_QUEUES" || k=="GPU_MAX_HW_QUEUES" ||
               k=="GPU_PINNED_MIN_XFER_SIZE";
    }
    const char* lookup(const char* name) const {
        if(!name || !*name)return nullptr;
        std::lock_guard<std::mutex> lock(mu_);
        auto it=values_.find(name);
        return it==values_.end()?nullptr:it->second.c_str();
    }
    void insert_default(const char* key,const char* val) const {
        if(!key || !*key || !val || !tracked(key))return;
        std::lock_guard<std::mutex> lock(mu_);
        values_.emplace(key,val);
    }
public:
    explicit RuntimeConfig(char* const* settings) {
        for(auto e=settings;e && *e;++e){
            std::string_view full(*e);
            const auto pos=full.find('=');
            if(pos!=full.npos && tracked(full.substr(0,pos)))
                values_.emplace(std::string(full.substr(0,pos)),std::string(full.substr(pos+1)));
        }
    }
    std::optional<execution::RuntimePolicy> resolve(int width,const memory::Placement& facts,
              execution::ProjectionQualification qualification,int64_t block,int64_t fixed_chunk=0,
              std::optional<operations::PreparedPrefill> prepared={}) const {
        execution::RuntimePolicy p;
        bool malformed=false;
        auto flag=[&](const char* name,bool d=false){
            const char* v=lookup(name);
            if(!v)return d;
            if(!std::strcmp(v,"1"))return true;
            if(!std::strcmp(v,"0"))return false;
            malformed=true;return false;
        };
        auto number=[&](const char* name, bool count=false)->std::optional<int>{
            const char* v=lookup(name);
            if(count && v && (!*v || (v[0]=='0' && v[1]) || std::strspn(v,"0123456789")!=std::strlen(v)))
                malformed=true;
            if(!v || !*v)return {};
            char* tail=nullptr;
            long n=std::strtol(v,&tail,10);
            if(*tail || n<-1000000 || n>1000000)malformed=true;
            return static_cast<int>(n);
        };
        const auto dense=lookup("SUMOSERVE_DENSE_I8_TC");
        p.dense_off=dense && !std::strcmp(dense,"0");
        if(!qualification.accepts(width,p.dense_off) || block<=0)return {};
        p.paired_q8=flag("SUMOSERVE_PAIRED_Q8_W32") && p.dense_off && width==32 && !lookup("SUMOSERVE_EMULATE_CC");
        p.memory.kv=facts.kv;
        p.prepared.kv=facts.kv;
        if(prepared) p.prepared=std::move(*prepared);
        if(p.prepared.exact() && lookup("SUMOSERVE_NATIVE_STUDY"))return {};
        if(facts.kv==memory::KvFormat::Bf16 &&
           (lookup("SUMOSERVE_PROMPT_ATTN_OLD") || !flag("SUMOSERVE_QSA_PA_V3")))return {};
        p.memory.queue_start=flag("SUMOSERVE_QUEUE_START");
        p.memory.total_slots=facts.total_slots;
        p.memory.reference_slots=number("SUMOSERVE_EXPERT_REFERENCE_SLOTS", true).value_or(0);
        p.memory.verify_uploads=lookup("SUMOSERVE_QUEUE_START") && lookup("SUMOSERVE_BGEN_LOGITS");
        p.memory.partial_loan=flag("SUMOSERVE_PREFILL_TAIL_LOAN",facts.can_lend());
        p.selector.rows=flag("SUMOSERVE_QSA_ROWS");
        p.selector.cluster=flag("SUMOSERVE_QSA_CLUSTER",true);
        p.selector.old=lookup("SUMOSERVE_TOPK_OLD")!=nullptr;
        p.selector.capacity_guard=lookup("SUMOSERVE_TOPK_CAPACITY_GUARD")!=nullptr;
        p.selector.any_card=flag("SUMOSERVE_TOPK_ACTIVE_ANY");
        p.selector.min_blocks=number("SUMOSERVE_TOPK_REG_MIN_BLOCKS").value_or(-1);
        p.selector.thread=number("SUMOSERVE_SCORES_THREAD").value_or(-1);
        p.selector.log_thread=lookup("SUMOSERVE_SCORES_THREAD_TRACE")!=nullptr;
        p.selector.early_exit=flag("SUMOSERVE_QSA_EARLY_EXIT",true);
        p.selector.sample=number("SUMOSERVE_TOPK_SAMPLE").value_or(-1);
        p.selector.split=number("SUMOSERVE_TOPK_SPLIT").value_or(-1);
        auto truthy=[&](const char* k){
            const char* v=lookup(k);
            return v && *v && !std::strchr("0fFnN",*v);
        };
        const char* scan=lookup("SUMOSERVE_QSA_LSA_SCAN");
        p.selector.lsa=scan && *scan ? truthy("SUMOSERVE_QSA_LSA_SCAN"):
            (truthy("SUMOSERVE_Q4_ARCH") || truthy("SUMOSERVE_Q4_ARCH_EXACT"));
        p.selector.halve=number("SUMOSERVE_SCORES_HALVE").value_or(-1);
        p.selector.multi=flag("SUMOSERVE_SCORES_MULTI",true);
        p.selector.stream=flag("SUMOSERVE_TOPK_STREAM",true);
        if(auto n=number("SUMOSERVE_TOPK_WIDE_V2"))p.selector.wide_threshold=*n==0?-1:*n>1?*n:4096;
        if(lookup("SUMOSERVE_TOPK_512"))p.selector.block512=flag("SUMOSERVE_TOPK_512");
        const char* defaults=lookup("SUMOSERVE_DEFAULTS");
        p.selector.sm70_perf=flag("SUMOSERVE_SM70_PERF",true) && (!defaults || std::strcmp(defaults,"026"));
        p.selector.sm75_perf=flag("SUMOSERVE_SM75_PERF",true);
        p.selector.e12=kernels::e12_decode::parse_e12_mode_env(lookup("SUMOSERVE_E12_DECODE")) !=
                       kernels::e12_decode::kE12ModeOff;
        p.schedule = {flag("SUMOSERVE_PF_ROUTED_WHOLE_STAGE"), flag("SUMOSERVE_PF_GDN_DOUBLE_STAGE"),
                      flag("SUMOSERVE_PF_ROUTED_QUEUE"), flag("SUMOSERVE_PF_GDN_INLINE"), flag("SUMOSERVE_PF_INT8_STAGED")};
        p.prefill.legacy_selector=lookup("SUMOSERVE_SELECT_OLD")!=nullptr;
        p.prefill.routed=prefill::routed_stream::enabled_from(lookup("SUMOSERVE_PREFILL_ROUTED_STREAM"));
        p.prefill.depth=number("SUMOSERVE_PREFILL_ROUTED_STREAM_DEPTH").value_or(16);
        p.admission.block=block;
        p.admission.allow_clone=p.admission.aligned(fixed_chunk) && !lookup("SUMOSERVE_ADMISSION_NO_CLONE");
        auto& s=p.spec;
        s.lookup_skip=number("SUMOSERVE_DF2_LOOKUP_SKIP");
        s.shadow_skip=number("SUMOSERVE_DF2_SHADOW_SKIP");
        if(lookup("SUMOSERVE_DRAFT_COPY"))s.copy=flag("SUMOSERVE_DRAFT_COPY");
        s.confidence=spec::parse_mtp_tau(lookup("SUMOSERVE_MTP_CONF_TAU"));
        s.stochastic=spec::parse_mtp_tau(lookup("SUMOSERVE_MTP_STOCH_TAU"));
        if(auto list=lookup("SUMOSERVE_DRAFT_PROPOSERS"))s.proposers=list;
        s.counts=flag("SUMOSERVE_DRAFT_COUNTS");
        const int planner=number("SUMOSERVE_BATCH_WINDOW_PLANNER").value_or(0);
        if (planner<0 || planner>2) malformed=true;
        const auto quality=p.prepared.exact() ? execution::Quality::bitwise : execution::Quality::bounded_drift;
        if(malformed || !p.valid(quality,width,facts,fixed_chunk))return {};
        return p;
    }
    static RuntimeConfig snapshot() {
#if defined(__APPLE__)
        auto env=*_NSGetEnviron();
#elif defined(_WIN32)
        auto env=_environ;
#else
        auto env=::environ;
#endif
        return RuntimeConfig(env);
    }
    class Lease {
        bool installed=false;
    public:
        explicit Lease(const RuntimeConfig& cfg) {
            const RuntimeConfig* none=nullptr;
            installed=bound_.compare_exchange_strong(none,&cfg);
        }
        Lease(const RuntimeConfig&&)=delete;
        Lease(const Lease&)=delete;
        Lease& operator=(const Lease&)=delete;
        ~Lease(){if(installed)bound_.store(nullptr);}
        explicit operator bool() const noexcept {return installed;}
    };
    const char* get(const char* name) const { return lookup(name); }
    static const char* value(const char* name) {
        auto cfg=bound_.load();
        return cfg?cfg->lookup(name):std::getenv(name);
    }
    static void set_default(const char* key,const char* val) {
        if(!key || !*key || !val)return;
        if(auto cfg=bound_.load())cfg->insert_default(key,val);
    }
};
}
