# Rendering cue planner and visual prompt composition

The `filmtool.rendering_cues` module provides deterministic, local-only
advisory planning for the existing `rendering-vocabulary` playbook. It does
not call a model, inspect images, invoke a renderer, or infer support from a
renderer name.

## Inspectable cue plan

`build_rendering_cue_plan(visual_intent, ...)` returns intent classification,
selected/rejected/conditional cues, per-cue rationale and relevance score,
capability warnings, material/lighting and camera/post cue relationships,
detected contradictions, unresolved assumptions, and explicit non-execution fields. Relevance values are authored priors for
repeatable planning—not model confidence, measured image quality, or proof
that a cue is supported by a renderer.

Renderer compatibility is unknown unless the caller supplies a capability
inventory. A cue is marked declared-supported only when its name appears in
the supplied `supported_features`; absent declarations produce warnings,
not inferred support. Renderer version is recorded as caller-supplied data
and is never guessed. No built-in version capability matrix is claimed; the plan
records the supplied version and sets `version_specific_rules_applied` to false.
Explicit feature declarations remain authoritative. Unsupported and unlisted
effects are not silently added.

Profiles currently distinguish industrial objects, portraits, products,
science-fiction environments, architecture, landscapes, documentary work,
and stylized 3D assets (eight profiles). An unmatched intent uses conservative general priors.
Callers may exclude categories or explicitly avoid cues. Conflicting prompt
constraints are surfaced for human resolution.

## Structured prompt sections

`compose_visual_prompt_sections` returns independently inspectable sections
for subject/scene, composition/framing, camera/lens, lighting,
materials/surfaces, environmental context, atmosphere/mood, color grading,
post-processing, negative constraints, and output requirements. It preserves
only supplied text and identifies unresolved sections rather than inventing
camera settings, renderer features, or scene facts.

All outputs are advisory. No render, edit, export, upload, deletion, or
overwrite operation is performed.

## Reusable presets

The `filmtool.presets` module loads the packaged JSON presets by allowlisted ID
and validates required fields, template references, provenance, and the
non-execution boundary. The current presets are `coastal_verite_bloom`,
`architectural_daylight`, `studio_product_accuracy`, and
`natural_landscape_morning`. The coastal preset retains its own composition,
35mm optics and restrained bloom controls; those requirements do not leak into
the other looks. Wheel packaging includes the preset resources and CI checks
that all four load from a clean installation.

Example:

```python
from filmtool.presets import list_prompt_presets, load_prompt_preset

for preset_id in list_prompt_presets():
    preset = load_prompt_preset(preset_id)
    print(preset["display_name"])
```
