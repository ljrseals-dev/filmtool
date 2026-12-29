"""Tkinter prompt assistant panel; no provider use without per-request opt-in."""
from __future__ import annotations

import hashlib
import json
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from filmtool.edit_plan import apply_edit_plan, preview_edit_plan, undo_edit_plan, validate_edit_plan, load_latest_undo_token
from filmtool.llm import LLMConfig, OpenAICompatibleClient
from filmtool.prompting import (
    TEMPLATE_BY_ID, TEMPLATES, PromptStore, validate_template_output,
    hygiene_check, diagnose, DIAGNOSTIC_QUESTIONS,
)


def open_assistant(app) -> None:
    if app.project is None:
        app.say("Open a project before using the AI assistant.")
        return
    project = app.project
    try:
        if getattr(app, "undo_token", None) is None:
            app.undo_token = load_latest_undo_token(project)
    except Exception as exc:
        messagebox.showerror("Edit recovery", str(exc), parent=app.root)
        return

    def ensure_same_project():
        if app.project is not project:
            raise RuntimeError("The active project changed. Close and reopen the assistant for the current project.")
    if getattr(app, "assistant_window", None) is not None:
        try:
            if app.assistant_window.winfo_exists():
                app.assistant_window.lift()
                return
        except tk.TclError:
            pass

    win = tk.Toplevel(app.root)
    app.assistant_window = win
    def close_assistant():
        app.assistant_window = None
        app.assistant_output = None
        app.assistant_plan_box = None
        app.assistant_status_var = None
        win.destroy()
    win.protocol("WM_DELETE_WINDOW", close_assistant)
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
    def template_changed(_event=None):
        template_var.set(template_box.get().split(" — ", 1)[0])
        prompt_editor.delete("1.0", "end")
    template_box.bind("<<ComboboxSelected>>", template_changed)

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
    prompt_editor = tk.Text(frame, height=7, wrap="word")
    prompt_editor.pack(fill="both", expand=True)

    ttk.Label(frame, text="Model response — validated preview only").pack(anchor="w", pady=(8, 0))
    output = tk.Text(frame, height=7, wrap="word", state="disabled")
    output.pack(fill="both", expand=True)
    app.assistant_output = output

    def get_prompt(rebuild=False):
        template = TEMPLATE_BY_ID[template_var.get()]
        existing = prompt_editor.get("1.0", "end").strip()
        if rebuild or not existing:
            values = json.loads(inputs.get("1.0", "end").strip() or "{}")
            existing = template.build(values, language.get().strip())
            prompt_editor.delete("1.0", "end")
            prompt_editor.insert("end", existing)
        return template, existing

    def preview():
        try:
            get_prompt(rebuild=True)
            status.set("Prompt rebuilt and validated locally. No network request was made.")
        except Exception as exc:
            messagebox.showerror("Prompt validation", str(exc), parent=win)

    def generate():
        if not enabled.get():
            messagebox.showwarning("Model disabled", "Explicitly enable the model for this request first.", parent=win)
            return
        try:
            template, prompt = get_prompt(rebuild=False)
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
                            parsed = validate_edit_plan(parsed, project)
                        rendered = json.dumps(parsed, ensure_ascii=False, indent=2)
                        valid = True
                    except Exception as exc:
                        rendered = "SCHEMA VALIDATION FAILED — NOT APPLICABLE\n" + str(exc) + "\n\nRaw response:\n" + str(result.data)
                else:
                    rendered = result.error or result.reason or result.status.value
                try:
                    store = PromptStore(project.root / ".filmtool" / "prompts.sqlite3")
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

    discipline_actions = ttk.Frame(frame)
    discipline_actions.pack(fill="x", pady=4)

    def store_for_project():
        return PromptStore(project.root / ".filmtool" / "prompts.sqlite3")

    def hygiene_report():
        try:
            report = hygiene_check(prompt_editor.get("1.0", "end"))
            failed = [item["label"] for item in report["checks"] if not item["passed"]]
            messagebox.showinfo(
                "Prompt hygiene",
                f'{report["passed"]}/{report["total"]} checks ({report["pass_rate"]}%).\n'
                + ("Needs attention: " + "; ".join(failed) if failed else "All heuristic checks passed.")
                + "\n\nThis is a structural heuristic, not proof of correctness.",
                parent=win,
            )
        except Exception as exc:
            messagebox.showerror("Hygiene check", str(exc), parent=win)

    def save_prompt_version():
        template, body = get_prompt(rebuild=False)
        version = simpledialog.askstring("Prompt version", "Version label (e.g. 1.0.1):", parent=win)
        if not version:
            return
        hypothesis = simpledialog.askstring("Change hypothesis", "What change are you testing?", parent=win)
        if hypothesis is None:
            return
        if not messagebox.askyesno(
            "Store prompt version locally",
            "This stores the complete prompt editor text, including any entered production data, in the project's local SQLite database. Continue?",
            parent=win,
        ):
            return
        try:
            store_for_project().save_prompt_version(template.id, version, body, hypothesis)
            status.set("Prompt version saved locally.")
        except Exception as exc:
            messagebox.showerror("Version not saved", str(exc), parent=win)

    def prompt_history():
        template = TEMPLATE_BY_ID[template_var.get()]
        rows = store_for_project().history(template.id)
        if not rows:
            messagebox.showinfo("Prompt history", "No saved versions for this template.", parent=win)
            return
        lines = [f'{row["version"]} — {row["created_at"]}\nHypothesis: {row["hypothesis"]}' for row in rows]
        messagebox.showinfo("Prompt version history", "\n\n".join(lines), parent=win)

    def evaluation_report():
        report = store_for_project().evaluation_report(template_var.get())
        messagebox.showinfo(
            "Evaluation results",
            f'Runs: {report["runs"]}; passed: {report["passed"]}; failed: {report["failed"]}; '
            f'pass rate: {report["pass_rate"] if report["pass_rate"] is not None else "not yet measured"}%.\n'
            "Only explicitly recorded evaluation outcomes are counted.",
            parent=win,
        )

    def add_evaluation_case():
        template = TEMPLATE_BY_ID[template_var.get()]
        case_input = simpledialog.askstring("Evaluation input", "Input JSON object for this test case:", parent=win)
        if not case_input:
            return
        expected = simpledialog.askstring("Expected properties", "Comma-separated properties required for a pass:", parent=win)
        if not expected:
            return
        try:
            store_for_project().add_eval_case(
                template.id, json.loads(case_input),
                [item.strip() for item in expected.split(",") if item.strip()],
            )
            status.set("Evaluation case saved. Record a result only after running and checking it.")
        except Exception as exc:
            messagebox.showerror("Evaluation case rejected", str(exc), parent=win)

    def diagnostic():
        answers = []
        try:
            while True:
                result = diagnose(answers)
                if result["complete"]:
                    store_for_project().record_diagnostic(answers)
                    messagebox.showinfo(
                        "Diagnostic result",
                        result["outcome"] + "\n" + result["recommendation"],
                        parent=win,
                    )
                    return
                index = result["next_question"]
                question, hint = DIAGNOSTIC_QUESTIONS[index]
                answer = messagebox.askyesnocancel(
                    f"Five-question diagnostic — Q{index + 1}",
                    question + "\n\n" + hint + "\n\nYes = works / No = fails. Cancel stops without recording.",
                    parent=win,
                )
                if answer is None:
                    status.set("Diagnostic cancelled; no result recorded.")
                    return
                answers.append(bool(answer))
        except Exception as exc:
            messagebox.showerror("Diagnostic input", str(exc), parent=win)


    def record_evaluation():
        store = store_for_project()
        case_id = simpledialog.askstring("Record evaluation", "Existing evaluation case ID:", parent=win)
        if not case_id:
            return
        versions = store.history(template_var.get())
        if not versions:
            messagebox.showwarning("Evaluation", "Save a prompt version first.", parent=win)
            return
        version_id = simpledialog.askstring(
            "Prompt version ID",
            "Enter the prompt version ID to associate with this run:\n" +
            "\n".join(f'{v["version"]}: {v["id"]}' for v in versions),
            parent=win,
        )
        if not version_id:
            return
        model_name = model.get().strip() or "manual"
        locale = language.get().strip() or "en"
        passed = messagebox.askyesno("Evaluation result", "Did the output satisfy every expected property?", parent=win)
        observed = simpledialog.askstring("Observed result", "Observed result JSON (or plain text):", parent=win)
        if observed is None:
            return
        try:
            try:
                observed_value = json.loads(observed)
            except json.JSONDecodeError:
                observed_value = {"notes": observed}
            store.record_eval(case_id, version_id, model_name, locale, passed, observed_value)
            status.set("Evaluation outcome recorded.")
        except Exception as exc:
            messagebox.showerror("Evaluation not recorded", str(exc), parent=win)

    def add_patch_rule():
        rule = simpledialog.askstring("Defensive rule", "Exact rule text to audit:", parent=win)
        if not rule:
            return
        reason = simpledialog.askstring("Rule provenance", "Specific incident or failure this rule prevents:", parent=win)
        if not reason:
            return
        try:
            rule_id = store_for_project().add_patch_rule(rule, reason)
            messagebox.showinfo("Patch rule logged", "Pending rule ID:\n" + rule_id, parent=win)
        except Exception as exc:
            messagebox.showerror("Patch rule rejected", str(exc), parent=win)

    def review_patch_rule():
        store = store_for_project()
        rule_id = simpledialog.askstring("Review patch rule", "Patch rule ID:", parent=win)
        if not rule_id:
            return
        decision = simpledialog.askstring("Review decision", "Enter activate or retire:", parent=win)
        review_id = simpledialog.askstring("Review identifier", "Independent review record/reference:", parent=win)
        evidence = simpledialog.askstring("Evaluation evidence", "Comma-separated recorded evaluation run IDs:", parent=win)
        if not decision or not review_id or not evidence:
            return
        try:
            store.review_patch_rule(rule_id, decision.strip().lower(), review_id, [x.strip() for x in evidence.split(",") if x.strip()])
            status.set("Defensive rule review recorded.")
        except Exception as exc:
            messagebox.showerror("Patch review rejected", str(exc), parent=win)

    def patch_audit():
        report = store_for_project().patch_audit_report()
        if not report:
            messagebox.showinfo("Defensive patch audit", "No defensive rules have been recorded.", parent=win)
            return
        lines = [
            f'{item["status"]}: {item["rule"]} | evals={item["evidence_runs"]}, '
            f'pass={item["passed"]}, fail={item["failed"]}, '
            f'possible_harm={item["possible_harm"]}, redundant={item["possible_redundancy"]}'
            for item in report
        ]
        messagebox.showinfo("Defensive patch audit", "\n".join(lines) + "\n\nCandidates require human review; nothing is automatically retired.", parent=win)

    for label, callback in (
        ("Hygiene check", hygiene_report),
        ("Save prompt version", save_prompt_version),
        ("Version history", prompt_history),
        ("Evaluation report", evaluation_report),
        ("Add evaluation case", add_evaluation_case),
        ("Record evaluation", record_evaluation),
        ("Five-question diagnostic", diagnostic),
        ("Patch audit", patch_audit),
        ("Add defensive rule", add_patch_rule),
        ("Review defensive rule", review_patch_rule),
    ):
        ttk.Button(discipline_actions, text=label, command=callback).pack(side="left", padx=2)

    ttk.Label(frame, text="Structured edit plan JSON — preview first; only clip reorder and trim can currently be applied").pack(anchor="w", pady=(8, 0))
    plan_box = tk.Text(frame, height=5, wrap="word")
    plan_box.pack(fill="x")
    app.assistant_plan_box = plan_box
    plan_box.insert("1.0", '{"schema_version":"1.0","summary":"Edit proposal","operations":[]}')

    def preview_plan():
        try:
            ensure_same_project()
            preview_edit_plan(json.loads(plan_box.get("1.0", "end").strip()), project)
            status.set("Edit plan validated; project unchanged.")
        except Exception as exc:
            messagebox.showerror("Edit plan rejected", str(exc), parent=win)

    def apply_plan():
        try:
            ensure_same_project()
            data = json.loads(plan_box.get("1.0", "end").strip())
            preview_edit_plan(data, project)
            if not messagebox.askyesno("Apply edit plan", "Apply these validated timeline changes?", parent=win):
                return
            app.undo_token = apply_edit_plan(data, project, approved=True)
            status.set("Approved changes applied. Undo is available.")
        except Exception as exc:
            messagebox.showerror("Edit plan not applied", str(exc), parent=win)

    def undo_plan():
        if getattr(app, "undo_token", None) is None:
            messagebox.showinfo("Undo", "No applied edit plan is available.", parent=win)
            return
        try:
            undo_edit_plan(app.undo_token, project)
            app.undo_token = load_latest_undo_token(project)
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
