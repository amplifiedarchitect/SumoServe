// metal/tests/kv_cpu.cpp - the K/V cache of the qsa kernels, int8 and turbo4, on a processor (msl_on_cpu.h): what qsa_prep
// stores, and the output of every attention path (qsa_attn, qsa_attn_mm, qsa_flash and their merges), against a reference
// written from the formats' definitions (kv_q8.hpp, kv_q4.hpp).  Built and run by test_kv_cpu.py.
#include "msl_on_cpu.h"

#include "kernels.inc"

#include "sumoserve/kernels/kv_q4.hpp"

#include <cstdio>
#include <random>

namespace {

using sumoserve::kernels::block_turbo4;
using sumoserve::kernels::kTurbo4Centroids;
using Row = std::array<double, QD>;

constexpr int CONTEXT = 130, T = 3, CELLS = CONTEXT + T, CHUNKS = (QBUDGET + QCH - 1) / QCH;
constexpr float EPS = 1e-6f;
int failures = 0;

void check(const char* what, double got, double limit) {
    const bool ok = got <= limit;
    failures += !ok;
    std::printf("  %-44s %.2e  (limit %.0e)%s\n", what, got, limit, ok ? "" : "  FAILED");
}

double sign(const uint32_t* s, int i) { return (s[i >> 5] >> (i & 31)) & 1u ? 1.0 : -1.0; }

// row i of the rotation: sign2[i] H[i][j] sign1[j] / 16, H[i][j] = (-1)^popcount(i & j); the transpose is the inverse
Row rotate(const Row& x, bool inverse) {
    using namespace sumoserve::kernels;
    Row y;
    for (int i = 0; i < QD; ++i) {
        double s = 0;
        for (int j = 0; j < QD; ++j)
            s += x[j] * (__builtin_popcount(i & j) & 1 ? -1.0 : 1.0) * sign(inverse ? kTurbo4Sign2 : kTurbo4Sign1, j);
        y[i] = s * sign(inverse ? kTurbo4Sign1 : kTurbo4Sign2, i) / 16.0;
    }
    return y;
}

struct Model {
    std::vector<float> qfull, k, v, norm, cs;
    explicit Model(int seed) : qfull((size_t) CELLS * QH * 2 * QD), k((size_t) CELLS * QKV * QD), v(k.size()), norm(QD), cs((size_t) CELLS * 64) {
        std::mt19937 rng((unsigned) seed);
        std::normal_distribution<float> n;
        for (float& x : qfull) x = n(rng);
        for (float& x : norm) x = 1.0f + 0.2f * n(rng);
        for (size_t i = 0; i < k.size(); ++i) {   // a few channels far above the rest, as in a real model
            const float big = i % QD % 61 == 7 ? 6.0f : 1.0f;
            k[i] = n(rng) * big;
            v[i] = n(rng) * big;
        }
        for (int p = 0; p < CELLS; ++p)
            for (int i = 0; i < 32; ++i) {
                const double a = p * std::pow(10000.0, -i / 32.0);
                cs[(size_t) (p * 64 + 2 * i)] = (float) std::cos(a);
                cs[(size_t) (p * 64 + 2 * i + 1)] = (float) std::sin(a);
            }
    }
    Row value(int cell, int h) const {
        Row r;
        for (int d = 0; d < QD; ++d) r[d] = v[(size_t) ((cell * QKV + h) * QD + d)];
        return r;
    }
    // a query or key row: rms norm, times the norm's weights, rotary position on the first 64 values
    Row placed(const float* x, int cell) const {
        double ss = 0;
        for (int d = 0; d < QD; ++d) ss += (double) x[d] * x[d];
        const double rs = 1.0 / std::sqrt(ss / QD + EPS);
        Row r;
        for (int d = 0; d < QD; ++d) r[d] = rs * x[d] * norm[(size_t) d];
        for (int i = 0; i < 32; ++i) {
            const double c = cs[(size_t) (cell * 64 + 2 * i)], s = cs[(size_t) (cell * 64 + 2 * i + 1)], a = r[i], b = r[i + 32];
            r[i] = a * c - b * s;
            r[i + 32] = a * s + b * c;
        }
        return r;
    }
    Row key(int cell, int h) const { return placed(&k[(size_t) ((cell * QKV + h) * QD)], cell); }
    Row query(int cell, int h) const { return placed(&qfull[(size_t) ((cell * QH + h) * 2 * QD)], cell); }
};

struct Cache {
    static constexpr size_t ROW = KV_TURBO4 ? 2 * sizeof(block_turbo4) : QD;
    std::vector<char> q = std::vector<char>(CELLS * QKV * ROW);
    std::vector<half> scale = std::vector<half>(CELLS * QKV * 4);

