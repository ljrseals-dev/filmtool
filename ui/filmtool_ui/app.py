"""Tkinter window over filmtool's public API. No editorial state lives here."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from filmtool import FFmpegRenderer, Project, RenderManager
from .assistant import open_assistant


def describe(result) -> str:
    detail = result.error or result.reason or str(result.data or "")
    return f"{result.stage}: {result.status.value} {detail}"


def render(project: Project, out: Path):
    manager = RenderManager(FFmpegRenderer(), project.root / ".filmtool" / "cache")
    return manager.render_resumable(
        project.timeline, out, project.fps, project.width, project.height,
        project_dir=project.root)


class App:
    def __init__(self, root: tk.Tk):
        self.root, self.project = root, None
        self.results: queue.Queue = queue.Queue()
        self.assistant_window = None
        self.assistant_output = None
        self.undo_token = None
        root.title("filmtool")
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        self.buttons = []
        for text, command in (("Open or create project", self.open),
                              ("Add media", self.add), ("Render", self.render),
                              ("AI Prompt Assistant", self.open_assistant)):
            button = ttk.Button(bar, text=text, command=command)
            button.pack(side="left", padx=4)
            self.buttons.append(button)
        self.log = tk.Text(root, width=80, height=20, state="disabled")
        self.log.pack(fill="both", expand=True, padx=8, pady=8)

    def say(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def open(self) -> None:
        folder = filedialog.askdirectory()
        if not folder:
            return
        try:
            exists = (Path(folder) / "project.json").exists()
            self.project = (Project.load if exists else Project.create)(Path(folder))
            self.say(str(self.project.status()))
        except Exception as e:
            self.say(f"open failed: {e}")

    def add(self) -> None:
        if not self.project:
            return self.say("Open a project first.")
        for name in filedialog.askopenfilenames():
            self.say(describe(self.project.add_clip(name)))

    def render(self) -> None:
        if not self.project:
            return self.say("Open a project first.")
        out = filedialog.asksaveasfilename(defaultextension=".mp4")
        if not out:
            return
        for button in self.buttons:
            button.state(["disabled"])
        self.say("Rendering...")

        def work(project=self.project):
            try:
                self.results.put(describe(render(project, Path(out))))
            except Exception as e:
                self.results.put(f"render failed: {e}")

        threading.Thread(target=work, daemon=True).start()
        self.root.after(200, self.poll)

    def open_assistant(self) -> None:
        open_assistant(self)

    def poll(self) -> None:
        if self.results.empty():
            self.root.after(200, self.poll)
            return
        item = self.results.get()
        if isinstance(item, tuple) and item[0] == "assistant":
            if self.assistant_output is not None:
                self.assistant_output.configure(state="normal")
                self.assistant_output.delete("1.0", "end")
                self.assistant_output.insert("end", item[1])
                self.assistant_output.configure(state="disabled")
            if len(item) > 2 and item[2] is not None and getattr(self, "assistant_plan_box", None) is not None:
                self.assistant_plan_box.delete("1.0", "end")
                self.assistant_plan_box.insert("end", item[2])
            if len(item) > 3 and getattr(self, "assistant_status_var", None) is not None:
                self.assistant_status_var.set(item[3])
        else:
            self.say(str(item))
        for button in self.buttons:
            button.state(["!disabled"])


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
