"""Tkinter prompt assistant panel; no provider use without per-request opt-in."""
from __future__ import annotations

import hashlib
import json
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from filmtool.edit_plan import apply_edit_plan, preview_edit_plan, undo_edit_plan, validate_edit_plan
from filmtool.llm import LLMConfig, OpenAICompatibleClient
from filmtool.prompting import (
    TEMPLATE_BY_ID, TEMPLATES, PromptStore, validate_template_output,
)


def open_assistant(app) -> None:
    if app.project is None:
        app.say("Open a project before using the AI assistant.")
        return
    if getattr(app, "assistant_window", None) is not None:
        try:
            if app.assistant_window.winfo_exists():
                app.assistant_window.lift()
                return
        except tk.TclError:
            pass

    win = tk.Toplevel(app.root)
    app.assistant_window = win
    win.title("Filmtool AI Prompt Assistant — opt-in")
    win.geometry("900x780")
    frame = ttk.Frame(win, padding=10)
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text="Prompt template").pack(anchor="w")
    template_var = tk.StringVar(value=TEMPLATES[0].id)
    choices = [f"{t.id} — {t.title}" for t in TEMPLATES]
    template_box = ttk.Combobox(frame, state="readonly", values=choices)
    template_box.current(0)
    template_box.pack(fill="x", pady=(0, 8))
    template_box.bind("<<ComboboxSelected>>", lambda _e: template_var.set(template_box.get().split(" — ", 1)[0]))

    settings = ttk.Frame(frame)
    settings.pack(fill="x")
    endpoint = tk.StringVar(value="http://127.0.0.1:11434/v1")
    model = tk.StringVar(value="llama3.2")
    language = tk.StringVar(value="en")
    enabled = tk.BooleanVar(value=False)
    remote = tk.BooleanVar(value=False)
    ttk.Label(settings, text="Endpoint").grid(row=0, column=0, sticky="w")
    ttk.Entry(settings, textvariable=endpoint, width=40).grid(row=0, column=1, sticky="ew", padx=4)
    ttk.Label(settings, text="Model").grid(row=0, column=2, sticky="w")
    ttk.Entry(settings, textvariable=model, width=18).grid(row=0, column=3, sticky="ew", padx=4)
    ttk.Label(settings, text="Language tag").grid(row=1, column=0, sticky="w")
    ttk.Entry(settings, textvariable=language, width=16).grid(row=1, column=1, sticky="w", padx=4)
    ttk.Checkbutton(settings, text="Enable model for this request", variable=enabled).grid(row=1, column=2, columnspan=2, sticky="w")
    ttk.Checkbutton(settings, text="Authorize remote HTTPS endpoint", variable=remote).grid(row=2, column=2, columnspan=2, sticky="w")
    settings.columnconfigure(1, weight=1)

    ttk.Label(frame, text="Template inputs (JSON; only explicit prompt text is sent)").pack(anchor="w", pady=(8, 0))
    inputs = tk.Text(frame, height=6, wrap="word")
    inputs.pack(fill="x")
    inputs.insert("1.0", '{"brief": "Describe the filmmaking task here"}')

    status = tk.StringVar(value="Offline. Prompt preview is local; model use is disabled.")
    ttk.Label(frame, textvariable=status).pack(anchor="w", pady=4)
    app.assistant_status_var = status
    ttk.Label(frame, text="Prompt preview").pack(anchor="w")
    prompt_view = tk.Text(frame, height=7, wrap="word", state="disabled")
    prompt_view.pack(fill="both", expand=True)

    ttk.Label(frame, text="Model response — validated preview only").pack(anchor="w", pady=(8, 0))
    output = tk.Text(frame, height=7, wrap="word", state="disabled")
    output.pack(fill="both", expand=True)
    app.assistant_output = output

    def get_prompt():
        template = TEMPLATE_BY_ID[template_var.get()]
        values = json.loads(inputs.get("1.0", "end").strip() or "{}")
        prompt = template.build(values, language.get().strip())
        prompt_view.configure(state="normal")
        prompt_view.delete("1.0", "end")
        prompt_view.insert("end", prompt)
        prompt_view.configure(state="disabled")
        return template, prompt

    def preview():
        try:
            get_prompt()
            status.set("Prompt validated locally. No network request was made.")
        except Exception as exc:
            messagebox.showerror("Prompt validation", str(exc), parent=win)

    def generate():
        if not enabled.get():
            messagebox.showwarning("Model disabled", "Explicitly enable the model for this request first.", parent=win)
            return
        try:
            template, prompt = get_prompt()
            url = endpoint.get().strip()
            local = url.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))
            if not local and not remote.get():
                raise PermissionError("Remote endpoints require separate authorization.")
            if not local and not messagebox.askyesno(
                "Remote transmission",
                "Send only the prompt text to this remote HTTPS endpoint? No footage or project files are attached.",
                parent=win,
            ):
                return
            config = LLMConfig(
                enabled=True, endpoint=url, model=model.get().strip(),
                language=language.get().strip(), allow_remote=remote.get(),
            )
            status.set("Authorized request in progress…")

            def worker():
                result = OpenAICompatibleClient(config).complete(prompt)
                valid = False
                if result.ok:
                    try:
                        parsed = validate_template_output(template.id, str(result.data))
                        if template.id == "timeline-edit-plan":
                            parsed = validate_edit_plan(parsed, app.project)
                        rendered = json.dumps(parsed, ensure_ascii=False, indent=2)
                        valid = True
                    except Exception as exc:
                        rendered = "SCHEMA VALIDATION FAILED — NOT APPLICABLE\n" + str(exc) + "\n\nRaw response:\n" + str(result.data)
                else:
                    rendered = result.error or result.reason or result.status.value
                try:
                    store = PromptStore(app.project.root / ".filmtool" / "prompts.sqlite3")
                    versions = store.history(template.id)
                    if not any(v["version"] == template.version for v in versions):
                        store.save_prompt_version(
                            template.id, template.version, template.purpose,
                            "Initial independently authored Filmtool template",
                        )
                    store.record_generation(
                        template.id, template.version, "openai-compatible",
                        config.model, config.language,
                        hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                        hashlib.sha256(str(result.data).encode("utf-8")).hexdigest(),
                        valid,
                    )
                except Exception as exc:
                    rendered += "\n\nLocal provenance recording failed: " + str(exc)
                plan_json = rendered if valid and template.id == "timeline-edit-plan" else None
                status_text = "Response received; schema-valid." if valid else "Response received; schema validation failed."
                app.results.put(("assistant", rendered, plan_json, status_text))

            threading.Thread(target=worker, daemon=True).start()
            app.root.after(200, app.poll)
        except Exception as exc:
            messagebox.showerror("Assistant request blocked", str(exc), parent=win)

    actions = ttk.Frame(frame)
    actions.pack(fill="x", pady=5)
    ttk.Button(actions, text="Build local preview", command=preview).pack(side="left", padx=3)
    ttk.Button(actions, text="Generate suggestion (opt-in)", command=generate).pack(side="left", padx=3)

    ttk.Label(frame, text="Structured edit plan JSON — preview first; only clip reorder and trim can currently be applied").pack(anchor="w", pady=(8, 0))
    plan_box = tk.Text(frame, height=5, wrap="word")
    plan_box.pack(fill="x")
    app.assistant_plan_box = plan_box
    plan_box.insert("1.0", '{"schema_version":"1.0","summary":"Edit proposal","operations":[]}')

    def preview_plan():
        try:
            preview_edit_plan(json.loads(plan_box.get("1.0", "end").strip()), app.project)
            status.set("Edit plan validated; project unchanged.")
        except Exception as exc:
            messagebox.showerror("Edit plan rejected", str(exc), parent=win)

    def apply_plan():
        try:
            data = json.loads(plan_box.get("1.0", "end").strip())
            preview_edit_plan(data, app.project)
            if not messagebox.askyesno("Apply edit plan", "Apply these validated timeline changes?", parent=win):
                return
            app.undo_token = apply_edit_plan(data, app.project, approved=True)
            status.set("Approved changes applied. Undo is available.")
        except Exception as exc:
            messagebox.showerror("Edit plan not applied", str(exc), parent=win)

    def undo_plan():
        if getattr(app, "undo_token", None) is None:
            messagebox.showinfo("Undo", "No applied edit plan is available.", parent=win)
            return
        try:
            undo_edit_plan(app.undo_token, app.project)
            app.undo_token = None
            status.set("Last edit plan undone and project saved.")
        except Exception as exc:
            messagebox.showerror("Undo failed", str(exc), parent=win)

    plan_actions = ttk.Frame(frame)
    plan_actions.pack(fill="x", pady=5)
    ttk.Button(plan_actions, text="Validate / preview", command=preview_plan).pack(side="left", padx=3)
    ttk.Button(plan_actions, text="Apply after approval", command=apply_plan).pack(side="left", padx=3)
    ttk.Button(plan_actions, text="Undo last plan", command=undo_plan).pack(side="left", padx=3)
    ttk.Label(
        frame,
        text="Privacy: no footage, project files, transcripts, subtitles, or metadata are attached automatically. Prompt text is sent only after opt-in. Local generation history stores hashes and model/prompt metadata, not prompt/output contents.",
        wraplength=850,
    ).pack(anchor="w", pady=5)
