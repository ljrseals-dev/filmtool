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

The catalogue contains 25 independently authored, versioned filmmaking playbooks:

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
