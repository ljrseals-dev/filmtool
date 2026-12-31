"""Accessible Tkinter browser for the local Hollywood template reference catalog."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from filmtool.template_discovery import TemplateCatalog


class TemplateDiscoveryWindow(tk.Toplevel):
    """Discovery-only catalog UI; selecting a record never edits a project."""

    def __init__(self, master):
        super().__init__(master)
        self.title("Hollywood Template Discovery")
        self.geometry("1080x700")
        self.minsize(760, 500)
        self.catalog = TemplateCatalog()
        self._build()
        self._render()

    def _build(self):
        toolbar = ttk.Frame(self, padding=10)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Search templates").pack(side="left")
        self.query = tk.StringVar()
        search = ttk.Entry(toolbar, textvariable=self.query, width=32)
        search.pack(side="left", padx=(6, 12))
        search.bind("<Return>", lambda _event: self._render())
        ttk.Button(toolbar, text="Search", command=self._render).pack(side="left")
        ttk.Button(toolbar, text="Import catalog…", command=self._import).pack(side="right", padx=3)
        ttk.Button(toolbar, text="Export catalog…", command=self._export).pack(side="right", padx=3)

        filters = ttk.Frame(self, padding=(10, 0, 10, 8))
        filters.pack(fill="x")
        ttk.Label(filters, text="Genre").pack(side="left")
        self.genre = tk.StringVar()
        self.genre_box = ttk.Combobox(filters, textvariable=self.genre, state="readonly", width=20,
                                       values=("All", "film noir", "science fiction", "horror", "action",
                                               "romance", "documentary", "western", "fantasy", "thriller"))
        self.genre_box.set("All")
        self.genre_box.pack(side="left", padx=6)
        self.genre_box.bind("<<ComboboxSelected>>", lambda _event: self._render())
        ttk.Label(filters, text="Rights").pack(side="left", padx=(12, 0))
        self.rights = tk.StringVar(value="All")
        rights_box = ttk.Combobox(filters, textvariable=self.rights, state="readonly", width=22,
                                  values=("All", "unknown", "metadata_only", "review_required",
                                          "approved", "restricted", "prohibited",
                                          "public_domain_verified", "license_verified"))
        rights_box.pack(side="left", padx=6)
        rights_box.bind("<<ComboboxSelected>>", lambda _event: self._render())

        split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True, padx=10, pady=8)
        left = ttk.Frame(split, padding=4)
        right = ttk.Frame(split, padding=8)
        split.add(left, weight=3)
        split.add(right, weight=2)
        ttk.Label(left, text="Template gallery").pack(anchor="w")
        self.cards = ttk.Treeview(left, columns=("category", "rights", "resolution"),
                                  show="tree headings", selectmode="browse")
        self.cards.heading("#0", text="Template")
        self.cards.heading("category", text="Category")
        self.cards.heading("rights", text="Rights status")
        self.cards.heading("resolution", text="Resolution metadata")
        self.cards.column("#0", width=220)
        self.cards.column("category", width=140)
        self.cards.column("rights", width=130)
        self.cards.column("resolution", width=120)
        self.cards.pack(fill="both", expand=True, pady=(6, 0))
        self.cards.bind("<<TreeviewSelect>>", self._select)
        self.cards.bind("<Return>", self._select)

        ttk.Label(right, text="Template details").pack(anchor="w")
        self.preview = tk.Canvas(right, height=150, background="#151923",
                                 highlightthickness=0, takefocus=False)
        self.preview.pack(fill="x", pady=(6, 8))
        self.details = tk.Text(right, wrap="word", height=18, state="disabled",
                               padx=8, pady=8, font=("TkDefaultFont", 10))
        self.details.pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Import a catalog to browse template references.")
        ttk.Label(self, textvariable=self.status, padding=(10, 4)).pack(fill="x")

    def _render(self):
        self.cards.delete(*self.cards.get_children())
        genre = self.genre.get()
        rights = self.rights.get()
        try:
            records = self.catalog.search(
                query=self.query.get(),
                genre="" if genre in ("", "All") else genre,
                rights_status="" if rights in ("", "All") else rights,
                sort="relevance",
            )
        except ValueError as exc:
            self.status.set(f"Search rejected: {exc}")
            return
        for record in records:
            category = ", ".join(record.categories[:2]) or record.production_category or "Uncategorized"
            resolution = ", ".join(record.resolution_tags) or "Not specified"
            self.cards.insert("", "end", iid=record.id, text=record.title,
                              values=(category, record.rights_status, resolution))
        self.status.set(f"{len(records)} reference(s) · local catalog only · no assets downloaded")
        if records:
            first = self.cards.get_children()[0]
            self.cards.selection_set(first)
            self._show_record(records[0])
        else:
            self._show_empty()

    def _show_empty(self):
        self.preview.delete("all")
        self.preview.create_text(16, 24, anchor="nw", fill="#f2f2f2",
                                 text="HOLLYWOOD TEMPLATE DISCOVERY")
        self.preview.create_text(16, 58, anchor="nw", fill="#b9c1d0",
                                 text="No matching references. Import a catalog or change filters.")
        self._set_details("No templates found. Search is limited to the local metadata catalog.")

    def _select(self, _event=None):
        selected = self.cards.selection()
        if selected:
            try:
                self._show_record(self.catalog.get(selected[0]))
            except KeyError:
                self._show_empty()

    def _show_record(self, record):
        self.preview.delete("all")
        self.preview.create_rectangle(0, 0, 1080, 150, fill="#10131b", outline="")
        # Original vector illustration, generated from primitives rather than film imagery.
        self.preview.create_rectangle(0, 108, 1080, 150, fill="#252b38", outline="")
        for x, height, width in ((18, 52, 44), (70, 76, 52), (132, 43, 38),
                                 (178, 64, 48), (236, 35, 36), (282, 58, 50)):
            self.preview.create_rectangle(x, 108-height, x+width, 108,
                                          fill="#30394a", outline="#69758a")
            for wx in range(x+7, x+width-4, 13):
                self.preview.create_rectangle(wx, 108-height+9, wx+4, 108-height+14,
                                              fill="#c2a56b", outline="")
        self.preview.create_polygon(365, 0, 560, 0, 700, 108, 470, 108,
                                    fill="#303044", outline="")
        self.preview.create_oval(520, -105, 760, 135, fill="#62513e", outline="")
        self.preview.create_rectangle(720, 12, 1068, 138, outline="#b4a078", width=2)
        self.preview.create_text(744, 30, anchor="nw", fill="#f4e8ca",
                                 text=record.title[:42], width=300,
                                 font=("TkDefaultFont", 13, "bold"))
        self.preview.create_text(744, 76, anchor="nw", fill="#e0cda5",
                                 text="ILLUSTRATIVE SYNTHETIC PREVIEW\\nNo film stills · no source footage · no rights claim",
                                 font=("TkDefaultFont", 9))
        self.preview.create_text(18, 12, anchor="nw", fill="#e4d6b5",
                                 text="FILMTOOL / TEMPLATE STUDY", font=("TkDefaultFont", 8, "bold"))
        verification = "No rights approval recorded"
        if record.verification:
            verification = (f"Verification: {record.verification.status} by "
                            f"{record.verification.reviewer} ({record.verification.verified_at})")
        lines = [
            record.title, "=" * min(len(record.title), 72),
            record.description,
            "",
            f"Categories: {', '.join(record.categories) or '—'}",
            f"Production: {record.production_category or '—'}",
            f"Visual style: {', '.join(record.visual_style) or '—'}",
            f"Editing style: {', '.join(record.editing_style) or '—'}",
            f"Mood / era: {', '.join(record.mood) or '—'} / {record.era or '—'}",
            f"Resolution metadata: {', '.join(record.resolution_tags) or '—'}",
            f"Aspect ratio / frame rate: {record.aspect_ratio or '—'} / {record.frame_rate or '—'}",
            f"Source: {record.source_name or '—'} {record.source_url}",
            f"License: {record.license} {record.license_url}",
            f"Rights status: {record.rights_status}",
            verification,
            f"Attribution: {record.attribution or '—'}",
            f"Provenance: {record.provenance}",
            f"Notes: {record.notes or '—'}",
            "",
            "Resolution labels are catalog metadata, not verified rendering capability.",
        ]
        self._set_details("\n".join(lines))

    def _set_details(self, value):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", value)
        self.details.configure(state="disabled")

    def _import(self):
        path = filedialog.askopenfilename(parent=self, title="Import template metadata",
                                          filetypes=(("JSON catalog", "*.json"), ("All files", "*.*")))
        if not path:
            return
        try:
            candidate = TemplateCatalog.load(path)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Catalog import rejected", str(exc), parent=self)
            return
        self.catalog = candidate
        self._render()

    def _export(self):
        path = filedialog.asksaveasfilename(parent=self, title="Export template metadata",
                                            defaultextension=".json",
                                            filetypes=(("JSON catalog", "*.json"),))
        if not path:
            return
        try:
            self.catalog.save(path)
        except OSError as exc:
            messagebox.showerror("Catalog export failed", str(exc), parent=self)
            return
        self.status.set(f"Catalog exported: {path}")
