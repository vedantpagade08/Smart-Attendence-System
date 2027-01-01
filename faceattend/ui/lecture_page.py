import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk, messagebox
from zoneinfo import ZoneInfo

from faceattend.core import config
from faceattend.ui import theme
from faceattend.ui.theme import C, F, px

TZ = ZoneInfo(config.TIMEZONE)

DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")
TIME_FORMATS = ("%H:%M", "%I:%M %p", "%I:%M%p")
REPEAT_CHOICES = ["Does not repeat", "Weekly for 2 weeks", "Weekly for 4 weeks",
                  "Weekly for 8 weeks", "Weekly for 12 weeks", "Weekly for 16 weeks"]


def _now() -> datetime:
    return datetime.now(TZ)


def parse_date(text: str):
    text = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def parse_time(text: str):
    text = text.strip().upper()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            pass
    return None


def _repeat_count(choice: str) -> int:
    for word in choice.split():
        if word.isdigit():
            return int(word)
    return 1


def lecture_state(row, now: datetime) -> str:
    """CANCELLED / LIVE / UPCOMING / DONE for a Lectures row."""
    if str(row[8]).upper() == "CANCELLED":
        return "CANCELLED"
    day, start, end = row[5], row[6], row[7]
    begins = datetime.combine(day, start, tzinfo=TZ)
    ends = datetime.combine(day, end, tzinfo=TZ)
    if now < begins:
        return "UPCOMING"
    if now <= ends:
        return "LIVE"
    return "DONE"