    // the stored row, scaled and in the model's own space
    Row read(int cell, int h) const {
        const size_t row = (size_t) (cell * QKV + h);
        Row r;
        for (int d = 0; d < QD; ++d) {
            if (KV_TURBO4) {
                block_turbo4 b;
                std::memcpy(&b, &q[row * ROW + (size_t) (d / 128) * sizeof b], sizeof b);
                half norm;
                std::memcpy(&norm, &b.norm, 2);
                const int j = d % 128;
                r[d] = (double) kTurbo4Centroids[j < 64 ? b.qs[j] & 15 : b.qs[j - 64] >> 4] * (double) norm;
            } else {
                r[d] = (double) (signed char) q[row * ROW + (size_t) d] * (double) scale[row * 4 + (size_t) (d / 64)];
            }
        }
        return KV_TURBO4 ? rotate(r, true) : r;
    }
};

// the row a store should give: the nearest code of every value, and the scale of its group
Row stored(const Row& x) {
    Row r = KV_TURBO4 ? rotate(x, false) : x;
    const int n = KV_TURBO4 ? 128 : 64;
    for (int g = 0; g < QD; g += n) {
        double len = 0, top = 0, got = 0;
        for (int d = g; d < g + n; ++d) { len += r[d] * r[d]; top = std::max(top, std::fabs(r[d])); }
        len = std::sqrt(len);
        for (int d = g; d < g + n; ++d) {
            if (!KV_TURBO4) { const double s = (double) (half) (top / 127.0); r[d] = std::rint(r[d] / s) * s; continue; }
            double best = kTurbo4Centroids[0];
            for (double c : kTurbo4Centroids) if (std::fabs(r[d] / len - c) < std::fabs(r[d] / len - best)) best = c;
            r[d] = best;
            got += best * best;
        }
        if (KV_TURBO4) for (int d = g; d < g + n; ++d) r[d] *= (double) (half) (len / std::sqrt(got));
    }
    return KV_TURBO4 ? rotate(r, true) : r;
}

struct Error {   // relative l2
    double e = 0, r = 0;
    void add(double got, double want) { e += (got - want) * (got - want); r += want * want; }
    double l2() const { return std::sqrt(e / r); }
};

}  // namespace

