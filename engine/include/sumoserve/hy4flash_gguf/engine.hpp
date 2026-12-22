// Native engine entry point for the hy_v4_flash GGUF architecture.
#pragma once

namespace sumoserve::hy4_flash {

/// The engine's command line (sumoserve's own flag names where they mean the same thing). Returns the process exit
/// code. Build-guarded: `sumoserve` only calls this when SUMOSERVE_HAVE_HY4_FLASH is defined.
int run(int argc, char** argv);

}  // namespace sumoserve::hy4_flash
