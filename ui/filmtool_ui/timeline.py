"""Interactive Tkinter timeline workspace backed by the OTIO project model."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import opentimelineio as otio

from filmtool.editor import move_clip, timeline_inventory
from filmtool.timeline_session import TimelineSession
from filmtool.nle_ops import item_from_clip


LEFT = 112
TOP = 42
TRACK_HEIGHT = 58


def format_timecode(seconds: float, fps: float) -> str:
    """Format a non-negative timeline position as HH:MM:SS:FF."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    frames = max(0, round(max(0.0, seconds) * fps))
    whole_seconds, frame = divmod(frames, round(fps))
    hours, remainder = divmod(whole_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}:{frame:02d}"


class TimelinePanel(ttk.Frame):
    """Timeline view with session-backed editing, ripple delete and undo/redo."""

    def __init__(self, master, on_change=None, on_selection=None):
        super().__init__(master)
        self.project = None
        self.session = None
        self.on_change = on_change
        self.on_selection = on_selection
        self.selected_clip_id = None
        self.selected_clip_ids = []
        self.playhead_seconds = 0.0
        self.zoom = 80.0
        self._clip_boxes = {}
        self._drag_origin = None

        toolbar = ttk.Frame(self, padding=(8, 5))
        toolbar.pack(fill="x")
        self.selection_label = ttk.Label(toolbar, text="No clip selected")
        self.selection_label.pack(side="left", padx=(0, 10))
        self.undo_button = ttk.Button(toolbar, text="Undo", command=self.undo, state="disabled")
        self.undo_button.pack(side="left", padx=2)
        self.redo_button = ttk.Button(toolbar, text="Redo", command=self.redo, state="disabled")
        self.redo_button.pack(side="left", padx=2)
        ttk.Button(toolbar, text="Split at playhead", command=self.split_selected).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Ripple delete", command=self.ripple_delete_selected).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Move earlier", command=lambda: self.nudge(-1)).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Move later", command=lambda: self.nudge(1)).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Add video track", command=lambda: self.add_track("video")).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Add audio track", command=lambda: self.add_track("audio")).pack(side="left", padx=2)
        self.lock_button = ttk.Button(toolbar, text="Lock track", command=self.toggle_lock)
        self.lock_button.pack(side="left", padx=2)
        self.visibility_button = ttk.Button(toolbar, text="Hide track", command=self.toggle_visibility)
        self.visibility_button.pack(side="left", padx=2)
        self.mute_button = ttk.Button(toolbar, text="Mute track", command=self.toggle_mute)
        self.mute_button.pack(side="left", padx=2)
        self.solo_button = ttk.Button(toolbar, text="Solo track", command=self.toggle_solo)
        self.solo_button.pack(side="left", padx=2)
        self.link_button = ttk.Button(toolbar, text="Link selected A/V", command=self.link_selected_av, state="disabled")
        self.link_button.pack(side="left", padx=2)
        self.unlink_button = ttk.Button(toolbar, text="Unlink A/V", command=self.unlink_selected_av, state="disabled")
        self.unlink_button.pack(side="left", padx=2)

        nlebar = ttk.Frame(self, padding=(8, 0, 8, 5))
        nlebar.pack(fill="x")
        ttk.Label(nlebar, text="NLE delta (frames)").pack(side="left")
        self.nle_delta = tk.IntVar(value=1)
        ttk.Spinbox(nlebar, from_=-100000, to=100000, width=7, textvariable=self.nle_delta).pack(side="left", padx=4)
        ttk.Button(nlebar, text="Roll", command=self.nle_roll).pack(side="left", padx=2)
        ttk.Button(nlebar, text="Slip", command=self.nle_slip).pack(side="left", padx=2)
        ttk.Button(nlebar, text="Slide", command=self.nle_slide).pack(side="left", padx=2)
        ttk.Button(nlebar, text="Ripple trim tail", command=self.nle_ripple_trim).pack(side="left", padx=2)
        ttk.Button(nlebar, text="Insert at playhead", command=lambda: self.nle_insert(False)).pack(side="left", padx=2)
        ttk.Button(nlebar, text="Overwrite at playhead", command=lambda: self.nle_insert(True)).pack(side="left", padx=2)

        trimbar = ttk.Frame(self, padding=(8, 0, 8, 5))
        trimbar.pack(fill="x")
        ttk.Label(trimbar, text="Trim in (frames)").pack(side="left")
        self.trim_start = tk.IntVar(value=0)
        self.trim_end = tk.IntVar(value=1)
        ttk.Spinbox(trimbar, from_=0, to=10000000, width=8, textvariable=self.trim_start).pack(side="left", padx=4)
        ttk.Label(trimbar, text="out").pack(side="left")
        ttk.Spinbox(trimbar, from_=1, to=10000000, width=8, textvariable=self.trim_end).pack(side="left", padx=4)
        ttk.Button(trimbar, text="Apply trim", command=self.apply_trim).pack(side="left", padx=4)
        self.timecode_label = ttk.Label(trimbar, text="00:00:00:00")
        self.timecode_label.pack(side="left", padx=12)
        ttk.Label(trimbar, text="Zoom").pack(side="right")
        self.zoom_var = tk.DoubleVar(value=self.zoom)
        ttk.Scale(trimbar, from_=24, to=240, variable=self.zoom_var, command=self._zoom_changed, length=130).pack(side="right", padx=5)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 5))
        self.canvas = tk.Canvas(body, height=300, background="#171b22", highlightthickness=0)
        self.hscroll = ttk.Scrollbar(body, orient="horizontal", command=self.canvas.xview)
        self.vscroll = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=self.hscroll.set, yscrollcommand=self.vscroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vscroll.grid(row=0, column=1, sticky="ns")
        self.hscroll.grid(row=1, column=0, sticky="ew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Control-z>", self._undo_key)
        self.canvas.bind("<Control-y>", self._redo_key)
        self.status = ttk.Label(self, text="Open or create a project to edit its timeline.", padding=(8, 2))
        self.status.pack(fill="x")

    def set_project(self, project) -> None:
        self.project = project
        self.session = TimelineSession(project) if project is not None else None
        self.selected_clip_id = None
        self.selected_clip_ids = []
        self.playhead_seconds = 0.0
        self._update_history_controls()
        self.refresh()

    def _undo_key(self, _event):
        self.undo()
        return "break"

    def _redo_key(self, _event):
        self.redo()
        return "break"

    def _update_history_controls(self) -> None:
        self.undo_button.configure(state="normal" if self.session and self.session.can_undo else "disabled")
        self.redo_button.configure(state="normal" if self.session and self.session.can_redo else "disabled")

    def _apply(self, operation: str, *args, **kwargs):
        if self.session is None:
            raise ValueError("open a project first")
        result = self.session.apply(operation, *args, **kwargs)
        self._update_history_controls()
        return result

    def undo(self) -> None:
        if self.session is None or not self.session.undo():
            self.status.configure(text="Nothing to undo.")
            return
        if self.selected_clip_id and not any(
            item.clip_id == self.selected_clip_id for item in timeline_inventory(self.project)
        ):
            self.selected_clip_id = None
        self.status.configure(text="Timeline edit undone.")
        self._notify()

    def redo(self) -> None:
        if self.session is None or not self.session.redo():
            self.status.configure(text="Nothing to redo.")
            return
        self.status.configure(text="Timeline edit redone.")
        self._notify()

    def _zoom_changed(self, value) -> None:
        self.zoom = float(value)
        self.refresh()

    def _track_duration(self, track) -> float:
        return sum(item.duration().to_seconds() for item in track)

    def _clip_start(self, track, item_index: int) -> float:
        return sum(track[i].duration().to_seconds() for i in range(item_index))

    def refresh(self) -> None:
        self.canvas.delete("all")
        self._clip_boxes = {}
        if self.project is None or self.project.timeline is None:
            self.canvas.create_text(18, 18, anchor="nw", fill="#aab4c0", text="No project loaded")
            self.canvas.configure(scrollregion=(0, 0, 900, 320))
            self._update_history_controls()
            return
        timeline = self.project.timeline
        inventory = timeline_inventory(self.project)
        by_position = {(item.track_index, item.item_index): item for item in inventory}
        longest = max((self._track_duration(t) for t in timeline.tracks), default=0.0)
        width = max(900, LEFT + int(longest * self.zoom) + 120)
        height = max(320, TOP + len(timeline.tracks) * TRACK_HEIGHT + 30)
        for second in range(int(longest) + 2):
            x = LEFT + second * self.zoom
            self.canvas.create_line(x, 22, x, height, fill="#303844", dash=(2, 4))
            self.canvas.create_text(x + 3, 10, anchor="nw", fill="#aab4c0", text=f"{second}s")
        for track_index, track in enumerate(timeline.tracks):
            y = TOP + track_index * TRACK_HEIGHT
            self.canvas.create_text(6, y + 17, anchor="w", fill="#dce3eb", text=track.name)
            self.canvas.create_line(LEFT, y + TRACK_HEIGHT - 4, width, y + TRACK_HEIGHT - 4, fill="#303844")
            settings = track.metadata.get("filmtool") or {}
            if not hasattr(settings, "get"):
                settings = {}
            if settings.get("locked") is True:
                self.canvas.create_text(6, y + 36, anchor="w", fill="#d29922", text="LOCKED")
            if settings.get("visible", True) is False:
                self.canvas.create_text(6, y + 49, anchor="w", fill="#d29922", text="HIDDEN")
            cursor = 0.0
            for item_index, item in enumerate(track):
                duration = item.duration().to_seconds()
                x1 = LEFT + cursor * self.zoom
                x2 = max(x1 + 3, LEFT + (cursor + duration) * self.zoom)
                if isinstance(item, otio.schema.Clip):
                    location = by_position.get((track_index, item_index))
                    if location is None:
                        cursor += duration
                        continue
                    selected = location.clip_id in self.selected_clip_ids or location.clip_id == self.selected_clip_id
                    fill = "#245f9e" if selected else ("#326b58" if track.kind == otio.schema.TrackKind.Audio else "#465b83")
                    outline = "#f0c674" if selected else "#7890b5"
                    self.canvas.create_rectangle(x1, y + 5, x2, y + 43, fill=fill, outline=outline, width=2 if selected else 1, tags=("clip", f"clip:{location.clip_id}"))
                    label = item.name or location.clip_id[:8]
                    self.canvas.create_text(x1 + 5, y + 13, anchor="nw", fill="white", text=label[:28], tags=("clip", f"clip:{location.clip_id}"))
                    self._clip_boxes[location.clip_id] = (track_index, item_index, cursor, cursor + duration)
                elif isinstance(item, otio.schema.Gap):
                    self.canvas.create_rectangle(x1, y + 10, x2, y + 38, fill="#252b34", outline="#3b4653", dash=(3, 3))
                cursor += duration
        play_x = LEFT + self.playhead_seconds * self.zoom
        self.canvas.create_line(play_x, 20, play_x, height, fill="#f85149", width=2, tags=("playhead",))
        self.canvas.configure(scrollregion=(0, 0, width, height))
        self.timecode_label.configure(text=format_timecode(self.playhead_seconds, self.project.fps))
        self._update_selection_label()
        self._update_history_controls()

    def _update_selection_label(self) -> None:
        if not self.selected_clip_id or self.project is None:
            self.selection_label.configure(text="No clip selected")
            self.link_button.state(["disabled"])
            self.unlink_button.state(["disabled"])
            for button in (self.mute_button, self.solo_button, self.visibility_button, self.lock_button):
                button.state(["disabled"])
            return
        entry = next((x for x in timeline_inventory(self.project) if x.clip_id == self.selected_clip_id), None)
        if entry is None:
            self.selected_clip_id = None
            self.selected_clip_ids = []
            self.selection_label.configure(text="No clip selected")
            self.link_button.state(["disabled"])
            self.unlink_button.state(["disabled"])
            for button in (self.mute_button, self.solo_button, self.visibility_button, self.lock_button):
                button.state(["disabled"])
            return
        selected_entries = [x for x in timeline_inventory(self.project) if x.clip_id in self.selected_clip_ids]
        if len(selected_entries) > 1:
            self.selection_label.configure(text=f"{len(selected_entries)} clips selected")
        else:
            self.selection_label.configure(text=f"{entry.name or entry.clip_id[:8]} · {entry.duration_frames} frames")
        self.link_button.state(["!disabled"] if len(selected_entries) == 2 else ["disabled"])
        try:
            from filmtool.linked import linked_clip_ids
            self.unlink_button.state(["!disabled"] if len(linked_clip_ids(self.project, entry.clip_id)) == 2 else ["disabled"])
        except (ValueError, KeyError):
            self.unlink_button.state(["disabled"])
        self.mute_button.state(["!disabled"])
        self.solo_button.state(["!disabled"])
        self.lock_button.state(["!disabled"])
        track = self.project.timeline.tracks[entry.track_index]
        self.visibility_button.state(["!disabled"] if track.kind == otio.schema.TrackKind.Video else ["disabled"])
        raw_settings = track.metadata.get("filmtool")
        settings = {} if raw_settings is None else raw_settings
        if not hasattr(settings, "get"):
            settings = {}
        muted, solo = settings.get("muted", False), settings.get("solo", False)
        if type(muted) is not bool or type(solo) is not bool:
            self.mute_button.state(["disabled"])
            self.solo_button.state(["disabled"])
            self.status.configure(text="Invalid track mute/solo metadata; controls disabled.")
        else:
            self.mute_button.configure(text="Unmute track" if muted else "Mute track")
            self.solo_button.configure(text="Unsolo track" if solo else "Solo track")
        visible = settings.get("visible", True)
        self.visibility_button.configure(text="Hide track" if visible is True else "Show track")
        self.trim_start.set(0)
        self.trim_end.set(entry.duration_frames)
        self.lock_button.configure(text="Unlock track" if self._is_locked(entry.track_index) else "Lock track")

    def _is_locked(self, track_index: int) -> bool:
        settings = self.project.timeline.tracks[track_index].metadata.get("filmtool")
        return bool(settings.get("locked")) if settings is not None and hasattr(settings, "get") else False

    def _on_click(self, event) -> None:
        if self.project is None:
            return
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self.playhead_seconds = max(0.0, (x - LEFT) / self.zoom)
        selected = None
        for item_id in self.canvas.find_overlapping(x, y, x, y):
            for tag in self.canvas.gettags(item_id):
                if tag.startswith("clip:"):
                    selected = tag[5:]
                    break
            if selected:
                break
        if event.state & 0x0001 and selected:
            if selected in self.selected_clip_ids:
                self.selected_clip_ids.remove(selected)
            else:
                self.selected_clip_ids.append(selected)
            self.selected_clip_id = selected if selected in self.selected_clip_ids else (self.selected_clip_ids[-1] if self.selected_clip_ids else None)
        else:
            self.selected_clip_id = selected
            self.selected_clip_ids = [selected] if selected else []
        self._drag_origin = (selected, x, y) if selected else None
        self.refresh()
        if self.on_selection:
            self.on_selection(self.selected_clip_id)

    def _on_drag(self, event) -> None:
        if self._drag_origin and self._drag_origin[0]:
            self.status.configure(text="Release over a track to move the selected clip.")

    def _on_release(self, event) -> None:
        if self.project is None or not self._drag_origin or not self._drag_origin[0]:
            self._drag_origin = None
            return
        clip_id, start_x, start_y = self._drag_origin
        self._drag_origin = None
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        if abs(x - start_x) < 8 and abs(y - start_y) < 8:
            return
        target_track = int((y - TOP) // TRACK_HEIGHT)
        if not 0 <= target_track < len(self.project.timeline.tracks):
            self.refresh()
            return
        target_time = max(0.0, (x - LEFT) / self.zoom)
        target_frame = round(target_time * self.project.fps)
        try:
            self._apply("move_clip_to_frame", clip_id, target_track, target_frame)
            self.status.configure(text="Clip moved; source media was not modified.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Move rejected: {exc}")
            self.refresh()

    def split_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before splitting.")
            return
        track = self.project.timeline.tracks[entry.track_index]
        offset = round((self.playhead_seconds - self._clip_start(track, entry.item_index)) * self.project.fps)
        try:
            self._apply("split_clip", entry.clip_id, offset)
            self.status.configure(text="Clip split at the playhead.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Split rejected: {exc}")

    def ripple_delete_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before ripple deleting.")
            return
        try:
            self._apply("ripple_delete_clip", entry.clip_id)
            self.selected_clip_id = None
            self.selected_clip_ids = []
            self.status.configure(text="Clip removed; following items closed the gap.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Ripple delete rejected: {exc}")

    def apply_trim(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before trimming.")
            return
        try:
            self._apply("trim_clip", entry.clip_id, self.trim_start.get(), self.trim_end.get())
            self.status.configure(text="Source range trimmed; original media preserved.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Trim rejected: {exc}")

    def nudge(self, direction: int) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before moving it.")
            return
        try:
            self._apply("move_clip", entry.clip_id, entry.track_index, entry.item_index + direction)
            self.status.configure(text="Clip order updated.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Move rejected: {exc}")

    def add_track(self, kind: str) -> None:
        if self.project is None:
            self.status.configure(text="Open a project first.")
            return
        prefix = "V" if kind == "video" else "A"
        names = {track.name for track in self.project.timeline.tracks}
        number = 1
        while f"{prefix}{number}" in names:
            number += 1
        try:
            self._apply("add_track", f"{prefix}{number}", kind)
            self.status.configure(text=f"Added {kind} track {prefix}{number}.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Track creation failed: {exc}")

    def toggle_visibility(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a video clip to change track visibility.")
            return
        track = self.project.timeline.tracks[entry.track_index]
        if track.kind != otio.schema.TrackKind.Video:
            self.status.configure(text="Visibility applies only to video tracks.")
            return
        settings = track.metadata.get("filmtool") or {}
        if not hasattr(settings, "get"):
            self.status.configure(text="Invalid track metadata; refusing to change visibility.")
            return
        visible = settings.get("visible", True)
        if type(visible) is not bool:
            self.status.configure(text="Invalid visibility metadata; refusing to change track state.")
            return
        try:
            self._apply("set_track_visible", entry.track_index, not visible)
            self.status.configure(text="Video track visibility updated.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Visibility change failed: {exc}")

    def toggle_mute(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before muting its track.")
            return
        track = self.project.timeline.tracks[entry.track_index]
        settings = track.metadata.get("filmtool")
        settings = {} if settings is None else settings
        if not hasattr(settings, "get"):
            self.status.configure(text="Invalid track metadata; refusing to change mute state.")
            return
        current = settings.get("muted", False)
        if type(current) is not bool:
            self.status.configure(text="Invalid mute metadata; refusing to change track state.")
            return
        try:
            self._apply("set_track_audio_state", entry.track_index, muted=not current)
            self.status.configure(text="Track mute state updated.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Track mute failed: {exc}")

    def toggle_solo(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip before soloing its track.")
            return
        track = self.project.timeline.tracks[entry.track_index]
        settings = track.metadata.get("filmtool") or {}
        if not hasattr(settings, "get"):
            self.status.configure(text="Invalid track metadata; refusing to change solo state.")
            return
        current = settings.get("solo", False)
        if type(current) is not bool:
            self.status.configure(text="Invalid solo metadata; refusing to change track state.")
            return
        try:
            self._apply("set_track_audio_state", entry.track_index, solo=not current)
            self.status.configure(text="Track solo state updated.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Track solo failed: {exc}")

    def toggle_lock(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a clip to lock or unlock its track.")
            return
        try:
            self._apply("set_track_locked", entry.track_index, not self._is_locked(entry.track_index))
            self.status.configure(text="Track lock state updated.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Track lock failed: {exc}")

    def _run_nle(self, operation, *args):
        try:
            self._apply(operation, *args)
            self.status.configure(text="NLE edit applied.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"NLE edit rejected: {exc}")
            self.refresh()

    def nle_roll(self):
        entry = self._selected_entry()
        if entry is not None:
            self._run_nle("roll_edit", entry.track_index, entry.item_index, self.nle_delta.get())

    def nle_slip(self):
        entry = self._selected_entry()
        if entry is not None:
            self._run_nle("slip_edit", entry.track_index, entry.item_index, self.nle_delta.get())

    def nle_slide(self):
        entry = self._selected_entry()
        if entry is not None:
            self._run_nle("slide_edit", entry.track_index, entry.item_index, self.nle_delta.get())

    def nle_ripple_trim(self):
        entry = self._selected_entry()
        if entry is not None:
            self._run_nle("nle_ripple_trim", entry.track_index, entry.item_index, "tail", self.nle_delta.get())

    def nle_insert(self, overwrite):
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a source clip first.")
            return
        try:
            source = self.project.timeline.tracks[entry.track_index][entry.item_index]
            new_item = item_from_clip(source, float(self.project.fps))
            at_frame = round(self.playhead_seconds * self.project.fps)
            operation = "overwrite_edit" if overwrite else "insert_edit"
            self._run_nle(operation, entry.track_index, at_frame, new_item)
        except Exception as exc:
            self.status.configure(text=f"Insert/overwrite rejected: {exc}")

    def link_selected_av(self) -> None:
        """Link exactly one selected video clip and one selected audio clip."""
        if self.project is None or len(self.selected_clip_ids) != 2:
            self.status.configure(text="Select exactly one video clip and one audio clip (Shift-click).")
            return
        entries = [next((x for x in timeline_inventory(self.project) if x.clip_id == clip_id), None) for clip_id in self.selected_clip_ids]
        if any(x is None for x in entries):
            self.status.configure(text="Selection is stale; refresh the timeline.")
            return
        video = [x for x in entries if self.project.timeline.tracks[x.track_index].kind == otio.schema.TrackKind.Video]
        audio = [x for x in entries if self.project.timeline.tracks[x.track_index].kind == otio.schema.TrackKind.Audio]
        if len(video) != 1 or len(audio) != 1:
            self.status.configure(text="Link requires exactly one video and one audio clip.")
            return
        try:
            self._apply("link_av", video[0].clip_id, audio[0].clip_id)
            self.status.configure(text="Audio/video clips linked. Shift-click both clips to select them.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Link rejected: {exc}")

    def unlink_selected_av(self) -> None:
        """Remove the selected clip's persisted A/V association."""
        entry = self._selected_entry()
        if entry is None:
            self.status.configure(text="Select a linked clip before unlinking.")
            return
        try:
            self._apply("unlink_av", entry.clip_id)
            self.status.configure(text="Audio/video link removed; clip placement is unchanged.")
            self._notify()
        except Exception as exc:
            self.status.configure(text=f"Unlink rejected: {exc}")

    def _selected_entry(self):
        if self.project is None or not self.selected_clip_id:
            return None
        return next((x for x in timeline_inventory(self.project) if x.clip_id == self.selected_clip_id), None)

    def _notify(self) -> None:
        self.refresh()
        if self.on_selection:
            self.on_selection(self.selected_clip_id)
        if self.on_change:
            self.on_change()
