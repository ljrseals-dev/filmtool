# Video ingestion, frame order and provenance

Filmtool's video pipeline extends the existing \`filmtool.media\` registry. It
does not move or rewrite source media.

## Inspect a source

    from filmtool.video import inspect_video, list_video_frames

    info = inspect_video("camera-recording.mp4")
    print(info["source_sha256"])
    print(info["video_streams"])

    frames = list_video_frames("camera-recording.mp4", stream_index=0)
    for frame in frames[:10]:
        print(frame.frame_index, frame.pts, frame.time_base, frame.timestamp_seconds)

Frame timestamps retain the stream's rational time base and presentation
timestamp (best-effort timestamp preferred, packet PTS as fallback). Do not
reconstruct variable-frame-rate timing from nominal FPS. Frame indices refer
to ffprobe's decoded-frame listing for the selected video stream.

## Extract into a project

    from filmtool.project import Project
    from filmtool.media import ingest_media
    from filmtool.video import extract_video_frame

    project = Project.load("my-filmtool-project")
    media_id = ingest_media(project, ["camera-recording.mp4"])[0].data
    result = extract_video_frame(project, media_id, 125, "exports/frame-00125.png")

Extraction selects the decoded frame index instead of using an approximate
seek time, so VFR recordings retain their original frame ordering. FFmpeg and
FFprobe must be installed. The output is a derived artifact; source footage is
read-only.

## Provenance ledger

Events are appended to \`.filmtool/provenance.jsonl\`. Each canonical JSON event
contains an event ID, sequence, UTC recording time, artifact identity, optional
source/output SHA-256 values, details, previous-event hash and event hash.

    from filmtool.provenance import verify_ledger
    print(verify_ledger("my-filmtool-project"))

A valid hash chain detects accidental or unsophisticated modification. It is
not a digital signature, trusted timestamp, proof of authorship, or proof that
the recorded event is truthful. A malformed or modified ledger returns
\`INSUFFICIENT_EVIDENCE\`; new events are not appended to an invalid chain.

## Current scope and limitations

- RGB video inspection and frame extraction are implemented as optional APIs.
- No RGB-D/Kinect capture, pose inference, skeletal retargeting, 3D rendering,
  surveillance classification, or ThinkWorks job transport is claimed here.
- Frame extraction is an offline FFmpeg operation, not a live capture service.
- Multi-writer ledger locking and signed manifests are not yet implemented.
- Hardware paths must be validated separately before claiming GPU/Kinect support.


## Command-line usage

    filmtool video inspect camera-recording.mp4
    filmtool video frames camera-recording.mp4 --stream-index 0
    filmtool video ingest my-filmtool-project camera-recording.mp4
    filmtool video extract-frame my-filmtool-project camera-recording 125 --out exports/frame-00125.png
    filmtool provenance verify my-filmtool-project

The ingest command uses the existing media registry and checksum-based
duplicate detection. The extraction command expects the registered media ID
shown by ingest.


The ledger is append-only by Filmtool's write behavior, not immutable storage. Without an external signed checkpoint or trusted remote anchor, deletion or truncation of the final ledger records may not be detectable. Use signed/off-host checkpoints when chain-of-custody requirements demand resistance to privileged tampering.
