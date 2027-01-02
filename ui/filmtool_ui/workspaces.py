"""Integrated project workspaces for media, script, storyboard and subtitles."""
from __future__ import annotations

import math
import shutil
import subprocess
import threading
import tkinter as tk
import uuid
from copy import deepcopy
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from filmtool import FFmpegRenderer, RenderManager
from filmtool.audio import AudioChain
from filmtool.effects import evaluate_effects, set_effects
from filmtool.editor import timeline_inventory
from filmtool.mixing import get_chain, set_chain
from filmtool.mixer import MixerState, ChannelStrip, Send, get_mixer, set_mixer
from filmtool.timeline import timeline_duration_seconds
from filmtool.media import (
    find_missing_media, generate_thumbnail, ingest_media, list_media,
    relink_media, verify_media,
)
from filmtool.story import (
    StoryProject, add_character, add_shot, export_fountain, import_fountain, load_story, save_story,
)
from filmtool.subtitles import (
    SubtitleCue, SubtitleTrack, export_subtitle_file, import_subtitle_file,
    load_subtitle_track, retime_subtitles, save_subtitle_track,
)
from .timeline import TimelinePanel
from .reference_photos import ReferencePhotoPanel


class MediaPanel(ttk.Frame):
    def __init__(self, master, on_log=None):
        super().__init__(master, padding=8)
        self.project = None
        self.on_log = on_log or (lambda message: None)
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Import assets", command=self.choose_import).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Add selected to timeline", command=self.add_selected).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Relink missing", command=self.relink_selected).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Generate thumbnail", command=self.thumbnail_selected).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Check integrity", command=self.verify).pack(side="left", padx=2)
        self.query = tk.StringVar()
        ttk.Label(toolbar, text="Search").pack(side="left", padx=(12, 3))
        ttk.Entry(toolbar, textvariable=self.query, width=18).pack(side="left")
        self.kind_filter = tk.StringVar(value="all")
        ttk.Label(toolbar, text="Type").pack(side="left", padx=(8, 3))
        self.kind_picker = ttk.Combobox(
            toolbar, textvariable=self.kind_filter, state="readonly",
            values=("all", "video", "audio", "image", "document"), width=10,
        )
        self.kind_picker.pack(side="left")
        self.kind_picker.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="Search", command=self.refresh).pack(side="left", padx=2)
        self.view_mode = tk.StringVar(value="list")
        self.view_button = ttk.Button(toolbar, text="Grid view", command=self.toggle_view)
        self.view_button.pack(side="left", padx=(8, 2))
        split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True, pady=(8, 4))
        listing = ttk.Frame(split, padding=(0, 0, 6, 0))
        inspector = ttk.Frame(split, padding=(6, 0, 0, 0))
        split.add(listing, weight=4)
        split.add(inspector, weight=2)
        columns = ("kind", "path", "size", "status")
        self.tree = ttk.Treeview(listing, columns=columns, show="headings", height=12)
        for key, label, width in (
            ("kind", "Type", 75), ("path", "Asset / source path", 420),
            ("size", "Size", 90), ("status", "Availability", 120),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, stretch=(key == "path"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.show_selected)
        self.grid_canvas = tk.Canvas(listing, highlightthickness=0)
        self.grid_scroll = ttk.Scrollbar(listing, orient="vertical", command=self.grid_canvas.yview)
        self.grid_canvas.configure(yscrollcommand=self.grid_scroll.set)
        self.grid_inner = ttk.Frame(self.grid_canvas)
        self.grid_window = self.grid_canvas.create_window(
            (0, 0), window=self.grid_inner, anchor="nw"
        )
        self.grid_inner.bind(
            "<Configure>",
            lambda _event: self.grid_canvas.configure(
                scrollregion=self.grid_canvas.bbox("all")
            ),
        )
        self.grid_canvas.bind(
            "<Configure>",
            lambda event: self.grid_canvas.itemconfigure(self.grid_window, width=event.width),
        )
        self.grid_tiles = {}
        self._grid_images = {}
        ttk.Label(inspector, text="ASSET INSPECTOR").pack(anchor="w")
        self.preview = ttk.Label(
            inspector, text="No preview generated", anchor="center",
            relief="groove", padding=8,
        )
        self.preview.pack(fill="x", pady=(6, 4))
        self._preview_image = None
        self.details = tk.Text(inspector, height=10, width=34, wrap="word",
                               state="disabled", relief="flat")
        self.details.pack(fill="both", expand=True, pady=(4, 0))
        self.status = tk.StringVar(value="Open a project to manage local assets.")
        ttk.Label(self, textvariable=self.status).pack(fill="x")

    def set_project(self, project):
        self.project = project
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if self.project is None:
            return
        missing = set(find_missing_media(self.project))
        kind = None if self.kind_filter.get() == "all" else self.kind_filter.get()
        entries = list_media(self.project, kind=kind, query=self.query.get() or None)
        for child in self.grid_inner.winfo_children():
            child.destroy()
        self.grid_tiles.clear()
        self._grid_images.clear()
        for entry in entries:
            state = "MISSING" if entry.id in missing else (
                "checksum recorded" if entry.metadata.get("sha256") else "no checksum baseline"
            )
            size = entry.metadata.get("size_bytes")
            size_label = self._format_size(size) if isinstance(size, int) else "—"
            self.tree.insert("", "end", iid=entry.id,
                             values=(entry.kind, entry.path, size_label, state))
            self._add_grid_tile(entry, state, size_label)
        self.status.set(
            f"{len(entries)} shown / {len(self.project.media)} assets · "
            f"{len(missing)} missing originals"
        )
        self.show_selected()

    def toggle_view(self):
        if self.view_mode.get() == "list":
            self.tree.pack_forget()
            self.grid_canvas.pack(side="left", fill="both", expand=True)
            self.grid_scroll.pack(side="right", fill="y")
            self.view_mode.set("grid")
            self.view_button.configure(text="List view")
        else:
            self.grid_canvas.pack_forget()
            self.grid_scroll.pack_forget()
            self.tree.pack(fill="both", expand=True)
            self.view_mode.set("list")
            self.view_button.configure(text="Grid view")

    def _add_grid_tile(self, entry, state, size_label):
        tile = ttk.Frame(self.grid_inner, padding=7, relief="ridge")
        tile.grid(
            row=len(self.grid_tiles) // 3, column=len(self.grid_tiles) % 3,
            sticky="nsew", padx=5, pady=5,
        )
        metadata = entry.metadata or {}
        thumbnail_path = metadata.get("thumbnail_path")
        photo = None
        if thumbnail_path:
            resolved = self.project.resolve_path(thumbnail_path)
            if resolved.is_file():
                try:
                    from PIL import Image, ImageTk
                    with Image.open(resolved) as source:
                        image = source.convert("RGB")
                        image.thumbnail((150, 92))
                        photo = ImageTk.PhotoImage(image)
                except Exception:
                    photo = None
        if photo is not None:
            self._grid_images[entry.id] = photo
            visual = ttk.Label(tile, image=photo, anchor="center")
        else:
            visual = ttk.Label(
                tile, text=entry.kind.upper(), anchor="center",
                font=("TkDefaultFont", 15, "bold"), width=17,
            )
        visual.pack(fill="x", pady=(2, 6))
        name = ttk.Button(
            tile, text=entry.id, command=lambda media_id=entry.id: self._select_grid_asset(media_id)
        )
        name.pack(fill="x")
        ttk.Label(
            tile, text=f"{size_label}  ·  {state}", anchor="center",
            wraplength=170,
        ).pack(fill="x", pady=(4, 0))
        self.grid_tiles[entry.id] = name

    def _select_grid_asset(self, media_id):
        if not self.tree.exists(media_id):
            return
        self.tree.selection_set(media_id)
        self.tree.focus(media_id)
        self.show_selected()

    @staticmethod
    def _format_size(size):
        value = float(size)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} TB"

    def show_selected(self, _event=None):
        entry = self._selected_entry()
        lines = []
        self._preview_image = None
        if entry is None:
            self.preview.configure(image="", text="No asset selected")
            lines = ["Select an asset to inspect its metadata."]
        else:
            path = self.project.resolve_path(entry.path)
            metadata = entry.metadata or {}
            self._show_thumbnail(metadata)
            lines = [
                entry.id,
                "",
                f"Type: {entry.kind}",
                f"Source: {entry.path}",
                f"Resolved: {path}",
                f"Available: {'yes' if path.is_file() else 'no'}",
                f"Size: {self._format_size(metadata['size_bytes'])}" if isinstance(metadata.get("size_bytes"), int) else "Size: unknown",
                f"MIME: {metadata.get('mime_type') or 'unknown'}",
                f"Duration: {metadata.get('duration_seconds')} s" if metadata.get("duration_seconds") is not None else "Duration: —",
                f"Dimensions: {metadata.get('width') or '—'} × {metadata.get('height') or '—'}",
                f"SHA-256: {metadata.get('sha256') or 'not recorded'}",
                "",
                "A checksum match establishes byte identity only; it does not prove source authenticity.",
            ]
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state="disabled")

    def _show_thumbnail(self, metadata):
        """Display an existing generated thumbnail without making it mandatory."""
        raw_path = metadata.get("thumbnail_path")
        if not raw_path or self.project is None:
            self.preview.configure(image="", text="No preview generated")
            return
        path = self.project.resolve_path(raw_path)
        if not path.is_file():
            self.preview.configure(image="", text="Preview file missing")
            return
        try:
            from PIL import Image, ImageTk
            with Image.open(path) as source:
                image = source.convert("RGB")
                image.thumbnail((360, 190))
                photo = ImageTk.PhotoImage(image)
            self._preview_image = photo
            self.preview.configure(image=photo, text="")
        except ImportError:
            self.preview.configure(image="", text="Install Pillow to display thumbnails")
        except Exception as exc:
            self.preview.configure(image="", text=f"Preview unavailable: {exc}")

    def choose_import(self):
        if self.project is None:
            self.status.set("Open a project first.")
            return
        paths = filedialog.askopenfilenames()
        if paths:
            self.import_paths(paths)

    def import_paths(self, paths):
        project = self.project
        if project is None:
            return
        paths = tuple(paths)
        self.status.set(f"Importing {len(paths)} asset(s)…")

        def work():
            try:
                results = ingest_media(project, paths)
            except Exception as exc:
                results = [exc]
            self.after(0, lambda: self._import_finished(results))

        threading.Thread(target=work, daemon=True).start()

    def _import_finished(self, results):
        for result in results:
            self.on_log(str(result) if isinstance(result, Exception) else (
                f"{result.stage}: {result.status.value} {result.data or result.error or result.reason}"
            ))
        self.refresh()
        self.status.set("Media import finished.")

    def _selected_entry(self):
        if self.project is None:
            return None
        selected = self.tree.selection()
        if not selected:
            return None
        return self.project.media.get(selected[0])

    def add_selected(self):
        entry = self._selected_entry()
        if entry is None:
            self.status.set("Select an asset first.")
            return
        if entry.kind not in ("video", "audio", "image"):
            self.status.set("Documents are stored in the media library, not placed on the timeline.")
            return
        result = self.project.add_clip(self.project.resolve_path(entry.path))
        self.on_log(f"{result.stage}: {result.status.value} {result.data or result.error}")
        self.status.set("Asset placed on the timeline." if result.ok else result.error)
        self.refresh()

    def relink_selected(self):
        entry = self._selected_entry()
        if entry is None:
            self.status.set("Select a missing asset first.")
            return
        path = filedialog.askopenfilename()
        if not path:
            return
        try:
            relink_media(self.project, entry.id, path)
        except PermissionError:
            if not messagebox.askyesno(
                "Checksum mismatch",
                "The selected file does not match the recorded checksum. Relink anyway and record the mismatch approval?",
            ):
                return
            relink_media(self.project, entry.id, path, allow_checksum_mismatch=True)
        except Exception as exc:
            self.status.set(f"Relink failed: {exc}")
            return
        self.status.set("Media relinked.")
        self.refresh()

    def thumbnail_selected(self):
        entry = self._selected_entry()
        if entry is None:
            self.status.set("Select a video or image first.")
            return
        self.status.set("Generating thumbnail…")

        def work():
            result = generate_thumbnail(self.project, entry.id)
            self.after(0, lambda: self._thumbnail_finished(result))

        threading.Thread(target=work, daemon=True).start()

    def _thumbnail_finished(self, result):
        self.status.set(
            f"Thumbnail: {result.status.value} {result.error or result.data or result.reason}"
        )
        self.show_selected()

    def verify(self):
        if self.project is None:
            return
        project = self.project
        self.status.set("Checking source checksums…")

        def work():
            try:
                results = verify_media(project)
            except Exception as exc:
                results = exc
            self.after(0, lambda: self._verification_finished(results))

        threading.Thread(target=work, daemon=True).start()

    def _verification_finished(self, results):
        if isinstance(results, Exception):
            self.status.set(f"Integrity check failed: {results}")
            return
        for item in results:
            self.on_log(f"Media {item['id']}: {item['status']} (checksum identity only)")
        self.refresh()
        self.status.set("Integrity check finished.")


