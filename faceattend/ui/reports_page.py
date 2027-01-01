import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox, filedialog
from zoneinfo import ZoneInfo

from faceattend.core import alerts
from faceattend.core import config
from faceattend.core import reports
from faceattend.ui import theme
from faceattend.ui.theme import C, F, px


class SummaryPage(tk.Frame):
    """Per-student attendance %, defaulters, CSV export and data deletion."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.rows, self.subject_rows = app, [], []
        self.row_ids = {}
        self.sending = False
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", pady=(0, 12))
        tk.Label(head, text="Attendance summary", font=F(16, "bold"), fg=C["text"], bg=C["bg"]).pack(side="left")
        buttons = [("Export CSV", self.export, "primary"), ("Refresh", self.load, "secondary")]
        if config.CURRENT_ROLE == "admin":
            buttons.insert(1, ("Delete student", self.delete, "danger"))
            buttons.append(("Email low attendance", self.send_alerts, "secondary"))
        for text, cmd, variant in buttons:
            theme.RoundButton(head, text, command=cmd, variant=variant, height=34,
                              size=9).pack(side="right", padx=(8, 0))
        self.only_low = tk.BooleanVar(value=False)
        tk.Checkbutton(head, text=f"Below {config.REQUIRED_PERCENT:.0f}% only", variable=self.only_low,
                       command=self.render, bg=C["bg"], fg=C["muted"], selectcolor=C["surface2"],
                       activebackground=C["bg"]).pack(side="right", padx=8)
        self.view = tk.StringVar(value="Overall")
        box = ttk.Combobox(head, textvariable=self.view, state="readonly", width=22,
                           style="Dark.TCombobox", font=F(10))
        box.configure(postcommand=lambda: box.configure(values=self.view_choices()))
        box.bind("<<ComboboxSelected>>", lambda e: self.render())
        box.pack(side="left", padx=(16, 0))
        columns = reports.HEADER + ["Subject"]
        self.tree = ttk.Treeview(self, columns=columns, show="headings", style="Dark.Treeview")
        for name in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=px(200 if name == "Name" else 100), anchor="w")
        self.tree.tag_configure("DEFAULTER", foreground=C["err"])
        self.tree.pack(fill="both", expand=True)

    def activate(self):
        self.load()

    def load(self):
        db = self.app.db
        if not db.conn and not db.connect():
            messagebox.showerror("Database", db.status)
            return
        students = [(s[0], s[1], s[2], s[8], s[6].date() if s[6] else None) for s in db.get_all_students()]
        lectures = [(r[2], r[5], r[6], r[7], r[8], r[10]) for r in db.get_lectures()]
        events = db.get_confirmed_events()
        rules = (datetime.now(ZoneInfo(config.TIMEZONE)), config.MIN_PRESENCE_RATIO, config.REQUIRED_PERCENT)
        self.rows = reports.build_report(students, [r[:5] for r in lectures], events, *rules)
        self.subject_rows = reports.build_subject_report(students, lectures, events, *rules)
        self.render()

    def view_choices(self):
        return ["Overall", "All subjects"] + sorted({r[8] for r in self.subject_rows}, key=str.casefold)

    def visible(self):
        view = self.view.get()
        if view == "Overall":
            rows = self.rows
        else:
            rows = [r for r in self.subject_rows if view in ("All subjects", r[8])]
        return [r for r in rows if not self.only_low.get() or r[7] == "DEFAULTER"]

    def render(self):
        self.tree.delete(*self.tree.get_children())
        self.row_ids = {}
        for r in self.visible():
            item = self.tree.insert("", tk.END, values=r, tags=(r[7],))
            self.row_ids[item] = r[0]

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="attendance_summary.csv")
        if not path:
            return
        try:
            header = reports.HEADER if self.view.get() == "Overall" else reports.HEADER + ["Subject"]
            reports.export_csv(path, self.visible(), header)
        except OSError as e:
            messagebox.showerror("Export failed", str(e))

    def delete(self):
        picked = self.tree.selection()
        if not picked:
            return
        student_id = self.row_ids[picked[0]]
        if not messagebox.askyesno(
                "Delete student", f"Permanently delete {student_id}, including face data and attendance?"):
            return
        if not self.app.db.delete_student(student_id, config.CURRENT_EMAIL):
            messagebox.showerror("Delete", "Could not delete this student.")
        self.app.refresh_list()
        self.load()

    def send_alerts(self):
        if self.sending:
            return
        if not alerts.is_configured():
            messagebox.showwarning("Email not set up",
                                   "Copy email_secrets.example.py to email_secrets.py, fill it in "
                                   "and restart the app.")
            return
        self.load()
        db = self.app.db
        if not db.conn:
            return
        batch, missing = alerts.build_alerts(
            self.subject_rows, db.get_alert_contacts(), db.get_recently_alerted(config.ALERT_COOLDOWN_DAYS),
            config.REQUIRED_PERCENT, config.ALERT_MIN_HELD)
        note = f"\n{len(missing)} low student(s) have no email address." if missing else ""
        if not batch:
            messagebox.showinfo("Email alerts", "No new alerts to send." + note)
            return
        if not messagebox.askyesno("Email alerts",
                                   f"Email students/parents of {len(batch)} student(s)?" + note):
            return
        self.sending = True
        result = []
        worker = threading.Thread(target=lambda: result.append(alerts.send_alerts(batch)), daemon=True)
        worker.start()

        def wait():  # database and Tk calls stay on the main thread
            if worker.is_alive():
                self.after(200, wait)
                return
            self.sending = False
            sent, errors = result[0] if result else ([], ["Sending stopped unexpectedly."])
            db.log_alerts(sent, config.CURRENT_EMAIL)
            text = f"Sent alerts for {len(sent)} of {len(batch)} student(s)."
            if errors:
                text += "\n\nProblems:\n" + "\n".join(errors[:5])
            messagebox.showinfo("Email alerts", text)

        wait()
