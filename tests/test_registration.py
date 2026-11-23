"""
PayTrack Day 3 Registration & Atomicity Tests
Tests registration input validation, Werkzeug password hashing,
and database transaction atomicity/rollback behavior.
"""

import unittest
from unittest.mock import MagicMock, patch
from decimal import Decimal
from app import create_app
from services.auth_service import AuthService
from utils.validators import validate_registration_input, normalize_email
from utils.security import hash_password, verify_password


class TestValidators(unittest.TestCase):
    """Tests input validation rules for registration."""

    def test_normalize_email(self):
        self.assertEqual(normalize_email("  Test@Example.COM  "), "test@example.com")
        self.assertEqual(normalize_email(""), "")

    def test_valid_registration_input(self):
        data = {
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }
        is_valid, msg = validate_registration_input(data)
        self.assertTrue(is_valid)
        self.assertEqual(msg, "")

    def test_missing_full_name(self):
        data = {
            "full_name": "   ",
            "email": "alice@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }
        is_valid, msg = validate_registration_input(data)
        self.assertFalse(is_valid)
        self.assertIn("Full name is required", msg)

    def test_invalid_email_format(self):
        data = {
            "full_name": "Alice Sharma",
            "email": "not-an-email",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }
        is_valid, msg = validate_registration_input(data)
        self.assertFalse(is_valid)
        self.assertIn("Invalid email address format", msg)

    def test_short_password(self):
        data = {
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "password": "short",
            "confirm_password": "short"
        }
        is_valid, msg = validate_registration_input(data)
        self.assertFalse(is_valid)
        self.assertIn("at least 8 characters", msg)

    def test_password_mismatch(self):
        data = {
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "password": "Password123!",
            "confirm_password": "DifferentPassword123!"
        }
        is_valid, msg = validate_registration_input(data)
        self.assertFalse(is_valid)
        self.assertIn("Passwords do not match", msg)


class TestSecurity(unittest.TestCase):
    """Tests password hashing and verification."""

    def test_password_hashing(self):
        password = "SecurePassword123!"
        hashed = hash_password(password)

        # Hash must not contain plaintext password
        self.assertNotEqual(hashed, password)
        # Hash must be verifiable
        self.assertTrue(verify_password(hashed, password))
        # Wrong password must fail
        self.assertFalse(verify_password(hashed, "WrongPassword"))


class TestAuthServiceRegistration(unittest.TestCase):
    """Tests AuthService registration logic and transaction atomicity."""

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor

    @patch("repositories.user_repository.UserRepository.find_by_email")
    @patch("repositories.user_repository.UserRepository.create_user")
    @patch("repositories.user_repository.UserRepository.create_account")
    def test_successful_registration_commits(self, mock_create_account, mock_create_user, mock_find_by_email):
        """Verifies that a valid registration commits both user and account."""
        mock_find_by_email.return_value = None
        mock_create_user.return_value = 1
        mock_create_account.return_value = 1

        data = {
            "full_name": "Bob Kumar",
            "email": "bob@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }

        user, err, status = AuthService.register_user(self.mock_conn, data)

        self.assertEqual(status, 201)
        self.assertIsNone(err)
        self.assertEqual(user["user_id"], 1)
        self.assertEqual(user["email"], "bob@example.com")
        self.assertNotIn("password", user)
        self.assertNotIn("password_hash", user)

        # Verify transaction commit was called
        self.mock_conn.commit.assert_called_once()
        self.mock_conn.rollback.assert_not_called()

    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_duplicate_email_returns_409(self, mock_find_by_email):
        """Verifies duplicate email is rejected with 409 Conflict."""
        mock_find_by_email.return_value = {"user_id": 1, "email": "bob@example.com"}

        data = {
            "full_name": "Bob Kumar",
            "email": "bob@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }

        user, err, status = AuthService.register_user(self.mock_conn, data)

        self.assertEqual(status, 409)
        self.assertIn("already registered", err)
        self.mock_conn.commit.assert_not_called()

    @patch("repositories.user_repository.UserRepository.find_by_email")
    @patch("repositories.user_repository.UserRepository.create_user")
    @patch("repositories.user_repository.UserRepository.create_account")
    def test_atomicity_rollback_on_account_creation_failure(self, mock_create_account, mock_create_user, mock_find_by_email):
        """
        CRITICAL ATOMICITY CHECK:
        If create_user succeeds but create_account fails (e.g. DB error),
        the entire transaction MUST roll back so no orphaned user is created!
        """
        mock_find_by_email.return_value = None
        mock_create_user.return_value = 1
        # Simulate database failure during account creation
        mock_create_account.side_effect = Exception("Disk write error")

        data = {
            "full_name": "Bob Kumar",
            "email": "bob@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }

        user, err, status = AuthService.register_user(self.mock_conn, data)

        self.assertEqual(status, 500)
        self.assertIsNone(user)
        # Verify rollback was called and commit was NEVER called
        self.mock_conn.rollback.assert_called_once()
        self.mock_conn.commit.assert_not_called()


class TestRegistrationEndpoint(unittest.TestCase):
    """Tests the Flask HTTP endpoint POST /api/auth/register."""

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def test_health_check(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "healthy")

    def test_register_invalid_json(self):
        response = self.client.post(
            "/api/auth/register",
            data="invalid json",
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["success"])

    @patch("services.auth_service.AuthService.register_user")
    @patch("routes.auth.get_db")
    def test_register_route_success(self, mock_get_db, mock_register_user):
        mock_get_db.return_value = MagicMock()
        mock_register_user.return_value = (
            {"user_id": 1, "full_name": "Alice", "email": "alice@example.com"},
            None,
            201
        )

        payload = {
            "full_name": "Alice",
            "email": "alice@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }
        response = self.client.post("/api/auth/register", json=payload)

        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["email"], "alice@example.com")


if __name__ == "__main__":
    unittest.main()
