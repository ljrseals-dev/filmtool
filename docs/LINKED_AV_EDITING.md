# Linked audio/video editing

Filmtool stores explicit A/V associations in each clip's `metadata.filmtool.av_link` object. The association is persisted in the canonical OTIO project and is never inferred from filenames.

The first linked-editing increment exposes:
- explicit pairing of one video clip with one audio clip;
- persisted sync-offset metadata;
- linked movement by a common project-frame delta;
- synchronized source-relative trimming;
- unlinking without changing timeline placement;
- transactional rollback if a linked operation fails, including locked-track and collision failures.

Current constraints are deliberate: links are pairs (one video plus one audio clip), paired clips must have equal source durations when linked, and trim applies the same source-relative bounds to both. Split propagation, multi-camera groups, stream-level relinking, and UI affordances remain separate work.