class LecturePage(tk.Frame):
    """Schedule lectures (one-off or weekly) and manage the timetable."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.rows = []
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0, minsize=px(350))
        self.grid_columnconfigure(1, weight=1)
        self._build_form().grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self._build_list().grid(row=0, column=1, sticky="nsew")

    def _build_form(self):
        card = theme.Card(self, "Schedule a lecture", "* required")
        body = card.body
        self.e = {}

        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(side="bottom", fill="x")
        theme.RoundButton(actions, "Schedule lecture", command=self.schedule,
                          variant="primary", height=44, size=11, icon="✓").pack(fill="x")
        theme.RoundButton(actions, "Clear form", command=self.clear_form,
                          variant="secondary", height=36, size=9).pack(fill="x", pady=(8, 0))

        wrap, ent, _ = theme.labeled_entry(body, "LECTURE TITLE *")
        wrap.pack(fill="x")
        self.e["title"] = ent

        row = tk.Frame(body, bg=C["surface"])
        row.pack(fill="x", pady=(10, 0))
        row.grid_columnconfigure((0, 1), weight=1, uniform="l1")
        self.class_var = tk.StringVar()
        wrap, self.class_cb = theme.labeled_combo(row, "CLASS *", self.class_var, [])
        wrap.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        wrap, ent, _ = theme.labeled_entry(row, "ROOM")
        wrap.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.e["room"] = ent

        row = tk.Frame(body, bg=C["surface"])
        row.pack(fill="x", pady=(10, 0))
        row.grid_columnconfigure((0, 1), weight=1, uniform="l0")
        self.subject_var = tk.StringVar()
        wrap, self.subject_cb = theme.labeled_combo(row, "SUBJECT *", self.subject_var, [])
        wrap.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        wrap, ent, _ = theme.labeled_entry(row, "TEACHER")
        wrap.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.e["teacher"] = ent

        wrap, ent, _ = theme.labeled_entry(body, "DATE *   (YYYY-MM-DD)")
        wrap.pack(fill="x", pady=(10, 0))
        self.e["date"] = ent
        ent.insert(0, _now().strftime("%Y-%m-%d"))

        row = tk.Frame(body, bg=C["surface"])
        row.pack(fill="x", pady=(10, 0))
        row.grid_columnconfigure((0, 1), weight=1, uniform="l2")
        wrap, ent, _ = theme.labeled_entry(row, "START *   (HH:MM)")
        wrap.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.e["start"] = ent
        wrap, ent, _ = theme.labeled_entry(row, "END *   (HH:MM)")
        wrap.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.e["end"] = ent

        self.repeat_var = tk.StringVar(value=REPEAT_CHOICES[0])
        wrap, _cb = theme.labeled_combo(body, "REPEAT", self.repeat_var, REPEAT_CHOICES)
        wrap.pack(fill="x", pady=(10, 0))

        wrap, ent, _ = theme.labeled_entry(body, "NOTES")
        wrap.pack(fill="x", pady=(10, 0))
        self.e["notes"] = ent
        return card

    def _build_list(self):
        col = tk.Frame(self, bg=C["bg"])

        head = tk.Frame(col, bg=C["bg"])
        head.pack(fill="x", pady=(0, 12))
        tk.Label(head, text="Lecture timetable", font=F(16, "bold"), fg=C["text"], bg=C["bg"]).pack(side="left")
        theme.RoundButton(head, "Refresh", command=self.load, variant="secondary", height=34,
                          size=9, icon="↻").pack(side="right")
        self.filter_var = tk.StringVar(value="Upcoming")
        theme.Segmented(head, self.filter_var, ["Today", "Upcoming", "All"]).pack(side="right", padx=(0, 10))
        self.filter_var.trace_add("write", lambda *a: self.load())

        tiles = tk.Frame(col, bg=C["bg"])
        tiles.pack(fill="x")
        for i in range(3):
            tiles.grid_columnconfigure(i, weight=1, uniform="t")
        self.t_today = theme.StatTile(tiles, "Today", 0, C["accent"])
        self.t_live = theme.StatTile(tiles, "In session now", 0, C["ok"])
        self.t_next = theme.StatTile(tiles, "Upcoming", 0, C["info"])
        for i, t in enumerate((self.t_today, self.t_live, self.t_next)):
            t.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 2 else 6))

        foot = tk.Frame(col, bg=C["bg"])
        foot.pack(side="bottom", fill="x", pady=(12, 0))
        self.lbl_info = tk.Label(foot, text="", font=F(10), fg=C["muted"], bg=C["bg"])
        self.lbl_info.pack(side="left")
        theme.RoundButton(foot, "Delete", command=self.delete_selected, variant="danger",
                          height=38, icon="✕").pack(side="right")
        theme.RoundButton(foot, "Cancel lecture", command=self.cancel_selected, variant="secondary",
                          height=38, icon="⊘").pack(side="right", padx=(0, 8))
        theme.RoundButton(foot, "Restore", command=self.restore_selected, variant="secondary",
                          height=38, icon="↺").pack(side="right", padx=(0, 8))

        card = theme.Card(col, pad=0)
        card.pack(fill="both", expand=True, pady=(14, 0))
        wrap = tk.Frame(card.body, bg=C["surface"])
        wrap.pack(fill="both", expand=True)
        cols = (("date", "Date", 100, "w"), ("time", "Time", 110, "w"), ("title", "Lecture", 200, "w"),
                ("class", "Class", 80, "center"), ("room", "Room", 80, "center"),
                ("teacher", "Teacher", 130, "w"), ("state", "Status", 100, "center"))
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings",
                                 style="Dark.Treeview", selectmode="browse")
        for cid, text, width, anchor in cols:
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=px(width), anchor=anchor, stretch=(cid == "title"))
        self.tree.tag_configure("odd", background=theme.mix(C["surface"], C["surface2"], 0.55))
        self.tree.tag_configure("even", background=C["surface"])
        self.tree.tag_configure("LIVE", foreground=C["ok"])
        self.tree.tag_configure("UPCOMING", foreground=C["text"])
        self.tree.tag_configure("DONE", foreground=C["faint"])
        self.tree.tag_configure("CANCELLED", foreground=C["err"])
        sc = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        return col

    # ------------------------------------------------------------ lifecycle
    def activate(self):
        self.load()

    def _ensure_db(self) -> bool:
        db = self.app.db
        if db.conn or db.connect():
            self.app._refresh_chips()
            return True
        self.app._refresh_chips()
        messagebox.showerror("Database", db.status)
        return False

    def load(self):
        if not self._ensure_db():
            return
        db = self.app.db
        self.class_cb.configure(values=db.get_classes())
        self.subject_cb.configure(values=db.get_subjects())

        now = _now()
        today = now.date()
        mode = self.filter_var.get()
        if mode == "Today":
            rows = db.get_lectures(today, today)
        elif mode == "Upcoming":
            rows = db.get_lectures(today, None)
        else:
            rows = db.get_lectures()
        self.rows = rows

        for item in self.tree.get_children():
            self.tree.delete(item)
        glyph = {"LIVE": "● LIVE", "UPCOMING": "Upcoming", "DONE": "Done", "CANCELLED": "Cancelled"}
        for i, r in enumerate(rows):
            state = lecture_state(r, now)
            time_txt = f"{r[6].strftime('%H:%M')} – {r[7].strftime('%H:%M')}"
            self.tree.insert("", tk.END, iid=str(r[0]), tags=("odd" if i % 2 else "even", state), values=(
                r[5].strftime("%a %d %b"), time_txt, r[1], r[2], r[4] or "", r[3] or "", glyph[state]))

        # tiles are always based on the whole schedule from today, regardless of the filter
        sched = rows if mode != "Today" else db.get_lectures(today, None)
        states = [(r, lecture_state(r, now)) for r in sched]
        self.t_today.set(sum(1 for r, s in states if r[5] == today and s != "CANCELLED"))
        self.t_live.set(sum(1 for _, s in states if s == "LIVE"))
        self.t_next.set(sum(1 for _, s in states if s == "UPCOMING"))
        self.lbl_info.config(text=f"{len(rows)} lecture(s) shown" if rows else "No lectures to show")

    # --------------------------------------------------------------- actions
    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Lectures", "Select a lecture in the table first.")
            return None
        lecture_id = int(sel[0])
        for r in self.rows:
            if r[0] == lecture_id:
                return r
        return None

    def schedule(self):
        title = self.e["title"].get().strip()
        class_name = self.class_var.get().strip()
        room = self.e["room"].get().strip()
        teacher = self.e["teacher"].get().strip()
        notes = self.e["notes"].get().strip()
        subject = " ".join(self.subject_var.get().split())
        day = parse_date(self.e["date"].get())
        start = parse_time(self.e["start"].get())
        end = parse_time(self.e["end"].get())

        if not title or not class_name or not subject:
            messagebox.showwarning("Missing fields", "Lecture title, class and subject are required.")
            return
        if day is None:
            messagebox.showwarning("Date", "Enter the date as YYYY-MM-DD (for example 2026-12-08).")
            return
        if start is None or end is None:
            messagebox.showwarning("Time", "Enter start and end times as HH:MM, 24-hour (for example 09:30).")
            return
        if end <= start:
            messagebox.showwarning("Time", "End time must be after the start time.")
            return
        if datetime.combine(day, end, tzinfo=TZ) < _now():
            messagebox.showwarning("Date", "That lecture has already ended. Pick a current or future time.")
            return
        if not self._ensure_db():
            return

        db = self.app.db
        weeks = _repeat_count(self.repeat_var.get())
        batch, clashes = [], []
        for n in range(weeks):
            d = day + timedelta(weeks=n)
            for c in db.find_lecture_conflicts(class_name, room, d, start, end):
                clashes.append(f"{d.strftime('%d %b')}: “{c[1]}” ({c[2]}"
                               f"{', room ' + c[3] if c[3] else ''}, "
                               f"{c[4].strftime('%H:%M')}–{c[5].strftime('%H:%M')})")
            batch.append({"title": title, "class_name": class_name, "teacher": teacher, "room": room,
                          "day": d, "start": start, "end": end, "notes": notes, "subject": subject})
        if clashes:
            shown = "\n".join(clashes[:6]) + (f"\n…and {len(clashes) - 6} more" if len(clashes) > 6 else "")
            messagebox.showerror("Schedule clash",
                                 "This overlaps lectures that are already scheduled for the same class "
                                 "or room:\n\n" + shown)
            return

        saved = db.add_lectures(batch, config.CURRENT_EMAIL)
        if not saved:
            messagebox.showerror("Error", "Could not save the lecture. Check the database connection.")
            return
        self.app.log_msg(f"Scheduled {saved} lecture(s): {title} · {class_name}")
        messagebox.showinfo("Scheduled", f"{saved} lecture(s) scheduled for {class_name}.")
        # keep class/date/room/times for quick entry of the next one
        self.e["title"].delete(0, tk.END)
        self.e["notes"].delete(0, tk.END)
        self.repeat_var.set(REPEAT_CHOICES[0])
        self.load()

    def cancel_selected(self):
        r = self._selected()
        if r is None:
            return
        if str(r[8]).upper() == "CANCELLED":
            messagebox.showinfo("Lectures", "That lecture is already cancelled.")
            return
        if messagebox.askyesno("Cancel lecture", f"Cancel “{r[1]}” for {r[2]} on {r[5].strftime('%d %b')}?"):
            self.app.db.set_lecture_status(r[0], "CANCELLED")
            self.app.log_msg(f"Cancelled lecture: {r[1]} · {r[2]}")
            self.load()

    def restore_selected(self):
        r = self._selected()
        if r is None:
            return
        if str(r[8]).upper() != "CANCELLED":
            messagebox.showinfo("Lectures", "Only cancelled lectures can be restored.")
            return
        clashes = self.app.db.find_lecture_conflicts(r[2], r[4] or "", r[5], r[6], r[7])
        if clashes:
            messagebox.showerror("Schedule clash", "Another lecture now occupies that slot, so this one "
                                                   "can't be restored.")
            return
        self.app.db.set_lecture_status(r[0], "SCHEDULED")
        self.app.log_msg(f"Restored lecture: {r[1]} · {r[2]}")
        self.load()

    def delete_selected(self):
        r = self._selected()
        if r is None:
            return
        if messagebox.askyesno("Delete lecture",
                               f"Permanently delete “{r[1]}” for {r[2]} on {r[5].strftime('%d %b')}?\n\n"
                               "Attendance events already linked to it are kept."):
            self.app.db.delete_lecture(r[0])
            self.app.log_msg(f"Deleted lecture: {r[1]} · {r[2]}")
            self.load()

    def clear_form(self):
        for key, ent in self.e.items():
            ent.delete(0, tk.END)
        self.e["date"].insert(0, _now().strftime("%Y-%m-%d"))
        self.class_var.set("")
        self.subject_var.set("")
        self.repeat_var.set(REPEAT_CHOICES[0])
