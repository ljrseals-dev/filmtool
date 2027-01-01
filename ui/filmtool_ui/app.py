"""Tkinter window over filmtool's public API. No editorial state lives here."""
from __future__ import annotations

import queue
import threading
from copy import copy, deepcopy
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from filmtool import FFmpegRenderer, Project, RenderManager
from .assistant import open_assistant
from .discovery import TemplateDiscoveryWindow
from .workspaces import ProductionWorkspace
from filmtool.localization import ui_text


FILMTOOL_COLORS = {
    "background": "#0b1220",
    "surface": "#111c2e",
    "panel": "#162338",
    "panel_active": "#20344f",
    "accent": "#3b82f6",
    "accent_bright": "#60a5fa",
    "text": "#f1f5f9",
    "muted": "#a7b7cc",
    "border": "#33465f",
    "selection": "#1d4ed8",
}


def apply_filmtool_theme(root: tk.Tk) -> ttk.Style:
    """Apply the shared dark editing palette to the existing Tk desktop shell."""
    colors = FILMTOOL_COLORS
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    root.configure(background=colors["background"])
    root.option_add("*Text.background", colors["background"])
    root.option_add("*Text.foreground", colors["text"])
    root.option_add("*Text.insertBackground", colors["text"])
    root.option_add("*Text.selectBackground", colors["selection"])
    root.option_add("*Text.selectForeground", "#ffffff")
    root.option_add("*Canvas.background", colors["background"])

    style.configure(".", background=colors["surface"], foreground=colors["text"])
    style.configure("TFrame", background=colors["surface"])
    style.configure("Filmtool.Header.TFrame", background=colors["background"])
    style.configure("Filmtool.Toolbar.TFrame", background=colors["surface"])
    style.configure("TLabel", background=colors["surface"], foreground=colors["text"])
    style.configure(
        "Filmtool.Wordmark.TLabel", background=colors["background"],
        foreground="#ffffff", font=("TkDefaultFont", 17, "bold"),
    )
    style.configure(
        "Filmtool.Tagline.TLabel", background=colors["background"],
        foreground=colors["accent_bright"], font=("TkDefaultFont", 8, "bold"),
    )
    style.configure(
        "TButton", background=colors["panel"], foreground=colors["text"],
        bordercolor=colors["border"], lightcolor=colors["panel"],
        darkcolor=colors["background"], focuscolor=colors["accent"],
        padding=(10, 6), relief="flat",
    )
    style.map(
        "TButton",
        background=[
            ("disabled", colors["surface"]),
            ("pressed", colors["selection"]),
            ("active", colors["panel_active"]),
        ],
        foreground=[("disabled", colors["muted"]), ("active", "#ffffff")],
    )
    style.configure("TNotebook", background=colors["background"], borderwidth=0)
    style.configure(
        "TNotebook.Tab", background=colors["panel"], foreground=colors["muted"],
        padding=(12, 8), bordercolor=colors["border"],
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", colors["selection"]), ("active", colors["panel_active"])],
        foreground=[("selected", "#ffffff"), ("active", "#ffffff")],
    )
    style.configure(
        "Treeview", background=colors["background"], fieldbackground=colors["background"],
        foreground=colors["text"], rowheight=26, bordercolor=colors["border"],
    )
    style.configure(
        "Treeview.Heading", background=colors["panel"], foreground=colors["text"],
        relief="flat", padding=(8, 6),
    )
    style.map(
        "Treeview",
        background=[("selected", colors["selection"])],
        foreground=[("selected", "#ffffff")],
    )
    style.configure(
        "TEntry", fieldbackground=colors["background"], foreground=colors["text"],
        bordercolor=colors["border"], insertcolor=colors["text"],
    )
    style.configure(
        "TCombobox", fieldbackground=colors["background"], foreground=colors["text"],
        bordercolor=colors["border"], arrowcolor=colors["accent_bright"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", colors["background"])],
        foreground=[("readonly", colors["text"])],
    )
    style.configure("TScale", background=colors["surface"], troughcolor=colors["background"])
    style.configure("TScrollbar", background=colors["panel"], troughcolor=colors["background"])
    style.configure("TLabelframe", background=colors["surface"], bordercolor=colors["border"])
    style.configure("TLabelframe.Label", background=colors["surface"], foreground=colors["accent_bright"])
    return style


class FilmtoolBrandHeader(ttk.Frame):
    """Compact in-app wordmark and film-reel mark; no external asset required."""

    def __init__(self, master):
        super().__init__(master, style="Filmtool.Header.TFrame", padding=(18, 12))
        colors = FILMTOOL_COLORS
        self.logo = tk.Canvas(
            self, width=46, height=46, background=colors["background"],
            highlightthickness=0, borderwidth=0,
        )
        self.logo.pack(side="left", padx=(0, 12))
        self.logo.create_oval(3, 3, 43, 43, outline=colors["accent_bright"], width=2)
        self.logo.create_oval(10, 10, 36, 36, outline=colors["accent"], width=2)
        for x, y in ((16, 16), (30, 16), (16, 30), (30, 30)):
            self.logo.create_oval(
                x - 2, y - 2, x + 2, y + 2,
                fill=colors["accent_bright"], outline="",
            )
        self.logo.create_oval(20, 20, 26, 26, fill="#ffffff", outline="")
        copy = ttk.Frame(self, style="Filmtool.Header.TFrame")
        copy.pack(side="left", fill="y")
        self.wordmark = ttk.Label(copy, text="FILMTOOL", style="Filmtool.Wordmark.TLabel")
        self.wordmark.pack(anchor="w")
        self.tagline = ttk.Label(
            copy, text="LOCAL-FIRST FILMMAKING STUDIO",
            style="Filmtool.Tagline.TLabel",
        )
        self.tagline.pack(anchor="w", pady=(1, 0))


def describe(result) -> str:
    detail = result.error or result.reason or str(result.data or "")
    return f"{result.stage}: {result.status.value} {detail}"


def render(project: Project, out: Path, timeline=None, allow_overwrite: bool = False):
    manager = RenderManager(FFmpegRenderer(), project.root / ".filmtool" / "cache")
    timeline_snapshot = timeline if timeline is not None else project.timeline
    return manager.render_resumable(
        timeline_snapshot, out, project.fps, project.width, project.height,
        project_dir=project.root, allow_overwrite=allow_overwrite)


class App:
    def __init__(self, root: tk.Tk):
        self.root, self.project = root, None
        self.results: queue.Queue = queue.Queue()
        self.assistant_window = None
        self.discovery_window = None
        self.assistant_output = None
        self.undo_token = None
        self.root = root
        self.interface_language = tk.StringVar(value="en")
        self.style = apply_filmtool_theme(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title(ui_text("app_title", self.interface_language.get()))
        root.geometry("1280x860")

        self.brand_header = FilmtoolBrandHeader(root)
        self.brand_header.pack(fill="x")
        self.brand_wordmark = self.brand_header.wordmark
        bar = ttk.Frame(root, padding=8, style="Filmtool.Toolbar.TFrame")
        bar.pack(fill="x")
        self.buttons = []
        self.button_keys = []
        for key, command in (("open_project", self.open),
                             ("add_media", self.add), ("render", self.render),
                             ("assistant", self.open_assistant)):
            button = ttk.Button(bar, text=ui_text(key, self.interface_language.get()), command=command)
            button.pack(side="left", padx=4)
            self.buttons.append(button)
            self.button_keys.append(key)
        ttk.Button(bar, text="Template Discovery", command=self.open_discovery).pack(side="left", padx=4)
        self.language_label = ttk.Label(bar, text=ui_text("interface_language", self.interface_language.get()))
        self.language_label.pack(side="right", padx=(8, 2))
        self.language_picker = ttk.Combobox(
            bar, textvariable=self.interface_language, values=("en", "es", "fr"),
            state="readonly", width=6,
        )
        self.language_picker.pack(side="right", padx=4)
        self.language_picker.bind("<<ComboboxSelected>>", self.apply_interface_language)
        self.workspace = ProductionWorkspace(root, on_log=self.say)
        self.workspace.pack(fill="both", expand=True, padx=8, pady=(2, 4))
        self.log = tk.Text(
            root, width=80, height=5, state="disabled",
            background=FILMTOOL_COLORS["background"],
            foreground=FILMTOOL_COLORS["text"],
            insertbackground=FILMTOOL_COLORS["text"],
            selectbackground=FILMTOOL_COLORS["selection"],
            relief="flat", highlightthickness=1,
            highlightbackground=FILMTOOL_COLORS["border"],
        )
        self.log.pack(fill="x", padx=8, pady=(0, 8))

    def apply_interface_language(self, _event=None) -> None:
        language = self.interface_language.get()
        self.root.title(ui_text("app_title", language))
        self.language_label.configure(text=ui_text("interface_language", language))
        for button, key in zip(self.buttons, self.button_keys):
            button.configure(text=ui_text(key, language))

    def close(self) -> None:
        if hasattr(self, "workspace"):
            self.workspace.stop_playback()
        self.root.destroy()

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
            self.workspace.set_project(self.project)
            self.say(str(self.project.status()))
        except Exception as e:
            self.say(f"{ui_text('open_failed', self.interface_language.get())}: {e}")

    def add(self) -> None:
        if not self.project:
            return self.say(ui_text("open_project_first", self.interface_language.get()))
        paths = filedialog.askopenfilenames()
        if paths:
            self.workspace.import_media(paths)

    def open_discovery(self) -> None:
        if self.discovery_window is not None and self.discovery_window.winfo_exists():
            self.discovery_window.lift()
            return
        self.discovery_window = TemplateDiscoveryWindow(self.root)

    def render(self) -> None:
        if not self.project:
            return self.say("Open a project first.")
        out = filedialog.asksaveasfilename(defaultextension=".mp4")
        if not out:
            return
        output_path = Path(out)
        overwrite_approved = False
        if output_path.exists():
            if not messagebox.askyesno(
                "Overwrite export", f"The file already exists. Replace {output_path}?"
            ):
                return
            overwrite_approved = True
        timeline_snapshot = deepcopy(getattr(self.project, "timeline", None))
        render_project = copy(self.project)
        if timeline_snapshot is not None:
            render_project.timeline = timeline_snapshot
        for button in self.buttons:
            button.state(["disabled"])
        render_failed = ui_text("render_failed", self.interface_language.get())
        self.say(ui_text("rendering", self.interface_language.get()))

        def work(project=render_project, failure_label=render_failed,
                 overwrite=overwrite_approved):
            try:
                self.results.put(describe(render(
                    project, output_path, allow_overwrite=overwrite
                )))
            except Exception as e:
                self.results.put(f"{failure_label}: {e}")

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
