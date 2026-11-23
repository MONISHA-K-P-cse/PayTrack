"""
PayTrack Day 4 Login, JWT, and Protected Routes Tests
Tests login verification, timing-attack mitigation, JWT token lifecycle,
signature/expiry validation, and @require_jwt route protection.
"""

import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import jwt
from config import Config
from app import create_app
from services.auth_service import AuthService
from utils.security import hash_password, DUMMY_PASSWORD_HASH
from utils.jwt_utils import generate_access_token, decode_access_token


class TestJWTUtilities(unittest.TestCase):
    """Tests JWT creation, algorithm pinning (HS256), and expiration checks."""

    def test_generate_and_decode_valid_token(self):
        token = generate_access_token(user_id=1, email="alice@example.com")
        self.assertIsInstance(token, str)

        payload = decode_access_token(token)
        self.assertEqual(payload["user_id"], 1)
        self.assertEqual(payload["email"], "alice@example.com")
        self.assertIn("exp", payload)
        self.assertIn("iat", payload)

    def test_expired_token_rejection(self):
        # Create an expired payload
        past_time = datetime.now(timezone.utc) - timedelta(minutes=5)
        expired_payload = {
            "sub": "1",
            "user_id": 1,
            "email": "alice@example.com",
            "iat": past_time - timedelta(minutes=30),
            "exp": past_time
        }
        expired_token = jwt.encode(expired_payload, Config.JWT_SECRET_KEY, algorithm="HS256")

        with self.assertRaises(jwt.ExpiredSignatureError):
            decode_access_token(expired_token)

    def test_tampered_signature_rejection(self):
        token = generate_access_token(user_id=1, email="alice@example.com")
        # Tamper with the secret key
        with self.assertRaises(jwt.InvalidSignatureError):
            jwt.decode(token, "wrong_secret_key_that_is_32_characters_long!", algorithms=["HS256"])


class TestLoginService(unittest.TestCase):
    """Tests AuthService.login_user credentials check and timing attack mitigation."""

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor

    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_successful_login(self, mock_find_by_email):
        raw_password = "CorrectPassword123!"
        mock_find_by_email.return_value = {
            "user_id": 1,
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "password_hash": hash_password(raw_password)
        }

        data = {"email": "alice@example.com", "password": raw_password}
        res, err, status = AuthService.login_user(self.mock_conn, data)

        self.assertEqual(status, 200)
        self.assertIsNone(err)
        self.assertIn("access_token", res)
        self.assertEqual(res["token_type"], "Bearer")
        self.assertEqual(res["user"]["email"], "alice@example.com")
        self.assertNotIn("password", res["user"])
        self.assertNotIn("password_hash", res["user"])

    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_wrong_password_returns_401(self, mock_find_by_email):
        mock_find_by_email.return_value = {
            "user_id": 1,
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "password_hash": hash_password("CorrectPassword123!")
        }

        data = {"email": "alice@example.com", "password": "WrongPassword123!"}
        res, err, status = AuthService.login_user(self.mock_conn, data)

        self.assertEqual(status, 401)
        self.assertIsNone(res)
        self.assertEqual(err, "Invalid email or password.")

    @patch("services.auth_service.verify_password")
    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_unknown_email_runs_dummy_hash_for_timing_attack_protection(
        self, mock_find_by_email, mock_verify_password
    ):
        """
        CRITICAL TIMING-ATTACK CHECK:
        If user is not found, verify_password MUST still run against DUMMY_PASSWORD_HASH
        so the time taken is identical to an existing user check.
        """
        mock_find_by_email.return_value = None

        data = {"email": "nonexistent@example.com", "password": "Password123!"}
        res, err, status = AuthService.login_user(self.mock_conn, data)

        self.assertEqual(status, 401)
        self.assertEqual(err, "Invalid email or password.")
        # Verify dummy password verification ran
        mock_verify_password.assert_called_once_with(DUMMY_PASSWORD_HASH, "Password123!")


class TestProtectedRoutes(unittest.TestCase):
    """Tests protected route authorization, token parsing, and user data isolation."""

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.valid_token = generate_access_token(user_id=1, email="alice@example.com")

    def test_missing_auth_header_rejected(self):
        response = self.client.get("/api/users/me")
        self.assertEqual(response.status_code, 401)
        data = response.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Authorization token required", data["error"])

    def test_malformed_auth_header_rejected(self):
        headers = {"Authorization": f"Basic {self.valid_token}"}
        response = self.client.get("/api/users/me", headers=headers)
        self.assertEqual(response.status_code, 401)
        self.assertIn("Expected 'Bearer <token>'", response.get_json()["error"])

    def test_expired_token_rejected_by_route(self):
        past_time = datetime.now(timezone.utc) - timedelta(minutes=5)
        expired_token = jwt.encode(
            {"sub": "1", "user_id": 1, "email": "alice@example.com", "iat": past_time - timedelta(minutes=30), "exp": past_time},
            Config.JWT_SECRET_KEY,
            algorithm="HS256"
        )
        headers = {"Authorization": f"Bearer {expired_token}"}
        response = self.client.get("/api/users/me", headers=headers)
        self.assertEqual(response.status_code, 401)
        self.assertIn("expired", response.get_json()["error"].lower())

    @patch("routes.users.get_db")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    def test_get_current_user_profile_success(self, mock_find_by_id, mock_get_db):
        mock_get_db.return_value = MagicMock()
        mock_find_by_id.return_value = {
            "user_id": 1,
            "full_name": "Alice Sharma",
            "email": "alice@example.com",
            "created_at": datetime(2026, 11, 12, 10, 0, 0)
        }

        headers = {"Authorization": f"Bearer {self.valid_token}"}
        response = self.client.get("/api/users/me", headers=headers)

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["full_name"], "Alice Sharma")
        self.assertEqual(data["user"]["user_id"], 1)

    @patch("routes.users.get_db")
    @patch("repositories.user_repository.UserRepository.find_account_by_user_id")
    def test_get_current_user_account_success(self, mock_find_account, mock_get_db):
        mock_get_db.return_value = MagicMock()
        mock_find_account.return_value = {
            "account_id": 10,
            "user_id": 1,
            "balance": Decimal("10000.00"),
            "created_at": datetime(2026, 11, 12, 10, 0, 0)
        }

        headers = {"Authorization": f"Bearer {self.valid_token}"}
        response = self.client.get("/api/users/me/account", headers=headers)

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["account"]["balance"], "10000.00")  # Two-decimal string

    @patch("routes.users.get_db")
    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_receiver_lookup_success(self, mock_find_by_email, mock_get_db):
        mock_get_db.return_value = MagicMock()
        mock_find_by_email.return_value = {
            "user_id": 2,
            "full_name": "Bob Kumar",
            "email": "bob@example.com",
            "password_hash": "secret_hash_never_exposed"
        }

        headers = {"Authorization": f"Bearer {self.valid_token}"}
        response = self.client.get("/api/users/lookup?email=bob@example.com", headers=headers)

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["full_name"], "Bob Kumar")
        # Ensure private fields are NEVER exposed
        self.assertNotIn("password_hash", data["user"])
        self.assertNotIn("balance", data["user"])

    @patch("routes.users.get_db")
    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_receiver_lookup_not_found(self, mock_find_by_email, mock_get_db):
        mock_get_db.return_value = MagicMock()
        mock_find_by_email.return_value = None

        headers = {"Authorization": f"Bearer {self.valid_token}"}
        response = self.client.get("/api/users/lookup?email=unknown@example.com", headers=headers)

        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.get_json()["success"])


if __name__ == "__main__":
    unittest.main()
