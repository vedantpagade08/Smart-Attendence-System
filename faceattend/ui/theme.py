"""
theme.py - shared look & feel for the Face Attendance desktop UI.

Everything visual lives here (colours, fonts, rounded buttons, chips, cards,
pose stepper, video canvas, OpenCV overlay helpers) so the screens stay small
and consistent.  No business logic in this file.
"""
import ctypes
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

# --------------------------------------------------------------------------- #
#  Palette & fonts
# --------------------------------------------------------------------------- #
C = {
    "bg": "#0b0e1a",        # window background
    "sidebar": "#0f1324",   # top bars
    "surface": "#141830",   # cards
    "surface2": "#1b2040",  # inputs / raised
    "border": "#262d52",
    "text": "#e9ecff",
    "muted": "#8790b8",
    "faint": "#5a6390",
    "accent": "#6c7bff",
    "accent_hover": "#8290ff",
    "accent2": "#22d3ee",
    "ok": "#34d399",
    "warn": "#fbbf24",
    "err": "#f87171",
    "info": "#60a5fa",
}
FONT = "Segoe UI"
MONO = "Consolas"


def F(size=10, weight="normal"):
    return (FONT, size, weight)


# --- Windows high-DPI: without this Tk is bitmap-stretched by Windows (blurry) ---
SCALE = 1.0


def enable_hidpi():
    global SCALE
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        SCALE = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96.0)
    except Exception:
        SCALE = 1.0


enable_hidpi()  # must run before the first Tk() is created


def px(n):
    """Scale a design-time pixel value to the current screen DPI."""
    return int(round(n * SCALE))


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    """Blend hex colours: t=0 -> c1, t=1 -> c2."""
    a, b = _rgb(c1), _rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def bgr(hex_color):
    r, g, b = _rgb(hex_color)
    return (b, g, r)


