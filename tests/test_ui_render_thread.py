"""Regression tests for Tkinter render-worker thread boundaries."""
import queue
import threading

from filmtool_ui import app as ui_app


class _MainThreadOnlyLanguage:
    def __init__(self):
        self.owner = threading.get_ident()

    def get(self):
        if threading.get_ident() != self.owner:
            raise RuntimeError("Tk variable read outside the UI thread")
        return "es"


class _Root:
    def after(self, _delay, _callback):
        return None


def test_render_worker_uses_localized_label_captured_on_ui_thread(monkeypatch, tmp_path):
    instance = ui_app.App.__new__(ui_app.App)
    instance.project = object()
    instance.interface_language = _MainThreadOnlyLanguage()
    instance.buttons = []
    instance.results = queue.Queue()
    instance.root = _Root()
    instance.say = lambda _line: None

    monkeypatch.setattr(ui_app.filedialog, "asksaveasfilename", lambda **_kwargs: str(tmp_path / "out.mp4"))

    def fail_render(_project, _out, **_kwargs):
        raise RuntimeError("render failed")

    monkeypatch.setattr(ui_app, "render", fail_render)
    original_thread = threading.Thread
    started = []

    def capture_thread(*args, **kwargs):
        worker = original_thread(*args, **kwargs)
        started.append(worker)
        return worker

    monkeypatch.setattr(ui_app.threading, "Thread", capture_thread)
    instance.render()
    for worker in started:
        worker.join(timeout=5)
        assert not worker.is_alive()

    result = instance.results.get_nowait()
    assert result.startswith("Error de renderizado: render failed")
