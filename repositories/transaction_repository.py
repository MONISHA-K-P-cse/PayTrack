"""
PayTrack Transaction & Fraud Alert Repository
Encapsulates parameterized SQL queries for the transactions and fraud_alerts tables.
"""

from datetime import datetime, timezone
from decimal import Decimal


class TransactionRepository:

    @staticmethod
    def create_transaction(
        cursor,
        sender_user_id: int,
        receiver_user_id: int,
        amount: Decimal,
        status: str,
        idempotency_key: str
    ) -> int:
        """
        Inserts a new transaction record (SUCCESS, FAILED, or FLAGGED).
        Returns the newly created transaction_id.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sql = """
            INSERT INTO transactions (
                sender_user_id, receiver_user_id, amount, status, idempotency_key, created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s);
        """
        cursor.execute(
            sql,
            (sender_user_id, receiver_user_id, str(amount), status, idempotency_key, now)
        )
        return cursor.lastrowid

    @staticmethod
    def create_fraud_alert(cursor, transaction_id: int, reason: str) -> int:
        """
        Inserts a fraud alert for a FLAGGED transaction.
        Returns the newly created fraud_alert_id.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sql = """
            INSERT INTO fraud_alerts (transaction_id, reason, created_at)
            VALUES (%s, %s, %s);
        """
        cursor.execute(sql, (transaction_id, reason, now))
        return cursor.lastrowid

    @staticmethod
    def find_by_sender_and_idempotency_key(
        cursor, sender_user_id: int, idempotency_key: str, for_update: bool = False
    ) -> dict | None:
        """
        Finds a transaction by sender and client-supplied idempotency key.
        Used to prevent duplicate processing on retries.
        Supports optional locking read (FOR UPDATE) for concurrency safety.
        """
        sql = f"""
            SELECT transaction_id, sender_user_id, receiver_user_id, amount, status, idempotency_key, created_at
            FROM transactions
            WHERE sender_user_id = %s AND idempotency_key = %s
            LIMIT 1{" FOR UPDATE" if for_update else ""};
        """
        cursor.execute(sql, (sender_user_id, idempotency_key))
        row = cursor.fetchone()
        if not row:
            return None

        if isinstance(row, dict):
            return row
        return {
            "transaction_id": row[0],
            "sender_user_id": row[1],
            "receiver_user_id": row[2],
            "amount": row[3],
            "status": row[4],
            "idempotency_key": row[5],
            "created_at": row[6]
        }

    @staticmethod
    def find_by_id(cursor, transaction_id: int) -> dict | None:
        """Finds a transaction by primary key transaction_id."""
        sql = """
            SELECT transaction_id, sender_user_id, receiver_user_id, amount, status, idempotency_key, created_at
            FROM transactions
            WHERE transaction_id = %s
            LIMIT 1;
        """
        cursor.execute(sql, (transaction_id,))
        row = cursor.fetchone()
        if not row:
            return None

        if isinstance(row, dict):
            return row
        return {
            "transaction_id": row[0],
            "sender_user_id": row[1],
            "receiver_user_id": row[2],
            "amount": row[3],
            "status": row[4],
            "idempotency_key": row[5],
            "created_at": row[6]
        }

    @staticmethod
    def count_recent_transfers_to_receiver(
        cursor, sender_user_id: int, receiver_user_id: int, since_timestamp: str
    ) -> int:
        """
        Counts previous transaction attempts from sender to a specific receiver
        within a rolling time window.
        Used for Fraud Rule 1 (Repeated Transactions to the Same Receiver).
        """
        sql = """
            SELECT COUNT(*)
            FROM transactions
            WHERE sender_user_id = %s
              AND receiver_user_id = %s
              AND created_at >= %s;
        """
        cursor.execute(sql, (sender_user_id, receiver_user_id, since_timestamp))
        row = cursor.fetchone()
        if not row:
            return 0
        if isinstance(row, dict):
            return list(row.values())[0]
        return row[0]

    @staticmethod
    def count_recent_transfers_by_sender(
        cursor, sender_user_id: int, since_timestamp: str
    ) -> int:
        """
        Counts all previous transaction attempts initiated by the sender
        within a rolling time window, regardless of receiver.
        Used for Fraud Rule 2 (Rapid Transaction Frequency).
        """
        sql = """
            SELECT COUNT(*)
            FROM transactions
            WHERE sender_user_id = %s
              AND created_at >= %s;
        """
        cursor.execute(sql, (sender_user_id, since_timestamp))
        row = cursor.fetchone()
        if not row:
            return 0
        if isinstance(row, dict):
            return list(row.values())[0]
        return row[0]
