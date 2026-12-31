import json
import threading
import time

import pytest

from filmtool.jobs import JobQueue
from filmtool.job_worker import JobWorker


def test_queue_submit_idempotency_and_conflict(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    first = queue.submit("video.inspect", {"path": "/media/a.mp4"}, idempotency_key="request-1")
    second = queue.submit("video.inspect", {"path": "/media/a.mp4"}, idempotency_key="request-1")
    assert first["id"] == second["id"]
    with pytest.raises(ValueError, match="different request"):
        queue.submit("video.inspect", {"path": "/media/b.mp4"}, idempotency_key="request-1")


def test_claim_complete_and_event_history(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    job = queue.submit("video.inspect", {"path": "/media/a.mp4"})
    claimed = queue.claim("worker-a")
    assert claimed["id"] == job["id"]
    assert claimed["status"] == "running"
    assert queue.complete(job["id"], "worker-a", {"streams": 1})
    saved = queue.get(job["id"])
    assert saved["status"] == "succeeded"
    assert saved["result"] == {"streams": 1}
    assert [event["event_type"] for event in queue.events(job["id"])] == ["queued", "claimed", "succeeded"]


def test_worker_retries_then_succeeds(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    job = queue.submit("demo.work", {}, max_attempts=2)
    attempts = {"count": 0}

    def handler(payload, cancelled):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("transient")
        return {"ok": True}

    worker = JobWorker(queue, "worker-a", {"demo.work": handler})
    worker.run_once()
    assert queue.get(job["id"])["status"] == "queued"
    worker.run_once()
    assert queue.get(job["id"])["status"] == "succeeded"
    assert attempts["count"] == 2


def test_cancel_queued_job(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    job = queue.submit("demo.work", {})
    assert queue.cancel(job["id"])["status"] == "cancelled"
    assert queue.claim("worker-a") is None


def test_concurrent_claims_do_not_duplicate_job(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    queue.submit("demo.work", {})
    results = []
    barrier = threading.Barrier(3)

    def claim(worker):
        barrier.wait()
        results.append(queue.claim(worker))

    threads = [threading.Thread(target=claim, args=(f"worker-{i}",)) for i in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()
    assert sum(item is not None for item in results) == 1


def test_payload_must_be_finite_json(tmp_path):
    queue = JobQueue(tmp_path / "jobs.db")
    with pytest.raises(ValueError):
        queue.submit("demo.work", {"not_finite": float("nan")})


def test_http_requires_bearer_token_and_accepts_job(tmp_path):
    from http.client import HTTPConnection
    from threading import Thread
    from http.server import ThreadingHTTPServer
    from filmtool.jobs_http import make_handler

    queue = JobQueue(tmp_path / "jobs.db")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(queue, "x" * 32))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_port)
        connection.request("POST", "/v1/jobs", body=json.dumps({"job_type": "video.inspect", "payload": {}}),
                           headers={"Content-Type": "application/json"})
        assert connection.getresponse().status == 401
        connection.close()
        connection = HTTPConnection("127.0.0.1", server.server_port)
        connection.request("POST", "/v1/jobs", body=json.dumps({"job_type": "video.inspect", "payload": {}}),
                           headers={"Authorization": "Bearer " + "x" * 32, "Content-Type": "application/json"})
        response = connection.getresponse()
        assert response.status == 202
        assert json.loads(response.read())["status"] == "queued"
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