class ScriptPanel(ttk.Frame):
    def __init__(self, master, on_change=None):
        super().__init__(master, padding=8)
        self.project = None
        self.story = StoryProject()
        self.on_change = on_change or (lambda: None)
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Import Fountain", command=self.import_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Save script", command=self.save).pack(side="left", padx=2)
        ttk.Button(bar, text="Export Fountain", command=self.export_file).pack(side="left", padx=2)
        metadata = ttk.Frame(self)
        metadata.pack(fill="x", pady=(6, 0))
        self.logline = tk.StringVar()
        self.synopsis = tk.StringVar()
        self.treatment = tk.StringVar()
        for label, variable in (("Logline", self.logline), ("Synopsis", self.synopsis), ("Treatment", self.treatment)):
            row = ttk.Frame(metadata)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=12).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        self.editor = tk.Text(self, wrap="word", undo=True, height=18)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.editor.yview)
        self.editor.configure(yscrollcommand=scroll.set)
        self.editor.pack(side="left", fill="both", expand=True, pady=(8, 0))
        scroll.pack(side="right", fill="y", pady=(8, 0))
        self.status = tk.StringVar(value="Fountain screenplay editor")
        ttk.Label(self, textvariable=self.status).pack(side="bottom", fill="x")

    def set_project(self, project):
        self.project = project
        self.story = load_story(project) if project else StoryProject()
        self.logline.set(self.story.logline)
        self.synopsis.set(self.story.synopsis)
        self.treatment.set(self.story.treatment)
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", export_fountain(self.story))
        self.status.set(f"Revision {self.story.revision}")

    def import_file(self):
        path = filedialog.askopenfilename(filetypes=[("Fountain screenplay", "*.fountain *.txt"), ("All files", "*.*")])
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", text)
            self.status.set(f"Imported {Path(path).name}; save to attach it to this project.")
        except Exception as exc:
            self.status.set(f"Import failed: {exc}")

    def save(self):
        if self.project is None:
            self.status.set("Open a project first.")
            return
        try:
            parsed = import_fountain(self.editor.get("1.0", "end-1c"))
            existing = load_story(self.project)
            parsed.logline = self.logline.get()
            parsed.synopsis = self.synopsis.get()
            parsed.treatment = self.treatment.get()
            parsed.characters = existing.characters
            parsed.revision = existing.revision
            old_by_key = {(scene.scene_number, scene.heading.casefold()): scene for scene in existing.scenes}
            for scene in parsed.scenes:
                old = old_by_key.get((scene.scene_number, scene.heading.casefold()))
                if old:
                    scene.id = old.id
                    scene.continuity_notes = old.continuity_notes
            new_ids = {scene.id for scene in parsed.scenes}
            orphaned = [shot for shot in existing.shots if shot.scene_id not in new_ids]
            if orphaned:
                raise ValueError(
                    f"{len(orphaned)} storyboard shot(s) reference scenes removed or renamed in this script; "
                    "preserve those scene headings or resolve the shots before saving."
                )
            parsed.shots = existing.shots
            save_story(self.project, parsed)
            self.story = parsed
            self.status.set(f"Saved screenplay revision {parsed.revision}")
            self.on_change()
        except Exception as exc:
            self.status.set(f"Save rejected: {exc}")

    def export_file(self):
        path = filedialog.asksaveasfilename(defaultextension=".fountain", filetypes=[("Fountain", "*.fountain")])
        if not path:
            return
        destination = Path(path)
        if destination.exists() and not messagebox.askyesno("Overwrite screenplay", f"Replace {destination}?"):
            return
        try:
            from filmtool.story import export_fountain as render_fountain
            destination.write_text(render_fountain(import_fountain(self.editor.get("1.0", "end-1c"))), encoding="utf-8")
            self.status.set(f"Exported {destination.name}")
        except Exception as exc:
            self.status.set(f"Export failed: {exc}")


