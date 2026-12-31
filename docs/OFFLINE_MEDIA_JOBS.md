# Offline media job service

Filmtool's media queue is a separate, local-first service for long-running
offline work. It is not part of a preview/render UI thread and is not coupled
to ThinkWorks' latency-sensitive voice/TDM scheduler.

## Install and start

    pip install -e '.[dev,pose,sprite]'
    export FILMTOOL_JOBS_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
    filmtool-jobs-server --database ./state/media-jobs.sqlite3 --host 127.0.0.1 --port 8765

In a second process, start one or more workers. Input roots are explicit
allowlists; output artifacts are written under the configured output root.

    filmtool-jobs-worker --database ./state/media-jobs.sqlite3 \
      --input-root ./media --output-root ./exports

The queue uses SQLite WAL, transactional claims, idempotency keys, attempt
limits, worker leases, cancellation requests, and a durable event history.
A worker must use a registered handler; clients cannot submit shell commands,
Python expressions, module names, or executable paths.

## API

All routes except `GET /healthz` require `Authorization: Bearer $FILMTOOL_JOBS_TOKEN`.

- `POST /v1/jobs` — submit a job; JSON fields: `job_type`, `payload`,
  optional `idempotency_key`, optional `max_attempts`.
- `GET /v1/jobs/{id}` — inspect job state and result.
- `GET /v1/jobs/{id}/events` — read durable lifecycle events.
- `POST /v1/jobs/{id}/cancel` — cancel queued work or request cooperative
  cancellation of a running handler.

The API binds to loopback by default. Remote binding requires
`FILMTOOL_JOBS_ALLOW_REMOTE=1` and must be placed behind a trusted TLS
terminator/firewall. Do not expose the plain HTTP listener directly to the
internet. Use a high-entropy token and protect the SQLite file and media roots
with operating-system permissions.

## Built-in worker handlers

- `video.inspect`: ffprobe stream/container inspection.
- `video.list_frames`: presentation-order frame enumeration with source PTS
  and rational time base.
- `pose.render_sprite_sheet`: render a JSON array of validated pose frames
  into a PNG atlas plus timestamped manifest.

Input paths must resolve inside a worker's configured `--input-root`. Sprite
output names are simple filenames under `--output-root`. This service does not
accept remote URLs or fetch media from the network.

## Operational semantics and limits

- Delivery is at-least-once: a worker can lose its lease after performing work.
  Handlers should therefore be idempotent and write outputs atomically.
- SQLite serializes claims across worker processes; it is intended for one
  machine or a local shared filesystem, not a multi-host network filesystem.
- Cancellation is cooperative. Long-running handlers must periodically check
  the cancellation callback to stop promptly.
- Worker leases recover abandoned work. Retries stop at `max_attempts`.
- The service stores job payloads/results as JSON and caps each at 1 MiB.
  Large media stays in files, not the queue database.
- This API has bearer authentication but no built-in TLS, multi-tenant policy,
  remote object storage, or distributed scheduler. Keep it on loopback or
  behind a trusted TLS proxy.
