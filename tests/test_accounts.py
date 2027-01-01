import tempfile
import unittest
from pathlib import Path
from unittest import mock

from faceattend.core import accounts
from faceattend.core import config
from faceattend.core.security import hash_password, verify_password


class AccountTests(unittest.TestCase):
    def setUp(self):
        config.ADMIN_EMAIL = "owner@school.test"
        config.ADMIN_PASSWORD_HASH = hash_password("owner-pass")
        self.users = {"t@school.test": (hash_password("teach-pass"), "teacher")}

    def login(self, email, password):
        return accounts.authenticate(email, password, self.users.get)

    def test_roles(self):
        self.assertEqual(self.login("Owner@school.test", "owner-pass"), "admin")
        self.assertEqual(self.login("t@school.test", "teach-pass"), "teacher")

    def test_rejected(self):
        self.assertIsNone(self.login("t@school.test", "wrong"))
        self.assertIsNone(self.login("nobody@school.test", "teach-pass"))

    def test_teacher_cannot_manage(self):
        for page in ("reg", "wall", "users"):
            self.assertNotIn(page, accounts.PAGES["teacher"])

    def test_owner_changes_login(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(accounts, "SECRETS_FILE", Path(folder) / "secrets.py"):
            config.CURRENT_EMAIL = "owner@school.test"
            db = mock.Mock(conn=True, find_user=self.users.get)
            self.assertTrue(accounts.change_login("wrong", "new@school.test", "", db))
            self.assertTrue(accounts.change_login("owner-pass", "t@school.test", "", db))
            self.assertEqual(accounts.change_login("owner-pass", "New@school.test", "new-pass-1", db), "")
            self.assertEqual(self.login("new@school.test", "new-pass-1"), "admin")
            self.assertIsNone(self.login("owner@school.test", "owner-pass"))
            self.assertIn("new@school.test", accounts.SECRETS_FILE.read_text())

    def test_added_admin_changes_password(self):
        self.users["a@school.test"] = (hash_password("admin-pass"), "admin")
        config.CURRENT_EMAIL = "a@school.test"
        db = mock.Mock(conn=True, find_user=self.users.get)
        self.assertEqual(accounts.change_login("admin-pass", "a@school.test", "admin-pass-2", db), "")
        old, new, stored, role = db.rename_user.call_args.args
        self.assertEqual((old, new, role), ("a@school.test", "a@school.test", "admin"))
        self.assertTrue(verify_password("admin-pass-2", stored))


if __name__ == "__main__":
    unittest.main()