class StoryboardPanel(ttk.Frame):
    def __init__(self, master, on_change=None):
        super().__init__(master, padding=8)
        self.project = None
        self.story = StoryProject()
        self.on_change = on_change or (lambda: None)
        split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)
        left = ttk.Frame(split, padding=4)
        right = ttk.Frame(split, padding=4)
        split.add(left, weight=1)
        split.add(right, weight=3)
        ttk.Label(left, text="Scenes").pack(anchor="w")
        self.scenes = ttk.Treeview(left, columns=("heading",), show="headings", height=8)
        self.scenes.heading("heading", text="Scene")
        self.scenes.pack(fill="both", expand=True)
        self.scenes.bind("<<TreeviewSelect>>", self.refresh_shots)
        ttk.Label(left, text="Characters").pack(anchor="w", pady=(8, 0))
        self.characters = ttk.Treeview(left, columns=("name", "description"), show="headings", height=5)
        self.characters.heading("name", text="Name")
        self.characters.heading("description", text="Profile")
        self.characters.column("name", width=110)
        self.characters.column("description", width=180)
        self.characters.pack(fill="both", expand=True)
        self.character_name = tk.StringVar()
        self.character_description = tk.StringVar()
        ttk.Entry(left, textvariable=self.character_name).pack(fill="x", pady=2)
        ttk.Entry(left, textvariable=self.character_description).pack(fill="x", pady=2)
        ttk.Button(left, text="Add character", command=self.add_character).pack(anchor="e")
        ttk.Label(right, text="Shots").pack(anchor="w")
        self.shots = ttk.Treeview(right, columns=("number", "description", "framing", "lens"), show="headings", height=9)
        for key, label, width in (("number", "#", 45), ("description", "Description", 300), ("framing", "Framing", 120), ("lens", "Lens", 90)):
            self.shots.heading(key, text=label)
            self.shots.column(key, width=width)
        self.shots.pack(fill="both", expand=True)
        form = ttk.Frame(right, padding=(0, 8))
        form.pack(fill="x")
        self.description = tk.StringVar()
        self.movement = tk.StringVar()
        self.lens = tk.StringVar()
        self.framing = tk.StringVar()
        self.lighting = tk.StringVar()
        self.notes = tk.StringVar()
        self.image_reference = tk.StringVar()
        fields = (
            ("Shot description", self.description),
            ("Camera movement", self.movement),
            ("Lens", self.lens),
            ("Framing", self.framing),
            ("Lighting", self.lighting),
            ("Notes", self.notes),
        )
        for label, variable in fields:
            row = ttk.Frame(form)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=18).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        image_row = ttk.Frame(form)
        image_row.pack(fill="x", pady=2)
        ttk.Label(image_row, text="Image reference", width=18).pack(side="left")
        ttk.Entry(image_row, textvariable=self.image_reference).pack(side="left", fill="x", expand=True)
        ttk.Button(image_row, text="Browse", command=self.choose_image).pack(side="left", padx=3)
        ttk.Button(form, text="Add shot to selected scene", command=self.add_shot).pack(anchor="e", pady=4)
        self.status = tk.StringVar(value="Select a scene to plan its shots.")
        ttk.Label(self, textvariable=self.status).pack(fill="x")

    def set_project(self, project):
        self.project = project
        self.story = load_story(project) if project else StoryProject()
        self.refresh()

    def refresh(self):
        self.scenes.delete(*self.scenes.get_children())
        for scene in self.story.scenes:
            self.scenes.insert("", "end", iid=scene.id, values=(f"{scene.scene_number}. {scene.heading}",))
        self.characters.delete(*self.characters.get_children())
        for character in self.story.characters:
            self.characters.insert("", "end", iid=character.id, values=(character.name, character.description))
        self.refresh_shots()

    def refresh_shots(self, _event=None):
        self.shots.delete(*self.shots.get_children())
        selected = self.scenes.selection()
        if not selected:
            return
        scene_id = selected[0]
        for shot in self.story.shots:
            if shot.scene_id == scene_id:
                self.shots.insert("", "end", iid=shot.id, values=(shot.shot_number, shot.description, shot.framing, shot.lens))

    def add_character(self):
        if self.project is None:
            self.status.set("Open a project first.")
            return
        try:
            add_character(self.story, self.character_name.get(), self.character_description.get())
            save_story(self.project, self.story)
            self.character_name.set("")
            self.character_description.set("")
            self.refresh()
            self.on_change()
        except Exception as exc:
            self.status.set(f"Character rejected: {exc}")

    def choose_image(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.tif *.tiff")])
        if path:
            self.image_reference.set(path)

    def add_shot(self):
        selected = self.scenes.selection()
        if self.project is None or not selected:
            self.status.set("Select a scene first.")
            return
        try:
            add_shot(
                self.story, selected[0], self.description.get(),
                camera_movement=self.movement.get(), lens=self.lens.get(),
                framing=self.framing.get(), lighting=self.lighting.get(),
                image_reference=self.image_reference.get() or None,
                notes=self.notes.get(),
            )
            save_story(self.project, self.story)
            self.description.set("")
            self.status.set("Shot saved.")
            self.refresh_shots()
            self.on_change()
        except Exception as exc:
            self.status.set(f"Shot rejected: {exc}")


class SubtitlePanel(ttk.Frame):
    def __init__(self, master, on_log=None):
        super().__init__(master, padding=8)
        self.project = None
        self.track: SubtitleTrack | None = None
        self.on_log = on_log or (lambda message: None)
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Import SRT/VTT", command=self.import_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Save cue", command=self.save_cue).pack(side="left", padx=2)
        ttk.Button(bar, text="Export SRT", command=lambda: self.export_file(".srt")).pack(side="left", padx=2)
        ttk.Button(bar, text="Export VTT", command=lambda: self.export_file(".vtt")).pack(side="left", padx=2)
        ttk.Label(bar, text="Language").pack(side="left", padx=(12, 3))
        self.language = tk.StringVar(value="und")
        ttk.Entry(bar, textvariable=self.language, width=10).pack(side="left")
        ttk.Label(bar, text="Offset ms").pack(side="left", padx=(12, 3))
        self.offset = tk.IntVar(value=0)
        ttk.Spinbox(bar, from_=-3600000, to=3600000, textvariable=self.offset, width=9).pack(side="left")
        ttk.Button(bar, text="Apply offset / frame snap", command=self.retime).pack(side="left", padx=3)
        self.cues = ttk.Treeview(self, columns=("start", "end", "text"), show="headings", height=9)
        for key, label, width in (("start", "Start ms", 90), ("end", "End ms", 90), ("text", "Subtitle text", 600)):
            self.cues.heading(key, text=label)
            self.cues.column(key, width=width)
        self.cues.pack(fill="both", expand=True, pady=(8, 4))
        self.cues.bind("<<TreeviewSelect>>", self.select_cue)
        edit = ttk.Frame(self)
        edit.pack(fill="x")
        self.start_ms = tk.IntVar(value=0)
        self.end_ms = tk.IntVar(value=1000)
        self.cue_text = tk.StringVar()
        for label, variable, width in (("Start", self.start_ms, 10), ("End", self.end_ms, 10)):
            ttk.Label(edit, text=label).pack(side="left")
            ttk.Spinbox(edit, from_=0, to=86400000, textvariable=variable, width=width).pack(side="left", padx=3)
        ttk.Entry(edit, textvariable=self.cue_text).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(edit, text="Add cue", command=self.add_cue).pack(side="left", padx=2)
        self.status = tk.StringVar(value="Import a subtitle file to begin.")
        ttk.Label(self, textvariable=self.status).pack(fill="x")

    def set_project(self, project):
        self.project = project
        self.track = None
        self.refresh()

    def refresh(self):
        self.cues.delete(*self.cues.get_children())
        if self.project is None:
            return
        directory = self.project.root / ".filmtool" / "subtitles"
        if self.track is None and directory.is_dir():
            files = sorted(directory.glob("*.json"))
            if files:
                try:
                    self.track = load_subtitle_track(self.project, files[0].stem)
                except Exception as exc:
                    self.status.set(f"Subtitle load failed: {exc}")
        if self.track:
            self.language.set(self.track.language)
            for cue in self.track.cues:
                self.cues.insert("", "end", iid=cue.id, values=(cue.start_ms, cue.end_ms, cue.text))
            self.status.set(f"{len(self.track.cues)} cues · {self.track.language}")

    def import_file(self):
        if self.project is None:
            self.status.set("Open a project first.")
            return
        path = filedialog.askopenfilename(filetypes=[("Subtitles", "*.srt *.vtt")])
        if not path:
            return
        try:
            self.track = import_subtitle_file(self.project, path, self.language.get() or "und")
            self.refresh()
            self.status.set(f"Imported {len(self.track.cues)} subtitle cues.")
        except Exception as exc:
            self.status.set(f"Import failed: {exc}")

    def select_cue(self, _event=None):
        if self.track is None:
            return
        selected = self.cues.selection()
        if not selected:
            return
        cue = next((item for item in self.track.cues if item.id == selected[0]), None)
        if cue:
            self.start_ms.set(cue.start_ms)
            self.end_ms.set(cue.end_ms)
            self.cue_text.set(cue.text)

    def save_cue(self):
        if self.track is None or self.project is None:
            return
        selected = self.cues.selection()
        if not selected:
            self.status.set("Select a cue to edit, or use Add cue.")
            return
        cue = next(item for item in self.track.cues if item.id == selected[0])
        cue.start_ms, cue.end_ms, cue.text = self.start_ms.get(), self.end_ms.get(), self.cue_text.get()
        try:
            save_subtitle_track(self.project, self.track)
            self.refresh()
        except Exception as exc:
            self.status.set(f"Cue save rejected: {exc}")

    def add_cue(self):
        if self.track is None or self.project is None:
            self.status.set("Import a subtitle track first.")
            return
        self.track.cues.append(SubtitleCue(
            id=__import__("uuid").uuid4().hex,
            start_ms=self.start_ms.get(), end_ms=self.end_ms.get(), text=self.cue_text.get(),
        ))
        self.track.cues.sort(key=lambda item: item.start_ms)
        try:
            save_subtitle_track(self.project, self.track)
            self.refresh()
        except Exception as exc:
            self.status.set(f"Cue rejected: {exc}")

    def retime(self):
        if self.track is None or self.project is None:
            return
        try:
            self.track = retime_subtitles(self.track, offset_ms=self.offset.get(), fps=self.project.fps)
            save_subtitle_track(self.project, self.track)
            self.refresh()
        except Exception as exc:
            self.status.set(f"Retime rejected: {exc}")

    def export_file(self, suffix):
        if self.track is None:
            self.status.set("Import a subtitle track first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=suffix, filetypes=[("Subtitle file", f"*{suffix}")])
        if not path:
            return
        destination = Path(path)
        overwrite = destination.exists()
        if overwrite and not messagebox.askyesno("Overwrite subtitles", f"Replace {destination}?"):
            return
        try:
            export_subtitle_file(self.track, destination, overwrite=overwrite)
            self.status.set(f"Exported {destination.name}")
        except Exception as exc:
            self.status.set(f"Export failed: {exc}")






class ClipInspector(ttk.Frame):
    """Non-destructive per-clip color/transform and audio filter controls."""

    def __init__(self, master, on_change=None):
        super().__init__(master, padding=12)
        self.project = None
        self.clip_id = None
        self.on_change = on_change or (lambda: None)
        self.values = {
            "brightness": tk.DoubleVar(value=0.0),
            "contrast": tk.DoubleVar(value=1.0),
            "saturation": tk.DoubleVar(value=1.0),
            "opacity": tk.DoubleVar(value=1.0),
            "scale": tk.DoubleVar(value=1.0),
            "rotate": tk.DoubleVar(value=0.0),
            "volume": tk.DoubleVar(value=1.0),
            "eq_freq": tk.IntVar(value=1000),
            "eq_gain": tk.DoubleVar(value=0.0),
            "fade_in": tk.DoubleVar(value=0.0),
            "fade_out": tk.DoubleVar(value=0.0),
        }
        ttk.Label(self, text="Select a timeline clip to edit its non-destructive settings.").pack(anchor="w")
        video = ttk.LabelFrame(self, text="Color and transform", padding=8)
        video.pack(fill="x", pady=6)
        for label, key in (
            ("Brightness (-1 to 1)", "brightness"),
            ("Contrast (0 to 3)", "contrast"),
            ("Saturation (0 to 3)", "saturation"),
            ("Opacity (0 to 1)", "opacity"),
            ("Scale (> 0)", "scale"),
            ("Rotation (degrees)", "rotate"),
        ):
            row = ttk.Frame(video)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=24).pack(side="left")
            ttk.Entry(row, textvariable=self.values[key], width=12).pack(side="left")
        ttk.Button(video, text="Apply video settings", command=self.apply_video).pack(anchor="e", pady=(5, 0))

        audio = ttk.LabelFrame(self, text="Audio", padding=8)
        audio.pack(fill="x", pady=6)
        for label, key, width in (
            ("Volume (0 to 4)", "volume", 12),
            ("EQ frequency (Hz)", "eq_freq", 12),
            ("EQ gain (dB)", "eq_gain", 12),
            ("Fade in (seconds)", "fade_in", 12),
            ("Fade out (seconds)", "fade_out", 12),
        ):
            row = ttk.Frame(audio)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=24).pack(side="left")
            ttk.Entry(row, textvariable=self.values[key], width=width).pack(side="left")
        ttk.Button(audio, text="Apply audio settings", command=self.apply_audio).pack(anchor="e", pady=(5, 0))
        self.status = tk.StringVar(value="No clip selected.")
        ttk.Label(self, textvariable=self.status).pack(fill="x", pady=4)

    def set_project(self, project):
        self.project = project
        self.set_selection(None)

    def _selected_clip(self):
        if self.project is None or self.clip_id is None:
            return None
        entry = next((item for item in timeline_inventory(self.project) if item.clip_id == self.clip_id), None)
        if entry is None:
            return None
        return self.project.timeline.tracks[entry.track_index][entry.item_index]

    def set_selection(self, clip_id):
        self.clip_id = clip_id
        clip = self._selected_clip()
        if clip is None:
            self.status.set("No clip selected.")
            return
        try:
            values = evaluate_effects(clip, clip.duration().to_seconds() / 2)
            for key in ("brightness", "contrast", "saturation", "opacity", "scale", "rotate"):
                self.values[key].set(values[key])
            chain = get_chain(clip)
            audio_values = {"volume": 1.0, "eq_freq": 1000, "eq_gain": 0.0, "fade_in": 0.0, "fade_out": 0.0}
            if chain:
                for node in chain._nodes:
                    params = node.params
                    if node.name == "volume":
                        raw_volume = str(params.get("volume", "1.0"))
                        if raw_volume.endswith("dB"):
                            audio_values["volume"] = 10 ** (float(raw_volume[:-2]) / 20.0)
                        else:
                            audio_values["volume"] = float(raw_volume)
                    elif node.name == "equalizer":
                        audio_values["eq_freq"] = int(float(params.get("f", 1000)))
                        audio_values["eq_gain"] = float(params.get("g", 0.0))
                    elif node.name == "afade" and params.get("t") == "in":
                        audio_values["fade_in"] = float(params.get("d", 0.0))
                    elif node.name == "afade" and params.get("t") == "out":
                        audio_values["fade_out"] = float(params.get("d", 0.0))
            for key, value in audio_values.items():
                self.values[key].set(value)
            self.status.set(f"Editing clip {self.clip_id[:8]} · {clip.duration().to_seconds():.2f}s")
        except Exception as exc:
            self.status.set(f"Could not inspect clip settings: {exc}")

    def apply_video(self):
        clip = self._selected_clip()
        if clip is None:
            self.status.set("Select a clip first.")
            return
        try:
            set_effects(
                clip,
                brightness=self.values["brightness"].get(),
                contrast=self.values["contrast"].get(),
                saturation=self.values["saturation"].get(),
                opacity=self.values["opacity"].get(),
                scale=self.values["scale"].get(),
                rotate=self.values["rotate"].get(),
            )
            self.project.save()
            self.status.set("Video settings saved non-destructively.")
            self.on_change()
        except Exception as exc:
            self.status.set(f"Video settings rejected: {exc}")

    def apply_audio(self):
        clip = self._selected_clip()
        if clip is None:
            self.status.set("Select a clip first.")
            return
        try:
            volume = self.values["volume"].get()
            frequency = self.values["eq_freq"].get()
            eq_gain = self.values["eq_gain"].get()
            fade_in = self.values["fade_in"].get()
            fade_out = self.values["fade_out"].get()
            duration = clip.duration().to_seconds()
            if not 0 <= volume <= 4:
                raise ValueError("volume must be between 0 and 4")
            if not 20 <= frequency <= 20000:
                raise ValueError("EQ frequency must be between 20 and 20000 Hz")
            if not -24 <= eq_gain <= 24:
                raise ValueError("EQ gain must be between -24 and 24 dB")
            if fade_in < 0 or fade_out < 0 or fade_in > duration or fade_out > duration:
                raise ValueError("fade durations must be within the clip duration")
            chain = AudioChain()
            if volume != 1.0:
                chain.volume(volume)
            if eq_gain != 0.0:
                chain.simple_eq(frequency, eq_gain)
            if fade_in > 0:
                chain.fade_in(fade_in)
            if fade_out > 0:
                chain.fade_out(duration - fade_out, fade_out)
            set_chain(clip, chain)
            self.project.save()
            self.status.set("Audio filters saved non-destructively.")
            self.on_change()
        except Exception as exc:
            self.status.set(f"Audio settings rejected: {exc}")


