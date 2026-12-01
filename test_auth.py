import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from auth import (
    ROLE_DASHBOARDS,
    authenticate_user,
    create_user,
    initialize_auth_database,
    list_users,
    user_count,
)


class DashboardAuthenticationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "users.sqlite3"
        initialize_auth_database(self.database_path)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_manager_can_be_created_during_first_run_only(self) -> None:
        create_user(
            self.database_path,
            "manager",
            "a-long-manager-password",
            "manager",
            only_if_empty=True,
        )

        self.assertEqual(user_count(self.database_path), 1)
        with self.assertRaisesRegex(ValueError, "setup has already been completed"):
            create_user(
                self.database_path,
                "second",
                "another-long-password",
                "manager",
                only_if_empty=True,
            )

    def test_login_requires_matching_username_password_and_portal_role(self) -> None:
        create_user(
            self.database_path,
            "operator",
            "a-long-staff-password",
            "staff",
        )

        self.assertEqual(
            authenticate_user(
                self.database_path,
                "OPERATOR",
                "a-long-staff-password",
                "staff",
            ),
            {"username": "operator", "role": "staff"},
        )
        self.assertIsNone(
            authenticate_user(
                self.database_path,
                "operator",
                "a-long-staff-password",
                "manager",
            )
        )
        self.assertIsNone(
            authenticate_user(
                self.database_path,
                "operator",
                "incorrect-password",
                "staff",
            )
        )

    def test_passwords_are_not_stored_as_plaintext(self) -> None:
        password = "a-long-private-password"
        create_user(self.database_path, "manager", password, "manager")

        with closing(sqlite3.connect(self.database_path)) as connection:
            salt, password_hash = connection.execute(
                "SELECT password_salt, password_hash FROM users"
            ).fetchone()

        self.assertNotEqual(password.encode("utf-8"), password_hash)
        self.assertEqual(len(salt), 16)
        self.assertEqual(len(password_hash), 32)
        users = list_users(self.database_path)
        self.assertEqual([(user["username"], user["role"]) for user in users], [
            ("manager", "manager"),
        ])
        self.assertNotIn("password_hash", users[0])

    def test_invalid_or_duplicate_accounts_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least 6 characters"):
            create_user(self.database_path, "staff", "five5", "staff")
        with self.assertRaisesRegex(ValueError, "valid account role"):
            create_user(
                self.database_path,
                "unknown-role",
                "a-long-enough-password",
                "visitor",
            )

        create_user(self.database_path, "staff", "six123", "staff")
        with self.assertRaisesRegex(ValueError, "already in use"):
            create_user(
                self.database_path,
                "STAFF",
                "another-long-password",
                "staff",
            )

    def test_dashboard_access_is_limited_by_role(self) -> None:
        self.assertEqual(ROLE_DASHBOARDS["manager"], ("manager", "supply_chain"))
        self.assertEqual(ROLE_DASHBOARDS["staff"], ("staff",))
        self.assertEqual(ROLE_DASHBOARDS["supply_chain"], ("supply_chain",))


if __name__ == "__main__":
    unittest.main()
