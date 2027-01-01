import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox
from zoneinfo import ZoneInfo

import cv2
from PIL import Image, ImageTk

from faceattend.core import accounts
from faceattend.core import backup
from faceattend.core import config
from faceattend.ui import theme
from faceattend.core.camera_manager import camera_manager
from faceattend.core.database import DatabaseManager
from faceattend.core.face_processor import FaceProcessor
from faceattend.ui.lecture_page import LecturePage
from faceattend.ui.reports_page import SummaryPage
from faceattend.ui.users_page import UsersPage
from faceattend.ui.theme import C, F, px
from faceattend.ui.wall_monitor import WallPage

POSE_LABELS = {
    "front": "Front",
    "left_angled": "Left tilt",
    "right_angled": "Right tilt",
    "left_side": "Left side",
    "right_side": "Right side",
}


def pretty(pose: str) -> str:
    return POSE_LABELS.get(pose, pose.replace("_", " ").title())


class AdminApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("FaceAttend — Admin Console")
        theme.apply_theme(self.root)
        theme.center_geometry(self.root, 1440, 860)
        self.root.minsize(px(1100), px(640))

        self.processor = FaceProcessor()
        print("Models loaded:", self.processor.models_loaded)
        if not self.processor.models_loaded:
            messagebox.showerror("Model Error", "YuNet / SFace models not loaded!\nCheck the models folder.")

        self.db = DatabaseManager()

        self.collecting = False
        self.accepted_vectors = []
        self.accepted_thumbs = []
        self.accepted_count = 0
        self.last_accept_time = 0.0
        self.camera_running = False
        self.phase_index = 0
        self.phase_order = ["front", "left_angled", "right_angled", "left_side", "right_side"]
        self.phase_prompts = {
            "front": "Look straight at the camera",
            "left_angled": "Turn slightly to your left",
            "right_angled": "Turn slightly to your right",
            "left_side": "Turn further to your left",
            "right_side": "Turn further to your right",
        }
        self._students = []
        self._thumb_imgs = []
        self.pages = {}
        self.tabs = {}
        self.current = None
        self.consent = None
        self.backup_thread = None
        self.backup_result = None
        self.backup_manual = False
        self.backup_warned = False

        self._build_ui()
        self.db.connect()
        self._refresh_chips()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(300, self._update_video)
        self.root.after(2000, self._daily_backup)

    # ============================================================ backup
    def _daily_backup(self):
        self.start_backup()
        self.root.after(60 * 60 * 1000, self._daily_backup)  # catches the date changing

    def start_backup(self, manual=False):
        if self.backup_thread and self.backup_thread.is_alive():
            return
        if not self.db.conn:
            if manual:
                messagebox.showerror("Backup", "Connect the database first.")
            return
        self.backup_manual, self.backup_result = manual, None
        self.backup_thread = threading.Thread(
            target=lambda: setattr(self, "backup_result", backup.run_backup(force=manual)), daemon=True)
        self.backup_thread.start()
        self.root.after(500, self._finish_backup)

    def _finish_backup(self):
        if self.backup_thread.is_alive():
            self.root.after(500, self._finish_backup)
            return
        path, error = self.backup_result or (None, "Backup stopped unexpectedly.")
        if error:
            self.log_msg(f"Failed to back up database: {error}")
            if self.backup_manual or not self.backup_warned:
                self.backup_warned = True
                messagebox.showwarning("Backup failed", error)
        elif path:
            self.log_msg(f"Database backup saved: {path}")
            if self.backup_manual:
                messagebox.showinfo("Backup", f"Saved to:\n{path}")

    # ================================================================== UI
    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        self._build_topbar()

        # one window: every screen is a page stacked in the same cell
        self.stage = tk.Frame(self.root, bg=C["bg"])
        self.stage.grid(row=1, column=0, sticky="nsew", padx=18, pady=(14, 16))
        self.stage.grid_rowconfigure(0, weight=1)
        self.stage.grid_columnconfigure(0, weight=1)

        reg = tk.Frame(self.stage, bg=C["bg"])
        reg.grid_rowconfigure(0, weight=1)
        reg.grid_columnconfigure(0, weight=0, minsize=px(350))
        reg.grid_columnconfigure(1, weight=1)
        reg.grid_columnconfigure(2, weight=0, minsize=px(320))
        self._build_form(reg).grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self._build_camera(reg).grid(row=0, column=1, sticky="nsew")
        self._build_side(reg).grid(row=0, column=2, sticky="nsew", padx=(14, 0))

        self.wall_page = WallPage(self.stage)
        self.lecture_page = LecturePage(self.stage, self)
        self.report_page = ReportPage(self.stage, self)

        self.summary_page = SummaryPage(self.stage, self)

        self.users_page = UsersPage(self.stage, self)

        for name, page in (("reg", reg), ("wall", self.wall_page), ("lectures", self.lecture_page),
                           ("report", self.report_page), ("summary", self.summary_page),
                           ("users", self.users_page)):
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page

        self._show_idle()
        self.video.show_placeholder("Camera is off", "Press “Start Camera” to begin enrolment")
        self.show_page(accounts.PAGES[config.CURRENT_ROLE][0] if config.CURRENT_ROLE == "teacher" else "reg")

    def show_page(self, name):
        if name == self.current or name not in accounts.PAGES.get(config.CURRENT_ROLE, ()):
            return
        if self.current == "wall":
            self.wall_page.deactivate()
        if name == "wall" and self.camera_running:
            self.stop_camera()
            self.log_msg("Registration camera stopped to free the camera for the wall view")
        self.pages[name].tkraise()
        self.current = name
        for key, tab in self.tabs.items():
            tab.set_active(key == name)
        if name == "wall":
            self.wall_page.activate()
        elif name == "lectures":
            self.lecture_page.activate()
        elif name == "report":
            self.report_page.activate()
        elif name == "summary":
            self.summary_page.activate()
        elif name == "users":
            self.users_page.activate()

    # -------------------------------------------------------------- top bar
    def _build_topbar(self):
        bar = tk.Frame(self.root, bg=C["sidebar"])
        bar.grid(row=0, column=0, sticky="ew")
        inner = tk.Frame(bar, bg=C["sidebar"])
        inner.pack(fill="x", padx=20, pady=(10, 0))

        theme.Brand(inner, "FaceAttend", "ADMIN CONSOLE").pack(side="left", pady=(0, 8))

        nav = tk.Frame(inner, bg=C["sidebar"])
        nav.pack(side="left", padx=(36, 0), pady=(6, 0))
        for key, text, icon in (("reg", "Registration", "◉"), ("wall", "Wall Camera", "▣"),
                                ("lectures", "Lectures", "◷"),
                                ("report", "Today's Attendance", "☰"),
                                ("summary", "Summary", "%"),
                                ("users", "Users", "☺")):
            if key not in accounts.PAGES.get(config.CURRENT_ROLE, ()):
                continue
            tab = theme.NavTab(nav, text, lambda k=key: self.show_page(k), active=False, icon=icon)
            tab.pack(side="left", padx=(0, 6))
            self.tabs[key] = tab

        user = tk.Frame(inner, bg=C["sidebar"])
        user.pack(side="right", pady=(0, 8))
        email = config.CURRENT_EMAIL
        col = tk.Frame(user, bg=C["sidebar"])
        self.user_label = tk.Label(col, text=email, font=F(9, "bold"), fg=C["text"], bg=C["sidebar"])
        self.user_label.pack(anchor="e")
        tk.Label(col, text=config.CURRENT_ROLE.title(), font=F(8), fg=C["muted"], bg=C["sidebar"]).pack(anchor="e")
        theme.Avatar(user, email[:1]).pack(side="right")
        col.pack(side="right", padx=(0, 10))

        chips = tk.Frame(inner, bg=C["sidebar"])
        chips.pack(side="right", padx=(0, 24), pady=(0, 8))
        self.chip_models = theme.Chip(chips, "Models", "idle")
        self.chip_db = theme.Chip(chips, "SQL Server", "idle")
        self.chip_cam = theme.Chip(chips, "Camera off", "idle")
        for c in (self.chip_models, self.chip_db, self.chip_cam):
            c.pack(side="left", padx=(0, 8))

        tk.Frame(bar, height=1, bg=C["border"]).pack(fill="x")

    def _refresh_chips(self):
        if self.processor.models_loaded:
            self.chip_models.set("Models ready", "ok")
        else:
            self.chip_models.set("Models missing", "err")
        if self.db.conn:
            self.chip_db.set("SQL Server connected", "ok")
        else:
            self.chip_db.set("SQL Server offline", "err")

    # ----------------------------------------------------------------- form
    def _build_form(self, parent):
        card = theme.Card(parent, "Student details", "* required")
        body = card.body
        self.entries = {}

        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(side="bottom", fill="x")
        theme.RoundButton(actions, "Save Student + Faces", command=self.save_student,
                          variant="primary", height=44, size=11, icon="✓").pack(fill="x")
        theme.RoundButton(actions, "Clear form", command=self.clear_form,
                          variant="secondary", height=36, size=9).pack(fill="x", pady=(8, 0))

        wrap, ent, box = theme.labeled_entry(body, "STUDENT ID *")
        wrap.pack(fill="x")
        gen = theme.RoundButton(box, "Generate", command=self.generate_student_id,
                                variant="ghost", height=26, size=9, radius=8)
        gen.configure(bg=C["surface2"])
        gen.pack(side="right", padx=(0, 4), before=ent)
        self.entries["Student ID*"] = ent

        wrap, ent, _ = theme.labeled_entry(body, "FULL NAME *")
        wrap.pack(fill="x", pady=(10, 0))
        self.entries["Full Name*"] = ent

        row = tk.Frame(body, bg=C["surface"])
        row.pack(fill="x", pady=(10, 0))
        row.grid_columnconfigure((0, 1), weight=1, uniform="c1")
        wrap, ent, _ = theme.labeled_entry(row, "CLASS *")
        wrap.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entries["Class*"] = ent
        self.stream_var = tk.StringVar()
        wrap, cb = theme.labeled_combo(row, "STREAM *", self.stream_var,
                                       ["Science", "Commerce", "Arts", "Computer Science", "Other"])
        wrap.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.entries["Stream*"] = cb

        row = tk.Frame(body, bg=C["surface"])
        row.pack(fill="x", pady=(10, 0))
        row.grid_columnconfigure((0, 1), weight=1, uniform="c2")
        wrap, ent, _ = theme.labeled_entry(row, "ROLL NUMBER *")
        wrap.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entries["Roll*"] = ent
        wrap, ent, _ = theme.labeled_entry(row, "PHONE")
        wrap.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.entries["Phone"] = ent

        wrap, ent, _ = theme.labeled_entry(body, "EMAIL")
        wrap.pack(fill="x", pady=(10, 0))
        self.entries["Email"] = ent

        tk.Label(body, text="GENDER *", font=F(9, "bold"), fg=C["muted"],
                 bg=C["surface"]).pack(anchor="w", pady=(12, 4))
        self.gender_var = tk.StringVar(value="Male")
        theme.Segmented(body, self.gender_var, ["Male", "Female", "Other"]).pack(fill="x")
        return card

    # --------------------------------------------------------------- camera
    def _build_camera(self, parent):
        card = theme.Card(parent, "Live capture", "automatic face collection")
        body = card.body

        btns = tk.Frame(body, bg=C["surface"])
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        specs = [
            ("Start Camera", self.start_camera, "success", "▶"),
            ("Stop", self.stop_camera, "secondary", "■"),
            ("Start Capture", self.start_collection, "primary", "◉"),
            ("Next Pose", self.next_phase, "secondary", "»"),
            ("Cancel", self.cancel_collection, "danger", "✕"),
        ]
        for i, (text, cmd, variant, icon) in enumerate(specs):
            btns.grid_columnconfigure(i, weight=1, uniform="b")
            theme.RoundButton(btns, text, command=cmd, variant=variant, width=10,
                              height=38, size=9, icon=icon).grid(row=0, column=i, sticky="ew",
                                                                padx=(0 if i == 0 else 4, 0 if i == 4 else 4))

        strip = tk.Frame(body, bg=C["surface"])
        strip.pack(side="bottom", fill="x", pady=(10, 0))
        counter = tk.Frame(strip, bg=C["surface"])
        counter.pack(side="right", padx=(12, 0))
        self.lbl_samples = tk.Label(counter, text=f"0 / {config.TARGET_SAMPLES}", font=F(18, "bold"),
                                    fg=C["text"], bg=C["surface"])
        self.lbl_samples.pack(anchor="e")
        tk.Label(counter, text="SAMPLES", font=F(8, "bold"), fg=C["muted"], bg=C["surface"]).pack(anchor="e")
        self.thumb_strip = tk.Canvas(strip, height=px(54), bg=C["surface"], highlightthickness=0, bd=0)
        self.thumb_strip.pack(side="left", fill="x", expand=True)

        self.stepper = theme.PoseStepper(body, [(k, pretty(k)) for k in self.phase_order])
        self.stepper.pack(side="bottom", fill="x", pady=(8, 0))

        banner = tk.Frame(body, bg=C["surface2"], highlightthickness=1, highlightbackground=C["border"])
        banner.pack(side="bottom", fill="x", pady=(10, 0))
        tk.Label(banner, text="◎", font=F(16), fg=C["accent2"], bg=C["surface2"]).pack(side="left", padx=(12, 8), pady=8)
        self.lbl_pose = tk.Label(banner, text="", font=F(11, "bold"), fg=C["text"], bg=C["surface2"], anchor="w")
        self.lbl_pose.pack(side="left", fill="x", expand=True)
        self.lbl_feedback = tk.Label(banner, text="", font=F(9, "bold"), fg=C["muted"], bg=C["surface2"])
        self.lbl_feedback.pack(side="right", padx=12)

        self.video = theme.VideoCanvas(body, height=px(240))
        self.video.pack(side="top", fill="both", expand=True)
        return card

    # ----------------------------------------------------------- right side
    def _build_side(self, parent):
        col = tk.Frame(parent, bg=C["bg"], width=px(320))
        col.grid_propagate(False)
        col.pack_propagate(False)

        students = theme.Card(col, "Registered students")
        students.pack(fill="both", expand=True)
        self.chip_count = theme.Chip(students.head, "0", "info", height=24)
        self.chip_count.pack(side="right")
        sb = students.body

        box = tk.Frame(sb, bg=C["surface2"], highlightthickness=1, highlightbackground=C["border"])
        box.pack(fill="x", pady=(0, 10))
        tk.Label(box, text="⌕", font=F(12), fg=C["muted"], bg=C["surface2"]).pack(side="left", padx=(10, 0))
        self.search_var = tk.StringVar()
        search = tk.Entry(box, textvariable=self.search_var, bg=C["surface2"], fg=C["text"],
                          insertbackground=C["text"], relief="flat", bd=0, font=F(10))
        search.pack(side="left", fill="x", expand=True, padx=8, pady=7)
        search.bind("<FocusIn>", lambda e: box.configure(highlightbackground=C["accent"]))
        search.bind("<FocusOut>", lambda e: box.configure(highlightbackground=C["border"]))
        self.search_var.trace_add("write", lambda *a: self._render_students())

        wrap = tk.Frame(sb, bg=C["surface"])
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=("ID", "Name", "Class", "Roll"), show="headings",
                                 style="Dark.Treeview", selectmode="browse")
        for col_id, text, width, anchor, stretch in (
            ("ID", "Student ID", 84, "w", False), ("Name", "Name", 100, "w", True),
            ("Class", "Class", 50, "center", False), ("Roll", "Roll", 44, "center", False),
        ):
            self.tree.heading(col_id, text=text, anchor=anchor)
            self.tree.column(col_id, width=px(width), anchor=anchor, stretch=stretch)
        self.tree.tag_configure("odd", background=theme.mix(C["surface"], C["surface2"], 0.55))
        self.tree.tag_configure("even", background=C["surface"])
        sc = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")

        logc = theme.Card(col, "Activity")
        logc.pack(fill="x", pady=(14, 0))
        lw = tk.Frame(logc.body, bg=C["surface"])
        lw.pack(fill="both", expand=True)
        self.log = tk.Text(lw, height=7, font=(theme.MONO, 9), state=tk.DISABLED, bg=C["surface"],
                           fg=C["text"], relief="flat", bd=0, wrap="word", cursor="arrow",
                           selectbackground=C["accent"], padx=0, pady=0, spacing1=2)
        ls = ttk.Scrollbar(lw, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=ls.set)
        self.log.pack(side="left", fill="both", expand=True)
        ls.pack(side="right", fill="y")
        self.log.tag_configure("ts", foreground=C["faint"])
        self.log.tag_configure("ok", foreground=C["ok"])
        self.log.tag_configure("warn", foreground=C["warn"])
        self.log.tag_configure("err", foreground=C["err"])
        self.log.tag_configure("info", foreground=C["text"])
        return col

    # ============================================================ helpers
    def log_msg(self, msg: str):
        low = msg.lower()
        if low.startswith(("failed", "could not")):
            tag = "err"
        elif low.startswith("rejected") or "cancel" in low or "cleared" in low or "stopped" in low:
            tag = "warn"
        elif low.startswith(("accepted", "student", "camera started", "generated")) or "reached" in low \
                or "saved" in low:
            tag = "ok"
        else:
            tag = "info"
        self.log.config(state=tk.NORMAL)
        self.log.insert(tk.END, datetime.now().strftime("%H:%M:%S  "), "ts")
        self.log.insert(tk.END, msg + "\n", tag)
        if int(self.log.index("end-1c").split(".")[0]) > 300:
            self.log.delete("1.0", "50.0")
        self.log.see(tk.END)
        self.log.config(state=tk.DISABLED)

    def _set_feedback(self, text, kind="muted"):
        colors = {"ok": C["ok"], "warn": C["warn"], "err": C["err"], "muted": C["muted"]}
        self.lbl_feedback.config(text=text, fg=colors.get(kind, C["muted"]))

    def _counts(self):
        counts = {}
        for _, angle in self.accepted_vectors:
            counts[angle] = counts.get(angle, 0) + 1
        return counts

    def _update_progress(self):
        active = self.phase_index if (self.collecting and self.phase_index < len(self.phase_order)) else -1
        self.stepper.update_state(self._counts(), config.POSE_TARGETS, active)
        self.lbl_samples.config(text=f"{len(self.accepted_vectors)} / {config.TARGET_SAMPLES}")

    def _render_thumbs(self):
        self.thumb_strip.delete("all")
        self._thumb_imgs = []
        thumbs = self.accepted_thumbs[-14:]
        if not thumbs:
            self.thumb_strip.create_text(4, px(27), text="Captured faces will appear here", anchor="w",
                                         fill=C["faint"], font=F(9))
            return
        size, step = px(48), px(54)
        for i, t in enumerate(thumbs):
            im = ImageTk.PhotoImage(Image.fromarray(t).resize((size, size), Image.Resampling.LANCZOS))
            self._thumb_imgs.append(im)
            x = 2 + i * step
            self.thumb_strip.create_rectangle(x - 1, 2, x + size + 1, size + 4, outline=C["ok"], width=1)
            self.thumb_strip.create_image(x, 3, image=im, anchor="nw")

    def _show_idle(self):
        self.lbl_pose.config(text="Ready — start the camera, then press Start Capture")
        self._set_feedback("")
        self._render_thumbs()
        self._update_progress()

    # ============================================================ camera
    def start_camera(self):
        if camera_manager.start_for_registration():
            self.camera_running = True
            self.chip_cam.set("Camera live", "ok")
            self.log_msg("Camera started for registration")
        else:
            self.chip_cam.set("Camera error", "err")
            messagebox.showerror("Camera Error", "Could not start camera for registration")

    def stop_camera(self):
        camera_manager.stop_registration()
        self.camera_running = False
        self.video.show_placeholder("Camera is off", "Press “Start Camera” to begin enrolment")
        self.chip_cam.set("Camera off", "idle")
        self._set_feedback("")
        self.log_msg("Camera stopped")

    # ============================================================ collection
    def start_collection(self):
        if not self.camera_running:
            messagebox.showwarning("Camera", "Please start the camera first.")
            return
        student_id = self.entries["Student ID*"].get().strip()
        if not student_id:
            messagebox.showwarning("Input", "Enter Student ID first.")
            return
        if self.db.student_exists(student_id):
            messagebox.showerror("Duplicate", f"Student ID '{student_id}' already exists!")
            return
        self.consent = self._ask_consent(student_id)
        if not self.consent:
            self.log_msg("Collection cancelled — no consent")
            return

        self.accepted_vectors = []
        self.accepted_thumbs = []
        self.accepted_count = 0
        self.collecting = True
        self.phase_index = 0
        self.last_accept_time = 0.0
        self.log_msg(f"Started face collection for {student_id}")
        self._render_thumbs()
        self._show_phase()
        self._update_progress()

    def _ask_consent(self, student_id):
        """Modal form. Returns the consent record, or None if closed without agreement."""
        win = tk.Toplevel(self.root, bg=C["bg"])
        win.title("Consent")
        win.resizable(False, False)
        win.transient(self.root)
        card = theme.Card(win, "Record consent")
        card.pack(padx=14, pady=14)
        tk.Label(card.body, text="Face embeddings (numbers, not photos) will be stored and used\n"
                                 "for attendance. For a minor, a parent or guardian must agree.",
                 font=F(9), fg=C["muted"], bg=C["surface"], justify="left").pack(anchor="w", pady=(0, 10))
        wrap, name, _ = theme.labeled_entry(card.body, "NAME OF PERSON AGREEING *")
        wrap.pack(fill="x", pady=(0, 10))
        relation = tk.StringVar(value="Student")
        wrap, box = theme.labeled_combo(card.body, "THEY ARE THE", relation, ["Student", "Parent", "Guardian"])
        box.configure(state="readonly")
        wrap.pack(fill="x", pady=(0, 10))
        wrap, parent_email, _ = theme.labeled_entry(card.body, "PARENT EMAIL (FOR ALERTS, OPTIONAL)")
        wrap.pack(fill="x", pady=(0, 10))
        parent_email.configure(width=38)
        agreed = tk.BooleanVar(value=False)
        tk.Checkbutton(card.body, text="This person has agreed", variable=agreed, bg=C["surface"],
                       fg=C["text"], selectcolor=C["surface2"], activebackground=C["surface"]).pack(anchor="w")
        result = []

        def submit():
            email = parent_email.get().strip()
            if not name.get().strip() or not agreed.get():
                messagebox.showwarning("Consent", "Enter the name and tick the agreement box.", parent=win)
            elif email and "@" not in email:
                messagebox.showwarning("Consent", "Enter a valid parent email or leave it blank.", parent=win)
            else:
                result.append({"student_id": student_id, "given_by": name.get().strip(),
                               "relationship": relation.get(), "parent_email": email,
                               "recorded_by": config.CURRENT_EMAIL})
                win.destroy()

        theme.RoundButton(card.body, "Record consent", command=submit, variant="primary",
                          height=40).pack(fill="x", pady=(10, 0))
        name.focus_set()
        win.grab_set()
        self.root.wait_window(win)
        return result[0] if result else None

    def next_phase(self):
        if not self.collecting:
            return
        self.phase_index += 1
        if self.phase_index >= len(self.phase_order):
            self.collecting = False
            self.lbl_pose.config(text="Capture complete — review the samples, then Save")
            self.log_msg("All poses finished")
            self._update_progress()
            messagebox.showinfo("Poses done", "Pose steps are finished.\nSave the student if the samples look right, or Cancel and start again.")
            return
        self._show_phase()
        self._update_progress()

    def _show_phase(self):
        pose = self.phase_order[self.phase_index]
        self.lbl_pose.config(text=f"{self.phase_index + 1}/{len(self.phase_order)}  ·  {self.phase_prompts[pose]}")
        self.log_msg(self.phase_prompts[pose])

    def cancel_collection(self):
        self.consent = None
        self.collecting = False
        self.accepted_vectors = []
        self.accepted_thumbs = []
        self.accepted_count = 0
        self.phase_index = 0
        self._show_idle()
        self.log_msg("Collection cancelled")

    # ============================================================ video loop
    def _update_video(self):
        try:
            self._video_tick()
        finally:
            self.root.after(30, self._update_video)

    def _video_tick(self):
        if not self.camera_running or self.current != "reg":
            return
        frame = camera_manager.get_registration_frame()
        if frame is None:
            return
        faces = self.processor.detect_faces(frame)
        display = frame.copy()
        fh, fw = display.shape[:2]
        feedback, kind = "No face detected", "warn"

        if faces is not None and len(faces) > 0:
            if len(faces) > 1:
                feedback, kind = f"{len(faces)} faces — one person at a time", "err"
                for f in faces:
                    x, y, w, h = f[:4].astype(int)
                    theme.draw_corner_box(display, x, y, w, h, theme.bgr(C["err"]))
            else:
                face = faces[0]
                x, y, w, h = face[:4].astype(int)
                good, reason = self.processor.check_quality(frame, face, allow_turn=True)
                color = theme.bgr(C["ok"]) if good else theme.bgr(C["warn"])
                theme.draw_corner_box(display, x, y, w, h, color)
                pose = self.processor.classify_pose(face)
                feedback, kind = (pretty(pose), "ok") if good else (reason, "warn")

                if self.collecting and good and self.phase_index < len(self.phase_order):
                    wanted = self.phase_order[self.phase_index]
                    have = sum(1 for _, ang in self.accepted_vectors if ang == wanted)
                    if pose != wanted:
                        feedback, kind = f"Need {pretty(wanted)}, seeing {pretty(pose)}", "warn"
                    elif have >= config.POSE_TARGETS[wanted]:
                        feedback, kind = f"{pretty(wanted)} done — press Next Pose", "ok"
                    else:
                        now = time.time()
                        if now - self.last_accept_time >= (config.COLLECTION_INTERVAL_MS / 1000.0):
                            vec = self.processor.extract_feature(frame, face)
                            if vec is None:
                                self.log_msg("Rejected: feature extraction failed")
                            elif self.processor.is_near_duplicate(vec, [v for v, _ in self.accepted_vectors]):
                                self.log_msg("Rejected: near-duplicate")
                            else:
                                self.accepted_vectors.append((vec, wanted))
                                thumb = self.processor.crop_thumb(frame, face)
                                if thumb is not None:
                                    self.accepted_thumbs.append(thumb)
                                    self._render_thumbs()
                                self.accepted_count += 1
                                self.last_accept_time = now
                                self.log_msg(f"Accepted {wanted} sample {have + 1}")
                                if have + 1 >= config.POSE_TARGETS[wanted]:
                                    self.log_msg(f"{wanted} target reached")
                                    self.next_phase()
                                self._update_progress()

        if self.collecting:
            cv2.ellipse(display, (fw // 2, fh // 2), (int(fh * 0.27), int(fh * 0.37)), 0, 0, 360,
                        (255, 255, 255), 1, cv2.LINE_AA)
        theme.draw_pill(display, "LIVE", (10, 10), theme.bgr(C["err"]), scale=0.45)

        self.video.show_frame(display)
        self._set_feedback(feedback, kind)
        self._update_progress()

    # ============================================================ database
    def save_student(self):
        student_id = self.entries["Student ID*"].get().strip()
        full_name = self.entries["Full Name*"].get().strip()
        class_name = self.entries["Class*"].get().strip()
        gender = self.gender_var.get()
        phone = self.entries["Phone"].get().strip()
        email = self.entries["Email"].get().strip()

        roll = self.entries["Roll*"].get().strip()
        stream = self.entries["Stream*"].get().strip()

        if not student_id or not full_name or not class_name or not stream or not roll:
            messagebox.showwarning("Missing Fields", "Student ID, Full Name, Class, Stream and Roll Number are required.")
            return
        if self.db.student_exists(student_id):
            messagebox.showerror("Duplicate", f"Student ID '{student_id}' already exists.")
            return
        front_count = sum(1 for _, ang in self.accepted_vectors if ang == "front")
        if front_count < 3:
            messagebox.showwarning("Incomplete", f"Need at least 3 front samples.\nCurrently have {front_count}.")
            return
        if not self.consent or self.consent["student_id"] != student_id:
            messagebox.showwarning("Consent", "No consent is recorded for this Student ID.\n"
                                              "Press Start Capture again.")
            return
        if not messagebox.askyesno("Approve samples", f"Save {len(self.accepted_vectors)} face samples for {full_name}?"):
            return

        if not self.db.conn and not self.db.connect():
            self._refresh_chips()
            messagebox.showerror("Database", self.db.status)
            return
        self._refresh_chips()

        matched_id = self.db.find_matching_student(
            [v for v, _ in self.accepted_vectors], threshold=config.ENROLL_DUPLICATE_THRESHOLD
        )
        if matched_id:
            messagebox.showerror(
                "Face Already Registered",
                f"This face is already registered under Student ID: {matched_id}\n\n"
                "Each person can only be registered once."
            )
            self.log_msg(f"Rejected: face already belongs to {matched_id}")
            return

        if self.db.add_student(student_id, full_name, class_name, gender, phone, email, stream, roll,
                               consent=self.consent):
            saved = self.db.save_embeddings(student_id, self.accepted_vectors)
            self.log_msg(f"Student {student_id} saved with {saved} faces")
            messagebox.showinfo("Success", f"Student '{full_name}' registered successfully!")
            self.clear_form()
            self.refresh_list()
        else:
            messagebox.showerror("Error", "Failed to save student.")

    def generate_student_id(self):
        class_name = self.entries["Class*"].get().strip()
        stream = self.entries["Stream*"].get().strip()
        if not class_name or not stream:
            messagebox.showwarning("Missing Info", "Please enter Class and Stream first.\nThen click Generate.")
            return
        if not self.db.conn and not self.db.connect():
            self._refresh_chips()
            messagebox.showerror("Database", self.db.status)
            return
        next_id = self.db.get_next_student_id(class_name, stream)
        self.entries["Student ID*"].delete(0, tk.END)
        self.entries["Student ID*"].insert(0, next_id)
        self.log_msg(f"Generated Student ID: {next_id}")

    def clear_form(self):
        self.consent = None
        for key, entry in self.entries.items():
            if key == "Stream*":
                self.stream_var.set("")
            else:
                entry.delete(0, tk.END)
        self.gender_var.set("Male")
        self.accepted_vectors = []
        self.accepted_thumbs = []
        self.accepted_count = 0
        self.collecting = False
        self.phase_index = 0
        self._show_idle()
        self.log_msg("Form cleared")

    def refresh_list(self):
        self._students = list(self.db.get_all_students())
        self._render_students()
        self._refresh_chips()
        self.log_msg("Student list refreshed")

    def _render_students(self):
        q = self.search_var.get().strip().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        shown = 0
        for s in self._students:
            roll = s[8] if len(s) > 8 and s[8] else ""
            values = (s[0], s[1], s[2], roll)
            if q and not any(q in str(v).lower() for v in values):
                continue
            self.tree.insert("", tk.END, values=values, tags=("odd" if shown % 2 else "even",))
            shown += 1
        total = len(self._students)
        self.chip_count.set(f"{shown}" if shown == total else f"{shown} / {total}", "info")

    # ============================================================ shutdown
    def on_close(self):
        try:
            self.wall_page.deactivate()
        except Exception:
            pass
        camera_manager.stop_all()
        self.db.disconnect()
        self.root.destroy()

    def run(self):
        self.refresh_list()
        self.root.mainloop()


class ReportPage(tk.Frame):
    """Today's attendance: summary tiles + table + bulk confirm (a page, not a window)."""

    def __init__(self, parent, app: AdminApp):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.day = datetime.now(ZoneInfo(config.TIMEZONE)).date()
        self.pending = []

        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", pady=(0, 12))
        tk.Label(head, text="Today's attendance", font=F(16, "bold"), fg=C["text"], bg=C["bg"]).pack(side="left")
        self.lbl_day = tk.Label(head, text="", font=F(10), fg=C["muted"], bg=C["bg"])
        self.lbl_day.pack(side="left", padx=(14, 0), pady=(5, 0))
        theme.RoundButton(head, "Refresh", command=self.load, variant="secondary", height=34,
                          size=9, icon="↻").pack(side="right")

        tiles = tk.Frame(self, bg=C["bg"])
        tiles.pack(fill="x")
        for i in range(4):
            tiles.grid_columnconfigure(i, weight=1, uniform="t")
        self.t_total = theme.StatTile(tiles, "Total events", 0, C["accent"])
        self.t_in = theme.StatTile(tiles, "Entries", 0, C["ok"])
        self.t_out = theme.StatTile(tiles, "Exits", 0, C["warn"])
        self.t_pend = theme.StatTile(tiles, "Pending review", 0, C["err"])
        for i, t in enumerate((self.t_total, self.t_in, self.t_out, self.t_pend)):
            t.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

        foot = tk.Frame(self, bg=C["bg"])
        foot.pack(side="bottom", fill="x", pady=(12, 0))
        self.lbl_pending = tk.Label(foot, text="", font=F(10), fg=C["muted"], bg=C["bg"])
        self.lbl_pending.pack(side="left")
        self.btn_confirm = theme.RoundButton(foot, "Confirm all pending", command=self.confirm_pending,
                                             variant="primary", height=38, icon="✓")
        self.btn_confirm.pack(side="right")

        card = theme.Card(self, pad=0)
        card.pack(fill="both", expand=True, pady=(14, 0))
        wrap = tk.Frame(card.body, bg=C["surface"])
        wrap.pack(fill="both", expand=True)
        cols = (("time", "Time", 90, "w"), ("type", "Event", 110, "w"), ("name", "Name", 220, "w"),
                ("class", "Class", 90, "center"), ("roll", "Roll", 80, "center"),
                ("conf", "Match", 80, "center"), ("status", "Status", 110, "center"))
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", style="Dark.Treeview")
        for cid, text, width, anchor in cols:
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=px(width), anchor=anchor, stretch=(cid == "name"))
        self.tree.tag_configure("odd", background=theme.mix(C["surface"], C["surface2"], 0.55))
        self.tree.tag_configure("even", background=C["surface"])
        self.tree.tag_configure("pending", foreground=C["warn"])
        sc = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")

    def activate(self):
        self.load()

    def load(self):
        db = self.app.db
        if not db.conn and not db.connect():
            self.app._refresh_chips()
            messagebox.showerror("Database", db.status)
            return
        self.app._refresh_chips()
        self.day = datetime.now(ZoneInfo(config.TIMEZONE)).date()
        self.lbl_day.config(text=self.day.strftime("%A, %d %B %Y"))
        rows = db.get_attendance_by_date(self.day)
        self.pending = db.get_pending_review_events()
        for item in self.tree.get_children():
            self.tree.delete(item)

        entries = exits = 0
        glyph = {"ENTRY": "▲  ENTRY", "RE-ENTRY": "↺  RE-ENTRY", "EXIT": "▼  EXIT"}
        for i, row in enumerate(rows):
            when = row[6]
            stamp = when.strftime("%H:%M:%S") if hasattr(when, "strftime") else str(when)
            etype = str(row[5])
            if etype in ("ENTRY", "RE-ENTRY"):
                entries += 1
            elif etype == "EXIT":
                exits += 1
            status = str(row[8])
            tags = ["odd" if i % 2 else "even"]
            if status.upper() == "PENDING":
                tags.append("pending")
            self.tree.insert("", tk.END, tags=tags, values=(
                stamp, glyph.get(etype, etype), row[2], row[3], row[4] or "", f"{row[7]:.2f}", status))

        self.t_total.set(len(rows))
        self.t_in.set(entries)
        self.t_out.set(exits)
        self.t_pend.set(len(self.pending))
        self.lbl_pending.config(text=f"{len(self.pending)} event(s) waiting for admin review"
                                if self.pending else "Nothing waiting for review")
        self.btn_confirm.set_enabled(bool(self.pending) and config.CURRENT_ROLE == "admin")

    def confirm_pending(self):
        db = self.app.db
        count = len(self.pending)
        for item in self.pending:
            db.update_event_verification(int(item[0]), "CONFIRMED", config.CURRENT_EMAIL,
                                         "Confirmed from report")
        messagebox.showinfo("Review", f"Confirmed {count} pending events.")
        self.load()
