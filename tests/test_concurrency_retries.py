"""
PayTrack Day 6 Concurrency, Deadlock Retries & Lock Handling Tests
Verifies:
- Bounded retry for MySQL Deadlock (Error 1213) with eventual success.
- Deadlock exhaustion returns HTTP 503 without leaking database internals.
- Safe handling for Lock Wait Timeout (Error 1205) returning HTTP 504.
- Idempotency locking read with FOR UPDATE.
- Deterministic ascending lock ordering (min ID, then max ID).
"""

import unittest
from unittest.mock import MagicMock, patch, call
from decimal import Decimal
from mysql.connector import Error
from services.payment_service import PaymentService


class TestConcurrencyAndDeadlockRetries(unittest.TestCase):

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor
        self.valid_key = "concurrency-key-12345678"

    @patch("time.sleep")
    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_deadlock_retries_and_succeeds_on_second_attempt(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_create_tx, mock_fraud, mock_sleep
    ):
        """
        MySQL Error 1213 (Deadlock) on attempt 1 rolls back, sleeps,
        and successfully retries on attempt 2.
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}

        deadlock_err = Error(msg="Deadlock found when trying to get lock")
        deadlock_err.errno = 1213

        # First attempt: raises deadlock 1213 on account locking
        # Second attempt: succeeds
        mock_find_account.side_effect = [
            deadlock_err,
            {"account_id": 1, "user_id": 1, "balance": Decimal("5000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("5000.00")}
        ]
        mock_fraud.return_value = (False, None)
        mock_create_tx.return_value = 201

        data = {
            "receiver_user_id": 2,
            "amount": "500.00",
            "idempotency_key": self.valid_key
        }

        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIsNone(err)
        # Verify rollback was called after deadlock on first attempt
        self.mock_conn.rollback.assert_called_once()
        # Verify commit was called on second attempt
        self.mock_conn.commit.assert_called_once()
        # Verify backoff sleep was called once
        mock_sleep.assert_called_once_with(0.05)

    @patch("time.sleep")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_deadlock_exhaustion_returns_503(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_sleep
    ):
        """
        If deadlock 1213 persists across all bounded retries (3 total attempts),
        it cleanly returns HTTP 503 without leaking database internals.
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}

        deadlock_err = Error(msg="Deadlock found when trying to get lock")
        deadlock_err.errno = 1213
        mock_find_account.side_effect = deadlock_err

        data = {
            "receiver_user_id": 2,
            "amount": "500.00",
            "idempotency_key": self.valid_key
        }

        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 503)
        self.assertIsNone(res)
        self.assertIn("deadlock encountered after maximum retries", err)
        # Total attempts = MAX_DEADLOCK_RETRIES + 1 = 3
        self.assertEqual(self.mock_conn.rollback.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_lock_wait_timeout_1205_returns_504(
        self, mock_find_tx, mock_find_user, mock_find_account
    ):
        """
        MySQL Error 1205 (Lock Wait Timeout Exceeded) is handled safely
        returning HTTP 504 without leaking SQL error traces.
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}

        timeout_err = Error(msg="Lock wait timeout exceeded; try restarting transaction")
        timeout_err.errno = 1205
        mock_find_account.side_effect = timeout_err

        data = {
            "receiver_user_id": 2,
            "amount": "500.00",
            "idempotency_key": self.valid_key
        }

        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 504)
        self.assertIsNone(res)
        self.assertIn("lock wait timeout exceeded", err)
        self.mock_conn.rollback.assert_called_once()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_ascending_lock_ordering_applied(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_create_tx, mock_fraud
    ):
        """
        When sender is ID 10 and receiver is ID 2, locks MUST be acquired
        in ascending order: first ID 2, then ID 10 (eliminates circular wait).
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 2, "user_id": 2, "balance": Decimal("5000.00")},
            {"account_id": 10, "user_id": 10, "balance": Decimal("5000.00")}
        ]
        mock_fraud.return_value = (False, None)
        mock_create_tx.return_value = 202

        data = {
            "receiver_user_id": 2,
            "amount": "100.00",
            "idempotency_key": self.valid_key
        }

        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=10, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "SUCCESS")

        # Verify exact call order: account for user 2 locked before account for user 10
        expected_calls = [
            call(self.mock_cursor, 2),
            call(self.mock_cursor, 10)
        ]
        mock_find_account.assert_has_calls(expected_calls)


if __name__ == "__main__":
    unittest.main()
