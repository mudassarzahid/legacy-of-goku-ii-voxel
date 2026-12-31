// Determinism probe: gate R0 of the replay recorder (docs/decisions.md).
#pragma once

#include "app/App.h"

namespace log2v {

// Headless determinism check: runs --frames of --press through WalkSteer from
// --resume DIR (state.ss + in-memory game.sav), verifies identical replay across
// fresh cores and a midpoint checkpoint, and writes fingerprints to determinism_path.
// Returns 0 on match, 1 on divergence, 2 on setup error.
int run_determinism(const AppOptions& options);

}  // namespace log2v
