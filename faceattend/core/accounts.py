"""Who may sign in, and what each role may open."""
import os

from faceattend.core import config
from faceattend.core.security import hash_password, verify_password

SECRETS_FILE = config.BASE_DIR / "config_secrets.py"

ROLES = ("teacher", "admin")
PAGES = {
    "admin": ("reg", "wall", "lectures", "report", "summary", "users"),
    "teacher": ("lectures", "report", "summary"),
}


def authenticate(email, password, find_user):
    """Return 'admin', 'teacher' or None. The owner login works even if the database is down."""
    email = email.strip().lower()
    if email == config.ADMIN_EMAIL.strip().lower():
        return "admin" if verify_password(password, config.ADMIN_PASSWORD_HASH) else None
    user = find_user(email)  # (password_hash, role) or None
    if user and user[1] in ROLES and verify_password(password, user[0]):
        return user[1]
    return None


def save_owner(email, password_hash):
    """Write the owner login to disk and start using it immediately."""
    temp = SECRETS_FILE.with_suffix(".tmp")
    temp.write_text(f"ADMIN_EMAIL = {email!r}\nADMIN_PASSWORD_HASH = {password_hash!r}\n",
                    encoding="utf-8")
    os.replace(temp, SECRETS_FILE)  # never leaves a half-written file
    config.ADMIN_EMAIL, config.ADMIN_PASSWORD_HASH = email, password_hash


def change_login(current_password, new_email, new_password, db):
    """Change the signed-in admin's email and/or password. Returns an error message, or ""."""
    old = config.CURRENT_EMAIL
    owner = config.ADMIN_EMAIL.strip().lower()
    new_email = new_email.strip().lower()
    user = None if old == owner else db.find_user(old)
    if old == owner:
        stored = config.ADMIN_PASSWORD_HASH
    elif user:
        stored = user[0]
    else:
        return "Your account was not found. Check the database connection."
    if not verify_password(current_password, stored):
        return "Current password is incorrect."
    if "@" not in new_email:
        return "Enter a valid email."
    if new_password and len(new_password) < 8:
        return "The new password needs at least 8 characters."
    if new_email != old:
        if not db.conn:
            return "Connect the database before changing the email."
        if new_email == owner or db.find_user(new_email):
            return "That email is already in use."
    password_hash = hash_password(new_password) if new_password else stored
    if old == owner:
        try:
            save_owner(new_email, password_hash)
        except OSError as e:
            return f"Could not save: {e}"
    elif not db.rename_user(old, new_email, password_hash, user[1]):
        return "Could not save the new login."
    config.CURRENT_EMAIL = new_email
    return ""
