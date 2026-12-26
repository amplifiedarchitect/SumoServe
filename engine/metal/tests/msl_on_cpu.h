// metal/tests/msl_on_cpu.h - runs the qsa kernels on a processor: the parts of the Metal language they use, with every thread
// of a threadgroup as a fiber, so that barriers, simdgroup functions and the matrix units work as they do on a GPU.
// test_kv_cpu.py turns the kernel files into C++ and includes them after this header.
#pragma once

#include <ucontext.h>

#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <functional>
#include <memory>
#include <type_traits>
#include <vector>

using uint = unsigned int;
using ushort = unsigned short;
using uchar = unsigned char;
using ulong = unsigned long;
using half = _Float16;

#define device
#define threadgroup
#define constant const

struct float2 { float x, y; };
struct uint3 { uint x, y, z; };
template <class T> struct Vec4 {
    T x, y, z, w;
    explicit Vec4(T s) : x(s), y(s), z(s), w(s) {}
    Vec4(T a, T b, T c, T d) : x(a), y(b), z(c), w(d) {}
    template <class U> explicit Vec4(const Vec4<U>& v) : x(T(v.x)), y(T(v.y)), z(T(v.z)), w(T(v.w)) {}
    Vec4 operator*(T s) const { return {T(x * s), T(y * s), T(z * s), T(w * s)}; }
};
using float4 = Vec4<float>;
using half4 = Vec4<half>;
using char4 = Vec4<signed char>;

template <class A, class B> auto min(A a, B b) { return a < b ? a : b; }
template <class A, class B> auto max(A a, B b) { return a > b ? a : b; }
template <class T> T clamp(T v, T lo, T hi) { return min(max(v, lo), hi); }
template <class T> T as_type(float v) { T r; static_assert(sizeof r == sizeof v); std::memcpy(&r, &v, sizeof r); return r; }
inline float rsqrt(float v) { return 1.0f / std::sqrt(v); }
inline uint popcount(uint v) { return (uint) __builtin_popcount(v); }
using std::exp, std::fabs, std::fma, std::rint, std::sqrt;

namespace cpu {

struct Fiber {
    ucontext_t at;
    std::unique_ptr<char[]> stack;
    bool done;
};
inline std::vector<Fiber> fibers;
inline ucontext_t home;
inline size_t now = 0;   // the running fiber: its thread index in the threadgroup
inline std::function<void()> body;

inline void yield() {
    const size_t from = now;
    do now = (now + 1) % fibers.size(); while (fibers[now].done && now != from);
    if (now != from) swapcontext(&fibers[from].at, &fibers[now].at);
}

struct Gate {   // opens when `size` fibers wait at it
    size_t size = 0, waiting = 0;
    unsigned turn = 0;
    void wait() {
        const unsigned t = turn;
        if (++waiting == size) { waiting = 0; ++turn; }
        else while (turn == t) yield();
    }
};
struct Simdgroup {
    Gate gate;
    const void* lane[32];   // what each lane hands to the others
};
inline Gate all;
inline Simdgroup simd[8];
inline Simdgroup& mine() { return simd[now / 32]; }

inline void run_fiber() {
    body();
    fibers[now].done = true;
    for (const Fiber& f : fibers)
        if (!f.done) { yield(); return; }   // (yield never comes back to a fiber that is done)
    setcontext(&home);
}

// one threadgroup of `threads`: f(thread, simdgroup, lane)
template <class F> void group(size_t threads, F f) {
    fibers.resize(threads);
    all = Gate{threads};
    for (Simdgroup& s : simd) s.gate = Gate{32};
    body = [&f] { f((ushort) now, (ushort) (now / 32), (ushort) (now % 32)); };
    constexpr size_t STACK = 256 << 10;
    for (Fiber& b : fibers) {
        if (!b.stack) b.stack.reset(new char[STACK]);
        b.done = false;
        getcontext(&b.at);
        b.at.uc_stack.ss_sp = b.stack.get();
        b.at.uc_stack.ss_size = STACK;
        b.at.uc_link = nullptr;
        makecontext(&b.at, run_fiber, 0);
    }
    now = 0;
    swapcontext(&home, &fibers[0].at);
}

// hands v to the simdgroup and folds use(lane, value) over all its lanes
template <class T, class U> void share(const T& v, U use) {
    Simdgroup& s = mine();
    s.lane[now % 32] = &v;
    s.gate.wait();
    for (int l = 0; l < 32; ++l) use(l, *(const T*) s.lane[l]);
    s.gate.wait();
}

}  // namespace cpu

