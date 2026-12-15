"""Point-and-click window for tracekit. No Python knowledge needed."""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .analysis import analyze
from .io import load_clauses, load_requirements, load_results, load_tests
from .report import COLORS, FILLS, _issues, clause_rows, write_all, write_html

DEMO_DIR = os.path.join(os.path.dirname(__file__), "demo_data")
FILETYPES = [("CSV or Excel", "*.csv *.xlsx *.txt"), ("All", "*.*")]
CLAUSE_TYPES = [("PDF, CSV or Excel", "*.pdf *.csv *.xlsx"), ("PDF", "*.pdf"), ("All", "*.*")]


def open_path(path: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror("Open", str(exc))


class PdfReview(tk.Toplevel):
    """Review window: double-click a clause to switch it between applicable and not applicable."""

    def __init__(self, master, pdf: str, clauses, standard: str, out_dir: str, on_done) -> None:
        super().__init__(master)
        self.title("Review clauses found in the PDF")
        self.geometry("1100x640")
        self.clauses, self.pdf, self.standard, self.out_dir, self.on_done = clauses, pdf, standard, out_dir, on_done
        n_shall = sum(len(c.shall) for c in clauses)
        ttk.Label(self, padding=(10, 8), text=(
            f"{os.path.basename(pdf)}:  {len(clauses)} clauses,  {n_shall} 'shall' statements.   "
            "Double-click a row to mark it applicable or not. Clauses without 'shall' start as not applicable."),
            wraplength=1060).pack(anchor="w")
        body = ttk.Frame(self, padding=(10, 0))
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("use", "clause", "title", "shall", "should"), show="headings")
        for c, w, a in (("use", 80, "center"), ("clause", 80, "center"), ("title", 380, "w"),
                        ("shall", 60, "center"), ("should", 60, "center")):
            self.tree.heading(c, text={"use": "Applicable"}.get(c, c.title()))
            self.tree.column(c, width=w, anchor=a, stretch=c == "title")
        self.tree.tag_configure("yes", background="#e8f5e9")
        self.tree.tag_configure("no", background="#f5f5f5", foreground="#888")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.preview = tk.Text(body, width=50, wrap="word", font=("Segoe UI", 9))
        self.preview.pack(side="left", fill="both", padx=(8, 0))
        for i, c in enumerate(clauses):
            self.tree.insert("", "end", iid=str(i), values=self._row(c), tags=("yes" if c.applicable else "no",))
        self.tree.bind("<Double-Button-1>", self._toggle)
        self.tree.bind("<<TreeviewSelect>>", self._show)
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        self.draft = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Also create draft requirements (one per 'shall')", variable=self.draft).pack(side="left")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bar, text="Save and use", command=self._save).pack(side="right", padx=6)
        self.transient(master)

    @staticmethod
    def _row(c):
        return ("yes" if c.applicable else "no", c.clause_id, ("    " * (c.level - 1)) + c.title,
                len(c.shall), len(c.should))

    def _toggle(self, _e=None) -> None:
        for iid in self.tree.selection():
            c = self.clauses[int(iid)]
            c.applicable = not c.applicable
            self.tree.item(iid, values=self._row(c), tags=("yes" if c.applicable else "no",))

    def _show(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        c = self.clauses[int(sel[0])]
        self.preview.delete("1.0", "end")
        self.preview.insert("end", f"{c.clause_id} {c.title}\n\n")
        for s in c.shall:
            self.preview.insert("end", f"SHALL  {s}\n\n")
        for s in c.should:
            self.preview.insert("end", f"SHOULD {s}\n\n")
        if not c.shall and not c.should:
            self.preview.insert("end", "(no requirement statements)")

    def _save(self) -> None:
        from .pdfimport import save_clauses_csv, save_draft_requirements
        os.makedirs(self.out_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(self.pdf))[0]
        cl = save_clauses_csv(self.clauses, os.path.join(self.out_dir, f"{base}_clauses.csv"), self.standard)
        dr = None
        if self.draft.get():
            dr = save_draft_requirements(self.clauses, os.path.join(self.out_dir, f"{base}_draft_requirements.csv"))
        self.on_done(cl, dr)
        messagebox.showinfo("Saved", f"Clause list saved:\n{cl}" + (f"\n\nDraft requirements:\n{dr}" if dr else "")
                            + "\n\nYou can open and edit these files in Excel.", parent=self)
        self.destroy()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Requirements traceability")
        self.geometry("1280x840")
        self.minsize(1040, 640)
        self.q: "queue.Queue" = queue.Queue()
        self.files = []
        self._photos = []
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("H.TLabel", font=("Segoe UI", 15, "bold"))
        s.configure("Step.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        s.configure("Run.TButton", font=("Segoe UI", 11, "bold"), padding=6)
        s.configure("Treeview", rowheight=22)
        self._build()
        self.after(100, self._drain)

    # UI
    def _file_row(self, parent, label: str, var: tk.StringVar, optional: bool = False, types=None) -> None:
        ttk.Label(parent, text=label + ("  (optional)" if optional else "")).pack(anchor="w", pady=(2, 0))
        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=lambda: self._pick(var, label, types)).pack(side="left", padx=(4, 0))

    def _build(self) -> None:
        left = ttk.Frame(self, padding=12, width=370)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        bottom = ttk.Frame(left)
        bottom.pack(side="bottom", fill="x")
        ttk.Button(bottom, text="Load demo files", command=self._demo).pack(anchor="w", pady=(6, 0))
        self.run_btn = ttk.Button(bottom, text="Run", style="Run.TButton", command=self._run)
        self.run_btn.pack(fill="x", pady=(8, 4))
        self.prog = ttk.Progressbar(bottom, mode="indeterminate")
        self.prog.pack(fill="x")
        ttk.Label(left, text="Requirements traceability", style="H.TLabel").pack(anchor="w")
        ttk.Label(left, text="Requirements to tests, coverage and release gate", foreground="#666").pack(anchor="w", pady=(0, 8))

        f0 = ttk.LabelFrame(left, text="1. Standard or customer spec (optional)", style="Step.TLabelframe", padding=6)
        f0.pack(fill="x")
        self.std_name, self.clauses = tk.StringVar(), tk.StringVar()
        ttk.Label(f0, text="Name, e.g. IEC 60601-1 or customer spec").pack(anchor="w")
        ttk.Entry(f0, textvariable=self.std_name).pack(fill="x")
        self._file_row(f0, "Standard file: PDF, or clause list CSV/Excel", self.clauses, types=CLAUSE_TYPES)
        ttk.Button(f0, text="Review PDF clauses / draft requirements...",
                   command=self._review_pdf).pack(anchor="w", pady=(4, 0))

        f1 = ttk.LabelFrame(left, text="2. Your files (CSV or Excel)", style="Step.TLabelframe", padding=6)
        f1.pack(fill="x", pady=(8, 0))
        self.req, self.tests, self.res = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self._file_row(f1, "Requirements", self.req)
        self._file_row(f1, "Test cases", self.tests)
        self._file_row(f1, "Test results", self.res, optional=True)

        f2 = ttk.LabelFrame(left, text="3. Release gate", style="Step.TLabelframe", padding=6)
        f2.pack(fill="x", pady=(8, 0))
        self.gate = tk.BooleanVar(value=True)
        self.min_cov = tk.DoubleVar(value=100.0)
        self.allow_failed = tk.BooleanVar(value=False)
        self.high_risk = tk.BooleanVar(value=True)
        ttk.Checkbutton(f2, text="Apply release gate", variable=self.gate).pack(anchor="w")
        row = ttk.Frame(f2)
        row.pack(anchor="w", pady=2)
        ttk.Label(row, text="Minimum coverage %").pack(side="left")
        ttk.Spinbox(row, textvariable=self.min_cov, from_=0, to=100, increment=5, width=6).pack(side="left", padx=6)
        ttk.Checkbutton(f2, text="High risk requirements must be verified", variable=self.high_risk).pack(anchor="w")
        ttk.Checkbutton(f2, text="Allow failed tests", variable=self.allow_failed).pack(anchor="w")

        f3 = ttk.LabelFrame(left, text="4. Report", style="Step.TLabelframe", padding=6)
        f3.pack(fill="x", pady=(8, 0))
        self.project = tk.StringVar(value="My product")
        ttk.Label(f3, text="Project name").pack(anchor="w")
        ttk.Entry(f3, textvariable=self.project).pack(fill="x")
        ttk.Label(f3, text="Save reports to").pack(anchor="w", pady=(4, 0))
        self.out = tk.StringVar(value=os.path.abspath("trace_reports"))
        orow = ttk.Frame(f3)
        orow.pack(fill="x")
        ttk.Entry(orow, textvariable=self.out).pack(side="left", fill="x", expand=True)
        ttk.Button(orow, text="...", width=3, command=self._pick_out).pack(side="left", padx=(4, 0))


        right = ttk.Frame(self, padding=(0, 12, 12, 12))
        right.pack(side="left", fill="both", expand=True)
        self.banner = tk.Label(right, text="Choose your files (or load the demo) and press Run",
                               font=("Segoe UI", 15, "bold"), bg="#e0e0e0", fg="#333", pady=8)
        self.banner.pack(fill="x")
        self.cards = ttk.Frame(right)
        self.cards.pack(fill="x", pady=(8, 0))
        self.card_vals = {}
        for key, color in (("Clauses covered", "#6a1b9a"), ("Requirements", "#37474f"), ("Coverage", "#1565c0"), ("Verified", COLORS["VERIFIED"]),
                           ("Failed", COLORS["FAILED"]), ("Not covered", COLORS["NOT_COVERED"]),
                           ("High risk open", COLORS["BLOCKED"])):
            c = tk.Frame(self.cards, bg="white", highlightthickness=1, highlightbackground="#ddd")
            c.pack(side="left", padx=(0, 6), ipadx=6, ipady=4)
            tk.Frame(c, bg=color, height=4).pack(fill="x")
            v = tk.Label(c, text="-", font=("Segoe UI", 18, "bold"), bg="white")
            v.pack(anchor="w", padx=8)
            tk.Label(c, text=key, fg="#666", bg="white").pack(anchor="w", padx=8)
            self.card_vals[key] = v

        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True, pady=(8, 0))
        self.std_tab = self._tree_tab("Standard")
        self.matrix = self._tree_tab("Matrix")
        self.issues = self._tree_tab("Issues")
        cf = ttk.Frame(self.nb)
        self.nb.add(cf, text="Charts")
        self.chart_row = ttk.Frame(cf)
        self.chart_row.pack(fill="both", expand=True)
        ff = ttk.Frame(self.nb, padding=6)
        self.nb.add(ff, text="Report files")
        ttk.Button(ff, text="Open HTML report", command=lambda: self._open_ext(".html")).pack(anchor="w")
        ttk.Button(ff, text="Open Excel matrix", command=lambda: self._open_ext(".xlsx")).pack(anchor="w", pady=4)
        ttk.Button(ff, text="Open report folder", command=lambda: open_path(self.out.get())).pack(anchor="w")
        self.file_list = tk.Listbox(ff, font=("Consolas", 10))
        self.file_list.pack(fill="both", expand=True, pady=(6, 0))

    def _tree_tab(self, name: str) -> ttk.Treeview:
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=name)
        t = ttk.Treeview(f, show="headings")
        ys = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        xs = ttk.Scrollbar(f, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        t.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        f.rowconfigure(0, weight=1)
        f.columnconfigure(0, weight=1)
        for status, fill in FILLS.items():
            t.tag_configure(status, background="#" + fill)
        return t

    # actions
    def _pick(self, var: tk.StringVar, label: str, types=None) -> None:
        p = filedialog.askopenfilename(title=label, filetypes=types or FILETYPES)
        if p:
            var.set(p)
            if p.lower().endswith(".pdf"):
                self._review_pdf()

    def _review_pdf(self) -> None:
        path = self.clauses.get()
        if not path.lower().endswith(".pdf"):
            messagebox.showinfo("PDF", "Choose the standard or spec PDF first (step 1).")
            return
        try:
            from .pdfimport import extract_clauses
            found = extract_clauses(path)
        except Exception as exc:
            messagebox.showerror("PDF", str(exc))
            return
        PdfReview(self, path, found, self.std_name.get().strip(), self.out.get(), self._use_reviewed)

    def _use_reviewed(self, csv_path: str, draft_path) -> None:
        self.clauses.set(csv_path)
        if draft_path and not self.req.get():
            self.req.set(draft_path)

    def _pick_out(self) -> None:
        p = filedialog.askdirectory()
        if p:
            self.out.set(p)

    def _demo(self) -> None:
        d = os.path.join(self.out.get(), "demo_inputs")
        os.makedirs(d, exist_ok=True)
        for var, name in ((self.req, "requirements.csv"), (self.tests, "tests.csv"), (self.res, "results.csv"),
                          (self.clauses, "standard_clauses.csv")):
            dst = os.path.join(d, name)
            shutil.copy(os.path.join(DEMO_DIR, name), dst)
            var.set(dst)
        self.project.set("Demo: smart charger")
        self.std_name.set("DPS-01 Demo product spec")

    def _run(self) -> None:
        if not self.req.get() or not self.tests.get():
            messagebox.showinfo("Files", "Choose the requirements and test case files (or press Load demo files).")
            return
        args = (self.req.get(), self.tests.get(), self.res.get() or None, self.out.get(), self.project.get(),
                self.gate.get(), float(self.min_cov.get()), self.allow_failed.get(), self.high_risk.get(),
                self.clauses.get() or None, self.std_name.get().strip())
        self.run_btn.state(["disabled"])
        self.prog.start(12)
        self.banner.configure(text="Working...", bg="#fff3cd", fg="#7a5b00")

        def work():
            try:
                req, tests, res, out, project, gate, cov, allow, hr, cl, std = args
                rep = analyze(load_requirements(req), load_tests(tests), load_results(res),
                              load_clauses(cl, std), std)
                reasons = rep.gate(cov, allow, hr) if gate else None
                files = write_all(rep, out, project, reasons)
                charts = os.path.join(out, "charts")
                write_html(rep, files[0], project, reasons, save_charts_to=charts)
                self.q.put(("done", (rep, reasons, files, charts)))
            except Exception as exc:
                self.q.put(("error", exc))
        threading.Thread(target=work, daemon=True).start()

    def _drain(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.prog.stop()
                self.run_btn.state(["!disabled"])
                if kind == "error":
                    self.banner.configure(text="Could not read the files", bg="#ffebee", fg="#c62828")
                    messagebox.showerror("Error", f"{payload}\n\nCheck the column names (see README).")
                else:
                    self._show(*payload)
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _show(self, rep, reasons, files, charts_dir) -> None:
        if reasons is None:
            self.banner.configure(text=f"Verified {rep.verified_pct:.0f}%  |  coverage {rep.coverage_pct:.0f}%",
                                  bg="#37474f", fg="white")
        elif not reasons:
            self.banner.configure(text="Release gate PASSED", bg=COLORS["VERIFIED"], fg="white")
        else:
            self.banner.configure(text="Release gate BLOCKED:  " + ";  ".join(reasons), bg=COLORS["FAILED"],
                                  fg="white", wraplength=820, justify="left")
        vals = {"Clauses covered": f"{rep.clause_coverage_pct:.0f}%" if rep.clauses else "-",
                "Requirements": len(rep.requirements), "Coverage": f"{rep.coverage_pct:.0f}%",
                "Verified": f"{rep.verified_pct:.0f}%", "Failed": rep.count("FAILED"),
                "Not covered": rep.count("NOT_COVERED"), "High risk open": len(rep.high_risk_open)}
        for k, v in vals.items():
            self.card_vals[k].configure(text=str(v))

        st = self.std_tab
        st.delete(*st.get_children())
        st["columns"] = ["clause", "title", "status", "requirements"]
        for c, w in (("clause", 90), ("title", 280), ("status", 130), ("requirements", 460)):
            st.heading(c, text=c.title())
            st.column(c, width=w, minwidth=w, anchor="center" if c in ("clause", "status") else "w", stretch=False)
        if rep.clauses:
            for c in rep.clauses:
                st.insert("", "end", tags=(c.status,), values=[
                    c.clause.clause_id, c.clause.title, c.status.replace("_", " "),
                    "   ".join(f"{r} ({v.replace('_', ' ').lower()})" for r, v in c.req_status.items()) or "none"])
        else:
            st.insert("", "end", values=["", "No standard loaded (optional: step 1)", "", ""])

        tests = [t.test_id for t in rep.tests]
        cols = ["req", "title", "risk", "status"] + tests
        t = self.matrix
        t.delete(*t.get_children())
        t["columns"] = cols
        for c, w in zip(cols, [80, 320, 70, 125] + [52] * len(tests)):
            t.heading(c, text=c.upper() if c in ("req", "risk", "status") else (c.title() if c == "title" else c))
            t.column(c, width=w, minwidth=w, anchor="w" if c == "title" else "center", stretch=False)
        sym = {"PASS": "✔", "FAIL": "✖", "BLOCKED": "■", "NOT_RUN": "•"}
        for r in rep.requirements:
            t.insert("", "end", tags=(r.status,), values=[r.req.req_id, r.req.title, r.req.risk,
                     r.status.replace("_", " ")] + [sym.get(r.results.get(x, ""), "") for x in tests])

        it = self.issues
        it.delete(*it.get_children())
        it["columns"] = ["type", "item", "detail"]
        for c, w in (("type", 260), ("item", 100), ("detail", 420)):
            it.heading(c, text=c.title())
            it.column(c, width=w, anchor="w")
        for a, b, c in _issues(rep):
            tag = "FAILED" if "failed" in a else "NOT_COVERED" if "covered" in a else "BLOCKED"
            it.insert("", "end", values=[a, b, c], tags=(tag,))

        for w in self.chart_row.winfo_children():
            w.destroy()
        self._photos = []
        for name in ("status", "risk"):
            p = os.path.join(charts_dir, f"chart_{name}.png")
            if os.path.exists(p):
                maxw = max(300, (self.nb.winfo_width() - 40) // 2)
                try:
                    from PIL import Image, ImageTk
                    im = Image.open(p)
                    im.thumbnail((maxw, 600))
                    ph = ImageTk.PhotoImage(im)
                except ImportError:
                    ph = tk.PhotoImage(file=p)
                    k = max(1, int(ph.width() / maxw + 0.999))
                    ph = ph.subsample(k)
                self._photos.append(ph)
                tk.Label(self.chart_row, image=ph, bg="white").pack(side="left", padx=8, pady=8)

        self.files = files
        self.file_list.delete(0, "end")
        for f in files:
            self.file_list.insert("end", os.path.abspath(f))
        self.nb.select(0 if rep.clauses else 1)

    def _open_ext(self, ext: str) -> None:
        f = next((x for x in self.files if x.endswith(ext)), None)
        if f:
            open_path(os.path.abspath(f))
        else:
            messagebox.showinfo("Report", "Run first. Excel output needs openpyxl installed.")


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
