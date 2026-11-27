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

    @staticmethod
    def get_success_summary_metrics(cursor, user_id: int) -> dict:
        """
        Retrieves total successful sent/received amounts and counts for a user.
        Excludes FAILED and FLAGGED transactions from all monetary totals.
        Uses indexed sender and receiver history queries.
        """
        # 1. Total Sent (SUCCESS only)
        sql_sent = """
            SELECT COALESCE(SUM(amount), 0.00) AS total_sent, COUNT(*) AS count_sent
            FROM transactions
            WHERE sender_user_id = %s AND status = 'SUCCESS';
        """
        cursor.execute(sql_sent, (user_id,))
        row_sent = cursor.fetchone()
        if isinstance(row_sent, dict):
            total_sent = row_sent["total_sent"]
            count_sent = row_sent["count_sent"]
        else:
            total_sent = row_sent[0] if row_sent else 0
            count_sent = row_sent[1] if row_sent else 0

        # 2. Total Received (SUCCESS only)
        sql_recv = """
            SELECT COALESCE(SUM(amount), 0.00) AS total_received, COUNT(*) AS count_recv
            FROM transactions
            WHERE receiver_user_id = %s AND status = 'SUCCESS';
        """
        cursor.execute(sql_recv, (user_id,))
        row_recv = cursor.fetchone()
        if isinstance(row_recv, dict):
            total_received = row_recv["total_received"]
            count_recv = row_recv["count_recv"]
        else:
            total_received = row_recv[0] if row_recv else 0
            count_recv = row_recv[1] if row_recv else 0

        return {
            "total_sent": Decimal(str(total_sent)),
            "total_received": Decimal(str(total_received)),
            "successful_transaction_count": int(count_sent) + int(count_recv)
        }

    @staticmethod
    def find_latest_transactions_for_dashboard(cursor, user_id: int, limit: int = 5) -> list:
        """
        Retrieves latest transactions involving the user for dashboard display.
        Enforces visibility rules:
        - Sender sees all attempts (SUCCESS, FAILED, FLAGGED).
        - Receiver sees SUCCESS only.
        Stable order: created_at DESC, transaction_id DESC.
        """
        sql = """
            SELECT 
                t.transaction_id,
                t.sender_user_id,
                t.receiver_user_id,
                t.amount,
                t.status,
                t.idempotency_key,
                t.created_at,
                u_s.full_name AS sender_name,
                u_s.email AS sender_email,
                u_r.full_name AS receiver_name,
                u_r.email AS receiver_email
            FROM transactions t
            JOIN users u_s ON t.sender_user_id = u_s.user_id
            JOIN users u_r ON t.receiver_user_id = u_r.user_id
            WHERE (t.sender_user_id = %s)
               OR (t.receiver_user_id = %s AND t.status = 'SUCCESS')
            ORDER BY t.created_at DESC, t.transaction_id DESC
            LIMIT %s;
        """
        cursor.execute(sql, (user_id, user_id, limit))
        rows = cursor.fetchall() or []
        results = []
        for r in rows:
            if isinstance(r, dict):
                results.append(r)
            else:
                results.append({
                    "transaction_id": r[0],
                    "sender_user_id": r[1],
                    "receiver_user_id": r[2],
                    "amount": r[3],
                    "status": r[4],
                    "idempotency_key": r[5],
                    "created_at": r[6],
                    "sender_name": r[7],
                    "sender_email": r[8],
                    "receiver_name": r[9],
                    "receiver_email": r[10]
                })
        return results

    @staticmethod
    def find_sent_transactions(cursor, sender_user_id: int, limit: int = 10, offset: int = 0) -> list:
        """
        Retrieves paginated transactions initiated by sender (all statuses).
        Joined with receiver details.
        """
        sql = """
            SELECT 
                t.transaction_id,
                t.sender_user_id,
                t.receiver_user_id,
                t.amount,
                t.status,
                t.idempotency_key,
                t.created_at,
                u_r.full_name AS receiver_name,
                u_r.email AS receiver_email
            FROM transactions t
            JOIN users u_r ON t.receiver_user_id = u_r.user_id
            WHERE t.sender_user_id = %s
            ORDER BY t.created_at DESC, t.transaction_id DESC
            LIMIT %s OFFSET %s;
        """
        cursor.execute(sql, (sender_user_id, limit, offset))
        rows = cursor.fetchall() or []
        results = []
        for r in rows:
            if isinstance(r, dict):
                results.append(r)
            else:
                results.append({
                    "transaction_id": r[0],
                    "sender_user_id": r[1],
                    "receiver_user_id": r[2],
                    "amount": r[3],
                    "status": r[4],
                    "idempotency_key": r[5],
                    "created_at": r[6],
                    "receiver_name": r[7],
                    "receiver_email": r[8]
                })
        return results

    @staticmethod
    def count_sent_transactions(cursor, sender_user_id: int) -> int:
        """Counts total transactions initiated by sender (all statuses)."""
        sql = "SELECT COUNT(*) FROM transactions WHERE sender_user_id = %s;"
        cursor.execute(sql, (sender_user_id,))
        row = cursor.fetchone()
        if not row:
            return 0
        if isinstance(row, dict):
            return list(row.values())[0]
        return row[0]

    @staticmethod
    def find_received_transactions(cursor, receiver_user_id: int, limit: int = 10, offset: int = 0) -> list:
        """
        Retrieves paginated transactions received by user (SUCCESS only).
        Joined with sender details.
        """
        sql = """
            SELECT 
                t.transaction_id,
                t.sender_user_id,
                t.receiver_user_id,
                t.amount,
                t.status,
                t.idempotency_key,
                t.created_at,
                u_s.full_name AS sender_name,
                u_s.email AS sender_email
            FROM transactions t
            JOIN users u_s ON t.sender_user_id = u_s.user_id
            WHERE t.receiver_user_id = %s AND t.status = 'SUCCESS'
            ORDER BY t.created_at DESC, t.transaction_id DESC
            LIMIT %s OFFSET %s;
        """
        cursor.execute(sql, (receiver_user_id, limit, offset))
        rows = cursor.fetchall() or []
        results = []
        for r in rows:
            if isinstance(r, dict):
                results.append(r)
            else:
                results.append({
                    "transaction_id": r[0],
                    "sender_user_id": r[1],
                    "receiver_user_id": r[2],
                    "amount": r[3],
                    "status": r[4],
                    "idempotency_key": r[5],
                    "created_at": r[6],
                    "sender_name": r[7],
                    "sender_email": r[8]
                })
        return results

    @staticmethod
    def count_received_transactions(cursor, receiver_user_id: int) -> int:
        """Counts total transactions received by user (SUCCESS only)."""
        sql = "SELECT COUNT(*) FROM transactions WHERE receiver_user_id = %s AND status = 'SUCCESS';"
        cursor.execute(sql, (receiver_user_id,))
        row = cursor.fetchone()
        if not row:
            return 0
        if isinstance(row, dict):
            return list(row.values())[0]
        return row[0]

    @staticmethod
    def find_all_user_transactions(cursor, user_id: int, limit: int = 10, offset: int = 0) -> list:
        """
        Retrieves paginated combined history (sent attempts + received SUCCESS).
        """
        sql = """
            SELECT 
                t.transaction_id,
                t.sender_user_id,
                t.receiver_user_id,
                t.amount,
                t.status,
                t.idempotency_key,
                t.created_at,
                u_s.full_name AS sender_name,
                u_s.email AS sender_email,
                u_r.full_name AS receiver_name,
                u_r.email AS receiver_email
            FROM transactions t
            JOIN users u_s ON t.sender_user_id = u_s.user_id
            JOIN users u_r ON t.receiver_user_id = u_r.user_id
            WHERE (t.sender_user_id = %s)
               OR (t.receiver_user_id = %s AND t.status = 'SUCCESS')
            ORDER BY t.created_at DESC, t.transaction_id DESC
            LIMIT %s OFFSET %s;
        """
        cursor.execute(sql, (user_id, user_id, limit, offset))
        rows = cursor.fetchall() or []
        results = []
        for r in rows:
            if isinstance(r, dict):
                results.append(r)
            else:
                results.append({
                    "transaction_id": r[0],
                    "sender_user_id": r[1],
                    "receiver_user_id": r[2],
                    "amount": r[3],
                    "status": r[4],
                    "idempotency_key": r[5],
                    "created_at": r[6],
                    "sender_name": r[7],
                    "sender_email": r[8],
                    "receiver_name": r[9],
                    "receiver_email": r[10]
                })
        return results

    @staticmethod
    def count_all_user_transactions(cursor, user_id: int) -> int:
        """Counts total combined transactions (sent attempts + received SUCCESS)."""
        sql = """
            SELECT COUNT(*) FROM transactions 
            WHERE (sender_user_id = %s)
               OR (receiver_user_id = %s AND status = 'SUCCESS');
        """
        cursor.execute(sql, (user_id, user_id))
        row = cursor.fetchone()
        if not row:
            return 0
        if isinstance(row, dict):
            return list(row.values())[0]
        return row[0]

    @staticmethod
    def find_detail_by_id(cursor, transaction_id: int) -> dict | None:
        """
        Retrieves complete transaction detail joined with sender, receiver,
        and optional fraud alert reason.
        """
        sql = """
            SELECT 
                t.transaction_id,
                t.sender_user_id,
                t.receiver_user_id,
                t.amount,
                t.status,
                t.idempotency_key,
                t.created_at,
                u_s.full_name AS sender_name,
                u_s.email AS sender_email,
                u_r.full_name AS receiver_name,
                u_r.email AS receiver_email,
                fa.reason AS fraud_reason
            FROM transactions t
            JOIN users u_s ON t.sender_user_id = u_s.user_id
            JOIN users u_r ON t.receiver_user_id = u_r.user_id
            LEFT JOIN fraud_alerts fa ON t.transaction_id = fa.transaction_id
            WHERE t.transaction_id = %s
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
            "created_at": row[6],
            "sender_name": row[7],
            "sender_email": row[8],
            "receiver_name": row[9],
            "receiver_email": row[10],
            "fraud_reason": row[11]
        }
