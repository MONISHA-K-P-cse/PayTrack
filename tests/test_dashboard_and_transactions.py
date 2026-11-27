"""
PayTrack Day 7 Tests: Dashboard, History, Pagination, and Detail Access
Verifies:
- Dashboard summary calculation from SUCCESS transactions only.
- Formatting money as two-decimal string across all endpoints.
- Latest 5 transactions visibility rules.
- Sent transactions history (includes SUCCESS, FAILED, FLAGGED) with pagination (capped at 50).
- Received transactions history (SUCCESS only).
- Transaction detail authorization (sender sees all, receiver sees SUCCESS only, third-party gets 404).
- 404 returned for missing or unauthorized transactions to prevent information disclosure.
"""

import unittest
from unittest.mock import MagicMock, patch
from decimal import Decimal
from datetime import datetime
from app import create_app
from utils.jwt_utils import generate_access_token


class TestDashboardAndTransactions(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        # Generate tokens for Alice (user 1), Bob (user 2), and Charlie (user 3)
        self.alice_token = generate_access_token(user_id=1, email="alice@example.com")
        self.bob_token = generate_access_token(user_id=2, email="bob@example.com")
        self.charlie_token = generate_access_token(user_id=3, email="charlie@example.com")

        self.alice_headers = {"Authorization": f"Bearer {self.alice_token}"}
        self.bob_headers = {"Authorization": f"Bearer {self.bob_token}"}
        self.charlie_headers = {"Authorization": f"Bearer {self.charlie_token}"}

    # =========================================================================
    # 1. Dashboard Summary Tests
    # =========================================================================

    @patch("routes.transactions.get_db")
    @patch("repositories.user_repository.UserRepository.find_account_by_user_id")
    @patch("repositories.transaction_repository.TransactionRepository.get_success_summary_metrics")
    @patch("repositories.transaction_repository.TransactionRepository.find_latest_transactions_for_dashboard")
    def test_dashboard_summary_success(
        self, mock_latest, mock_metrics, mock_account, mock_get_db
    ):
        """Dashboard summary returns balance, successful totals, and latest transactions."""
        mock_get_db.return_value = MagicMock()
        mock_account.return_value = {
            "account_id": 1,
            "user_id": 1,
            "balance": Decimal("9500.00"),
            "created_at": datetime(2026, 11, 20, 10, 0, 0)
        }
        mock_metrics.return_value = {
            "total_sent": Decimal("500.00"),
            "total_received": Decimal("200.00"),
            "successful_transaction_count": 3
        }
        mock_latest.return_value = [
            {
                "transaction_id": 101,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("500.00"),
                "status": "SUCCESS",
                "idempotency_key": "key-1",
                "created_at": datetime(2026, 11, 27, 10, 0, 0),
                "sender_name": "Alice Sharma",
                "sender_email": "alice@example.com",
                "receiver_name": "Bob Kumar",
                "receiver_email": "bob@example.com"
            },
            {
                "transaction_id": 102,
                "sender_user_id": 2,
                "receiver_user_id": 1,
                "amount": Decimal("200.00"),
                "status": "SUCCESS",
                "idempotency_key": "key-2",
                "created_at": datetime(2026, 11, 27, 9, 30, 0),
                "sender_name": "Bob Kumar",
                "sender_email": "bob@example.com",
                "receiver_name": "Alice Sharma",
                "receiver_email": "alice@example.com"
            }
        ]

        response = self.client.get("/api/transactions/summary", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        summary = data["summary"]
        self.assertEqual(summary["current_balance"], "9500.00")
        self.assertEqual(summary["total_sent"], "500.00")
        self.assertEqual(summary["total_received"], "200.00")
        self.assertEqual(summary["successful_transaction_count"], 3)
        self.assertEqual(len(summary["latest_transactions"]), 2)

        # Check latest transactions direction and counterparty mapping
        tx1 = summary["latest_transactions"][0]
        self.assertEqual(tx1["direction"], "SENT")
        self.assertEqual(tx1["counterparty_name"], "Bob Kumar")
        self.assertEqual(tx1["amount"], "500.00")

        tx2 = summary["latest_transactions"][1]
        self.assertEqual(tx2["direction"], "RECEIVED")
        self.assertEqual(tx2["counterparty_name"], "Bob Kumar")
        self.assertEqual(tx2["amount"], "200.00")

    def test_dashboard_summary_requires_auth(self):
        """Dashboard summary rejects requests without a valid Bearer token."""
        response = self.client.get("/api/transactions/summary")
        self.assertEqual(response.status_code, 401)

    @patch("routes.transactions.get_db")
    @patch("repositories.user_repository.UserRepository.find_account_by_user_id")
    def test_dashboard_summary_missing_account_returns_404(
        self, mock_account, mock_get_db
    ):
        """Returns 404 if the user's account record is missing."""
        mock_get_db.return_value = MagicMock()
        mock_account.return_value = None

        response = self.client.get("/api/transactions/summary", headers=self.alice_headers)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.get_json()["success"])

    # =========================================================================
    # 2. Sent Transactions History Tests
    # =========================================================================

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.count_sent_transactions")
    @patch("repositories.transaction_repository.TransactionRepository.find_sent_transactions")
    def test_sent_transactions_returns_all_statuses_and_pagination(
        self, mock_find, mock_count, mock_get_db
    ):
        """Sent transactions endpoint returns all statuses (SUCCESS, FAILED, FLAGGED) with pagination."""
        mock_get_db.return_value = MagicMock()
        mock_count.return_value = 3
        mock_find.return_value = [
            {
                "transaction_id": 103,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("15000.00"),
                "status": "FLAGGED",
                "idempotency_key": "k-flagged",
                "created_at": datetime(2026, 11, 27, 11, 0, 0),
                "receiver_name": "Bob Kumar",
                "receiver_email": "bob@example.com"
            },
            {
                "transaction_id": 102,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("99999.00"),
                "status": "FAILED",
                "idempotency_key": "k-failed",
                "created_at": datetime(2026, 11, 27, 10, 30, 0),
                "receiver_name": "Bob Kumar",
                "receiver_email": "bob@example.com"
            },
            {
                "transaction_id": 101,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("500.00"),
                "status": "SUCCESS",
                "idempotency_key": "k-success",
                "created_at": datetime(2026, 11, 27, 10, 0, 0),
                "receiver_name": "Bob Kumar",
                "receiver_email": "bob@example.com"
            }
        ]

        response = self.client.get("/api/transactions/sent?page=1&limit=10", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["transactions"]), 3)
        self.assertEqual(data["pagination"]["total_count"], 3)
        self.assertEqual(data["pagination"]["page"], 1)

        statuses = [t["status"] for t in data["transactions"]]
        self.assertIn("FLAGGED", statuses)
        self.assertIn("FAILED", statuses)
        self.assertIn("SUCCESS", statuses)

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.count_sent_transactions")
    @patch("repositories.transaction_repository.TransactionRepository.find_sent_transactions")
    def test_sent_transactions_pagination_capping(
        self, mock_find, mock_count, mock_get_db
    ):
        """Limit is capped at 50 per PRD specification."""
        mock_get_db.return_value = MagicMock()
        mock_count.return_value = 0
        mock_find.return_value = []

        response = self.client.get("/api/transactions/sent?limit=150", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertEqual(data["pagination"]["limit"], 50)
        # Verify repository was called with limit=50
        mock_find.assert_called_once_with(mock_get_db.return_value.cursor.return_value, 1, limit=50, offset=0)

    # =========================================================================
    # 3. Received Transactions History Tests
    # =========================================================================

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.count_received_transactions")
    @patch("repositories.transaction_repository.TransactionRepository.find_received_transactions")
    def test_received_transactions_returns_success_only(
        self, mock_find, mock_count, mock_get_db
    ):
        """Received transactions endpoint strictly contains SUCCESS transactions only."""
        mock_get_db.return_value = MagicMock()
        mock_count.return_value = 1
        mock_find.return_value = [
            {
                "transaction_id": 105,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("400.00"),
                "status": "SUCCESS",
                "idempotency_key": "k-recv-success",
                "created_at": datetime(2026, 11, 27, 12, 0, 0),
                "sender_name": "Alice Sharma",
                "sender_email": "alice@example.com"
            }
        ]

        response = self.client.get("/api/transactions/received", headers=self.bob_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["transactions"]), 1)
        self.assertEqual(data["transactions"][0]["status"], "SUCCESS")
        self.assertEqual(data["transactions"][0]["direction"], "RECEIVED")
        self.assertEqual(data["transactions"][0]["sender_name"], "Alice Sharma")

    # =========================================================================
    # 4. Combined Transactions History Tests
    # =========================================================================

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.count_all_user_transactions")
    @patch("repositories.transaction_repository.TransactionRepository.find_all_user_transactions")
    def test_combined_transactions_endpoint(
        self, mock_find, mock_count, mock_get_db
    ):
        """GET /api/transactions returns combined history with sender and receiver mappings."""
        mock_get_db.return_value = MagicMock()
        mock_count.return_value = 2
        mock_find.return_value = [
            {
                "transaction_id": 101,
                "sender_user_id": 1,
                "receiver_user_id": 2,
                "amount": Decimal("500.00"),
                "status": "SUCCESS",
                "idempotency_key": "k-1",
                "created_at": datetime(2026, 11, 27, 10, 0, 0),
                "sender_name": "Alice Sharma",
                "sender_email": "alice@example.com",
                "receiver_name": "Bob Kumar",
                "receiver_email": "bob@example.com"
            },
            {
                "transaction_id": 102,
                "sender_user_id": 2,
                "receiver_user_id": 1,
                "amount": Decimal("200.00"),
                "status": "SUCCESS",
                "idempotency_key": "k-2",
                "created_at": datetime(2026, 11, 27, 9, 30, 0),
                "sender_name": "Bob Kumar",
                "sender_email": "bob@example.com",
                "receiver_name": "Alice Sharma",
                "receiver_email": "alice@example.com"
            }
        ]

        response = self.client.get("/api/transactions", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["transactions"]), 2)
        self.assertEqual(data["transactions"][0]["direction"], "SENT")
        self.assertEqual(data["transactions"][1]["direction"], "RECEIVED")

    # =========================================================================
    # 5. Transaction Detail & Authorization Tests
    # =========================================================================

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_sender_can_view_own_success_detail(self, mock_find, mock_get_db):
        """Sender can view their own SUCCESS transaction details."""
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 201,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("250.00"),
            "status": "SUCCESS",
            "idempotency_key": "key-201",
            "created_at": datetime(2026, 11, 27, 11, 0, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": None
        }

        response = self.client.get("/api/transactions/201", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["transaction"]["transaction_id"], 201)
        self.assertEqual(data["transaction"]["direction"], "SENT")
        self.assertEqual(data["transaction"]["amount"], "250.00")

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_sender_can_view_own_flagged_detail_with_fraud_reason(self, mock_find, mock_get_db):
        """Sender can view their own FLAGGED transaction details including fraud_reason."""
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 202,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("15000.00"),
            "status": "FLAGGED",
            "idempotency_key": "key-flagged",
            "created_at": datetime(2026, 11, 27, 11, 5, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": "High-value transfer exceeding ₹10,000 threshold."
        }

        response = self.client.get("/api/transactions/202", headers=self.alice_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["transaction"]["status"], "FLAGGED")
        self.assertIn("High-value transfer", data["transaction"]["fraud_reason"])

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_receiver_can_view_incoming_success_detail(self, mock_find, mock_get_db):
        """Receiver can view incoming SUCCESS transaction."""
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 201,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("250.00"),
            "status": "SUCCESS",
            "idempotency_key": "key-201",
            "created_at": datetime(2026, 11, 27, 11, 0, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": None
        }

        response = self.client.get("/api/transactions/201", headers=self.bob_headers)
        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["transaction"]["direction"], "RECEIVED")

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_receiver_cannot_view_incoming_failed_detail_returns_404(self, mock_find, mock_get_db):
        """
        Receiver attempting to view incoming FAILED transaction returns 404
        to prevent information disclosure.
        """
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 203,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("50000.00"),
            "status": "FAILED",
            "idempotency_key": "key-failed",
            "created_at": datetime(2026, 11, 27, 11, 10, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": None
        }

        # Bob (user 2) tries to inspect Alice's failed attempt to pay him
        response = self.client.get("/api/transactions/203", headers=self.bob_headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Transaction not found.")

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_receiver_cannot_view_incoming_flagged_detail_returns_404(self, mock_find, mock_get_db):
        """
        Receiver attempting to view incoming FLAGGED transaction returns 404
        to prevent information disclosure.
        """
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 204,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("15000.00"),
            "status": "FLAGGED",
            "idempotency_key": "key-flagged-2",
            "created_at": datetime(2026, 11, 27, 11, 15, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": "High-value transfer exceeding ₹10,000 threshold."
        }

        response = self.client.get("/api/transactions/204", headers=self.bob_headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Transaction not found.")

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_unrelated_third_party_returns_404(self, mock_find, mock_get_db):
        """
        Charlie (user 3) attempting to view a transaction between Alice and Bob returns 404.
        Returns 404 instead of 403 to prevent resource enumeration.
        """
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = {
            "transaction_id": 201,
            "sender_user_id": 1,
            "receiver_user_id": 2,
            "amount": Decimal("250.00"),
            "status": "SUCCESS",
            "idempotency_key": "key-201",
            "created_at": datetime(2026, 11, 27, 11, 0, 0),
            "sender_name": "Alice Sharma",
            "sender_email": "alice@example.com",
            "receiver_name": "Bob Kumar",
            "receiver_email": "bob@example.com",
            "fraud_reason": None
        }

        response = self.client.get("/api/transactions/201", headers=self.charlie_headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Transaction not found.")

    @patch("routes.transactions.get_db")
    @patch("repositories.transaction_repository.TransactionRepository.find_detail_by_id")
    def test_nonexistent_transaction_returns_404(self, mock_find, mock_get_db):
        """Nonexistent transaction returns 404."""
        mock_get_db.return_value = MagicMock()
        mock_find.return_value = None

        response = self.client.get("/api/transactions/99999", headers=self.alice_headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Transaction not found.")
