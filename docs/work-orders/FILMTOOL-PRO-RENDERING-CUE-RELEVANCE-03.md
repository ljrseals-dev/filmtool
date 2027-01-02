# FILMTOOL-PRO-RENDERING-CUE-RELEVANCE-03

**Scope:** Extend rendering vocabulary beyond a universal keyword checklist.

**Implementation:** `filmtool.rendering_cues.build_rendering_cue_plan`.

**Acceptance:** Distinguish eight authored intent profiles; return selected, rejected and conditional cues with relevance scores and rationale; respect explicit avoids and category filters; surface contradictory constraints, renderer capability gaps and unresolved assumptions. Never infer renderer support from a renderer name or execute rendering.

**Status:** Implemented with deterministic offline tests. Scores are authored priors, not model confidence or visual-quality proof. Full exact-head CI pending.
