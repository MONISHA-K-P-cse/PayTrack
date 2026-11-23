"""
PayTrack Fraud Detection Automated Test Suite
Verifies the three behavior and value-based fraud detection rules:
- Rule 1: Repeated Transactions to the Same Receiver (3 or more within 5 minutes)
- Rule 2: Rapid Transaction Frequency (more than 5 transactions within 5 minutes)
- Rule 3: High-Value Transaction (amount strictly exceeding ₹10,000)
- Invariants: Flagged transactions do not debit/credit balances; correct fraud alerts created;
  idempotent retries do not increase fraud counts; amounts > ₹10,000 are flagged rather than rejected.
"""

import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from services.fraud_service import FraudService
from services.payment_service import PaymentService


class TestFraudServiceRules(unittest.TestCase):
    """Direct unit tests for the 3 fraud detection rules in FraudService."""

    def setUp(self):
        self.mock_cursor = MagicMock()
        self.base_time = datetime(2026, 11, 12, 12, 0, 0, tzinfo=timezone.utc)

    # -------------------------------------------------------------------------
    # Rule 1 Tests: Repeated Transactions to the Same Receiver
    # -------------------------------------------------------------------------

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_1_first_transaction_to_receiver_allowed(self, mock_r1_count, mock_r2_count):
        """1. First transaction to the same receiver is allowed (previous count = 0)."""
        mock_r1_count.return_value = 0
        mock_r2_count.return_value = 0
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertFalse(is_fraud)
        self.assertIsNone(reason)

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_1_second_transaction_to_receiver_allowed(self, mock_r1_count, mock_r2_count):
        """2. Second transaction to the same receiver within 5 minutes is allowed (previous count = 1)."""
        mock_r1_count.return_value = 1
        mock_r2_count.return_value = 1
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertFalse(is_fraud)
        self.assertIsNone(reason)

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_1_third_transaction_to_receiver_flagged(self, mock_count):
        """3. Third transaction to the same receiver within 5 minutes is FLAGGED (previous count = 2)."""
        mock_count.return_value = 2
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertTrue(is_fraud)
        self.assertEqual(reason, "Repeated transactions between the same sender and receiver within 5 minutes.")

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_1_outside_five_minute_window_not_flagged(self, mock_r1_count, mock_r2_count):
        """Transfers outside the 5-minute window are excluded and do not trigger Rule 1."""
        # Query checks created_at >= window_5m; attempts older than 5 mins are excluded by DB
        mock_r1_count.return_value = 1
        mock_r2_count.return_value = 1
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertFalse(is_fraud)
        expected_window = (self.base_time - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        mock_r1_count.assert_called_once_with(self.mock_cursor, 1, 2, expected_window)

    # -------------------------------------------------------------------------
    # Rule 2 Tests: Rapid Transaction Frequency
    # -------------------------------------------------------------------------

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_2_up_to_five_transactions_allowed(self, mock_r1, mock_r2):
        """Up to 5 transactions within 5 minutes are allowed (previous count = 4, this is 5th)."""
        mock_r1.return_value = 0  # To different receivers
        mock_r2.return_value = 4  # 4 previous transactions in 5 minutes
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertFalse(is_fraud)
        self.assertIsNone(reason)

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_2_more_than_five_transactions_flagged(self, mock_r1, mock_r2):
        """4. More than 5 transactions within 5 minutes triggers Rule 2 (previous count = 5, this is 6th)."""
        mock_r1.return_value = 0  # To different receivers (Rule 1 doesn't trigger)
        mock_r2.return_value = 5  # 5 previous transactions in 5 minutes
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=6,
            amount=Decimal("500.00"), current_time=self.base_time
        )
        self.assertTrue(is_fraud)
        self.assertEqual(reason, "Unusually high transaction frequency within 5 minutes.")

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_2_counts_transactions_across_different_receivers(self, mock_r1, mock_r2):
        """5. Transactions to different receivers are all counted together for Rule 2."""
        mock_r1.return_value = 0  # Different receiver
        mock_r2.return_value = 6  # 6 previous transactions across different receivers
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=7,
            amount=Decimal("100.00"), current_time=self.base_time
        )
        self.assertTrue(is_fraud)
        self.assertEqual(reason, "Unusually high transaction frequency within 5 minutes.")

    # -------------------------------------------------------------------------
    # Rule 3 Tests: High-Value Transaction
    # -------------------------------------------------------------------------

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_3_exactly_ten_thousand_is_not_flagged(self, mock_r1, mock_r2):
        """6. A transaction of exactly ₹10,000 does not trigger Rule 3."""
        mock_r1.return_value = 0
        mock_r2.return_value = 0
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("10000.00"), current_time=self.base_time
        )
        self.assertFalse(is_fraud)
        self.assertIsNone(reason)

    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_by_sender")
    @patch("repositories.transaction_repository.TransactionRepository.count_recent_transfers_to_receiver")
    def test_rule_3_greater_than_ten_thousand_is_flagged(self, mock_r1, mock_r2):
        """7. A transaction of ₹10,000.01 triggers Rule 3."""
        mock_r1.return_value = 0
        mock_r2.return_value = 0
        is_fraud, reason = FraudService.evaluate(
            self.mock_cursor, sender_user_id=1, receiver_user_id=2,
            amount=Decimal("10000.01"), current_time=self.base_time
        )
        self.assertTrue(is_fraud)
        self.assertEqual(reason, "Transaction amount exceeds the configured high-value threshold of ₹10,000.")