# --------------------------------------------------------------------------- #
#  Canvas drawing helpers
# --------------------------------------------------------------------------- #
def rounded_rect(cv, x1, y1, x2, y2, r=10, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def paint_gradient(cv, w, h, stops, tag="grad", step=3):
    cv.delete(tag)
    for i in range(0, h, step):
        t = i / max(1, h - 1)
        seg = t * (len(stops) - 1)
        k = min(int(seg), len(stops) - 2)
        col = mix(stops[k], stops[k + 1], seg - k)
        cv.create_rectangle(0, i, w, i + step, fill=col, outline=col, tags=tag)
    cv.tag_lower(tag)


def draw_face_mark(cv, cx, cy, s, fg="#ffffff", scan=None, tag="mark"):
    """Face-scan icon: corner brackets + head/shoulders + scan line."""
    scan = scan or C["accent2"]
    h = s / 2
    L = s * 0.28
    w = max(2, int(s / 22))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = cx + sx * h, cy + sy * h
            cv.create_line(x, y, x - sx * L, y, fill=fg, width=w, capstyle="round", tags=tag)
            cv.create_line(x, y, x, y - sy * L, fill=fg, width=w, capstyle="round", tags=tag)
    r = s * 0.17
    cv.create_oval(cx - r, cy - r * 1.35, cx + r, cy + r * 0.65, outline=fg, width=w, tags=tag)
    cv.create_arc(cx - s * 0.3, cy + s * 0.12, cx + s * 0.3, cy + s * 0.62,
                  start=0, extent=180, style="arc", outline=fg, width=w, tags=tag)
    cv.create_line(cx - h * 0.8, cy - s * 0.02, cx + h * 0.8, cy - s * 0.02,
                   fill=scan, width=w, capstyle="round", tags=tag)


# --------------------------------------------------------------------------- #
#  Global ttk styling
# --------------------------------------------------------------------------- #
def apply_theme(root):
    global SCALE
    try:
        SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:
        pass
    root.configure(bg=C["bg"])
    s = ttk.Style(root)
    s.theme_use("clam")

    s.configure("Dark.Treeview", background=C["surface"], fieldbackground=C["surface"],
                foreground=C["text"], rowheight=px(32), borderwidth=0, relief="flat", font=F(10))
    s.layout("Dark.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.map("Dark.Treeview",
          background=[("selected", mix(C["accent"], C["surface"], 0.55))],
          foreground=[("selected", "#ffffff")])
    s.configure("Dark.Treeview.Heading", background=C["surface2"], foreground=C["muted"],
                font=F(9, "bold"), relief="flat", borderwidth=0, padding=(8, px(7)))
    s.map("Dark.Treeview.Heading", background=[("active", C["surface2"])])

    s.configure("Vertical.TScrollbar", troughcolor=C["surface"], background=C["border"],
                bordercolor=C["surface"], arrowcolor=C["muted"], lightcolor=C["border"],
                darkcolor=C["border"], relief="flat", arrowsize=12)
    s.map("Vertical.TScrollbar", background=[("active", C["faint"])])

    s.configure("Dark.TCombobox", fieldbackground=C["surface2"], background=C["surface2"],
                foreground=C["text"], arrowcolor=C["muted"], bordercolor=C["border"],
                lightcolor=C["border"], darkcolor=C["border"], padding=(8, 6),
                selectbackground=C["surface2"], selectforeground=C["text"])
    s.map("Dark.TCombobox",
          fieldbackground=[("readonly", C["surface2"])],
          background=[("active", C["surface2"])],
          bordercolor=[("focus", C["accent"])],
          lightcolor=[("focus", C["accent"])], darkcolor=[("focus", C["accent"])])

    root.option_add("*TCombobox*Listbox.background", C["surface2"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", F(10))


def center_geometry(root, max_w, max_h, margin_w=40, margin_h=90):
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    w, h = min(px(max_w), sw - margin_w), min(px(max_h), sh - margin_h)
    x, y = (sw - w) // 2, max(0, (sh - h) // 2 - 20)
    root.geometry(f"{w}x{h}+{x}+{y}")


# --------------------------------------------------------------------------- #
#  Widgets
# --------------------------------------------------------------------------- #
class RoundButton(tk.Canvas):
    VARIANTS = {
        "primary": dict(bg=C["accent"], hover=C["accent_hover"], fg="#ffffff", border=None),
        "success": dict(bg=C["ok"], hover=mix(C["ok"], "#ffffff", 0.18), fg="#052e22", border=None),
        "secondary": dict(bg=C["surface2"], hover=mix(C["surface2"], "#ffffff", 0.09),
                          fg=C["text"], border=C["border"]),
        "ghost": dict(bg=None, hover=C["surface2"], fg=C["muted"], border=None),
        "danger": dict(bg=mix(C["err"], C["surface"], 0.82), hover=mix(C["err"], C["surface"], 0.68),
                       fg=C["err"], border=None),
    }

    def __init__(self, master, text, command=None, variant="secondary", width=None,
                 height=38, icon="", radius=10, size=10):
        self._parent_bg = master.cget("bg")
        self._fnt = tkfont.Font(family=FONT, size=size, weight="bold")
        self._text = f"{icon}  {text}" if icon else text
        w = px(width) if width else self._fnt.measure(self._text) + px(34)
        super().__init__(master, width=w, height=px(height), bg=self._parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.command = command
        self.variant = variant
        self.radius = px(radius)
        self._enabled = True
        self._hover = False
        self._down = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _set_hover(self, v):
        self._hover = v
        if not v:
            self._down = False
        self._draw()

    def _press(self, _):
        if self._enabled:
            self._down = True
            self._draw()

    def _release(self, e):
        was = self._down
        self._down = False
        self._draw()
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        if was and inside and self._enabled and self.command:
            self.command()

    def set_enabled(self, enabled: bool):
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def set_text(self, text):
        self._text = text
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        v = self.VARIANTS[self.variant]
        fg = v["fg"]
        if not self._enabled:
            fill, fg, border = C["surface2"], C["faint"], None
        else:
            fill = v["hover"] if self._hover else v["bg"]
            if self._down and fill:
                fill = mix(fill, "#000000", 0.18)
            border = v["border"]
        if fill:
            rounded_rect(self, 1, 1, w - 1, h - 1, self.radius, fill=fill,
                         outline=border or fill)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._fnt)


class Chip(tk.Canvas):
    KINDS = {"ok": C["ok"], "warn": C["warn"], "err": C["err"],
             "info": C["info"], "idle": C["faint"]}

    def __init__(self, master, text="", kind="idle", height=28):
        self._bg = master.cget("bg")
        self._ch = px(height)
        super().__init__(master, height=self._ch, bg=self._bg, highlightthickness=0, bd=0)
        self._fnt = tkfont.Font(family=FONT, size=9, weight="bold")
        self.kind = kind
        self._cw = 10
        self.set(text, kind)

    def set(self, text, kind=None):
        if kind:
            self.kind = kind
        self.text = text
        # NOTE: never name an attribute `_w` - tkinter uses it for the widget path.
        self._cw = self._fnt.measure(text) + px(38)
        self.configure(width=self._cw)
        self._draw()

    def _draw(self):
        self.delete("all")
        col = self.KINDS[self.kind]
        rounded_rect(self, 0, 0, self._cw - 1, self._ch - 1, self._ch / 2,
                     fill=mix(col, self._bg, 0.84), outline=mix(col, self._bg, 0.65))
        cy = self._ch / 2
        d = px(4)
        self.create_oval(px(11), cy - d, px(11) + 2 * d, cy + d, fill=col, outline="")
        self.create_text(px(26), cy, text=self.text, fill=col, font=self._fnt, anchor="w")


class Card(tk.Frame):
    """Bordered surface. Put content in `.body`; extra header widgets go in `.head`."""

    def __init__(self, master, title=None, subtitle=None, pad=16):
        super().__init__(master, bg=C["surface"], highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["border"])
        self.head = None
        if title:
            self.head = tk.Frame(self, bg=C["surface"])
            self.head.pack(fill="x", padx=pad, pady=(pad - 2, 0))
            tk.Label(self.head, text=title, font=F(12, "bold"), fg=C["text"],
                     bg=C["surface"]).pack(side="left")
            if subtitle:
                tk.Label(self.head, text=subtitle, font=F(9), fg=C["muted"],
                         bg=C["surface"]).pack(side="left", padx=(10, 0), pady=(3, 0))
        self.body = tk.Frame(self, bg=C["surface"])
        self.body.pack(fill="both", expand=True, padx=pad, pady=(10 if title else pad, pad))


def labeled_entry(master, label, show=None):
    """Returns (wrapper, entry, box). Pack/grid the wrapper."""
    bg = master.cget("bg")
    wrap = tk.Frame(master, bg=bg)
    tk.Label(wrap, text=label, font=F(9, "bold"), fg=C["muted"], bg=bg).pack(anchor="w", pady=(0, 4))
    box = tk.Frame(wrap, bg=C["surface2"], highlightthickness=1,
                   highlightbackground=C["border"], highlightcolor=C["border"])
    box.pack(fill="x")
    ent = tk.Entry(box, bg=C["surface2"], fg=C["text"], insertbackground=C["text"],
                   relief="flat", bd=0, font=F(10), show=show or "",
                   selectbackground=C["accent"], selectforeground="#ffffff")
    ent.pack(fill="x", padx=10, pady=7)
    ent.bind("<FocusIn>", lambda e: box.configure(highlightbackground=C["accent"]))
    ent.bind("<FocusOut>", lambda e: box.configure(highlightbackground=C["border"]))
    return wrap, ent, box


def labeled_combo(master, label, variable, values):
    bg = master.cget("bg")
    wrap = tk.Frame(master, bg=bg)
    tk.Label(wrap, text=label, font=F(9, "bold"), fg=C["muted"], bg=bg).pack(anchor="w", pady=(0, 4))
    cb = ttk.Combobox(wrap, textvariable=variable, values=values, style="Dark.TCombobox", font=F(10))
    cb.pack(fill="x")
    return wrap, cb


class Segmented(tk.Frame):
    def __init__(self, master, variable, options):
        super().__init__(master, bg=C["surface2"], highlightthickness=1,
                         highlightbackground=C["border"])
        self.var = variable
        self.btns = {}
        for o in options:
            lb = tk.Label(self, text=o, font=F(10, "bold"), padx=14, pady=5, cursor="hand2")
            lb.pack(side="left", expand=True, fill="x", padx=2, pady=2)
            lb.bind("<Button-1>", lambda e, o=o: self.var.set(o))
            self.btns[o] = lb
        variable.trace_add("write", lambda *a: self._sync())
        self._sync()

    def _sync(self):
        for o, lb in self.btns.items():
            sel = self.var.get() == o
            lb.configure(bg=C["accent"] if sel else C["surface2"],
                         fg="#ffffff" if sel else C["muted"])


class BrandMark(tk.Canvas):
    def __init__(self, master, size=38):
        size = px(size)
        super().__init__(master, width=size, height=size, bg=master.cget("bg"),
                         highlightthickness=0, bd=0)
        rounded_rect(self, 1, 1, size - 1, size - 1, 11, fill=C["accent"], outline="")
        rounded_rect(self, 1, 1, size - 1, size / 2, 11, fill=mix(C["accent"], "#ffffff", 0.12), outline="")
        rounded_rect(self, 1, size / 2 - 6, size - 1, size - 1, 11, fill=C["accent"], outline="")
        draw_face_mark(self, size / 2, size / 2, size * 0.5, fg="#ffffff", scan=C["accent2"])


class Brand(tk.Frame):
    def __init__(self, master, title, subtitle):
        bg = master.cget("bg")
        super().__init__(master, bg=bg)
        BrandMark(self).pack(side="left")
        col = tk.Frame(self, bg=bg)
        col.pack(side="left", padx=(10, 0))
        tk.Label(col, text=title, font=F(14, "bold"), fg=C["text"], bg=bg).pack(anchor="w")
        tk.Label(col, text=subtitle, font=F(8, "bold"), fg=C["accent2"], bg=bg).pack(anchor="w", pady=(0, 0))


class Avatar(tk.Canvas):
    def __init__(self, master, letter="A", size=34):
        size = px(size)
        super().__init__(master, width=size, height=size, bg=master.cget("bg"),
                         highlightthickness=0, bd=0)
        self.create_oval(1, 1, size - 1, size - 1, fill=mix(C["accent"], C["surface"], 0.55),
                         outline=C["accent"])
        self.create_text(size / 2, size / 2, text=(letter or "A").upper(),
                         fill="#ffffff", font=F(11, "bold"))


class NavTab(tk.Frame):
    def __init__(self, master, text, command, active=False, icon=""):
        self._bg = master.cget("bg")
        super().__init__(master, bg=self._bg, cursor="hand2")
        self.active = active
        self.command = command
        label = f"{icon}  {text}" if icon else text
        self.lbl = tk.Label(self, text=label, font=F(10, "bold"), bg=self._bg,
                            padx=14, pady=9, cursor="hand2")
        self.lbl.pack()
        self.underline = tk.Frame(self, height=2, bg=self._bg)
        self.underline.pack(fill="x", padx=10)
        for w in (self, self.lbl):
            w.bind("<Enter>", lambda e: self._paint(True))
            w.bind("<Leave>", lambda e: self._paint(False))
            w.bind("<Button-1>", lambda e: self.command and self.command())
        self._paint(False)

    def set_active(self, value: bool):
        self.active = value
        self._paint(False)

    def _paint(self, hover):
        if self.active:
            self.lbl.configure(fg=C["text"])
            self.underline.configure(bg=C["accent"])
        else:
            self.lbl.configure(fg=C["text"] if hover else C["muted"])
            self.underline.configure(bg=C["border"] if hover else self._bg)


class StatTile(tk.Frame):
    def __init__(self, master, label, value="0", color=None):
        super().__init__(master, bg=C["surface"], highlightthickness=1,
                         highlightbackground=C["border"])
        color = color or C["accent2"]
        tk.Frame(self, bg=color, height=3).pack(fill="x")
        self.value = tk.Label(self, text=str(value), font=F(20, "bold"), fg=C["text"], bg=C["surface"])
        self.value.pack(anchor="w", padx=14, pady=(8, 0))
        tk.Label(self, text=label.upper(), font=F(8, "bold"), fg=C["muted"],
                 bg=C["surface"]).pack(anchor="w", padx=14, pady=(0, 10))

    def set(self, v):
        self.value.configure(text=str(v))


class PoseStepper(tk.Canvas):
    """Connected circles showing capture progress for each head pose."""

    def __init__(self, master, steps):
        super().__init__(master, height=px(84), bg=master.cget("bg"), highlightthickness=0, bd=0)
        self.steps = steps  # [(key, label)]
        self.counts, self.targets, self.active = {}, {}, -1
        self._state = None
        self.bind("<Configure>", lambda e: self._draw())

    def update_state(self, counts, targets, active):
        state = (tuple(counts.get(k, 0) for k, _ in self.steps), active)
        if state == self._state:
            return
        self._state = state
        self.counts, self.targets, self.active = dict(counts), targets, active
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        n = len(self.steps)
        if w < 80 or n < 2:
            return
        bg = self.cget("bg")
        pad, y, r = px(48), px(22), px(13)
        gap = (w - 2 * pad) / (n - 1)
        for i in range(n - 1):
            k = self.steps[i][0]
            done = self.counts.get(k, 0) >= self.targets.get(k, 1)
            self.create_line(pad + i * gap + r, y, pad + (i + 1) * gap - r, y,
                             fill=C["ok"] if done else C["border"], width=3, capstyle="round")
        for i, (k, label) in enumerate(self.steps):
            x = pad + i * gap
            c, t = self.counts.get(k, 0), self.targets.get(k, 1)
            done, act = c >= t, i == self.active
            if act:
                self.create_oval(x - r - px(5), y - r - px(5), x + r + px(5), y + r + px(5),
                                 outline=mix(C["accent"], bg, 0.5), width=2)
            fill = C["ok"] if done else (C["accent"] if act else C["surface2"])
            outline = C["ok"] if done else (C["accent"] if act else C["border"])
            self.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline, width=2)
            self.create_text(x, y, text="✓" if done else str(i + 1),
                             fill="#052e22" if done else ("#ffffff" if act else C["muted"]),
                             font=F(9, "bold"))
            self.create_text(x, y + r + px(14), text=label, font=F(9, "bold"),
                             fill=C["text"] if (act or done) else C["muted"])
            self.create_text(x, y + r + px(29), text=f"{min(c, t)}/{t}", font=F(8),
                             fill=C["ok"] if done else C["faint"])


class VideoCanvas(tk.Canvas):
    """Letter-boxed live video surface with a friendly placeholder."""

    def __init__(self, master, **kw):
        super().__init__(master, bg="#05070f", highlightthickness=1,
                         highlightbackground=C["border"], bd=0, **kw)
        self._photo = None
        self._item = None
        self._mode = None
        self._ph = ("", "")
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, _):
        if self._mode == "placeholder":
            self._draw_placeholder()

    def show_placeholder(self, title="Camera is off", subtitle=""):
        self._ph = (title, subtitle)
        self._mode = "placeholder"
        self._draw_placeholder()

    def _draw_placeholder(self):
        self.delete("all")
        self._item = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 40:
            return
        rounded_rect(self, px(14), px(14), w - px(14), h - px(14), px(16), fill="", outline=C["border"], dash=(5, 5))
        draw_face_mark(self, w / 2, h / 2 - px(28), min(px(70), h * 0.28), fg=C["faint"], scan=C["accent"])
        self.create_text(w / 2, h / 2 + px(34), text=self._ph[0], fill=C["text"], font=F(13, "bold"))
        if self._ph[1]:
            self.create_text(w / 2, h / 2 + px(58), text=self._ph[1], fill=C["muted"], font=F(10))

    def show_frame(self, frame_bgr):
        cw, ch = self.winfo_width(), self.winfo_height()
        if cw < 20 or ch < 20 or frame_bgr is None:
            return
        h, w = frame_bgr.shape[:2]
        s = min((cw - 2) / w, (ch - 2) / h)
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        if self._mode != "frame" or self._item is None:
            self.delete("all")
            self._item = self.create_image(cw // 2, ch // 2, image=self._photo)
            self._mode = "frame"
        else:
            self.itemconfig(self._item, image=self._photo)
            self.coords(self._item, cw // 2, ch // 2)


# --------------------------------------------------------------------------- #
#  OpenCV overlay helpers (BGR colours)
# --------------------------------------------------------------------------- #
def draw_corner_box(img, x, y, w, h, color, thick=2):
    L = int(max(10, min(w, h) * 0.28))
    cv2.rectangle(img, (x, y), (x + w, y + h), color, 1, cv2.LINE_AA)
    for px, py, dx, dy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        cv2.line(img, (px, py), (px + dx * L, py), color, thick + 1, cv2.LINE_AA)
        cv2.line(img, (px, py), (px, py + dy * L), color, thick + 1, cv2.LINE_AA)


def draw_pill(img, text, org, color, scale=0.5, thick=1, pad=6, alpha=0.88):
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), base = cv2.getTextSize(text, font, scale, thick)
    H, W = img.shape[:2]
    bw, bh = tw + 2 * pad, th + base + pad + 2
    x1 = int(max(0, min(org[0], W - bw)))
    y1 = int(max(0, min(org[1], H - bh)))
    roi = img[y1:y1 + bh, x1:x1 + bw]
    if roi.size == 0:
        return
    col = np.array(color, dtype=np.float32)
    roi[:] = (roi.astype(np.float32) * (1 - alpha) + col * alpha).astype(np.uint8)
    b, g, r = color
    text_col = (20, 20, 20) if (0.114 * b + 0.587 * g + 0.299 * r) > 150 else (255, 255, 255)
    cv2.putText(img, text, (x1 + pad, y1 + pad // 2 + th + 1), font, scale, text_col, thick, cv2.LINE_AA)


def tint(img, x1, y1, x2, y2, color, alpha=0.12):
    roi = img[y1:y2, x1:x2]
    if roi.size == 0:
        return
    roi[:] = cv2.addWeighted(roi, 1 - alpha, np.full_like(roi, color), alpha, 0)


def dashed_vline(img, x, color, dash=14, gap=10, thick=2):
    y, H = 0, img.shape[0]
    while y < H:
        cv2.line(img, (x, y), (x, min(H, y + dash)), color, thick, cv2.LINE_AA)
        y += dash + gap
