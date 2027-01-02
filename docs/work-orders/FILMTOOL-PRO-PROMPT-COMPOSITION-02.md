# FILMTOOL-PRO-PROMPT-COMPOSITION-02

**Scope:** Provide independently inspectable visual prompt sections while preserving the existing PromptTemplate builder and untrusted-input boundary.

**Implementation:** `filmtool.rendering_cues.compose_visual_prompt_sections`.

**Acceptance:** Subject/scene, composition/framing, camera/lens, lighting, materials/surfaces, environmental context, atmosphere/mood, color grading, post-processing, negative constraints and output requirements are separate fields. Missing sections are reported; no camera, scene or renderer facts are invented.

**Status:** Implemented with offline tests. Full exact-head CI pending.
