"""Small authenticated stdlib HTTP surface for the offline media queue.

Bind to loopback by default and place behind a TLS-terminating trusted proxy
when remote ThinkWorks control-plane access is required.
"""
from __future__ import annotations

import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from .jobs import JobQueue

_MAX_BODY = 1_048_576
_JOB_ID = re.compile(r"^[0-9a-f-]{36}$")


def make_handler(queue: JobQueue, token: str):
    if not isinstance(token, str) or len(token) < 24:
        raise ValueError("media job API token must contain at least 24 characters")

    class Handler(BaseHTTPRequestHandler):
        server_version = "FilmtoolJobs/1"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Avoid logging request bodies, authorization headers, or media paths.
            super().log_message(fmt, *args)

        def _send(self, status: int, value: Any) -> None:
            body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            supplied = self.headers.get("Authorization", "")
            prefix = "Bearer "
            candidate = supplied[len(prefix):] if supplied.startswith(prefix) else ""
            return hmac.compare_digest(candidate.encode(), token.encode())

        def _body(self) -> dict[str, Any]:
            raw_length = self.headers.get("Content-Length", "")
            if not raw_length.isdigit() or int(raw_length) > _MAX_BODY:
                raise ValueError("invalid or oversized Content-Length")
            raw = self.rfile.read(int(raw_length))
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def do_GET(self) -> None:
            if urlsplit(self.path).path == "/healthz":
                self._send(200, {"status": "ok", "service": "filmtool-media-jobs"})
                return
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            parts = urlsplit(self.path).path.strip("/").split("/")
            if len(parts) == 3 and parts[:2] == ["v1", "jobs"] and _JOB_ID.fullmatch(parts[2]):
                job = queue.get(parts[2])
                self._send(200 if job else 404, job or {"error": "not_found"})
                return
            if len(parts) == 4 and parts[:2] == ["v1", "jobs"] and _JOB_ID.fullmatch(parts[2]) and parts[3] == "events":
                events = queue.events(parts[2])
                self._send(200 if events is not None else 404, {"events": events} if events is not None else {"error": "not_found"})
                return
            self._send(404, {"error": "not_found"})

        def do_POST(self) -> None:
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            path = urlsplit(self.path).path
            try:
                if path == "/v1/jobs":
                    body = self._body()
                    job = queue.submit(
                        body.get("job_type"), body.get("payload", {}),
                        idempotency_key=body.get("idempotency_key"),
                        max_attempts=body.get("max_attempts", 3),
                    )
                    self._send(202, job)
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[:2] == ["v1", "jobs"] and parts[3] == "cancel" and _JOB_ID.fullmatch(parts[2]):
                    job = queue.cancel(parts[2])
                    self._send(200 if job else 404, job or {"error": "not_found"})
                    return
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": "invalid_request", "message": str(exc)[:300]})
                return
            self._send(404, {"error": "not_found"})

    return Handler


def serve(database: str, token: str, *, host: str = "127.0.0.1", port: int = 8765) -> None:
    if host not in {"127.0.0.1", "::1", "localhost"} and os.environ.get("FILMTOOL_JOBS_ALLOW_REMOTE") != "1":
        raise ValueError("remote bind requires FILMTOOL_JOBS_ALLOW_REMOTE=1 and a trusted TLS proxy")
    queue = JobQueue(database)
    server = ThreadingHTTPServer((host, port), make_handler(queue, token))
    server.daemon_threads = True
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()
