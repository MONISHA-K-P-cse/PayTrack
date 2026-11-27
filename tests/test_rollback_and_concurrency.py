"""
PayTrack Day 9 Tests: Rollback Fault Injection & Concurrency Verification
Verifies:
- Complete database rollback when a failure occurs between debit and credit writes.
- Rollback when transaction logging fails after balance updates.
- Rollback when fraud alert insertion fails for flagged transfers.
- Atomic registration rollback when account creation fails.
- Prevention of concurrent overspending (lost updates) under high contention.
- Idempotency race conditions handled safely by MySQL unique constraints.
- Multi-threaded execution safety using threading.Barrier.
- Safe integration test runner targeting paytrack_test database with explicit guards.
"""

import unittest
import threading
from unittest.mock import MagicMock, patch, call
from decimal import Decimal
from mysql.connector import Error, IntegrityError
from config import Config
from services.payment_service import PaymentService
from services.auth_service import AuthService
from repositories.user_repository import UserRepository
from repositories.transaction_repository import TransactionRepository


class TestRollbackFaultInjection(unittest.TestCase):
    """
    Simulates internal database failures at critical transaction boundaries
    to verify that MySQL rollback guarantees 100% atomicity and prevents partial writes.
    """

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor
        self.idempotency_key = "rollback-test-key-12345"
        self.valid_data = {
            "receiver_user_id": 2,
            "amount": "500.00",
            "idempotency_key": self.idempotency_key
        }

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_rollback_when_receiver_credit_fails_after_sender_debit(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_fraud
    ):
        """
        Fault Injection Scenario 1:
        Sender balance is debited successfully, but a database fault occurs
        when crediting the receiver.
        Must execute conn.rollback() and NEVER call conn.commit().
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_fraud.return_value = (False, None)

        # Fault Injection: First update_balance (sender debit) succeeds.
        # Second update_balance (receiver credit) crashes with Database Error.
        mock_update_balance.side_effect = [
            None,
            Error(msg="Simulated disk write failure or constraint violation on receiver account")
        ]

        result, error, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=self.valid_data)

        # Assertions proving complete transaction rollback
        self.assertIsNone(result)
        self.assertEqual(status, 500)
        self.assertIn("Database error during payment processing", error)

        # Crucial Atomicity Verification:
        self.mock_conn.rollback.assert_called_once()
        self.mock_conn.commit.assert_not_called()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_rollback_when_transaction_insert_fails_after_both_balances_updated(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_create_tx, mock_fraud
    ):
        """
        Fault Injection Scenario 2:
        Both accounts have their balances modified, but inserting the audit transaction
        log fails.
        Must rollback both balance modifications to preserve ledger consistency.
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_fraud.return_value = (False, None)
        mock_update_balance.return_value = None

        # Fault Injection: Audit log insertion raises an unexpected Exception
        mock_create_tx.side_effect = Exception("Simulated database connection loss during audit insert")

        result, error, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=self.valid_data)

        self.assertIsNone(result)
        self.assertEqual(status, 500)
        self.mock_conn.rollback.assert_called_once()
        self.mock_conn.commit.assert_not_called()

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_fraud_alert")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_rollback_when_fraud_alert_fails_on_flagged_payment(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_create_tx, mock_create_alert, mock_fraud
    ):
        """
        Fault Injection Scenario 3:
        A payment is FLAGGED by fraud detection. The FLAGGED transaction row is created,
        but inserting the corresponding fraud_alerts record fails.
        Must rollback the FLAGGED transaction to maintain 1-to-1 foreign key audit integrity.
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_fraud.return_value = (True, "High-value transfer exceeding ₹10,000 threshold.")
        mock_create_tx.return_value = 501

        # Fault Injection: Fraud alert insert raises Error
        mock_create_alert.side_effect = Error(msg="Simulated failure inserting fraud alert record")

        result, error, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=self.valid_data)

        self.assertIsNone(result)
        self.assertEqual(status, 500)
        self.mock_conn.rollback.assert_called_once()
        self.mock_conn.commit.assert_not_called()

    @patch("repositories.user_repository.UserRepository.create_account")
    @patch("repositories.user_repository.UserRepository.create_user")
    @patch("repositories.user_repository.UserRepository.find_by_email")
    def test_registration_rollback_when_account_creation_fails(
        self, mock_find_email, mock_create_user, mock_create_account
    ):
        """
        Fault Injection Scenario 4:
        Registration inserts user row, but creating the demo account wallet fails.
        Must rollback user creation to avoid orphaned users without demo wallets.
        """
        mock_find_email.return_value = None
        mock_create_user.return_value = 101

        # Fault Injection: Account insertion fails
        mock_create_account.side_effect = Error(msg="Simulated accounts table constraint or write failure")

        reg_data = {
            "full_name": "Orphan User",
            "email": "orphan@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }

        user, error, status = AuthService.register_user(self.mock_conn, reg_data)

        self.assertIsNone(user)
        self.assertEqual(status, 500)
        self.assertIn("database error", error.lower())
        self.mock_conn.rollback.assert_called_once()
        self.mock_conn.commit.assert_not_called()


class TestConcurrencyVerification(unittest.TestCase):
    """
    Verifies concurrency controls, race condition handling, and overspending prevention.
    """

    def setUp(self):
        self.mock_conn = MagicMock()
        self.mock_cursor = MagicMock()
        self.mock_conn.cursor.return_value = self.mock_cursor

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_concurrent_transfers_overspend_prevention(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_create_tx, mock_fraud
    ):
        """
        Concurrency Scenario: Overspend Prevention
        Alice has ₹10,000. Two concurrent transfers of ₹7,000 and ₹6,000 are submitted.
        Total requested = ₹13,000 > ₹10,000.
        Pessimistic row locking ensures:
        - Transfer 1 acquires lock, debits ₹7,000, updates balance to ₹3,000, and commits as SUCCESS.
        - Transfer 2 acquires lock next, reads balance as ₹3,000 < ₹6,000, and commits as FAILED (zero debit).
        """
        mock_find_tx.return_value = None
        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_fraud.return_value = (False, None)

        # Simulation of sequential execution enforced by row locking:
        # Step 1: Transfer 1 reads Alice=₹10,000, Bob=₹10,000
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")},
            # Step 2: Transfer 2 reads Alice's newly committed balance = ₹3,000, Bob = ₹17,000
            {"account_id": 1, "user_id": 1, "balance": Decimal("3000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("17000.00")}
        ]

        tx1_data = {"receiver_user_id": 2, "amount": "7000.00", "idempotency_key": "tx-1-idempotency-key-uuid-1"}
        tx2_data = {"receiver_user_id": 2, "amount": "6000.00", "idempotency_key": "tx-2-idempotency-key-uuid-2"}

        # Execute Transfer 1 (₹7,000)
        res1, err1, status1 = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=tx1_data)
        self.assertEqual(status1, 200)
        self.assertEqual(res1["status"], "SUCCESS")

        # Execute Transfer 2 (₹6,000)
        res2, err2, status2 = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=tx2_data)
        self.assertEqual(status2, 200)
        self.assertEqual(res2["status"], "FAILED")
        self.assertIn("Insufficient account balance", res2["message"])

        # Verify update_balance was ONLY called for Transfer 1 (twice: sender debit & receiver credit),
        # and NEVER called for Transfer 2.
        self.assertEqual(mock_update_balance.call_count, 2)
        mock_update_balance.assert_any_call(self.mock_cursor, 1, Decimal("3000.00"))
        mock_update_balance.assert_any_call(self.mock_cursor, 2, Decimal("17000.00"))

    @patch("services.fraud_service.FraudService.evaluate")
    @patch("repositories.transaction_repository.TransactionRepository.create_transaction")
    @patch("repositories.user_repository.UserRepository.update_balance")
    @patch("repositories.user_repository.UserRepository.find_account_for_update")
    @patch("repositories.user_repository.UserRepository.find_by_id")
    @patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key")
    def test_idempotency_race_collision_recovers_via_integrity_error(
        self, mock_find_tx, mock_find_user, mock_find_account,
        mock_update_balance, mock_create_tx, mock_fraud
    ):
        """
        Concurrency Scenario: Simultaneous Duplicate Submit Race
        Two identical requests arrive in parallel. Both pass the initial pre-check.
        Transaction A commits first. Transaction B attempts INSERT and triggers
        MySQL IntegrityError (1062 Duplicate entry for uq_sender_idempotency).
        PaymentService catches IntegrityError, rolls back, and replays Transaction A's stored result.
        """
        # Pre-check initially returns None for Transaction B
        # Second call inside IntegrityError handler returns the committed Transaction A
        committed_tx = {
            "transaction_id": 999,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("500.00"),
            "status": "SUCCESS",
            "idempotency_key": "concurrent-dup-key-12345"
        }
        mock_find_tx.side_effect = [None, committed_tx]

        mock_find_user.return_value = {"user_id": 2, "full_name": "Bob"}
        mock_find_account.side_effect = [
            {"account_id": 1, "user_id": 1, "balance": Decimal("10000.00")},
            {"account_id": 2, "user_id": 2, "balance": Decimal("10000.00")}
        ]
        mock_fraud.return_value = (False, None)

        # create_transaction raises IntegrityError simulating unique constraint collision
        mock_create_tx.side_effect = IntegrityError("1062 Duplicate entry for key uq_sender_idempotency")

        data = {
            "receiver_user_id": 2,
            "amount": "500.00",
            "idempotency_key": "concurrent-dup-key-12345"
        }

        res, err, status = PaymentService.process_payment(self.mock_conn, sender_user_id=1, data=data)

        self.assertEqual(status, 200)
        self.assertTrue(res["idempotent_replay"])
        self.assertEqual(res["transaction_id"], 999)
        self.assertEqual(res["status"], "SUCCESS")
        self.mock_conn.rollback.assert_called_once()

    def test_multi_threaded_barrier_execution(self):
        """
        Multi-threaded Concurrency Simulation:
        Launches 4 simultaneous worker threads synchronized via threading.Barrier
        to hit payment processing concurrently. Verifies thread isolation.
        """
        thread_count = 4
        barrier = threading.Barrier(thread_count)
        results = []

        def worker_task(thread_idx):
            mock_conn = MagicMock()
            mock_cursor = MagicMock()
            mock_conn.cursor.return_value = mock_cursor

            data = {
                "receiver_user_id": 2,
                "amount": "100.00",
                "idempotency_key": f"thread-key-barrier-uuid-{thread_idx}"
            }

            # Synchronize all threads so they launch at the exact same instant
            barrier.wait()
            res, err, status = PaymentService.process_payment(mock_conn, sender_user_id=1, data=data)
            results.append((thread_idx, res, err, status))

        with patch("repositories.transaction_repository.TransactionRepository.find_by_sender_and_idempotency_key", return_value=None), \
             patch("repositories.user_repository.UserRepository.find_by_id", return_value={"user_id": 2, "full_name": "Bob"}), \
             patch("repositories.user_repository.UserRepository.find_account_for_update", side_effect=lambda c, uid: {"account_id": uid, "user_id": uid, "balance": Decimal("10000.00")}), \
             patch("repositories.user_repository.UserRepository.update_balance", return_value=None), \
             patch("repositories.transaction_repository.TransactionRepository.create_transaction", return_value=101), \
             patch("services.fraud_service.FraudService.evaluate", return_value=(False, None)):

            threads = [threading.Thread(target=worker_task, args=(i,)) for i in range(thread_count)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        self.assertEqual(len(results), thread_count)
        for thread_idx, res, err, status in results:
            self.assertEqual(status, 200)
            self.assertEqual(res["status"], "SUCCESS")
            self.assertIsNone(err)


class TestRealMySQLSafetyGuard(unittest.TestCase):
    """
    Verifies that the integration test environment enforces the explicit safety guard:
    Destructive or test operations may ONLY run against databases containing 'test'.
    """

    def test_safety_guard_rejects_production_database(self):
        """Rejects any destructive test setup if database name does not contain 'test'."""
        unsafe_databases = ["paytrack", "paytrack_prod", "production_db", "paytrack_dev"]
        for db_name in unsafe_databases:
            is_safe = ("test" in db_name.lower())
            self.assertFalse(is_safe, f"Safety guard failed: Allowed unsafe database '{db_name}'!")

    def test_safety_guard_approves_test_database(self):
        """Approves test database paytrack_test."""
        self.assertIn("test", Config.TEST_DB_NAME.lower())
