import tkinter as tk
from tkinter import messagebox

from faceattend.core import config
from faceattend.ui import theme
from faceattend.core.attendance_engine import AttendanceEngine
from faceattend.core.camera_manager import camera_manager
from faceattend.ui.login_window import LoginWindow
from faceattend.ui.theme import C, F, px

EVENT_STYLE = {
    "ENTRY": ("▲ ENTRY", C["ok"]),
    "RE-ENTRY": ("↺ RE-ENTRY", C["info"]),
    "EXIT": ("▼ EXIT", C["warn"]),
}
MAX_CARDS = 12


class EventCard(tk.Frame):
    """One row in the live event feed."""

    def __init__(self, master, ev: dict):
        super().__init__(master, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        label, col = EVENT_STYLE.get(ev["event_type"], (ev["event_type"], C["accent"]))
        tk.Frame(self, bg=col, width=4).pack(side="left", fill="y")
        body = tk.Frame(self, bg=C["surface"])
        body.pack(side="left", fill="both", expand=True, padx=10, pady=7)

        top = tk.Frame(body, bg=C["surface"])
        top.pack(fill="x")
        tk.Label(top, text=ev["name"], font=F(11, "bold"), fg=C["text"], bg=C["surface"],
                 anchor="w").pack(side="left")
        tk.Label(top, text=ev["when"].strftime("%H:%M:%S"), font=(theme.MONO, 9), fg=C["muted"],
                 bg=C["surface"]).pack(side="right")

        sub = tk.Frame(body, bg=C["surface"])
        sub.pack(fill="x", pady=(4, 0))
        tk.Label(sub, text=label, font=F(8, "bold"), fg=col, bg=theme.mix(col, C["surface"], 0.82),
                 padx=7, pady=1).pack(side="left")
        detail = f"Class {ev['class_name']}" if ev.get("class_name") else ""
        if ev.get("roll"):
            detail += f"  ·  Roll {ev['roll']}"
        tk.Label(sub, text=detail, font=F(9), fg=C["muted"], bg=C["surface"]).pack(side="left", padx=(8, 0))
        self.lbl_saved = tk.Label(sub, text="", font=F(8), fg=C["faint"], bg=C["surface"])
        self.lbl_saved.pack(side="right")
        status_col = C["ok"] if ev["status"] == "CONFIRMED" else C["warn"]
        tk.Label(sub, text=f"{ev['confidence']:.2f} · {ev['status']}", font=F(8, "bold"),
                 fg=status_col, bg=C["surface"]).pack(side="right", padx=(0, 8))
        self.refresh(ev)

    def refresh(self, ev: dict):
        if ev.get("saved"):
            self.lbl_saved.config(text="✓ saved", fg=C["ok"])
        else:
            self.lbl_saved.config(text="saving…", fg=C["faint"])


class WallPage(tk.Frame):
    """Live wall-camera attendance, as a page that can live inside any window.

    activate()   -> opens the camera + engine and starts the live loop
    deactivate() -> stops everything and frees the camera
    """

    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"])
        self.engine = AttendanceEngine()
        self.live = False
        self._last_ev = None
        self._cards = []          # newest first: (ev, widget)
        self._inside = {}         # student_id -> bool (this session)
        self._empty = None
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = tk.Frame(self, bg=C["bg"])
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tk.Label(bar, text="Live attendance", font=F(16, "bold"), fg=C["text"], bg=C["bg"]).pack(side="left")
        self.chip_cam = theme.Chip(bar, "Camera: —", "idle")
        self.chip_cam.pack(side="left", padx=(16, 0))
        theme.RoundButton(bar, "Reconnect camera", command=self.reconnect, variant="secondary",
                          height=34, size=9, icon="↻").pack(side="right", padx=(8, 0))
        theme.RoundButton(bar, "Reload faces", command=self.reload_faces, variant="secondary",
                          height=34, size=9, icon="⟳").pack(side="right")

        body = tk.Frame(self, bg=C["bg"])
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=px(360))

        left = theme.Card(body, "Live view", "door-line tracking")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.video = theme.VideoCanvas(left.body)
        self.video.pack(fill="both", expand=True)
        self.video.show_placeholder("Wall camera is off", "Open this tab to start live attendance")
        tk.Label(left.body,
                 text="Classroom side is on the right of the door line.  "
                      "Set INSIDE_IS_RIGHT = False in config.py if that is backwards.",
                 font=F(9), fg=C["muted"], bg=C["surface"], anchor="w").pack(fill="x", pady=(10, 0))

        right = tk.Frame(body, bg=C["bg"], width=px(360))
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        right.pack_propagate(False)

        tiles = tk.Frame(right, bg=C["bg"])
        tiles.pack(fill="x")
        for i in range(3):
            tiles.grid_columnconfigure(i, weight=1, uniform="t")
        self.t_inside = theme.StatTile(tiles, "Inside (session)", "0", C["ok"])
        self.t_tracks = theme.StatTile(tiles, "Tracks", "0", C["accent"])
        self.t_unknown = theme.StatTile(tiles, "Unknown hits", "0", C["err"])
        for i, t in enumerate((self.t_inside, self.t_tracks, self.t_unknown)):
            t.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 5, 0 if i == 2 else 5))

        feed = theme.Card(right, "Live events")
        feed.pack(fill="both", expand=True, pady=(14, 0))
        self.feed = tk.Frame(feed.body, bg=C["surface"])
        self.feed.pack(fill="both", expand=True)
        self.feed.pack_propagate(False)
        self._show_empty()

    def _show_empty(self):
        self._empty = tk.Label(self.feed, text="Waiting for activity…\nEntries and exits will appear here.",
                               font=F(10), fg=C["faint"], bg=C["surface"], justify="center")
        self._empty.pack(expand=True)

    # ------------------------------------------------------------ lifecycle
    def activate(self):
        if self.live:
            return
        if not self.engine.processor.models_loaded:
            messagebox.showerror("Models", "YuNet / SFace models were not found in the models folder.")
            return
        if not self.engine.load_embeddings():
            messagebox.showerror("Database", "Could not load face embeddings.\n" + self.engine.db.status)
            return
        if not camera_manager.start_for_attendance():
            self.chip_cam.set("Camera error", "err")
            self.video.show_placeholder("Could not open the wall camera",
                                        "Change ATT_CAMERA_INDEX in the environment or config.py")
            return
        self.engine.tracks.clear()
        if not self.engine.start(open_camera=False):
            messagebox.showerror("Start failed", "Attendance engine did not start.")
            return
        self.live = True
        self._tick()

    def deactivate(self):
        if not self.live:
            return
        self.live = False
        self.engine.stop()
        self.chip_cam.set("Camera off", "idle")
        self.video.show_placeholder("Wall camera is off", "Open this tab to start live attendance")

    def reconnect(self):
        ok = camera_manager.reconnect(camera_manager.attendance_camera_index)
        self._note("Camera reconnected" if ok else "Camera reconnect failed")

    def reload_faces(self):
        self.engine.load_embeddings()
        self._note("Reloaded registered face embeddings")

    # ----------------------------------------------------------------- feed
    def _note(self, text: str):
        self._drop_empty()
        lbl = tk.Label(self.feed, text=text, font=F(9), fg=C["muted"], bg=C["surface"], anchor="w")
        self._push(lbl)

    def _drop_empty(self):
        if self._empty is not None:
            self._empty.destroy()
            self._empty = None

    def _push(self, widget, ev=None):
        first = self._cards[0][1] if self._cards else None
        if first is not None:
            widget.pack(fill="x", pady=(0, 8), before=first)
        else:
            widget.pack(fill="x", pady=(0, 8))
        self._cards.insert(0, (ev, widget))
        while len(self._cards) > MAX_CARDS:
            _, old = self._cards.pop()
            old.destroy()

    # ----------------------------------------------------------------- loop
    def _tick(self):
        if not self.live:
            return
        index = camera_manager.attendance_camera_index
        state = camera_manager.camera_status(index)
        kind = {"CONNECTED": "ok", "WAITING": "info", "NO FRAMES": "warn"}.get(state, "err")
        self.chip_cam.set(f"Camera {index}: {state.title()}", kind)

        frame = camera_manager.get_attendance_frame()
        if frame is not None:
            overlays = self.engine.process_frame(frame)
            self._draw_overlays(frame, overlays)
            self.video.show_frame(frame)

        self._drain_events()
        self.t_tracks.set(len(self.engine.tracks))
        self.t_unknown.set(self.engine.unknown_count)
        self.t_inside.set(sum(1 for v in self._inside.values() if v))
        self.after(40, self._tick)

    def _draw_overlays(self, frame, overlays):
        h, w = frame.shape[:2]
        line_x = int(config.DOOR_LINE_X_RATIO * w)
        if config.INSIDE_IS_RIGHT:
            in_x1, in_x2, out_x1, out_x2 = line_x, w, 0, line_x
        else:
            in_x1, in_x2, out_x1, out_x2 = 0, line_x, line_x, w
        theme.tint(frame, in_x1, 0, in_x2, h, theme.bgr(C["ok"]), 0.10)
        theme.tint(frame, out_x1, 0, out_x2, h, theme.bgr(C["warn"]), 0.05)
        theme.dashed_vline(frame, line_x, (255, 200, 80))
        theme.draw_pill(frame, "INSIDE", (in_x1 + 10, h - 30), theme.bgr(C["ok"]), scale=0.45)
        theme.draw_pill(frame, "OUTSIDE", (out_x1 + 10, h - 30), theme.bgr("#b8892a"), scale=0.45)
        theme.draw_pill(frame, "DOOR LINE", (max(0, line_x - 40), 10), (255, 200, 80), scale=0.45)
        for item in overlays:
            x, y, bw, bh = item["box"]
            color = item["color"]
            theme.draw_corner_box(frame, x, y, bw, bh, color)
            theme.draw_pill(frame, item["label"], (x, y - 26), color, scale=0.45)

    def _drain_events(self):
        evs = self.engine.recent_events
        start = 0
        if self._last_ev is not None:
            # engine trims its list to the last 30, so track the last shown event by identity
            for i in range(len(evs) - 1, -1, -1):
                if evs[i] is self._last_ev:
                    start = i + 1
                    break
        for ev in evs[start:]:
            self._last_ev = ev
            self._drop_empty()
            self._push(EventCard(self.feed, ev), ev)
            self._inside[ev["student_id"]] = ev["event_type"] in ("ENTRY", "RE-ENTRY")
        for ev, widget in self._cards:
            if ev is not None and isinstance(widget, EventCard):
                widget.refresh(ev)


class WallMonitorWindow:
    """Standalone host (python wall_monitor.py): login -> one window with the wall page."""

    def __init__(self, root: tk.Misc):
        self.root = root
        self.root.title("Wall Camera — Live Attendance")
        theme.apply_theme(self.root)
        theme.center_geometry(self.root, 1360, 800)
        self.root.minsize(px(1000), px(620))
        self.page = WallPage(self.root)
        self.page.pack(fill="both", expand=True, padx=18, pady=16)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self.page.activate)

    def on_close(self):
        self.page.deactivate()
        self.root.destroy()


def start_wall():
    if config.CURRENT_ROLE != "admin":
        raise SystemExit("Only an admin can open the wall camera.")
    root = tk.Tk()
    WallMonitorWindow(root)
    root.mainloop()


if __name__ == "__main__":
    login = LoginWindow(on_success=start_wall)
    login.run()
