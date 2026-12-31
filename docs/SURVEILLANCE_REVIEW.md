# Privacy-conscious surveillance review

Filmtool's optional surveillance helper is a local motion-region detector and
human-review event recorder. It does not identify people, recognize faces,
classify intent, track identities across cameras, or make accusations.

## Motion detection

The MotionDetector accepts grayscale or BGR/BGRA uint8 frames from an
authorized recording source. It uses a running background model, thresholded
frame differences, morphological cleanup and connected-component regions.
The detector emits unclassified motion events with source frame index, PTS,
time base, bounding box, changed-pixel area and frame checksum.

    from filmtool.surveillance import MotionDetector

    detector = MotionDetector(threshold=24, min_area=500)
    events = detector.update(
        gray_frame,
        frame_index=100,
        pts=300300,
        time_base="1/30000",
        project_root="my-filmtool-project",
        camera_label="camera-01",
    )

Frames must be delivered in strictly increasing presentation-time order.
A new detector is required if frame dimensions change. Install NumPy and
OpenCV via Filmtool's optional pose extras.

## Human review

    from filmtool.surveillance import review_motion_event

    review_motion_event(
        "my-filmtool-project",
        events[0],
        decision="needs_context",
        reviewer_note="Review adjacent frames before drawing a conclusion.",
    )

Allowed decisions are confirm_motion, dismiss_motion and needs_context.
Each decision is appended to the project provenance ledger. The automated
detector itself only reports unclassified motion regions; a person must review
them.

## Boundaries

- Use only recordings you are authorized to review.
- No live camera activation is performed.
- No face recognition, biometric inference, person identification or
  cross-camera identity tracking is implemented.
- Motion is not evidence of wrongdoing or intent.
- The current helper processes caller-supplied frames; it does not yet decode
  complete video files or provide a desktop review UI.
- No cloud transfer or telemetry is performed by this module.
