"""Interactive software-3D visual simulation workspace.

This panel visualizes synthetic scenario data only. It is not a hardware
monitor, 3D renderer, medical device interface, or actuator controller.
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from .scene3d import draw_scene\n\nfrom filmtool.visual_simulation import (
    CAMERAS, SCENARIOS, build_visual_scene, playback_time, sample_animation,
)


class VisualSimulationPanel(ttk.Frame):
    """Canvas-based device schematic with deterministic timeline playback."""

    def __init__(self, master, on_log=None):
        super().__init__(master, padding=8)
        self.on_log = on_log or (lambda message: None)
        self.scene = build_visual_scene()
        self.position = 0.0
        self.speed = 1.0
        self.playing = False
        self._after_id = None
        self._last_tick = None

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Scenario").pack(side="left", padx=(0, 4))
        self.scenario = tk.StringVar(value="normal_operation")
        picker = ttk.Combobox(bar, textvariable=self.scenario, values=SCENARIOS,
                              state="readonly", width=24)
        picker.pack(side="left", padx=3)
        picker.bind("<<ComboboxSelected>>", self._scenario_changed)
        ttk.Label(bar, text="Camera").pack(side="left", padx=(10, 4))
        self.camera = tk.StringVar(value="three_quarter_product")
        camera_picker = ttk.Combobox(bar, textvariable=self.camera, values=tuple(CAMERAS),
                                     state="readonly", width=23)
        camera_picker.pack(side="left", padx=3)
        camera_picker.bind("<<ComboboxSelected>>", self._camera_changed)

        transport = ttk.Frame(self)
        transport.pack(fill="x", pady=(8, 4))
        self.play_button = ttk.Button(transport, text="Play", command=self.toggle_play)
        self.play_button.pack(side="left", padx=2)
        ttk.Button(transport, text="Reset", command=self.reset).pack(side="left", padx=2)
        ttk.Label(transport, text="Speed").pack(side="left", padx=(12, 4))
        self.speed_var = tk.StringVar(value="1×")
        speed_picker = ttk.Combobox(transport, textvariable=self.speed_var,
                                    values=("0.25×", "0.5×", "1×", "2×", "4×"),
                                    state="readonly", width=7)
        speed_picker.pack(side="left")
        speed_picker.bind("<<ComboboxSelected>>", self._speed_changed)
        self.time_label = tk.StringVar(value="00:00.0 / 00:06.0")
        ttk.Label(transport, textvariable=self.time_label).pack(side="right", padx=8)

        self.canvas = tk.Canvas(self, height=390, background="#0b1220",
                                highlightthickness=1, highlightbackground="#33465f")
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.canvas.bind("<Configure>", lambda _event: self._draw())
        self.timeline = tk.Canvas(self, height=64, background="#111c2e",
                                  highlightthickness=0)
        self.timeline.pack(fill="x", pady=(4, 0))
        self.status = tk.StringVar(value="SYNTHETIC SIMULATION · NO HARDWARE CONNECTED")
        ttk.Label(self, textvariable=self.status).pack(fill="x", pady=(6, 0))
        self._draw()

    def _scenario_changed(self, _event=None):
        self.pause()
        self.scene = build_visual_scene(self.scenario.get(), self.camera.get())
        self.position = 0.0
        self._draw()

    def _camera_changed(self, _event=None):
        self.scene = build_visual_scene(self.scenario.get(), self.camera.get())
        self._draw()

    def _speed_changed(self, _event=None):
        self.speed = float(self.speed_var.get().replace("×", ""))

    def toggle_play(self):
        if self.playing:
            self.pause()
        else:
            if self.position >= self.scene["duration_seconds"]:
                self.position = 0.0
            self.playing = True
            self.play_button.configure(text="Pause")
            self._schedule_tick()

    def _schedule_tick(self):
        if not self.playing:
            return
        self._after_id = self.after(50, self._tick)

    def _tick(self):
        if not self.playing:
            return
        step = 0.05 * self.speed
        self.position = playback_time(self.position + step, 1.0,
                                      self.scene["duration_seconds"])
        self._draw()
        if self.position >= self.scene["duration_seconds"]:
            self.pause()
        else:
            self._schedule_tick()

    def pause(self):
        self.playing = False
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self.play_button.configure(text="Play")

    def reset(self):
        self.pause()
        self.position = 0.0
        self._draw()

    def _draw(self):
        if not hasattr(self, "canvas"):
            return
        draw_scene(self.canvas, self.scene, self.position)
        self.time_label.set(
            f"{self.position:04.1f}s / {self.scene['duration_seconds']:04.1f}s"
        )
        self._draw_timeline()

    def _draw_timeline(self):
        self.timeline.delete("all")
        width = max(self.timeline.winfo_width(), 520)
        duration = self.scene["duration_seconds"]
        left, right = 18, width - 18
        y = 27
        self.timeline.create_line(left, y, right, y, fill="#64748b", width=3)
        for event in self.scene["events"]:
            x = left + (right-left) * event["time"] / duration
            color = {"normal": "#55d68b", "acknowledged": "#55d68b",
                     "warning": "#ffad42", "fault": "#ef6262",
                     "denied": "#ef6262", "offline": "#94a3b8"}.get(event["status"], "#60a5fa")
            self.timeline.create_oval(x-5, y-5, x+5, y+5, fill=color, outline="")
            self.timeline.create_text(x, 43, text=event["label"], fill="#cbd5e1",
                                      font=("TkDefaultFont", 7), anchor="n", width=110)
        marker = left + (right-left) * self.position / duration
        self.timeline.create_line(marker, 8, marker, 36, fill="#ffffff", width=2)

    def destroy(self):
        self.pause()
        super().destroy()
