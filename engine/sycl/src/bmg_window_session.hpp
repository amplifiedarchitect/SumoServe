#pragma once
#include <sycl/sycl.hpp>
namespace sumoserve::core { struct SessionState; }
namespace sumoserve::prefill {
void configure_bmg_window(core::SessionState& ss, sycl::queue& queue, bool single_unbatched);
}
