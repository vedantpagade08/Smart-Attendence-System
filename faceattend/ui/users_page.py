import tkinter as tk
from tkinter import ttk, messagebox

from faceattend.core import accounts
from faceattend.core import config
from faceattend.ui import theme
from faceattend.core.security import hash_password
from faceattend.ui.theme import C, F, px


class UsersPage(tk.Frame):
    """Admin only: add, update or remove teacher and admin logins."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        card = theme.Card(self, "Add or update a user")
        card.pack(side="left", fill="y", padx=(0, 14))
        wrap, self.email, _ = theme.labeled_entry(card.body, "EMAIL")
        wrap.pack(fill="x")
        wrap, self.password, _ = theme.labeled_entry(card.body, "PASSWORD (MIN 8)", show="•")
        wrap.pack(fill="x", pady=(10, 0))
        self.role = tk.StringVar(value="teacher")
        wrap, _ = theme.labeled_combo(card.body, "ROLE", self.role, list(accounts.ROLES))
        wrap.pack(fill="x", pady=(10, 0))
        theme.RoundButton(card.body, "Save user", command=self.save, variant="primary",
                          height=40).pack(fill="x", pady=(16, 0))
        theme.RoundButton(card.body, "Remove selected", command=self.remove, variant="danger",
                          height=36).pack(fill="x", pady=(8, 0))
        theme.RoundButton(card.body, "Change my login", command=self.change_my_login,
                          height=36).pack(fill="x", pady=(8, 0))
        theme.RoundButton(card.body, "Back up database now", command=lambda: app.start_backup(manual=True),
                          height=36).pack(fill="x", pady=(8, 0))
        self.owner_label = tk.Label(card.body, text=f"Owner (always admin):\n{config.ADMIN_EMAIL}",
                                    font=F(9), fg=C["muted"], bg=C["surface"], justify="left")
        self.owner_label.pack(anchor="w", pady=(16, 0))
        self.tree = ttk.Treeview(self, columns=("Email", "Role"), show="headings", style="Dark.Treeview")
        for name, width in (("Email", 320), ("Role", 120)):
            self.tree.heading(name, text=name)
            self.tree.column(name, width=px(width), anchor="w")
        self.tree.pack(side="left", fill="both", expand=True)

    def change_my_login(self):
        win = tk.Toplevel(self, bg=C["bg"])
        win.title("Change my login")
        win.resizable(False, False)
        win.transient(self.winfo_toplevel())
        card = theme.Card(win, "Change my login")
        card.pack(padx=14, pady=14)
        entries = []
        for label, show in (("CURRENT PASSWORD", "•"), ("EMAIL", None),
                            ("NEW PASSWORD (BLANK = KEEP)", "•"), ("REPEAT NEW PASSWORD", "•")):
            wrap, entry, _ = theme.labeled_entry(card.body, label, show=show)
            wrap.pack(fill="x", pady=(0, 10))
            entry.configure(width=34)
            entries.append(entry)
        current, email, new, repeat = entries
        email.insert(0, config.CURRENT_EMAIL)

        def submit():
            if new.get() != repeat.get():
                messagebox.showwarning("Change login", "The new passwords do not match.", parent=win)
                return
            db = self.app.db
            try:
                if not db.conn:
                    db.connect()
                error = accounts.change_login(current.get(), email.get(), new.get(), db)
            except Exception as e:
                error = f"Could not save: {e}"
            if error:
                messagebox.showwarning("Change login", error, parent=win)
                return
            win.destroy()
            self.app.user_label.config(text=config.CURRENT_EMAIL)
            self.owner_label.config(text=f"Owner (always admin):\n{config.ADMIN_EMAIL}")
            self.activate()
            messagebox.showinfo("Change login", "Saved. Use the new details next time you sign in.")

        theme.RoundButton(card.body, "Save changes", command=submit, variant="primary",
                          height=40).pack(fill="x", pady=(6, 0))
        current.focus_set()
        win.grab_set()

    def activate(self):
        db = self.app.db
        if not db.conn and not db.connect():
            messagebox.showerror("Database", db.status)
            return
        self.tree.delete(*self.tree.get_children())
        for email, role in db.list_users():
            self.tree.insert("", tk.END, iid=email, values=(email, role))

    def save(self):
        email = self.email.get().strip().lower()
        password, role = self.password.get(), self.role.get()
        if "@" not in email or len(password) < 8 or role not in accounts.ROLES:
            messagebox.showwarning("Check details", "Enter a valid email, role and 8+ character password.")
            return
        if email == config.ADMIN_EMAIL.strip().lower():
            messagebox.showwarning("Owner account", "Use “Change my login” while signed in as the owner.")
            return
        if self.tree.exists(email) and not messagebox.askyesno("Update user", f"Replace the login for {email}?"):
            return
        if not self.app.db.save_user(email, hash_password(password), role, config.CURRENT_EMAIL):
            messagebox.showerror("Users", "Could not save this user.")
            return
        self.email.delete(0, tk.END)
        self.password.delete(0, tk.END)
        self.activate()

    def remove(self):
        picked = self.tree.selection()
        if not picked:
            return
        email = picked[0]
        if email == config.CURRENT_EMAIL:
            messagebox.showwarning("Users", "You cannot remove your own account while signed in.")
            return
        if messagebox.askyesno("Remove access", f"Remove access for {email}?"):
            if not self.app.db.remove_user(email, config.CURRENT_EMAIL):
                messagebox.showerror("Users", "Could not remove this user.")
            self.activate()
