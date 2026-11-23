"""
PayTrack User & Account Repository
Encapsulates parameterized SQL queries for the users and accounts tables.
Does not manage transactions or commit/rollback directly; that is owned by the Service layer.
"""

from datetime import datetime, timezone
from decimal import Decimal


class UserRepository:

    @staticmethod
    def find_by_email(cursor, email: str) -> dict | None:
        """Finds a user by exact normalized email."""
        sql = """
            SELECT user_id, full_name, email, password_hash, created_at
            FROM users
            WHERE email = %s
            LIMIT 1;
        """
        cursor.execute(sql, (email,))
        row = cursor.fetchone()
        if not row:
            return None

        # Handle both dictionary and tuple cursors safely
        if isinstance(row, dict):
            return row
        return {
            "user_id": row[0],
            "full_name": row[1],
            "email": row[2],
            "password_hash": row[3],
            "created_at": row[4],
        }

    @staticmethod
    def find_by_id(cursor, user_id: int) -> dict | None:
        """Finds a user by primary key user_id."""
        sql = """
            SELECT user_id, full_name, email, password_hash, created_at
            FROM users
            WHERE user_id = %s
            LIMIT 1;
        """
        cursor.execute(sql, (user_id,))
        row = cursor.fetchone()
        if not row:
            return None

        if isinstance(row, dict):
            return row
        return {
            "user_id": row[0],
            "full_name": row[1],
            "email": row[2],
            "password_hash": row[3],
            "created_at": row[4],
        }

    @staticmethod
    def create_user(cursor, full_name: str, email: str, password_hash: str) -> int:
        """
        Inserts a new user record using UTC timestamp.
        Returns the newly generated user_id.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sql = """
            INSERT INTO users (full_name, email, password_hash, created_at)
            VALUES (%s, %s, %s, %s);
        """
        cursor.execute(sql, (full_name, email, password_hash, now))
        return cursor.lastrowid

    @staticmethod
    def create_account(cursor, user_id: int, initial_balance: Decimal) -> int:
        """
        Inserts the demo account associated with the user.
        Enforces 1-to-1 relationship and records UTC creation timestamp.
        Returns the newly generated account_id.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sql = """
            INSERT INTO accounts (user_id, balance, created_at)
            VALUES (%s, %s, %s);
        """
        cursor.execute(sql, (user_id, str(initial_balance), now))
        return cursor.lastrowid

    @staticmethod
    def find_account_by_user_id(cursor, user_id: int) -> dict | None:
        """Retrieves account record for a given user_id."""
        sql = """
            SELECT account_id, user_id, balance, created_at
            FROM accounts
            WHERE user_id = %s
            LIMIT 1;
        """
        cursor.execute(sql, (user_id,))
        row = cursor.fetchone()
        if not row:
            return None

        if isinstance(row, dict):
            return row
        return {
            "account_id": row[0],
            "user_id": row[1],
            "balance": row[2],
            "created_at": row[3],
        }

    @staticmethod
    def find_account_for_update(cursor, user_id: int) -> dict | None:
        """
        Retrieves account record with an exclusive row-level lock (FOR UPDATE).
        Essential for preventing concurrent overspending.
        """
        sql = """
            SELECT account_id, user_id, balance, created_at
            FROM accounts
            WHERE user_id = %s
            FOR UPDATE;
        """
        cursor.execute(sql, (user_id,))
        row = cursor.fetchone()
        if not row:
            return None

        if isinstance(row, dict):
            return row
        return {
            "account_id": row[0],
            "user_id": row[1],
            "balance": row[2],
            "created_at": row[3],
        }

    @staticmethod
    def update_balance(cursor, user_id: int, new_balance: Decimal) -> None:
        """Updates the balance for a given user_id."""
        sql = """
            UPDATE accounts
            SET balance = %s
            WHERE user_id = %s;
        """
        cursor.execute(sql, (str(new_balance), user_id))

