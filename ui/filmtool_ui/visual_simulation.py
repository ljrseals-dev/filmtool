"""Interactive, renderer-neutral 2D visual simulation workspace.

This panel visualizes synthetic scenario data only. It is not a hardware
monitor, 3D renderer, medical device interface, or actuator controller.
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from filmtool.visual_simulation import (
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
            self._last_tick = self.winfo_toplevel().tk.call("after", "info")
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
        canvas = self.canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 520)
        height = max(canvas.winfo_height(), 300)
        cx, cy = width * 0.48, height * 0.51
        radius = min(width * 0.25, height * 0.36, 135)
        state = sample_animation(self.scene, self.position)
        angle = math.radians(state["carousel_rotation_degrees"])
        canvas.create_text(18, 16, anchor="nw", fill="#93c5fd",
                           text=f"{self.scenario.get().replace('_', ' ').upper()}  ·  {self.camera.get()}")
        # Illustrative enclosure and carousel, not a measured product model.
        canvas.create_rounded_rectangle = None
        canvas.create_oval(cx-radius-24, cy-radius-24, cx+radius+24, cy+radius+24,
                           fill="#263746", outline="#8aa0b5", width=3)
        canvas.create_oval(cx-radius, cy-radius, cx+radius, cy+radius,
                           fill="#87939b", outline="#d3dde5", width=2)
        for index in range(8):
            a = angle + index * math.tau / 8
            px, py = cx + math.cos(a) * radius * 0.69, cy + math.sin(a) * radius * 0.69
            canvas.create_oval(px-15, py-15, px+15, py+15,
                               fill="#263746", outline="#d5e2ea", width=2)
        canvas.create_oval(cx-24, cy-24, cx+24, cy+24,
                           fill="#8fc9d8", outline="#d8f3fa", width=2)
        door = state["door_open_fraction"]
        dx = cx + radius + 32 + door * 42
        canvas.create_line(cx+radius+15, cy, dx, cy-70*door,
                           fill="#60a5fa", width=8)
        color = "#55d68b"
        if self.scenario.get() in ("environmental_warning", "unauthorized_action"):
            color = "#ffad42"
        if self.scenario.get() == "sensor_failure":
            color = "#ef6262"
        canvas.create_oval(cx-9, cy-radius-52, cx+9, cy-radius-34,
                           fill=color, outline="")
        canvas.create_text(cx, cy+radius+58, fill="#cbd5e1",
                           text="ILLUSTRATIVE DEVICE SCHEMATIC · NOT HARDWARE")
        self.time_label.set(f"{self.position:04.1f}s / {self.scene['duration_seconds']:04.1f}s")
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
