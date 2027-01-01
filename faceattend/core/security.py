import hashlib
import hmac
import os


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt = bytes.fromhex(stored.split("$")[0])
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)