class PreviewPanel(ttk.Frame):
    """In-app still-frame preview and optional FFplay playback from the playhead."""

    def __init__(self, master, timeline_panel, on_log=None):
        super().__init__(master, padding=6)
        self.timeline_panel = timeline_panel
        self.project = None
        self.on_log = on_log or (lambda message: None)
        self._busy = False
        self._process = None
        self._image = None
        controls = ttk.Frame(self)
        controls.pack(fill="x")
        ttk.Button(controls, text="Previous frame", command=lambda: self.step_frame(-1)).pack(side="left", padx=2)
        ttk.Button(controls, text="Preview frame", command=self.preview_frame).pack(side="left", padx=2)
        ttk.Button(controls, text="Next frame", command=lambda: self.step_frame(1)).pack(side="left", padx=2)
        ttk.Button(controls, text="Play from playhead", command=self.play_from_playhead).pack(side="left", padx=2)
        ttk.Button(controls, text="Stop playback", command=self.stop_playback).pack(side="left", padx=2)
        self.status = tk.StringVar(value="Select a timeline position and preview its rendered frame.")
        ttk.Label(controls, textvariable=self.status).pack(side="left", padx=10)
        self.image_label = ttk.Label(self, text="No preview frame rendered", anchor="center")
        self.image_label.pack(fill="both", expand=True, pady=(4, 0))

    def set_project(self, project):
        self.project = project
        self._image = None
        self.image_label.configure(image="", text="No preview frame rendered")
        self.status.set("Preview ready." if project else "Open a project to preview.")

    def _frame_position(self):
        if self.project is None or self.project.timeline is None:
            raise ValueError("open a project first")
        duration = timeline_duration_seconds(self.project.timeline)
        total_frames = max(0, math.ceil(duration * self.project.fps))
        if total_frames < 1:
            raise ValueError("timeline has no renderable frames")
        frame = round(self.timeline_panel.playhead_seconds * self.project.fps)
        return min(max(0, frame), total_frames - 1)

    def step_frame(self, direction: int) -> None:
        """Move the timeline playhead by exactly one project frame."""
        if type(direction) is not int or direction not in (-1, 1):
            self.status.set("Frame step must be -1 or 1.")
            return
        if self._busy:
            self.status.set("A preview task is already running.")
            return
        try:
            frame = self._frame_position()
            total_frames = max(
                1,
                math.ceil(
                    timeline_duration_seconds(self.project.timeline)
                    * self.project.fps
                ),
            )
            target = min(max(frame + direction, 0), total_frames - 1)
            self.timeline_panel.playhead_seconds = target / self.project.fps
            self.timeline_panel.refresh()
            self.preview_frame()
        except Exception as exc:
            self.status.set(f"Frame navigation unavailable: {exc}")

    def preview_frame(self):
        if self._busy:
            self.status.set("A preview task is already running.")
            return
        try:
            frame = self._frame_position()
            project = self.project
            timeline = deepcopy(project.timeline)
            folder = project.root / ".filmtool" / "preview"
            folder.mkdir(parents=True, exist_ok=True)
            token = uuid.uuid4().hex
            video_path = folder / f"frame-{token}.mp4"
            image_path = folder / f"frame-{token}.png"
        except Exception as exc:
            self.status.set(f"Preview unavailable: {exc}")
            return
        self._busy = True
        self.status.set(f"Rendering frame {frame}…")

        def work():
            try:
                renderer = FFmpegRenderer(prefer_gpu=False)
                result = renderer.render_part(
                    timeline, video_path, frame, frame + 1,
                    project.fps, project.width, project.height,
                    project_dir=project.root,
                )
                if not result.ok:
                    raise RuntimeError(result.error or "frame render failed")
                subprocess.run(
                    ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(video_path),
                     "-frames:v", "1", str(image_path)],
                    capture_output=True, text=True, check=True, timeout=30,
                )
                self.after(0, lambda: self._frame_ready(image_path, frame))
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda message=message: self._task_failed(f"Frame preview failed: {message}"))

        threading.Thread(target=work, daemon=True).start()

    def _frame_ready(self, image_path: Path, frame: int):
        try:
            image = tk.PhotoImage(file=str(image_path))
            factor = max(1, math.ceil(image.width() / 720))
            if factor > 1:
                image = image.subsample(factor, factor)
            self._image = image
            self.image_label.configure(image=image, text="")
            self.status.set(f"Preview frame {frame} · {frame / self.project.fps:.3f}s")
        except Exception as exc:
            self.status.set(f"Could not display preview: {exc}")
        finally:
            self._busy = False

    def play_from_playhead(self):
        if self._busy:
            self.status.set("A preview task is already running.")
            return
        if not shutil.which("ffplay"):
            self.status.set("FFplay is not installed; still-frame preview remains available.")
            return
        try:
            frame = self._frame_position()
            project = self.project
            timeline = deepcopy(project.timeline)
            folder = project.root / ".filmtool" / "preview"
            folder.mkdir(parents=True, exist_ok=True)
            output = folder / f"playback-{uuid.uuid4().hex}.mp4"
            start_seconds = frame / project.fps
        except Exception as exc:
            self.status.set(f"Playback unavailable: {exc}")
            return
        self._busy = True
        self.status.set("Rendering playback preview…")

        def work():
            try:
                manager = RenderManager(
                    FFmpegRenderer(prefer_gpu=False),
                    project.root / ".filmtool" / "preview-cache",
                )
                result = manager.render_resumable(
                    timeline, output, project.fps, project.width, project.height,
                    project_dir=project.root,
                )
                if not result.ok:
                    raise RuntimeError(result.error or "preview render failed")
                process = subprocess.Popen(
                    ["ffplay", "-hide_banner", "-loglevel", "error", "-autoexit",
                     "-ss", f"{start_seconds:.6f}", str(output)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._process = process
                self.after(0, lambda: self.status.set(
                    "Playing in FFplay; use its window for playback controls."
                ))
                process.wait()
                self._process = None
                self.after(0, self._playback_finished)
            except Exception as exc:
                message = str(exc)
                self.after(0, lambda message=message: self._task_failed(f"Playback failed: {message}"))

        threading.Thread(target=work, daemon=True).start()

    def _playback_finished(self):
        self._busy = False
        self.status.set("Playback finished.")

    def _task_failed(self, message: str):
        self._busy = False
        self.status.set(message)
        self.on_log(message)

    def stop_playback(self):
        process = self._process
        if process is None:
            self.status.set("No external playback process is active.")
            return
        try:
            process.terminate()
        except OSError as exc:
            self.status.set(f"Could not stop playback: {exc}")
            return
        self.status.set("Stopping playback…")


class TimelineWorkspace(ttk.Frame):
    def __init__(self, master, on_log=None):
        super().__init__(master)
        self.project = None
        self.timeline_panel = TimelinePanel(self, on_change=self._timeline_changed)
        self.preview_panel = PreviewPanel(self, self.timeline_panel, on_log=on_log)
        self.preview_panel.pack(fill="x", padx=4, pady=(4, 0))
        self.timeline_panel.pack(fill="both", expand=True, padx=4, pady=4)
        self.on_log = on_log or (lambda message: None)

    def _timeline_changed(self):
        self.preview_panel.set_project(self.project)
        self.on_log("Timeline saved.")

    def set_project(self, project):
        self.project = project
        self.timeline_panel.set_project(project)
        self.preview_panel.set_project(project)

    def stop_playback(self):
        self.preview_panel.stop_playback()


class MixerPanel(ttk.Frame):
    """Project-bound horizontal mixer console with vertical channel faders."""
    def __init__(self, master, on_log=None):
        super().__init__(master, padding=8)
        self.project = None
        self.on_log = on_log or (lambda message: None)
        self.state = None
        self._updating = False
        self._controls = {}

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Refresh tracks", command=self.refresh).pack(side="left", padx=2)
        self.status = tk.StringVar(value="Open a project to mix its tracks.")
        ttk.Label(toolbar, textvariable=self.status).pack(side="right")

        self.canvas = tk.Canvas(self, height=500, highlightthickness=0)
        self.scroll_x = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.scroll_x.set)
        self.canvas.pack(fill="both", expand=True, pady=(8, 0))
        self.scroll_x.pack(fill="x")
        self.strip_host = ttk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.strip_host, anchor="nw")
        self.strip_host.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Configure>", self._resize_canvas_window)

        ttk.Label(self, text="Offline FFmpeg mixer · edits persist to the active OTIO project. Peak meters, live playback, insert editing and automation transport are not yet implemented.", foreground="#9a6700", wraplength=1000).pack(fill="x", pady=(8, 0))

    def _update_scroll_region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize_canvas_window(self, _event=None):
        # Keep each strip at its natural width; only the height follows the viewport.
        self.canvas.itemconfigure(self.canvas_window, height=max(450, self.canvas.winfo_height()))

    def set_project(self, project):
        self.project = project
        self.refresh()

    def _persist(self):
        if self.project is None or self.project.timeline is None:
            return
        set_mixer(self.project.timeline, self.state)
        self.project.save()
        self.status.set("Mixer changes saved to project")
        self.on_log("Audio mixer state saved.")

    def refresh(self):
        for child in self.strip_host.winfo_children():
            child.destroy()
        self._controls.clear()
        if self.project is None or self.project.timeline is None:
            self.status.set("Open a project to mix its tracks.")
            return
        timeline = self.project.timeline
        try:
            self.state = get_mixer(timeline) or MixerState()
            if "master" not in self.state.channels:
                self.state.add_channel(ChannelStrip("master", "Master", kind="master"))
            for index, track in enumerate(timeline.tracks):
                metadata = track.metadata.get("filmtool")
                metadata = dict(metadata.items()) if metadata is not None and hasattr(metadata, "items") else {}
                channel_id = metadata.get("mixer_channel_id") or f"track-{index}"
                if channel_id not in self.state.channels:
                    kind = "dialogue" if track.kind == "Audio" else "sfx"
                    self.state.add_channel(ChannelStrip(
                        channel_id, track.name or f"Track {index + 1}",
                        kind=kind, source_track=track.name or None,
                    ))
                metadata["mixer_channel_id"] = channel_id
                track.metadata["filmtool"] = metadata
            set_mixer(timeline, self.state)
            self.project.save()
        except Exception as exc:
            self.status.set(f"Mixer state error: {exc}")
            messagebox.showerror("Audio Mixer", str(exc), parent=self)
            return

        for channel_id, channel in self.state.channels.items():
            self._build_strip(channel_id, channel)
        self.status.set(f"{len(self.state.channels)} channel strips · project state loaded")
        self._update_scroll_region()

    def _build_strip(self, channel_id, channel):
        strip = ttk.LabelFrame(self.strip_host, text=f"{channel.name}\n{channel.kind}", padding=7)
        strip.pack(side="left", fill="y", padx=4, pady=4)
        ttk.Label(strip, text=channel.color).pack()
        gain_text = tk.StringVar(value=f"{channel.gain_db:.1f} dB")
        gain = tk.DoubleVar(value=channel.gain_db)
        fader = ttk.Scale(
            strip, from_=24.0, to=-120.0, orient="vertical", length=245,
            variable=gain,
            command=lambda value, cid=channel_id, text=gain_text: self._change_gain(cid, value, text),
        )
        ttk.Label(strip, text="+24 dB").pack()
        fader.pack(padx=8, pady=5)
        ttk.Label(strip, text="0 dB  ·  -60 dB  ·  -120 dB").pack()
        fader.bind("<ButtonRelease-1>", lambda _event: self._persist())
        fader.bind("<KeyRelease>", lambda _event: self._persist())
        ttk.Label(strip, textvariable=gain_text).pack()

        pan_text = tk.StringVar(value=self._pan_label(channel.pan))
        pan = tk.DoubleVar(value=channel.pan)
        ttk.Label(strip, text="BAL").pack(pady=(8, 0))
        pan_scale = ttk.Scale(
            strip, from_=-1.0, to=1.0, orient="horizontal", length=110,
            variable=pan,
            command=lambda value, cid=channel_id, text=pan_text: self._change_pan(cid, value, text),
        )
        pan_scale.pack()
        pan_scale.bind("<ButtonRelease-1>", lambda _event: self._persist())
        pan_scale.bind("<KeyRelease>", lambda _event: self._persist())

        controls = ttk.Frame(strip)
        controls.pack(fill="x", pady=(8, 2))
        mute = ttk.Button(controls, text="M" if channel.muted else "Mute",
                          command=lambda cid=channel_id: self._toggle(cid, "muted"))
        solo = ttk.Button(controls, text="S" if channel.solo else "Solo",
                          command=lambda cid=channel_id: self._toggle(cid, "solo"))
        safe = ttk.Button(controls, text="Safe" if channel.solo_safe else "Solo Safe",
                          command=lambda cid=channel_id: self._toggle(cid, "solo_safe"))
        mute.pack(fill="x", pady=1)
        solo.pack(fill="x", pady=1)
        safe.pack(fill="x", pady=1)
        ttk.Label(strip, text="INSERTS").pack(anchor="w", pady=(8, 0))
        fx_text = tk.StringVar(value=self._fx_label(channel))
        ttk.Label(strip, textvariable=fx_text, wraplength=145).pack(fill="x")
        fx_buttons = ttk.Frame(strip)
        fx_buttons.pack(fill="x", pady=2)
        ttk.Button(fx_buttons, text="+ EQ", command=lambda cid=channel_id: self._add_insert(cid, "equalizer")).pack(side="left", expand=True, fill="x")
        ttk.Button(fx_buttons, text="+ Comp", command=lambda cid=channel_id: self._add_insert(cid, "acompressor")).pack(side="left", expand=True, fill="x")
        ttk.Button(strip, text="Clear FX", command=lambda cid=channel_id: self._clear_inserts(cid)).pack(fill="x")

        route_values = [f"{item.name} ({item.id})" for item in self.state.channels.values() if item.id != channel_id]
        route_lookup = {f"{item.name} ({item.id})": item.id for item in self.state.channels.values() if item.id != channel_id}
        ttk.Label(strip, text="OUTPUT").pack(anchor="w", pady=(8, 0))
        route_box = ttk.Combobox(strip, values=route_values, state="readonly", width=18)
        current_route = channel.output_id or self.state.master_id
        route_box.set(next((label for label, target in route_lookup.items() if target == current_route),
                           f"Master ({self.state.master_id})"))
        route_box.pack(fill="x")
        route_box.bind("<<ComboboxSelected>>", lambda _event, cid=channel_id, box=route_box, lookup=route_lookup: self._route_to(cid, box.get(), lookup))

        ttk.Label(strip, text="SEND").pack(anchor="w", pady=(6, 0))
        send_box = ttk.Combobox(strip, values=route_values, state="readonly", width=18)
        send_box.set("Choose destination")
        send_box.pack(fill="x")
        pre_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(strip, text="Pre-fader", variable=pre_var).pack(anchor="w")
        ttk.Button(strip, text="Add -12 dB Send",
                   command=lambda cid=channel_id, box=send_box, lookup=route_lookup, pre=pre_var:
                   self._add_send(cid, box.get(), lookup, pre.get())).pack(fill="x", pady=2)
        ttk.Button(strip, text="Reset", command=lambda cid=channel_id: self._reset(cid)).pack(fill="x", pady=(5, 0))
        self._controls[channel_id] = {
            "gain": gain, "gain_text": gain_text, "pan": pan, "pan_text": pan_text,
            "mute": mute, "solo": solo, "safe": safe, "fx_text": fx_text,
        }

    @staticmethod
    def _pan_label(value):
        return "L" if value < -0.01 else "R" if value > 0.01 else "C"

    def _change_gain(self, channel_id, value, label):
        if self._updating:
            return
        channel = self.state.get_channel(channel_id)
        channel.gain_db = round(float(value), 1)
        label.set(f"{channel.gain_db:.1f} dB")

    def _change_pan(self, channel_id, value, label):
        if self._updating:
            return
        channel = self.state.get_channel(channel_id)
        channel.pan = max(-1.0, min(1.0, round(float(value), 2)))
        label.set(self._pan_label(channel.pan))


    @staticmethod
    def _fx_label(channel):
        return ", ".join(item.get("name", "unknown") for item in channel.inserts) or "None"

    def _add_insert(self, channel_id, name):
        channel = self.state.get_channel(channel_id)
        defaults = {
            "equalizer": {"f": "1000", "t": "q", "w": "1", "g": "0"},
            "acompressor": {"threshold": "-18dB", "ratio": "2", "attack": "20", "release": "250"},
        }
        channel.inserts.append({"name": name, "params": defaults[name]})
        self._persist()
        self._controls[channel_id]["fx_text"].set(self._fx_label(channel))

    def _clear_inserts(self, channel_id):
        self.state.get_channel(channel_id).inserts.clear()
        self._persist()
        self._controls[channel_id]["fx_text"].set("None")

    def _route_to(self, channel_id, value, lookup):
        target_id = lookup.get(value)
        if target_id is None:
            return
        try:
            self.state.set_output(channel_id, target_id)
            self._persist()
        except Exception as exc:
            messagebox.showerror("Mixer Routing", str(exc), parent=self)
            self.refresh()

    def _add_send(self, channel_id, value, lookup, pre_fader):
        target_id = lookup.get(value)
        if target_id is None:
            messagebox.showwarning("Mixer Send", "Choose a send destination first.", parent=self)
            return
        try:
            self.state.add_send(channel_id, Send(target_id, -12.0, pre_fader=pre_fader))
            self._persist()
        except Exception as exc:
            messagebox.showerror("Mixer Send", str(exc), parent=self)
            self.refresh()

    def _toggle(self, channel_id, attribute):
        channel = self.state.get_channel(channel_id)
        setattr(channel, attribute, not getattr(channel, attribute))
        self._persist()
        controls = self._controls[channel_id]
        controls["mute"].configure(text="M" if channel.muted else "Mute")
        controls["solo"].configure(text="S" if channel.solo else "Solo")
        controls["safe"].configure(text="Safe" if channel.solo_safe else "Solo Safe")

    def _reset(self, channel_id):
        channel = self.state.get_channel(channel_id)
        channel.gain_db, channel.pan = 0.0, 0.0
        channel.muted = channel.solo = channel.solo_safe = False
        channel.sends.clear()
        channel.inserts.clear()
        channel.automation.clear()
        self._persist()
        self.refresh()


