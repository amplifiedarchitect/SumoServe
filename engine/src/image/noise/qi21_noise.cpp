// src/image/noise/qi21_noise.cpp - see include/sumoserve/image/qi21_noise.hpp.
#include "sumoserve/image/qi21_noise.hpp"

#include "sumoserve_noise.hpp"   // tools/image/sdcpp_noise (one source for sd-cli's patch and for this)

namespace sumoserve::image {

std::vector<float> qi21_noise(uint64_t seed, uint32_t n) { return sumoserve_noise::randn(seed, n, 0); }

}  // namespace sumoserve::image
