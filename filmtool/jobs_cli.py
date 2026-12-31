"""Command-line entry points for the local media job service and workers."""
from __future__ import annotations

import argparse
import logging
import os
import socket

from .job_worker import JobWorker, build_default_handlers
from .jobs import JobQueue
from .jobs_http import serve


def server_main() -> None:
    parser = argparse.ArgumentParser(description="Run the authenticated Filmtool media job API")
    parser.add_argument("--database", default=os.environ.get("FILMTOOL_JOBS_DB", "filmtool-jobs.sqlite3"))
    parser.add_argument("--host", default=os.environ.get("FILMTOOL_JOBS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FILMTOOL_JOBS_PORT", "8765")))
    args = parser.parse_args()
    token = os.environ.get("FILMTOOL_JOBS_TOKEN", "")
    if len(token) < 24:
        parser.error("FILMTOOL_JOBS_TOKEN must be set to at least 24 characters")
    serve(args.database, token, host=args.host, port=args.port)


def worker_main() -> None:
    parser = argparse.ArgumentParser(description="Run an offline Filmtool media worker")
    parser.add_argument("--database", default=os.environ.get("FILMTOOL_JOBS_DB", "filmtool-jobs.sqlite3"))
    parser.add_argument("--worker-id", default=f"{socket.gethostname()}-{os.getpid()}")
    parser.add_argument("--input-root", action="append", default=[])
    parser.add_argument("--output-root", default="filmtool-job-outputs")
    parser.add_argument("--poll-seconds", type=float, default=0.5)
    args = parser.parse_args()
    if not args.input_root:
        parser.error("at least one --input-root is required")
    logging.basicConfig(level=logging.INFO)
    queue = JobQueue(args.database)
    worker = JobWorker(queue, args.worker_id, build_default_handlers(
        allowed_input_roots=args.input_root, output_root=args.output_root,
    ))
    worker.serve(poll_seconds=args.poll_seconds)
