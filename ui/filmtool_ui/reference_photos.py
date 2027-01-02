"""Interactive Tk reference-photo board backed by the public workspace API."""
from __future__ import annotations

import tkinter as tk
import uuid
from copy import deepcopy
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from filmtool import ReferencePhotoWorkspace

try:
    from PIL import Image, ImageTk
except ImportError:  # Pillow is optional; Tk's PNG loader remains available.
    Image = ImageTk = None


class ReferencePhotoPanel(ttk.Frame):
    """Project-bound photo board with drag positioning and transform controls."""

    def __init__(self, master, on_log=None):
        super().__init__(master, padding=8)
        self.project = None
        self.workspace = None
        self.on_log = on_log or (lambda message: None)
        self._preview = None
        self._preview_size = (1, 1)
        self._preview_scale = 1.0
        self._canvas_origin = (0, 0)
        self._drag = None
        self._resize_drag = None
        self._crop_drag = None
        self._perspective_drag = None
        self._perspective_candidate = None
        self._alignment_guides = (None, None)
        self._updating = False
        self._undo_stack = []
        self._redo_stack = []
        self.snap_to_grid = tk.BooleanVar(value=False)
        self.edit_crop = tk.BooleanVar(value=False)
        self._crop_vars = {
            "x": tk.StringVar(value="0"),
            "y": tk.StringVar(value="0"),
            "width": tk.StringVar(value="1"),
            "height": tk.StringVar(value="1"),
        }
        self._perspective_vars = {
            f"p{point}{axis}": tk.StringVar(value=str(value))
            for point, pair in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))
            for axis, value in zip(("x", "y"), pair)
        }
        self._vars = {
            "x": tk.StringVar(value="0"),
            "y": tk.StringVar(value="0"),
            "scale": tk.StringVar(value="1"),
            "rotation_degrees": tk.StringVar(value="0"),
            "opacity": tk.StringVar(value="1"),
        }

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Import reference photos", command=self.import_photos).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Refresh", command=self.refresh).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Export board PNG", command=self.export_board).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Undo", command=self.undo_transform).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Redo", command=self.redo_transform).pack(side="left", padx=2)
        ttk.Checkbutton(toolbar, text="Snap 10 px", variable=self.snap_to_grid).pack(side="left", padx=4)
        ttk.Checkbutton(toolbar, text="Edit crop", variable=self.edit_crop,
                        command=self._render_preview).pack(side="left", padx=4)
        self.status = tk.StringVar(value="Open a project to create a reference-photo board.")
        ttk.Label(toolbar, textvariable=self.status).pack(side="right", padx=6)

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(body, padding=4)
        right = ttk.Frame(body, padding=8)
        body.add(left, weight=4)
        body.add(right, weight=1)

        self.canvas = tk.Canvas(left, background="#0b1220", highlightthickness=1,
                                highlightbackground="#33465f", width=850, height=600)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_motion)
        self.canvas.bind("<ButtonRelease-1>", self._drag_end)
        self.canvas.bind("<Configure>", lambda _event: self._schedule_preview())

        ttk.Label(right, text="REFERENCE LAYERS").pack(anchor="w")
        self.layers = tk.Listbox(right, height=12, exportselection=False)
        self.layers.pack(fill="x", pady=(4, 10))
        self.layers.bind("<<ListboxSelect>>", self._select_layer)

        ttk.Label(right, text="TRANSFORM").pack(anchor="w")
        labels = (("x", "X position (px)"), ("y", "Y position (px)"),
                  ("scale", "Scale"), ("rotation_degrees", "Rotation (°)"),
                  ("opacity", "Opacity (0–1)"))
        for key, label in labels:
            ttk.Label(right, text=label).pack(anchor="w", pady=(5, 1))
            entry = ttk.Entry(right, textvariable=self._vars[key], width=18)
            entry.pack(fill="x")
            entry.bind("<Return>", lambda _event: self.apply_transform())
        ttk.Button(right, text="Apply transform", command=self.apply_transform).pack(fill="x", pady=(10, 3))
        ttk.Button(right, text="Center selected", command=self.center_selected).pack(fill="x", pady=3)
        ttk.Separator(right).pack(fill="x", pady=8)
        ttk.Label(right, text="NORMALIZED CROP").pack(anchor="w")
        for key, label in (("x", "Left"), ("y", "Top"), ("width", "Width"), ("height", "Height")):
            ttk.Label(right, text=f"{label} (0–1)").pack(anchor="w", pady=(4, 1))
            ttk.Entry(right, textvariable=self._crop_vars[key], width=18).pack(fill="x")
        ttk.Button(right, text="Apply crop", command=self.apply_crop).pack(fill="x", pady=(8, 3))
        ttk.Button(right, text="Reset crop", command=self.reset_crop).pack(fill="x", pady=3)
        ttk.Separator(right).pack(fill="x", pady=8)
        ttk.Label(right, text="PERSPECTIVE REGISTRATION").pack(anchor="w")
        ttk.Label(right, text="Drag P1–P4 on the board when the layer is unrotated and uncropped; numeric controls remain available otherwise.", wraplength=210).pack(anchor="w")
        ttk.Label(right, text="Destination corners (normalized; 0–1 is image bounds)").pack(anchor="w")
        for point in range(4):
            line = ttk.Frame(right)
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=f"P{point + 1}").pack(side="left")
            for axis in ("x", "y"):
                ttk.Entry(line, textvariable=self._perspective_vars[f"p{point}{axis}"],
                          width=6).pack(side="left", padx=2)
        ttk.Button(right, text="Apply perspective", command=self.apply_perspective).pack(fill="x", pady=(6, 3))
        ttk.Button(right, text="Reset perspective", command=self.reset_perspective).pack(fill="x", pady=3)
        ttk.Label(
            right,
            text="Drag the selected layer on the board to reposition it. Original files are preserved; edits update project metadata only.",
            wraplength=210,
        ).pack(fill="x", pady=(12, 0))

    def set_project(self, project):
        self.project = project
        self.workspace = ReferencePhotoWorkspace(project.root) if project is not None else None
        self.refresh()

    def _selected_id(self):
        if self.workspace is None:
            return None
        selection = self.layers.curselection()
        if not selection:
            return None
        items = self.workspace.list_references()
        index = selection[0]
        return items[index]["id"] if index < len(items) else None

    def refresh(self):
        self.layers.delete(0, "end")
        if self.workspace is None:
            self.status.set("Open a project to create a reference-photo board.")
            self.canvas.delete("all")
            return
        items = self.workspace.list_references()
        for item in items:
            self.layers.insert("end", f'{item.get("label") or item["original_name"]} · {item["id"][:8]}')
        if items and not self.layers.curselection():
            self.layers.selection_set(0)
        self._load_selected()
        self._render_preview()
        self.status.set(f"{len(items)} reference layer(s) · drag to position")

    def import_photos(self):
        if self.workspace is None:
            self.status.set("Open a project first.")
            return
        paths = filedialog.askopenfilenames(
            parent=self, title="Import reference photos",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp"), ("All files", "*.*")],
        )
        if not paths:
            return
        try:
            for path in paths:
                self.workspace.import_photo(path)
            self.refresh()
            self.on_log(f"Imported {len(paths)} reference photo(s) without modifying originals.")
        except Exception as exc:
            messagebox.showerror("Reference photo import", str(exc), parent=self)

    def _current_transform(self, reference_id):
        item = next(
            (value for value in self.workspace.list_references() if value["id"] == reference_id),
            None,
        )
        if item is None:
            raise KeyError(reference_id)
        return deepcopy(item.get("transform", {}))

    def _update_transform(self, reference_id, **changes):
        """Persist a transform edit while retaining a reversible metadata snapshot."""
        before = self._current_transform(reference_id)
        self.workspace.update_transform(reference_id, **changes)
        self._undo_stack.append((reference_id, before))
        self._redo_stack.clear()
        self._load_selected()
        self._render_preview()

    def undo_transform(self):
        if self.workspace is None or not self._undo_stack:
            self.status.set("No reference-photo transform to undo.")
            return
        reference_id, previous = self._undo_stack.pop()
        current = self._current_transform(reference_id)
        self._redo_stack.append((reference_id, current))
        self.workspace.update_transform(reference_id, **previous)
        self._load_selected()
        self._render_preview()
        self.status.set("Reference-photo transform undone.")

    def redo_transform(self):
        if self.workspace is None or not self._redo_stack:
            self.status.set("No reference-photo transform to redo.")
            return
        reference_id, following = self._redo_stack.pop()
        current = self._current_transform(reference_id)
        self._undo_stack.append((reference_id, current))
        self.workspace.update_transform(reference_id, **following)
        self._load_selected()
        self._render_preview()
        self.status.set("Reference-photo transform redone.")

    def _select_layer(self, _event=None):
        self._load_selected()
        self._render_preview()

    def _load_selected(self):
        reference_id = self._selected_id()
        if reference_id is None:
            return
        item = next((value for value in self.workspace.list_references() if value["id"] == reference_id), None)
        if item is None:
            return
        transform = item.get("transform", {})
        self._updating = True
        try:
            for key, variable in self._vars.items():
                variable.set(str(transform.get(key, 1.0 if key in ("scale", "opacity") else 0.0)))
            crop = transform.get("crop") or (0.0, 0.0, 1.0, 1.0)
            for key, value in zip(("x", "y", "width", "height"), crop):
                self._crop_vars[key].set(str(value))
            quad = transform.get("perspective_quad") or ((0, 0), (1, 0), (1, 1), (0, 1))
            for point, pair in enumerate(quad):
                for axis, value in zip(("x", "y"), pair):
                    self._perspective_vars[f"p{point}{axis}"].set(str(value))
        finally:
            self._updating = False

    def apply_transform(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            self.status.set("Select a reference layer first.")
            return
        try:
            values = {key: float(variable.get()) for key, variable in self._vars.items()}
            self._update_transform(reference_id, **values)
            self._render_preview()
            self.status.set("Transform saved to project metadata.")
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid transform", str(exc), parent=self)

    def apply_crop(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            self.status.set("Select a reference layer first.")
            return
        try:
            crop = [float(self._crop_vars[key].get()) for key in ("x", "y", "width", "height")]
            self._update_transform(reference_id, crop=crop)
            self.status.set("Normalized crop saved to project metadata.")
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid crop", str(exc), parent=self)

    def reset_crop(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            return
        try:
            self._update_transform(reference_id, crop=None)
            self.status.set("Crop reset to the full image.")
        except Exception as exc:
            messagebox.showerror("Reset crop", str(exc), parent=self)

    def apply_perspective(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            self.status.set("Select a reference layer first.")
            return
        try:
            quad = [[float(self._perspective_vars[f"p{point}{axis}"].get())
                     for axis in ("x", "y")] for point in range(4)]
            self._update_transform(reference_id, perspective_quad=quad)
            self.status.set("Perspective registration saved; original photo preserved.")
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid perspective registration", str(exc), parent=self)

    def reset_perspective(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            return
        try:
            self._update_transform(reference_id, perspective_quad=None)
            self.status.set("Perspective registration reset.")
        except Exception as exc:
            messagebox.showerror("Reset perspective", str(exc), parent=self)

    def center_selected(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            return
        try:
            info = self.workspace.inspect_photo(reference_id)
            self._update_transform(
                reference_id, x=max(0, (1920 - info["width"]) / 2),
                y=max(0, (1080 - info["height"]) / 2),
            )
            self._load_selected()
            self._render_preview()
        except Exception as exc:
            messagebox.showerror("Center layer", str(exc), parent=self)

    def _render_preview(self):
        if self.workspace is None:
            return
        try:
            folder = self.project.root / ".filmtool" / "reference-photo-previews"
            folder.mkdir(parents=True, exist_ok=True)
            relative = Path(".filmtool") / "reference-photo-previews" / f"{uuid.uuid4().hex}.png"
            path = self.workspace.render_canvas(relative, width=1280, height=720,
                                                background=(18, 28, 44, 255))
            try:
                if Image is not None:
                    with Image.open(path) as source:
                        image = source.copy()
                    factor = min(1.0, max(1, self.canvas.winfo_width() - 16) / image.width,
                                 max(1, self.canvas.winfo_height() - 16) / image.height)
                    if factor < 1:
                        image = image.resize((max(1, round(image.width * factor)),
                                              max(1, round(image.height * factor))))
                    self._preview = ImageTk.PhotoImage(image)
                    self._preview_size = image.size
                    self._preview_scale = factor
                else:
                    self._preview = tk.PhotoImage(file=str(path))
                    factor = min(1.0, (self.canvas.winfo_width() - 16) / self._preview.width(),
                                 (self.canvas.winfo_height() - 16) / self._preview.height())
                    divisor = max(1, int(1 / factor))
                    if divisor > 1:
                        self._preview = self._preview.subsample(divisor, divisor)
                    self._preview_size = (self._preview.width(), self._preview.height())
                    self._preview_scale = self._preview.width() / 1280
            finally:
                path.unlink(missing_ok=True)
            self.canvas.delete("all")
            width, height = self._preview_size
            origin = (max(8, (self.canvas.winfo_width() - width) // 2),
                      max(8, (self.canvas.winfo_height() - height) // 2))
            self._canvas_origin = origin
            self.canvas.create_image(*origin, image=self._preview, anchor="nw", tags=("board",))
            self._draw_selection()
        except Exception as exc:
            self.status.set(f"Preview unavailable: {exc}")

    def _selection_bounds(self):
        reference_id = self._selected_id()
        if self.workspace is None or reference_id is None:
            return None
        item = next(value for value in self.workspace.list_references() if value["id"] == reference_id)
        info = self.workspace.inspect_photo(reference_id)
        transform = item["transform"]
        factor = self._preview_scale
        x = self._canvas_origin[0] + float(transform.get("x", 0)) * factor
        y = self._canvas_origin[1] + float(transform.get("y", 0)) * factor
        width = info["width"] * float(transform.get("scale", 1)) * factor
        height = info["height"] * float(transform.get("scale", 1)) * factor
        return x, y, x + width, y + height, info

    def _crop_rectangle(self, crop=None):
        bounds = self._selection_bounds()
        if bounds is None:
            return None
        x1, y1, _x2, _y2, info = bounds
        item = next(value for value in self.workspace.list_references()
                    if value["id"] == self._selected_id())
        transform = item["transform"]
        current = crop if crop is not None else (transform.get("crop") or (0.0, 0.0, 1.0, 1.0))
        scale = float(transform.get("scale", 1.0)) * self._preview_scale
        # The compositor anchors the cropped result at the layer's x/y position.
        # The crop overlay therefore starts at that origin; its size is the
        # normalized crop size multiplied by the original image dimensions.
        return (x1, y1,
                x1 + current[2] * info["width"] * scale,
                y1 + current[3] * info["height"] * scale)

    def _draw_crop_overlay(self, crop=None):
        rect = self._crop_rectangle(crop)
        if rect is None:
            return
        x1, y1, x2, y2 = rect
        self.canvas.create_rectangle(x1, y1, x2, y2, outline="#fbbf24",
                                     width=2, dash=(3, 2), tags=("selection", "crop-overlay"))
        self.canvas.create_rectangle(x2 - 6, y2 - 6, x2 + 6, y2 + 6,
                                     fill="#fbbf24", outline="#fff7ed",
                                     tags=("selection", "crop-handle"))

    def _draw_selection(self):
        try:
            if self.edit_crop.get():
                self._draw_crop_overlay()
                return
            bounds = self._selection_bounds()
            if bounds is not None:
                item = next(value for value in self.workspace.list_references()
                            if value["id"] == self._selected_id())
                transform = item.get("transform", {})
                if transform.get("perspective_quad") is not None:
                    self._draw_perspective_overlay(transform["perspective_quad"])
                    return
            if bounds is None:
                return
            x1, y1, x2, y2, _info = bounds
            self.canvas.create_rectangle(x1, y1, x2, y2, outline="#60a5fa",
                                         width=2, dash=(5, 3), tags=("selection",))
            self.canvas.create_oval(x1 - 4, y1 - 4, x1 + 4, y1 + 4, fill="#60a5fa",
                                    outline="", tags=("selection",))
            # Bottom-right grip preserves the source image's aspect ratio while resizing.
            self.canvas.create_rectangle(x2 - 6, y2 - 6, x2 + 6, y2 + 6,
                                         fill="#60a5fa", outline="#dbeafe",
                                         tags=("selection", "resize-handle"))
        except Exception:
            pass

    def _perspective_supported(self, transform):
        """The handle overlay is exact only for unrotated, uncropped layers."""
        return (abs(float(transform.get("rotation_degrees", 0.0))) < 1e-9
                and transform.get("crop") is None)

    def _draw_perspective_overlay(self, quad=None):
        bounds = self._selection_bounds()
        if bounds is None:
            return
        x1, y1, x2, y2, _info = bounds
        item = next(value for value in self.workspace.list_references()
                    if value["id"] == self._selected_id())
        transform = item.get("transform", {})
        if not self._perspective_supported(transform):
            self.canvas.create_rectangle(x1, y1, x2, y2, outline="#a78bfa",
                                         width=2, dash=(4, 3), tags=("selection",))
            return
        points = quad or transform.get("perspective_quad") or (
            (0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)
        )
        screen = [(x1 + float(px) * (x2 - x1), y1 + float(py) * (y2 - y1))
                  for px, py in points]
        coords = [coordinate for point in screen for coordinate in point]
        self.canvas.create_polygon(*coords, fill="", outline="#a78bfa", width=2,
                                   tags=("selection", "perspective-outline"))
        for index, (x, y) in enumerate(screen):
            self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6,
                                    fill="#c4b5fd", outline="#312e81", width=2,
                                    tags=("selection", f"perspective-handle-{index}"))
            self.canvas.create_text(x + 10, y - 10, text=f"P{index + 1}",
                                    fill="#ede9fe", anchor="sw",
                                    tags=("selection", "perspective-label"))

    def _drag_start(self, event):
        reference_id = self._selected_id()
        if reference_id is None:
            return
        if self.edit_crop.get():
            try:
                rect = self._crop_rectangle()
                if rect is not None:
                    x1, y1, x2, y2 = rect
                    # The preview displays the already-cropped raster anchored
                    # at the layer origin, so only the trailing corner is a
                    # truthful draggable crop boundary in this editing slice.
                    corner = "se"
                    hx, hy = x2, y2
                    if (event.x - hx) ** 2 + (event.y - hy) ** 2 <= 144:
                        item = next(value for value in self.workspace.list_references()
                                    if value["id"] == reference_id)
                        crop = item["transform"].get("crop") or [0.0, 0.0, 1.0, 1.0]
                        info = self.workspace.inspect_photo(reference_id)
                        self._crop_drag = (reference_id, corner, event.x, event.y,
                                           list(crop), info["width"], info["height"],
                                           float(item["transform"].get("scale", 1.0)))
                        self._drag = self._resize_drag = None
                        return
            except Exception:
                pass
            self._crop_drag = None
            return
        try:
            item = next(value for value in self.workspace.list_references()
                        if value["id"] == reference_id)
            transform = item.get("transform", {})
            quad = transform.get("perspective_quad")
            bounds = self._selection_bounds()
            if quad is not None and bounds is not None and self._perspective_supported(transform):
                x1, y1, x2, y2, _info = bounds
                points = [(x1 + float(px) * (x2 - x1), y1 + float(py) * (y2 - y1))
                          for px, py in quad]
                for index, (hx, hy) in enumerate(points):
                    if (event.x - hx) ** 2 + (event.y - hy) ** 2 <= 144:
                        self._perspective_drag = (reference_id, index, bounds, deepcopy(quad))
                        self._drag = self._resize_drag = None
                        return
        except Exception:
            pass
        self._perspective_drag = None
        try:
            bounds = self._selection_bounds()
            if bounds is not None:
                x1, y1, x2, y2, info = bounds
                if abs(event.x - x2) <= 10 and abs(event.y - y2) <= 10:
                    scale = float(self._vars["scale"].get() or 1)
                    self._resize_drag = (reference_id, x1, y1, info["width"], info["height"],
                                         scale, event.x, event.y)
                    self._drag = None
                    return
        except Exception:
            pass
        self._resize_drag = None
        self._drag = (reference_id, event.x, event.y,
                      float(self._vars["x"].get() or 0), float(self._vars["y"].get() or 0))

    def _aligned_position(self, reference_id, x, y):
        """Snap layer edges/centers to the board and peer-layer guides."""
        try:
            selected = next(item for item in self.workspace.list_references()
                            if item["id"] == reference_id)
            selected_info = self.workspace.inspect_photo(reference_id)
            scale = float(selected["transform"].get("scale", 1.0))
            width = selected_info["width"] * scale
            height = selected_info["height"] * scale
            tolerance = 8.0 / max(self._preview_scale, 0.0001)
            x_anchors = [x, x + width / 2, x + width]
            y_anchors = [y, y + height / 2, y + height]
            x_targets = [0.0, 640.0, 1280.0]
            y_targets = [0.0, 360.0, 720.0]
            for item in self.workspace.list_references():
                if item["id"] == reference_id:
                    continue
                info = self.workspace.inspect_photo(item["id"])
                transform = item.get("transform", {})
                other_scale = float(transform.get("scale", 1.0))
                ox, oy = float(transform.get("x", 0)), float(transform.get("y", 0))
                ow, oh = info["width"] * other_scale, info["height"] * other_scale
                x_targets.extend((ox, ox + ow / 2, ox + ow))
                y_targets.extend((oy, oy + oh / 2, oy + oh))
            x_matches = [(target - anchor, target)
                         for anchor in x_anchors for target in x_targets
                         if abs(target - anchor) <= tolerance]
            y_matches = [(target - anchor, target)
                         for anchor in y_anchors for target in y_targets
                         if abs(target - anchor) <= tolerance]
            x_delta = min(x_matches, key=lambda pair: abs(pair[0]), default=None)
            y_delta = min(y_matches, key=lambda pair: abs(pair[0]), default=None)
            guide_x = None if x_delta is None else self._canvas_origin[0] + x_delta[1] * self._preview_scale
            guide_y = None if y_delta is None else self._canvas_origin[1] + y_delta[1] * self._preview_scale
            self._alignment_guides = (guide_x, guide_y)
            return (x + (x_delta[0] if x_delta else 0),
                    y + (y_delta[0] if y_delta else 0))
        except Exception:
            self._alignment_guides = (None, None)
            return x, y

    def _draw_alignment_guides(self):
        guide_x, guide_y = self._alignment_guides
        if guide_x is not None:
            self.canvas.create_line(guide_x, self._canvas_origin[1],
                                    guide_x, self._canvas_origin[1] + self._preview_size[1],
                                    fill="#22d3ee", width=1, dash=(4, 3),
                                    tags=("selection", "alignment-guide"))
        if guide_y is not None:
            self.canvas.create_line(self._canvas_origin[0], guide_y,
                                    self._canvas_origin[0] + self._preview_size[0], guide_y,
                                    fill="#22d3ee", width=1, dash=(4, 3),
                                    tags=("selection", "alignment-guide"))

    def _drag_motion(self, event):
        if self._perspective_drag is not None:
            _reference_id, point, bounds, original = self._perspective_drag
            x1, y1, x2, y2, _info = bounds
            width, height = max(1.0, x2 - x1), max(1.0, y2 - y1)
            candidate = [list(pair) for pair in original]
            candidate[point] = [
                min(3.0, max(-2.0, (event.x - x1) / width)),
                min(3.0, max(-2.0, (event.y - y1) / height)),
            ]
            self._perspective_candidate = candidate[point]
            self.canvas.delete("selection")
            self._draw_perspective_overlay(candidate)
            return
        if self._crop_drag is not None:
            (reference_id, corner, start_x, start_y, original,
             source_width, source_height, scale) = self._crop_drag
            factor = max(self._preview_scale, 0.0001)
            dx = (event.x - start_x) / (source_width * scale * factor)
            dy = (event.y - start_y) / (source_height * scale * factor)
            left, top, width, height = original
            right, bottom = left + width, top + height
            if "w" in corner:
                left = min(right - 0.01, max(0.0, left + dx))
            else:
                right = max(left + 0.01, min(1.0, right + dx))
            if "n" in corner:
                top = min(bottom - 0.01, max(0.0, top + dy))
            else:
                bottom = max(top + 0.01, min(1.0, bottom + dy))
            crop = [left, top, right - left, bottom - top]
            for key, value in zip(("x", "y", "width", "height"), crop):
                self._crop_vars[key].set(f"{value:.5f}")
            self.canvas.delete("selection")
            self._draw_crop_overlay(crop)
            return
        if self._resize_drag is not None:
            reference_id, x1, y1, source_width, source_height, original_scale, _sx, _sy = self._resize_drag
            factor = max(self._preview_scale, 0.0001)
            width = max(1.0, source_width * original_scale * factor)
            height = max(1.0, source_height * original_scale * factor)
            ratio = max((event.x - x1) / width, (event.y - y1) / height, 0.001)
            scale = min(1000.0, max(0.001, original_scale * ratio))
            self._vars["scale"].set(f"{scale:.4f}")
            self.canvas.delete("selection")
            self._draw_drag_box(float(self._vars["x"].get()), float(self._vars["y"].get()))
            return
        if self._drag is None:
            return
        reference_id, start_x, start_y, original_x, original_y = self._drag
        factor = max(self._preview_scale, 0.0001)
        x = original_x + (event.x - start_x) / factor
        y = original_y + (event.y - start_y) / factor
        if self.snap_to_grid.get():
            x, y = round(x / 10) * 10, round(y / 10) * 10
        else:
            x, y = self._aligned_position(reference_id, x, y)
        self._vars["x"].set(f"{x:.2f}")
        self._vars["y"].set(f"{y:.2f}")
        self.canvas.delete("selection")
        self._draw_drag_box(x, y)

    def _draw_drag_box(self, x, y):
        reference_id = self._selected_id()
        try:
            item = next(value for value in self.workspace.list_references() if value["id"] == reference_id)
            info = self.workspace.inspect_photo(reference_id)
            factor = self._preview_scale
            preview_scale = float(self._vars["scale"].get() or item["transform"].get("scale", 1))
            width = info["width"] * preview_scale * factor
            height = info["height"] * preview_scale * factor
            left = self._canvas_origin[0] + x * factor
            top = self._canvas_origin[1] + y * factor
            self.canvas.create_rectangle(left, top, left + width, top + height,
                                         outline="#60a5fa", width=2, dash=(5, 3),
                                         tags=("selection",))
            self.canvas.create_rectangle(left + width - 6, top + height - 6,
                                         left + width + 6, top + height + 6,
                                         fill="#60a5fa", outline="#dbeafe",
                                         tags=("selection", "resize-handle"))
            self._draw_alignment_guides()
        except Exception:
            return

    def _drag_end(self, event):
        if self._perspective_drag is not None:
            reference_id, point, bounds, original = self._perspective_drag
            x1, y1, x2, y2, _info = bounds
            width, height = max(1.0, x2 - x1), max(1.0, y2 - y1)
            candidate = [list(pair) for pair in original]
            candidate[point] = [
                min(3.0, max(-2.0, (event.x - x1) / width)),
                min(3.0, max(-2.0, (event.y - y1) / height)),
            ]
            self._perspective_drag = None
            self._perspective_candidate = None
            if candidate == original:
                self._render_preview()
                return
            try:
                self._update_transform(reference_id, perspective_quad=candidate)
                self.status.set(f"Perspective corner P{point + 1} adjusted; undo/redo available.")
            except Exception as exc:
                self.status.set(f"Perspective edit rejected: {exc}")
                self._render_preview()
            return
        if self._crop_drag is not None:
            reference_id, _corner, start_x, start_y, original, source_width, source_height, scale = self._crop_drag
            self._crop_drag = None
            crop = [float(self._crop_vars[key].get())
                    for key in ("x", "y", "width", "height")]
            if crop != original:
                try:
                    self._update_transform(reference_id, crop=crop)
                    self.status.set("Crop boundary adjusted; undo/redo available.")
                except Exception as exc:
                    messagebox.showerror("Crop adjustment", str(exc), parent=self)
                    self._render_preview()
            return
        if self._resize_drag is not None:
            self._resize_drag = None
            self.apply_transform()
            self.status.set("Reference layer resized proportionally.")
            return
        if self._drag is None:
            return
        self._drag = None
        self._alignment_guides = (None, None)
        self.apply_transform()

    def _schedule_preview(self):
        if self.workspace is not None:
            self.after_idle(self._render_preview)

    def export_board(self):
        if self.workspace is None:
            self.status.set("Open a project first.")
            return
        destination = filedialog.asksaveasfilename(
            parent=self, title="Export reference board", defaultextension=".png",
            filetypes=[("PNG image", "*.png")],
        )
        if not destination:
            return
        target = Path(destination)
        try:
            if target.suffix.lower() != ".png":
                raise ValueError("reference board exports must use the .png extension")
            if target.exists() and not messagebox.askyesno(
                "Replace board export?", f"Replace {target}?", parent=self
            ):
                return
            # Render inside the project, then publish through a sibling temporary file.
            # An existing export remains intact unless the new copy is complete.
            relative = Path(".filmtool") / "reference-photo-previews" / f"export-{uuid.uuid4().hex}.png"
            generated = self.workspace.render_canvas(relative, width=1920, height=1080,
                                                      background=(18, 28, 44, 255))
            temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
            try:
                import os
                import shutil
                shutil.copyfile(generated, temporary)
                os.replace(temporary, target)
            finally:
                generated.unlink(missing_ok=True)
                temporary.unlink(missing_ok=True)
            self.status.set(f"Exported {target.name}")
            self.on_log(f"Reference board exported: {target}")
        except Exception as exc:
            messagebox.showerror("Export reference board", str(exc), parent=self)
