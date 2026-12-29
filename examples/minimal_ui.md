# Data contracts for a UI

A UI is a client of the core. It keeps no editorial state of its own.

## Project on disk

- `timeline.otio`: the only source of editorial truth.
- `project.json`: `name`, `fps`, `width`, `height`, `metadata`, and `media`
  (id to `{id, path, kind, proxy_path, duration_seconds, metadata}`).

## Calls

| Need | Call | Returns |
|---|---|---|
| Open or create | `Project.load(dir)`, `Project.create(dir)` | `Project` |
| Summary | `project.status()` | `dict` |
| Add media | `project.add_clip(path)` | `StageResult` |
| Render | `RenderManager.render_resumable(...)` | `StageResult` |
| GPU support | `FFmpegRenderer().capabilities()` | `RenderCapabilities` |

## StageResult

`stage`, `status` (`executed_procedurally`, `executed_neurally`, `skipped`,
`failed`), `data`, `reason` (why skipped), `error` (why failed), `metadata`.
Show `skipped` as "did not run", never as success.

## Effects, audio and transitions

Stored in OTIO: `filmtool.set_effects`, `filmtool.set_chain`,
`otio.schema.Transition`. Save with `project.save()`.
