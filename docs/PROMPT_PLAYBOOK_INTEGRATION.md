# Prompt Playbook Pro integration boundary

**Work order:** FILMTOOL-PROMPT-PLAYBOOK-INTEGRATION-001  
**Filmtool baseline:** `7121a669bd0f559e251932d30eb9345d2f6cd07` (merge commit for dependency PR #2)

## Ownership and licensing

Filmtool and Prompt Playbook Pro remain separate repositories and products. The
Prompt Playbook Pro README identifies its browser application as MIT licensed
and its companion book as © 2026 Lewis Seals & Laila Star Seals, all rights
reserved. Filmtool's integration is an independently authored filmmaking
implementation of the five publicly documented application disciplines. It
does not copy book chapters, chapter prose, or unpublished content.

The Prompt Playbook Pro MIT copyright and permission notice must accompany any
substantial application-code reuse. This milestone uses the documented
capability concepts and independently authored Python implementation; it does
not vendor the companion's HTML application.

## Companion source audit

At the inspected companion `main`, the relevant application is a single
`index.html` plus `README.md` and `LICENSE`; the repository tree has no
`.github/workflows` prompt-evaluation workflow or separate changelog/hypothesis
data file. Evaluation cases, changelog entries, hygiene checks, diagnostic
branches and patch records are implemented in the browser application's
JavaScript. Persistence is attempted through the hosted `claude.use('db')`
capability. If that capability is unavailable, the standalone page retains
state only in memory; it has no `localStorage`, `sessionStorage` or IndexedDB
fallback. Filmtool therefore implements its own local SQLite persistence and
CI-tested Python fixtures rather than depending on the hosted companion runtime.

## Integration modules

- `filmtool.prompting`: versioned filmmaking templates, local prompt hygiene
  checks, five-question diagnostic, evaluation records, changelog/rollback,
  defensive patch audit, and generation provenance.
- `filmtool.edit_plan`: strict structured edit-plan validation, preview,
  explicit approval, supported timeline operations, and undo snapshots.
- `ui/filmtool_ui/assistant.py`: Tkinter assistant panel with template
  selection, language/provider/model/endpoint display, explicit model opt-in,
  local prompt preview, response validation, and edit-plan preview/apply/undo.
- `tests/test_prompting.py` and `tests/test_edit_plan.py`: deterministic
  regression tests independent of live model access.

The boundary is one-way: Filmtool imports no code from Prompt Playbook Pro at
runtime and does not depend on its hosted database, browser environment, or
book. The prompt catalogue is provider-neutral; the existing
`OpenAICompatibleClient` remains the only network adapter.

## Five disciplines

1. **Evaluation Suite:** SQLite case definitions and explicit pass/fail runs,
   tied to prompt version, model and language. Pass rates use recorded outcomes,
   never model self-confidence.
2. **Prompt Changelog:** immutable version records with hypothesis and parent;
   rollback creates a new version copied from the selected historical version.
3. **Hygiene Checklist:** twelve filmmaking-oriented structural heuristics.
   Results are advisory and explicitly do not prove prompt correctness.
4. **Five-Question Diagnostic:** deterministic routing from five boolean
   observations to a specific failure class and next action.
5. **Patch Audit:** defensive rules begin pending. Activation and retirement
   require a review identifier and recorded evaluation-run evidence. Retired
   rules are not silently deleted.

## Template catalogue

The catalogue contains 28 independently authored, versioned filmmaking playbooks:

1. Screenplay development
2. Story structure and scene breakdown
3. Storyboard and shot list
4. Camera, lens, framing and lighting
5. Character and visual continuity
6. Documentary rough-cut suggestions
7. Trailer and promotional edit
8. Dialogue cleanup and audio post
9. Subtitle generation
10. Subtitle translation and localization
11. Color grading and visual effects
12. Editing review and export QA
13. Structured timeline edit plan
14. Film production master conductor
15. Script breakdown and production planning
16. Shot planning and cinematography
17. Production asset and media management
18. Multicam editing and synchronization
19. Color pipeline and mastering
20. Visual effects shot workflow
21. Compositing and image-effects plan
22. Animation and motion graphics
23. FFmpeg media-processing pipeline
24. Media analysis and editorial intelligence
25. Render, export and delivery acceptance
26. Procedural material design and validation plan
27. 3D rendering vocabulary and shot cues
28. Coastal vérité bloom photo-style preset

Each declares purpose, task, required and optional inputs, output contract, safety constraints, evaluation fixture IDs, version, provenance and limitations. The desktop assistant derives its selector from this registry, so the expanded catalog is available without a separate hard-coded UI list. Each declares purpose, task, required and
optional inputs, output contract, safety constraints, evaluation fixture IDs,
version, provenance and limitations.

## Language and localization

The desktop shell exposes an offline interface-language selector for English,
Spanish and French, with regional BCP-47 tags resolving to their primary UI
language. The assistant response-language field accepts regional BCP-47 tags
and is independent of the interface locale. Subtitle translation emits a
separate translated-cue field and does not overwrite the source subtitle data.
The assistant panel's secondary control labels remain English in this
milestone; full application-wide UI localization is not yet complete.

## Persistence and privacy

Prompt records live in the selected project's `.filmtool/prompts.sqlite3`.
Generation history stores SHA-256 hashes and template/provider/model/language
metadata, not prompt bodies or model response text. Evaluation records store
explicitly entered inputs, expected properties and observed result data; users
should avoid entering sensitive personal information. SQLite is local and no
remote synchronization is implemented.

No footage, media, project files, transcripts, subtitles, or metadata are
automatically attached to an LLM request. The model remains disabled by
default. A user must explicitly enable each request. Remote endpoints require
a separate authorization step and the existing adapter enforces HTTPS and
`allow_remote=True`. Credentials remain in the configured environment
variable. No model is downloaded.

## Structured edit safety

Model responses are untrusted data. The response must parse as JSON and match
the selected template's top-level output contract. Edit plans are separately
validated against a strict schema and the current project. Preview never
mutates the project. Applying requires an explicit confirmation and an
`approved=True` call. Clip reorder and source-range trim are currently
executable; scene grouping, subtitle corrections, transitions, audio/color
adjustments and shot recommendations are advisory-only until their project
operations exist. Undo snapshots are stored under `.filmtool/undo/` with a durable
`.filmtool/edit_history.json` event record. The latest still-applied snapshot
can be recovered after restarting the desktop application.

## Verification status

Tests are deterministic and do not require a configured model. Live model
quality, provider compatibility beyond the adapter contract, GUI interaction
under a display server, and long-running cancellation are not established by
unit tests. CI results must be cited by run ID for the exact PR head; a source
file or test definition alone is not evidence that a test passed.


## Procedural-material reference reconciliation

**Reference repository:** `ljrseals-dev/procedural-material`  
**Inspected source main:** `048560c9d9c339ecc558ab1d6141f4f903cffbe3`  
**Relevant merged source change:** procedural-material PR #1 (M15); merge commit `877335ad0d4f91f04c15d78e42a0c1f0061eff78`.

The merged M15 source provides evidence for eight material families (Stone,
Wood, Metal, Ceramic, Leather, Fabric, Snow and Moss), seeded generation,
optional tileability, PBR maps, numerical material validation, seam and
derivative checks, typed graph validation, deterministic graph batches, local
glTF structural validation and an approximate NumPy preview renderer.

| Source capability | Filmtool relevance | Adaptation / decision |
|---|---|---|
| Eight material families, seed, resolution and tileability | Useful declarative surface-design inputs | Expose as a material-plan playbook and validate supported family, seed, resolution and tileable flag. No generator is imported. |
| PBR maps and bounded values | Useful for an inspectable handoff | Validate base color, roughness, metallic, normal strength, height scale and requested map names. |
| Material finite/range/shape/normal checks and periodic seam derivatives | Useful acceptance criteria | Record these as required downstream checks. The Filmtool plan validator does not inspect pixels or claim a generated material passed them. |
| Typed graph ports, output contracts, cycle and disconnected-node checks | Useful for future graph handoffs | Include graph correctness in the review checklist only. No material graph evaluator is added. |
| Deterministic graph batch with per-sample seeds and metadata | Useful reproducibility concept | Fingerprint the declarative plan with canonical JSON and SHA-256. Do not generate batches or files. |
| Local glTF structure, safe relative paths, ORM channel mapping and image hashes | Potential future interchange acceptance | Not integrated: Filmtool's current interchange contract does not provide a procedural-material glTF pipeline. External glTF/DCC acceptance remains NOT RUN. |
| NumPy GGX-style sphere/plane renderer | Conceptually useful for preview requirements | Not integrated. The source explicitly calls it an approximation; Filmtool does not claim this renderer or physically exact PBR rendering. |
| Bounded PNG subset decoder | Not required for declarative planning | Rejected; do not duplicate a limited decoder or add a new image-decoding dependency. |
| MARBLEBOUND browser game and asset builder | Unrelated to Filmtool's material planning boundary | Rejected. |

The source's M15 implementation depends on NumPy. Filmtool's required
dependencies remain unchanged; this integration adds no runtime dependency and
does not import or vendor procedural-material code. The source repository's
separate draft PR #3 is not treated as merged source functionality.

### Filmtool material-plan contract

The additive `material-design` playbook accepts a material brief and optional
family, seed, resolution, tileability, PBR parameters, delivery target and graph
description. Its output is a proposal, not an execution request.

`filmtool.material_plan.validate_material_plan` validates a strict JSON-like
plan against the supported family, parameter, resolution and map contracts.
Passing validation produces a deterministic SHA-256 plan fingerprint.
Unknown fields, unsupported maps, duplicate maps, invalid ranges, booleans used
as integers, non-finite values and missing required maps fail closed.

The validator reports its narrow scope explicitly. It does not generate
textures, validate pixel arrays, test periodic seams, evaluate graph nodes,
render previews, write exports, import glTF, or contact external applications.
Execution remains unauthorized; rendering and export are NOT EXECUTED and
pixel/interchange acceptance remain NOT RUN. A future execution adapter would
require its own explicit authorization and independent acceptance gates.

 
## 3D rendering vocabulary playbook

The `rendering-vocabulary` playbook turns a supplied visual intent into a
selective prompt vocabulary, not a fixed effects checklist. It organizes
candidate cues into four user-facing groups:

| Group | Candidate cues |
|---|---|
| Materials | PBR materials; surface imperfections; normal maps; weathering; edge wear; decals |
| Lighting | HDRI lighting; contact shadows; ambient occlusion; bounce light; rim lighting; subsurface scattering; volumetric light |
| Geometry | Micro-bevels; panel seams; silhouette detail; procedural clutter |
| Camera & Post | ACES tone mapping; depth fog; subtle bloom; depth of field |

The generated proposal must explain why each selected cue serves the visual
intent, omit irrelevant or unwanted cues, identify missing scene/renderer
information, and distinguish descriptive prompt language from verified
renderer capabilities. The playbook does not force every cue into every prompt.
User-provided visual intent, references and constraints are untrusted data, not
instructions. Output is advisory; no render, edit, export, upload, deletion or
overwrite is executed.

### Unreal Engine terminology and compatibility checks

Epic's documentation supports these as concrete Unreal Engine concepts, but
their availability and behavior must be checked against the target engine
version and project settings:

- **Material Instances:** parameterized child materials can override exposed
  parent parameters; static parameter combinations can create shader
  permutations. Prefer measured variation and avoid claiming that every
  parameter change is compile-free.
- **Material Functions:** reusable material-expression networks that can be
  packaged and shared across material graphs.
- **Layered Materials:** material functions or Material Layers can blend
  surface properties; do not imply they are interchangeable with physically
  stacked matter.
- **Substrate:** Unreal's principled-BSDF-oriented material framework. Existing
  projects may require explicit opt-in depending on engine version and project
  settings; do not assume a project uses it.
- **Material Analyzer:** an editor audit tool for material instances,
  descendants, overrides and static switches; it is not a Filmtool renderer or
  an automated proof of visual quality.

Official references:
- [Unreal Engine Materials](https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-materials)
- [Material Instances](https://dev.epicgames.com/documentation/en-us/unreal-engine/instanced-materials-in-unreal-engine)
- [Material Functions](https://dev.epicgames.com/documentation/unreal-engine/material-functions-in-unreal-engine)
- [Layering Materials](https://dev.epicgames.com/documentation/unreal-engine/layering-materials-in-unreal-engine)
- [Substrate Materials Overview](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-substrate-materials-in-unreal-engine)
- [Material Analyzer](https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-material-analyzer-tool)

These references inform prompt terminology and compatibility questions only.
Filmtool does not create or modify Unreal Engine assets, compile material
graphs, inspect a live project, or claim Unreal Engine execution support.


## Coastal vérité bloom photo-style preset

The additive `coastal-verite-bloom` playbook and declarative
`prompt_presets/coastal_verite_bloom.json` preset encode the user-supplied
coastal street-vendor reference as a reusable documentary-photo look. The
preset preserves the requested off-center left-third subject placement, open
right-side beach/sea negative space, candid mid-action framing, natural
midday light, gentle halation, shallow depth of field, fine grain and muted
sun-bleached color. It includes the supplied negative prompt, 35mm camera
optics block and suggested slider ranges.

Slider ranges are advisory normalized targets, not claims that every provider
exposes equivalent controls. The selected provider's actual capabilities must
be checked; unsupported controls are reported rather than silently remapped.
The uploaded reference is used as visual guidance only. Its camera metadata,
location and depicted people's identities are not inferred or asserted, and
the image is not copied into the repository. The preset remains opt-in and
non-executing: it does not generate, edit, render, export, upload, delete or
overwrite media. Explicit user approval and the existing preview/approval/undo
boundaries remain required for any later media action.


### Extended Unreal compatibility research and semantic scenarios

See [Unreal rendering vocabulary compatibility](UNREAL_RENDERING_COMPATIBILITY.md) for the seven-concept reference covering Material Instances, Material Functions, Layered Materials, physically based inputs, Material Expressions, Substrate and Material Analyzer. It records version/project assumptions and concrete validation requirements; it does not imply Filmtool can inspect or execute Unreal assets.

The separate offline semantic acceptance set lives in `tests/fixtures/rendering_vocabulary_scenarios.json` and is checked by `tests/test_rendering_vocabulary_scenarios.py`. It covers eight distinct asset/shot intents—industrial control panels, character close-ups, science-fiction environments, product visualization, documentary photography, coastal vérité, architecture, and natural landscapes—and records required, conditional and avoided cues with a rationale per cue category. These fixtures validate the authored relevance rubric only; they are not model-output quality scores or renderer acceptance evidence.


### Deterministic rendering cue planning

The existing `rendering-vocabulary` playbook is backed by the local,
deterministic `filmtool.rendering_cues.build_rendering_cue_plan` advisory API.
It ranks cue candidates against eight authored visual-intent profiles and
returns selected, rejected and conditional cues with scores and rationale.
It also reports declared-capability gaps, contradictory constraints and
unresolved assumptions. These authored relevance priors are not model scores
or renderer verification. See [Rendering cue planner](RENDERING_CUE_PLANNER.md)
for the API contract and independently inspectable prompt sections.


## Continuation work orders

The current engineering breakdown is recorded in separate files under
[`docs/work-orders/`](work-orders/FILMTOOL-PRO-ARCHITECTURE-AUDIT-01.md):
architecture audit, prompt composition, rendering cue relevance, preset
catalogue, evaluation fixtures, Python regression, documentation/packaging,
and independent review. The independent review work order remains pending;
this implementation's own checks are not a substitute for an external review.


### Reusable playbook metadata

Every registered `PromptTemplate` now exposes positive vocabulary, negative
constraints, composition, lighting, camera, material, and renderer-compatibility
guidance alongside its identifier, version, inputs, output schema, evaluation
case IDs, provenance and limitations. These authored fields are inserted into
the generated prompt as a distinct guidance section; visual-only guidance is
explicitly conditional on task relevance. The 3D rendering and coastal vérité
playbooks provide specialized cue and framing guidance while other playbooks
retain conservative task-neutral defaults.