class TestPaymentServiceFraudIntegration(unittest.TestCase):
    """Integration tests verifying end-to-end payment processing with fraud detection."""

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor
        self.valid_key = "unique-test-key-12345678"

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_fraud_alert")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_transactions_above_ten_thousand_are_flagged_not_rejected(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_create_tx, mock_create_alert, mock_eval
    ):
        """
        8. Transactions above ₹10,000 (e.g. ₹25,000.00) are FLAGGED (HTTP 200),
        NOT rejected upfront due to an amount limit (NOT HTTP 400).
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("50000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_create_tx.return_value = 88
        reason = "Transaction amount exceeds the configured high-value threshold of ₹10,000."
        mock_eval.return_value = (True, reason)

        data = {
            "receiver_user_id": 2,
            "amount": "25000.00",  # Above ₹10,000
            "idempotency_key": self.valid_key
        }
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "FLAGGED")
        self.assertEqual(res["amount"], "25000.00")
        self.assertIn("exceeds the configured high-value threshold", res["message"])
        mock_create_alert.assert_called_once_with(self.mock_cursor, 88, reason)

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_fraud_alert")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_flagged_transactions_do_not_change_account_balances(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_create_tx, mock_create_alert, mock_eval
    ):
        """9. Flagged transactions do not debit sender or credit receiver."""
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_create_tx.return_value = 99
        mock_eval.return_value = (True, "Repeated transactions between the same sender and receiver within 5 minutes.")

        with patch("repositories.user_repository.UserRepository.update_balance") as mock_update_balance:
            data = {"receiver_user_id": 2, "amount": "500.00", "idempotency_key": self.valid_key}
            res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

            self.assertEqual(status, 200)
            self.assertEqual(res["status"], "FLAGGED")
            # Invariant: Neither account balance is updated
            mock_update_balance.assert_not_called()
            # Invariant: Committed
            self.mock_conn.commit.assert_called_once()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_idempotent_retries_do_not_increase_fraud_counts(self, mock_find_tx, mock_eval):
        """11. Idempotent retries replay the stored result and do NOT increment fraud counts."""
        mock_find_tx.return_value = {
            "transaction_id": 42,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("1000.00"),
            "status": "SUCCESS"
        }

        data = {"receiver_user_id": 2, "amount": "1000.00", "idempotency_key": self.valid_key}
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertTrue(res["idempotent_replay"])
        self.assertEqual(res["status"], "SUCCESS")
        # Fraud evaluation is never called on an idempotent replay
        mock_eval.assert_not_called()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_insufficient_balance_behavior_remains_unchanged(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_update_balance, mock_create_tx, mock_eval
    ):
        """12. Insufficient balance behavior remains unchanged (FAILED status, no balance movement)."""
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("50.00")},  # Only ₹50
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_eval.return_value = (False, None)  # Fraud passes
        mock_create_tx.return_value = 105

        data = {"receiver_user_id": 2, "amount": "500.00", "idempotency_key": self.valid_key}
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "FAILED")
        self.assertIn("Insufficient", res["message"])
        mock_update_balance.assert_not_called()
        self.mock_conn.commit.assert_called_once()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_successful_transfer_within_rules(
        self, mock_find_tx, mock_find_user, mock_find_account, mock_update_balance, mock_create_tx, mock_eval
    ):
        """Successful transfer when no fraud rules trigger and balance is sufficient."""
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("5000.00")}
        ]
        mock_eval.return_value = (False, None)
        mock_create_tx.return_value = 106

        data = {"receiver_user_id": 2, "amount": "2500.00", "idempotency_key": self.valid_key}
        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(mock_update_balance.call_count, 2)
        mock_update_balance.assert_any_call(self.mock_cursor, 1, Decimal("7500.00"))
        mock_update_balance.assert_any_call(self.mock_cursor, 2, Decimal("7500.00"))


if __name__ == "__main__":
    unittest.main()