int main() {
    const Model m(23);
    Cache K, V;
    std::vector<float> iq((size_t) CELLS * IH * ID, 1.0f), ik((size_t) CELLS * ID, 1.0f), inorm(ID, 1.0f), qcur((size_t) T * QH * QD),
        qidx((size_t) T * IH * ID), tail(4 * ID), dead(ID), pooled((size_t) (CELLS / 4 + 2) * ID);

    // ---- the store: the context's cells (keys and values only), then the window
    auto prep = [&](int pos0, int n_tok, int r0, int r1) {
        const QsaArgs a{(uint) pos0, 0, CELLS, (uint) n_tok, EPS};
        const size_t c = (size_t) pos0;
        for (int t = 0; t < n_tok; ++t)
            for (int r = r0; r < r1; ++r)
                cpu::group(256, [&](ushort tid, ushort sg, ushort lane) {
                    qsa_prep(&m.qfull[c * QH * 2 * QD], &m.k[c * QKV * QD], &m.v[c * QKV * QD], &iq[c * IH * ID], &ik[c * ID], m.norm.data(),
                             m.norm.data(), inorm.data(), inorm.data(), (const float2*) m.cs.data(), qcur.data(), qidx.data(), K.q.data(),
                             V.q.data(), K.scale.data(), V.scale.data(), tail.data(), dead.data(), pooled.data(), a, nullptr, nullptr,
                             uint3{(uint) r, (uint) t, 0}, tid, sg, lane);
                });
    };
    prep(0, CONTEXT, QH, QH + 2 * QKV);
    prep(CONTEXT, T, 0, QH + 2 * QKV);

    Error store, loss;
    for (int cell = 0; cell < CELLS; ++cell)
        for (int h = 0; h < QKV; ++h) {
            const Row k = m.key(cell, h), v = m.value(cell, h), gk = K.read(cell, h), gv = V.read(cell, h), wk = stored(k), wv = stored(v);
            for (int d = 0; d < QD; ++d) {
                store.add(gk[d], wk[d]);
                store.add(gv[d], wv[d]);
                loss.add(gk[d], k[d]);
                loss.add(gv[d], v[d]);
            }
        }
    std::printf("%s, %d query heads, matrix units %s: stored rows differ from the exact ones by %.2f%%\n", KV_TURBO4 ? "turbo4" : "int8", QH,
                KV_CPU_COOP_K4 ? "as on the M5" : "as on the M4", 100.0 * loss.l2());
    check("stored keys and values", store.l2(), 2e-3);   // (one of the 136,000 values on the other side of a midpoint is 1e-3)

    // ---- the attention of the window over every cell so far, from the cache as stored
    std::vector<double> want((size_t) T * QH * QD);
    for (int t = 0; t < T; ++t)
        for (int h = 0; h < QH; ++h) {
            const int cell = CONTEXT + t, g = h / (QH / QKV);
            const Row q = m.query(cell, h);
            std::vector<double> s;
            double top = -INFINITY, sum = 0;
            for (int c = 0; c <= cell; ++c) {
                const Row k = K.read(c, g);
                double d = 0;
                for (int i = 0; i < QD; ++i) d += q[i] * k[i];
                s.push_back(d / 16.0);
                top = std::max(top, s.back());
            }
            double* o = &want[(size_t) ((t * QH + h) * QD)];
            for (int c = 0; c <= cell; ++c) {
                const double p = std::exp(s[(size_t) c] - top);
                const Row v = V.read(c, g);
                sum += p;
                for (int d = 0; d < QD; ++d) o[d] += p * v[d];
            }
            const float* gate = &m.qfull[(size_t) ((cell * QH + h) * 2 * QD + QD)];
            for (int d = 0; d < QD; ++d) o[d] = o[d] / sum / (1.0 + std::exp(-(double) gate[d]));
        }
    auto compare = [&](const char* what, auto at, double limit) {
        Error e;
        for (size_t i = 0; i < want.size(); ++i) e.add((double) at[i], want[i]);
        check(what, e.l2(), limit);
    };

    const QsaArgs a{CONTEXT, 0, CELLS, T, EPS};
    const float* window = &m.qfull[(size_t) CONTEXT * QH * 2 * QD];
    std::vector<int> ids((size_t) T * QBUDGET);
    for (size_t i = 0; i < ids.size(); ++i) ids[i] = (int) (i % QBUDGET);
    std::vector<half> qh(qcur.size()), out(want.size());
    for (size_t i = 0; i < qh.size(); ++i) qh[i] = (half) qcur[i];
    std::vector<float> part((size_t) T * CHUNKS * QH * (QD + 2)), xp(5 * want.size());
    const uint used = (CELLS + QCH - 1) / QCH;

    auto grid = [](uint x, uint y, uint z, size_t threads, auto kernel) {
        for (uint k = 0; k < z; ++k)
            for (uint j = 0; j < y; ++j)
                for (uint i = 0; i < x; ++i)
                    cpu::group(threads, [&](ushort tid, ushort sg, ushort lane) { kernel(uint3{i, j, k}, tid, sg, lane); });
    };
    grid(used, QKV, T, 256, [&](uint3 tg, ushort tid, ushort sg, ushort lane) {
        qsa_attn(qcur.data(), K.q.data(), V.q.data(), K.scale.data(), V.scale.data(), ids.data(), part.data(), a, nullptr, tg, tid, sg, lane);
    });
    grid(QH, T, 1, 256, [&](uint3 tg, ushort tid, ushort sg, ushort lane) { qsa_merge(part.data(), window, xp.data(), a, nullptr, tg, tid, sg, lane); });
    compare("qsa_attn + qsa_merge", xp, 1e-5);

    std::fill(part.begin(), part.end(), NAN);
    grid(used, QKV, T, 32, [&](uint3 tg, ushort, ushort, ushort lane) {
        qsa_attn_mm(qh.data(), K.q.data(), V.q.data(), K.scale.data(), V.scale.data(), ids.data(), part.data(), a, tg, lane);
    });
    grid(QH, T, 1, 256, [&](uint3 tg, ushort tid, ushort sg, ushort lane) { qsa_merge_h(part.data(), window, out.data(), a, tg, tid, sg, lane); });
    compare("qsa_attn_mm + qsa_merge_h (fp16)", out, 2e-3);

    std::fill(out.begin(), out.end(), (half) NAN);
    grid(QKV, T, 1, 128, [&](uint3 tg, ushort tid, ushort sg, ushort lane) {
        qsa_flash(qh.data(), K.q.data(), V.q.data(), K.scale.data(), V.scale.data(), ids.data(), window, out.data(), a, tg, tid, sg, lane);
    });
    compare("qsa_flash (fp16)", out, 2e-3);
    return failures ? 1 : 0;
}