class ProductionWorkspace(ttk.Notebook):
    """One integrated notebook bound to a single open Filmtool project."""

    def __init__(self, master, on_log=None):
        super().__init__(master)
        self.on_log = on_log or (lambda message: None)
        self.timeline_workspace = TimelineWorkspace(self, on_log=self.on_log)
        self.timeline_panel = self.timeline_workspace.timeline_panel
        self.preview_panel = self.timeline_workspace.preview_panel
        self.media_panel = MediaPanel(self, on_log=self.on_log)
        self.script_panel = ScriptPanel(self, on_change=self.refresh_storyboard)
        self.storyboard_panel = StoryboardPanel(self, on_change=self.refresh_storyboard)
        self.subtitle_panel = SubtitlePanel(self, on_log=self.on_log)
        self.inspector_panel = ClipInspector(self, on_change=self._clip_settings_changed)
        self.mixer_panel = MixerPanel(self, on_log=self.on_log)
        self.reference_photo_panel = ReferencePhotoPanel(self, on_log=self.on_log)
        self.timeline_panel.on_selection = self.inspector_panel.set_selection
        self.add(self.timeline_workspace, text="Timeline")
        self.add(self.media_panel, text="Media")
        self.add(self.script_panel, text="Screenplay")
        self.add(self.storyboard_panel, text="Storyboard / Shots")
        self.add(self.subtitle_panel, text="Subtitles")
        self.add(self.inspector_panel, text="Audio & Effects")
        self.add(self.mixer_panel, text="Audio Mixer")
        self.add(self.reference_photo_panel, text="Reference Photos")

    def set_project(self, project):
        self.timeline_workspace.set_project(project)
        self.media_panel.set_project(project)
        self.script_panel.set_project(project)
        self.storyboard_panel.set_project(project)
        self.subtitle_panel.set_project(project)
        self.inspector_panel.set_project(project)
        self.mixer_panel.set_project(project)
        self.reference_photo_panel.set_project(project)

    def _clip_settings_changed(self):
        self.timeline_panel.refresh()
        self.preview_panel.set_project(self.timeline_workspace.project)
        self.on_log("Clip audio/effect settings saved.")

    def refresh_storyboard(self):
        self.storyboard_panel.story = load_story(self.script_panel.project) if self.script_panel.project else StoryProject()
        self.storyboard_panel.refresh()

    def import_media(self, paths):
        self.media_panel.import_paths(paths)

    def stop_playback(self):
        self.timeline_workspace.stop_playback()
