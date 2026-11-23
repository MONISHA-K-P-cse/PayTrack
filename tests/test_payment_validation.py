"""
PayTrack Payment Validation Tests
Tests amount string regex validation, decimal conversion, rejection of numeric types/exponents/negatives,
self-transfer rejection, and idempotency key rules.
Notice: There is no fixed upper limit; amounts > ₹10,000 pass input validation and are evaluated by fraud rules.
"""

import unittest
from unittest.mock import MagicMock, patch
from decimal import Decimal
from app import create_app
from services.payment_service import PaymentService
from utils.validators import validate_amount_string, validate_idempotency_key
from utils.jwt_utils import generate_access_token


class TestAmountAndIdempotencyValidators(unittest.TestCase):
    """Tests amount string regex, decimal conversion, and idempotency key rules."""

    def test_valid_amount_strings(self):
        # Valid cases include values > 10,000 because there is no fixed upper limit in input validation
        valid_cases = ["100", "100.5", "100.50", "5000.00", "10000.00", "15000.00", "50000.75"]
        for val in valid_cases:
            is_valid, err, dec = validate_amount_string(val)
            self.assertTrue(is_valid, f"Failed for valid case: {val}")
            self.assertEqual(err, "")
            self.assertIsInstance(dec, Decimal)

    def test_reject_numeric_types(self):
        # Numeric JSON types (float/int) must be rejected
        for val in [500, 500.0, 100.50]:
            is_valid, err, dec = validate_amount_string(val)
            self.assertFalse(is_valid)
            self.assertIn("must be provided as a string", err)

    def test_reject_more_than_two_decimal_places(self):
        is_valid, err, _ = validate_amount_string("10.123")
        self.assertFalse(is_valid)
        self.assertIn("at most two decimal places", err)

    def test_reject_zero_and_negative_amounts(self):
        for val in ["0", "0.00", "-50.00", "-1"]:
            is_valid, err, _ = validate_amount_string(val)
            self.assertFalse(is_valid)

    def test_idempotency_key_validation(self):
        # Valid: 16-100 characters [A-Za-z0-9_-]
        valid_key = "client-key-12345678"
        self.assertTrue(validate_idempotency_key(valid_key)[0])

        # Too short (< 16 chars)
        self.assertFalse(validate_idempotency_key("short_key")[0])

        # Invalid characters (space, special characters)
        self.assertFalse(validate_idempotency_key("key with spaces 12345678")[0])
        self.assertFalse(validate_idempotency_key("key@invalid!chars12345678")[0])


class TestPaymentServiceValidationAndOutcomes(unittest.TestCase):
    """Tests basic payment processing rules: self-transfer, receiver check, balance check, idempotency."""

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor
        self.valid_key = "unique-idemp-key-12345678"

    def test_self_transfer_rejected(self):
        data = {
            "receiver_user_id": 1,
            "amount": "500.00",
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)
        self.assertEqual(status, 400)
        self.assertIn("Self-transfers are not permitted", err)

    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_receiver_not_found(self, mock_find_tx, mock_find_user):
        mock_find_tx.return_value = None
        mock_find_user.return_value = None  # Receiver does not exist

        data = {
            "receiver_user_id": 999,
            "amount": "500.00",
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)
        self.assertEqual(status, 400)
        self.assertIn("Receiver user does not exist", err)

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_insufficient_balance_records_failed(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_update_balance, mock_create_tx, mock_fraud
    ):
        """
        When sender has insufficient funds:
        - Recorded as FAILED
        - No balances are updated
        - HTTP 200 returned with status: FAILED
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("200.00")},  # Only has ₹200
            {"account_id": 2, "user_id": 2, "balance": Decimal("5000.00")}
        ]
        mock_fraud.return_value = (False, None)
        mock_create_tx.return_value = 103

        data = {
            "receiver_user_id": 2,
            "amount": "1000.00",
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "FAILED")
        self.assertIn("Insufficient", res["message"])
        # Invariant: No balance movement
        mock_update_balance.assert_not_called()
        self.mock_conn.commit.assert_called_once()

    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_idempotency_replay_same_payload(self, mock_find_tx):
        mock_find_tx.return_value = {
            "transaction_id": 50,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("1500.00"),
            "status": "SUCCESS"
        }

        data = {
            "receiver_user_id": 2,
            "amount": "1500.00",
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertTrue(res["idempotent_replay"])
        self.assertEqual(res["transaction_id"], 50)
        self.assertEqual(res["status"], "SUCCESS")

    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_idempotency_conflict_different_payload_returns_409(self, mock_find_tx):
        mock_find_tx.return_value = {
            "transaction_id": 50,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("1500.00"),
            "status": "SUCCESS"
        }

        # Attempt with DIFFERENT amount
        data = {
            "receiver_user_id": 2,
            "amount": "2000.00",
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 409)
        self.assertIn("different payment payload", err)


class TestPaymentEndpoint(unittest.TestCase):
    """Tests POST /api/payments HTTP route integration."""

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.token = generate_access_token(user_id=1, email="alice@example.com")

    def test_missing_auth_header(self):
        response = self.client.post("/api/payments", json={})
        self.assertEqual(response.status_code, 401)

    @patch("routes.payments.get_db")
    @patch("services.payment_service.PaymentService.process_payment")
    def test_payment_route_success(self, mock_process_payment, mock_get_db):
        mock_get_db.return_value = MagicMock()
        mock_process_payment.return_value = (
            {
                "success": True,
                "status": "SUCCESS",
                "transaction_id": 99,
                "amount": "250.00",
                "message": "Payment successful.",
                "idempotent_replay": False
            },
            None,
            200
        )

        headers = {"Authorization": f"Bearer {self.token}"}
        payload = {
            "receiver_user_id": 2,
            "amount": "250.00",
            "idempotency_key": "valid-idempotency-key-1234"
        }
        response = self.client.post("/api/payments", json=payload, headers=headers)

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["status"], "SUCCESS")
        self.assertEqual(data["transaction_id"], 99)


if __name__ == "__main__":
    unittest.main()