enum class mem_flags { mem_none, mem_device, mem_threadgroup };
inline mem_flags operator|(mem_flags a, mem_flags) { return a; }
inline void threadgroup_barrier(mem_flags) { cpu::all.wait(); }
inline void simdgroup_barrier(mem_flags) { cpu::mine().gate.wait(); }

template <class T> T simd_sum(T v) { T r = 0; cpu::share(v, [&](int, T o) { r += o; }); return r; }
template <class T> T simd_max(T v) { T r = v; cpu::share(v, [&](int, T o) { r = max(r, o); }); return r; }
template <class T> T simd_min(T v) { T r = v; cpu::share(v, [&](int, T o) { r = min(r, o); }); return r; }
template <class T> T simd_or(T v) { T r = 0; cpu::share(v, [&](int, T o) { r |= o; }); return r; }
template <class T> T simd_shuffle(T v, ushort lane) { T r = v; cpu::share(v, [&](int l, T o) { if (l == lane) r = o; }); return r; }
template <class T> T simd_prefix_exclusive_sum(T v) {
    const int me = (int) (cpu::now % 32);
    T r = 0;
    cpu::share(v, [&](int l, T o) { if (l < me) r += o; });
    return r;
}

// The matrix units (Metal Performance Primitives): matmul2d with its right input in a cooperative tensor, on one simdgroup.
namespace mpp::tensor_ops {

struct execution_simdgroup {};
struct tensor_inline {};
template <class I, int> struct dextents {
    I e[2];
    dextents(I a, I b) : e{a, b} {}
};
struct matmul2d_descriptor {
    enum class mode { multiply, multiply_accumulate };
    int M, N, K;
    constexpr matmul2d_descriptor(int m, int n, int k, bool, bool, bool, mode) : M(m), N(n), K(k) {}
};

template <class T, class E, class> struct tensor {
    T* p;
    int e0, e1, stride;
    tensor(T* q, E e) : p(q), e0(e.e[0]), e1(e.e[1]), stride(e.e[0]) {}
    tensor slice(int a, int b) const { tensor t = *this; t.p += b * stride + a; t.e0 -= a; t.e1 -= b; return t; }
    template <int, int> tensor slice(int a, int b) const { return slice(a, b); }
};

// D0 x D1 values over 32 lanes: runs of 4 along dimension 0 (COOP_K4, the M5) or of 2 along dimension 1 (the M4)
template <class T, int D0, int D1> struct cooperative_tensor {
    static constexpr int CAP = D0 * D1 / 32;
    T v[CAP];
    int lane = (int) (cpu::now % 32);
    static std::array<int, 2> at(int e) {
        if (KV_CPU_COOP_K4) return {e % D0, e / D0};
        return {e / 2 % D0, e / (2 * D0) * 2 + e % 2};
    }
    uint16_t get_capacity() const { return CAP; }
    bool is_valid_element(int) const { return true; }
    std::array<int, 2> get_multidimensional_index(int i) const { return at(lane * CAP + i); }
    T& operator[](int i) { return v[i]; }
    const T& operator[](int i) const { return v[i]; }
    template <class X> void store(const X& t) const {
        for (int i = 0; i < CAP; ++i) {
            const auto ix = get_multidimensional_index(i);
            if (ix[0] < t.e0 && ix[1] < t.e1) t.p[ix[1] * t.stride + ix[0]] = v[i];
        }
    }
};

template <matmul2d_descriptor D, class> struct matmul2d {
    template <class, class R, class> auto get_right_input_cooperative_tensor() const { return cooperative_tensor<R, D.K, D.N>(); }
    template <class, class, class A> auto get_destination_cooperative_tensor() const { return cooperative_tensor<A, D.N, D.M>(); }
    template <class L, class R, class A> void run(const L& l, const R& r, A& acc) const {
        std::vector<float> right((size_t) D.K * D.N);
        cpu::share(r, [&](int lane, const R& o) {
            for (int i = 0; i < R::CAP; ++i) {
                const auto ix = R::at(lane * R::CAP + i);
                right[(size_t) (ix[1] * D.K + ix[0])] = float(o.v[i]);
            }
        });
        for (int i = 0; i < A::CAP; ++i) {
            const auto ix = acc.get_multidimensional_index(i);   // (n, m)
            if (ix[1] >= l.e1) continue;
            float s = 0.0f;
            for (int k = 0; k < D.K; ++k) s += float(l.p[ix[1] * l.stride + k]) * right[(size_t) (ix[0] * D.K + k)];
            acc[i] += s;
        }
    }
};

}  // namespace mpp::tensor_ops
namespace __tensor_ops_detail { template <class T> using __remove_addrspace_t = T; }
