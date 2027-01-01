import tkinter as tk

from faceattend.core import config
from faceattend.ui import theme
from faceattend.core import accounts
from faceattend.core.database import DatabaseManager
from faceattend.core.security import hash_password
from faceattend.ui.theme import C, F


class LoginWindow:
    W, H = 900, 540
    LEFT_W = 440

    def __init__(self, on_success):
        self.on_success = on_success
        # first run: no owner account yet, so this window creates it
        self.setup = not (config.ADMIN_EMAIL and config.ADMIN_PASSWORD_HASH)
        self.root = tk.Tk()
        self.root.title("FaceAttend — Admin Sign in")
        self.root.resizable(False, False)
        theme.apply_theme(self.root)

        self.pw, self.ph = theme.px(self.W), theme.px(self.H)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self._x, self._y = (sw - self.pw) // 2, max(0, (sh - self.ph) // 2 - 20)
        self.root.geometry(f"{self.pw}x{self.ph}+{self._x}+{self._y}")

        self._build_left()
        self._build_right()

        self.root.bind("<Return>", lambda e: self.login())
        self.pass_entry.focus_set()

    # ------------------------------------------------------------------ left
    def _build_left(self):
        cv = tk.Canvas(self.root, width=theme.px(self.LEFT_W), height=self.ph, highlightthickness=0, bd=0)
        cv.place(x=0, y=0)
        theme.paint_gradient(cv, self.LEFT_W, self.H, ["#141a55", "#3d2aa0", "#0e7fa8"])

        # soft decorative rings
        for cx, cy, r in ((400, 70, 150), (400, 70, 110), (60, 500, 170), (60, 500, 125)):
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=theme.mix("#3d2aa0", "#ffffff", 0.14), width=1)

        # logo tile
        theme.rounded_rect(cv, 40, 40, 84, 84, 13, fill=theme.mix("#3d2aa0", "#ffffff", 0.16), outline="")
        theme.draw_face_mark(cv, 62, 62, 26, fg="#ffffff", scan=C["accent2"])
        cv.create_text(98, 62, text="FaceAttend", anchor="w", fill="#ffffff", font=F(15, "bold"))

        # hero illustration
        theme.rounded_rect(cv, 130, 120, 310, 300, 34,
                           fill=theme.mix("#3d2aa0", "#ffffff", 0.10),
                           outline=theme.mix("#3d2aa0", "#ffffff", 0.28))
        theme.draw_face_mark(cv, 220, 210, 112, fg="#ffffff", scan=C["accent2"])

        cv.create_text(40, 346, text="Attendance that\nrecognises faces.", anchor="nw",
                       fill="#ffffff", font=F(22, "bold"))
        cv.create_text(40, 424, text="Contactless entry & exit tracking for classrooms.",
                       anchor="nw", fill=theme.mix("#ffffff", "#3d2aa0", 0.25), font=F(10))

        feats = ["On-device face recognition", "Door-line entry / exit detection",
                 "Stores embeddings, never photos"]
        for i, text in enumerate(feats):
            y = 462 + i * 24
            cv.create_oval(40, y - 7, 54, y + 7, fill=C["accent2"], outline="")
            cv.create_text(47, y, text="✓", fill="#04222b", font=F(8, "bold"))
            cv.create_text(64, y, text=text, anchor="w", fill="#ffffff", font=F(10))
        cv.scale("all", 0, 0, theme.SCALE, theme.SCALE)  # drawn at 100%, scaled to this screen's DPI

    # ----------------------------------------------------------------- right
    def _build_right(self):
        right = tk.Frame(self.root, bg=C["bg"])
        right.place(x=theme.px(self.LEFT_W), y=0, width=self.pw - theme.px(self.LEFT_W), height=self.ph)

        form = tk.Frame(right, bg=C["bg"])
        form.place(relx=0.5, rely=0.5, anchor="center", width=theme.px(330))

        tk.Label(form, text="Create admin account" if self.setup else "Welcome back", font=F(22, "bold"), fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(form, text="First time here: choose your email and password" if self.setup
                 else "Sign in as admin or teacher", font=F(10), fg=C["muted"],
                 bg=C["bg"]).pack(anchor="w", pady=(2, 26))

        wrap, self.email_entry, _ = theme.labeled_entry(form, "EMAIL")
        wrap.pack(fill="x")

        wrap, self.pass_entry, box = theme.labeled_entry(form, "PASSWORD", show="•")
        wrap.pack(fill="x", pady=(14, 0))
        self._show = False
        self.toggle = tk.Label(box, text="SHOW", font=F(8, "bold"), fg=C["muted"],
                               bg=C["surface2"], cursor="hand2", padx=10)
        self.toggle.pack(side="right", before=self.pass_entry)
        self.toggle.bind("<Button-1>", lambda e: self._toggle_password())

        if self.setup:
            wrap, self.repeat_entry, _ = theme.labeled_entry(form, "REPEAT PASSWORD (MIN 8)", show="•")
            wrap.pack(fill="x", pady=(14, 0))

        self.err = tk.Label(form, text="", font=F(9), fg=C["err"], bg=C["bg"],
                            anchor="w", justify="left", wraplength=theme.px(330))
        self.err.pack(fill="x", pady=(10, 0))

        theme.RoundButton(form, "Create account" if self.setup else "Sign in", command=self.login, variant="primary",
                          height=44, size=11).pack(fill="x", pady=(8, 0))

        tk.Label(right, text="Authorised staff only  ·  Face data stays on this machine",
                 font=F(8), fg=C["faint"], bg=C["bg"]).place(relx=0.5, rely=0.95, anchor="center")

    # ----------------------------------------------------------------- logic
    def _toggle_password(self):
        self._show = not self._show
        self.pass_entry.configure(show="" if self._show else "•")
        self.toggle.configure(text="HIDE" if self._show else "SHOW")

    def _shake(self, i=0):
        offs = [-10, 10, -8, 8, -4, 4, 0]
        if i >= len(offs):
            return
        self.root.geometry(f"+{self._x + offs[i]}+{self._y}")
        self.root.after(30, lambda: self._shake(i + 1))

    def _fail(self, msg):
        self.err.configure(text=msg)
        self._shake()

    def login(self):
        email = self.email_entry.get().strip()
        password = self.pass_entry.get()

        if self.setup:
            self.create_owner(email.lower(), password)
            return
        db = DatabaseManager()

        def find_user(address):
            return db.find_user(address) if db.connect() else None

        role = accounts.authenticate(email, password, find_user)
        db.disconnect()
        if role:
            config.CURRENT_EMAIL, config.CURRENT_ROLE = email.lower(), role
            self.root.destroy()
            self.on_success()
        else:
            self._fail("Incorrect email or password.")
            self.pass_entry.delete(0, tk.END)
            self.pass_entry.focus_set()

    def create_owner(self, email, password):
        if "@" not in email:
            self._fail("Enter a valid email.")
        elif len(password) < 8:
            self._fail("The password needs at least 8 characters.")
        elif password != self.repeat_entry.get():
            self._fail("The passwords do not match.")
        else:
            try:
                accounts.save_owner(email, hash_password(password))
            except OSError as e:
                self._fail(f"Could not save: {e}")
                return
            config.CURRENT_EMAIL, config.CURRENT_ROLE = email, "admin"
            self.root.destroy()
            self.on_success()

    def run(self):
        self.root.mainloop()
