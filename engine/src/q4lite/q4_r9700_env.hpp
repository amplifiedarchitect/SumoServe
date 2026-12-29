// MIT License, see notices/ENGINE-MIT.txt
// SPDX-License-Identifier: MIT
//
// src/q4lite/q4_r9700_env.hpp - sumoserve-q4-lite's SUMOSERVE_R9700_Q4 request (pure, no GPU headers, so it is unit-tested).
// sumoserve-q4-lite keeps the switch OFF unless it is set: unset -> off, SUMOSERVE_R9700_Q4=1 -> fast, + SUMOSERVE_R9700_Q4_EXACT=1 ->
// exact, SUMOSERVE_R9700_Q4_EXACT=1 alone -> exact. (The main `sumoserve` engine defaults to exact on a validated R9700 instead:
// sumoserve/core/r9700_q4.hpp. On sumoserve-q4-lite EXACT measured 4-8% slower than stock on the R9700, so no default here.)
#pragma once

namespace sumoserve::q4lite::r9700 {

inline bool env_truthy(const char* v) {
    if (!v || !v[0]) return false;
    return v[0] != '0' && v[0] != 'f' && v[0] != 'F' && v[0] != 'n' && v[0] != 'N';
}

// -1 = off, 1 = exact, 2 = fast
inline int resolve_mode(const char* q, const char* ex) {
    const bool req = env_truthy(q);
    const bool exact = env_truthy(ex);
    if (!req && !exact) return -1;
    return exact ? 1 : 2;
}

}  // namespace sumoserve::q4lite::r9700
