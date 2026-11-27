"""
PayTrack Transaction & Dashboard Service
Enforces business rules for dashboard summaries, transaction histories,
visibility filtering, and authorized detail access.
"""

import math
from decimal import Decimal
from repositories.transaction_repository import TransactionRepository
from repositories.user_repository import UserRepository


class TransactionService:
    MAX_PAGE_LIMIT = 50
    DEFAULT_PAGE_LIMIT = 10

    @classmethod
    def get_dashboard_summary(cls, cursor, user_id: int) -> tuple[dict | None, str | None, int]:
        """
        Retrieves the dashboard summary for the authenticated user.
        Includes:
        - Current account balance (two-decimal string)
        - Total sent and total received (computed from SUCCESS transactions only)
        - Count of successful transactions involving the user
        - Latest 5 transactions adhering to visibility rules
        """
        account = UserRepository.find_account_by_user_id(cursor, user_id)
        if not account:
            return None, "Account not found for user.", 404

        balance_val = account["balance"]
        if not isinstance(balance_val, Decimal):
            balance_val = Decimal(str(balance_val))
        balance_str = f"{balance_val:.2f}"

        metrics = TransactionRepository.get_success_summary_metrics(cursor, user_id)
        latest_rows = TransactionRepository.find_latest_transactions_for_dashboard(cursor, user_id, limit=5)

        formatted_latest = []
        for r in latest_rows:
            is_sender = (r["sender_user_id"] == user_id)
            direction = "SENT" if is_sender else "RECEIVED"
            counterparty_name = r["receiver_name"] if is_sender else r["sender_name"]
            counterparty_email = r["receiver_email"] if is_sender else r["sender_email"]

            formatted_latest.append({
                "transaction_id": r["transaction_id"],
                "direction": direction,
                "counterparty_name": counterparty_name,
                "counterparty_email": counterparty_email,
                "amount": f"{Decimal(str(r['amount'])):.2f}",
                "status": r["status"],
                "created_at": str(r["created_at"])
            })

        summary_data = {
            "current_balance": balance_str,
            "total_sent": f"{metrics['total_sent']:.2f}",
            "total_received": f"{metrics['total_received']:.2f}",
            "successful_transaction_count": metrics["successful_transaction_count"],
            "latest_transactions": formatted_latest
        }

        return summary_data, None, 200

    @classmethod
    def _parse_pagination(cls, page_param, limit_param) -> tuple[int, int]:
        """Sanitizes page and limit parameters, capping limit at MAX_PAGE_LIMIT (50)."""
        try:
            page = int(page_param) if page_param is not None else 1
            if page < 1:
                page = 1
        except (ValueError, TypeError):
            page = 1

        try:
            limit = int(limit_param) if limit_param is not None else cls.DEFAULT_PAGE_LIMIT
            if limit < 1:
                limit = cls.DEFAULT_PAGE_LIMIT
            elif limit > cls.MAX_PAGE_LIMIT:
                limit = cls.MAX_PAGE_LIMIT
        except (ValueError, TypeError):
            limit = cls.DEFAULT_PAGE_LIMIT

        return page, limit

    @classmethod
    def get_sent_history(cls, cursor, user_id: int, page_param=None, limit_param=None) -> tuple[dict, None, int]:
        """
        Retrieves paginated transactions initiated by the user (all statuses).
        """
        page, limit = cls._parse_pagination(page_param, limit_param)
        offset = (page - 1) * limit

        total_count = TransactionRepository.count_sent_transactions(cursor, user_id)
        rows = TransactionRepository.find_sent_transactions(cursor, user_id, limit=limit, offset=offset)

        total_pages = math.ceil(total_count / limit) if total_count > 0 else 1

        formatted = []
        for r in rows:
            formatted.append({
                "transaction_id": r["transaction_id"],
                "direction": "SENT",
                "sender_user_id": r["sender_user_id"],
                "receiver_user_id": r["receiver_user_id"],
                "receiver_name": r["receiver_name"],
                "receiver_email": r["receiver_email"],
                "amount": f"{Decimal(str(r['amount'])):.2f}",
                "status": r["status"],
                "idempotency_key": r["idempotency_key"],
                "created_at": str(r["created_at"])
            })

        return {
            "transactions": formatted,
            "pagination": {
                "page": page,
                "limit": limit,
                "total_count": total_count,
                "total_pages": total_pages
            }
        }, None, 200

    @classmethod
    def get_received_history(cls, cursor, user_id: int, page_param=None, limit_param=None) -> tuple[dict, None, int]:
        """
        Retrieves paginated transactions received by the user.
        Visibility rule: Receivers ONLY see SUCCESS transactions.
        """
        page, limit = cls._parse_pagination(page_param, limit_param)
        offset = (page - 1) * limit

        total_count = TransactionRepository.count_received_transactions(cursor, user_id)
        rows = TransactionRepository.find_received_transactions(cursor, user_id, limit=limit, offset=offset)

        total_pages = math.ceil(total_count / limit) if total_count > 0 else 1

        formatted = []
        for r in rows:
            formatted.append({
                "transaction_id": r["transaction_id"],
                "direction": "RECEIVED",
                "sender_user_id": r["sender_user_id"],
                "receiver_user_id": r["receiver_user_id"],
                "sender_name": r["sender_name"],
                "sender_email": r["sender_email"],
                "amount": f"{Decimal(str(r['amount'])):.2f}",
                "status": r["status"],
                "idempotency_key": r["idempotency_key"],
                "created_at": str(r["created_at"])
            })

        return {
            "transactions": formatted,
            "pagination": {
                "page": page,
                "limit": limit,
                "total_count": total_count,
                "total_pages": total_pages
            }
        }, None, 200

    @classmethod
    def get_all_history(cls, cursor, user_id: int, page_param=None, limit_param=None) -> tuple[dict, None, int]:
        """
        Retrieves paginated combined transaction history for the user.
        Sender sees all attempts; receiver sees SUCCESS only.
        """
        page, limit = cls._parse_pagination(page_param, limit_param)
        offset = (page - 1) * limit

        total_count = TransactionRepository.count_all_user_transactions(cursor, user_id)
        rows = TransactionRepository.find_all_user_transactions(cursor, user_id, limit=limit, offset=offset)

        total_pages = math.ceil(total_count / limit) if total_count > 0 else 1

        formatted = []
        for r in rows:
            is_sender = (r["sender_user_id"] == user_id)
            direction = "SENT" if is_sender else "RECEIVED"
            formatted.append({
                "transaction_id": r["transaction_id"],
                "direction": direction,
                "sender_user_id": r["sender_user_id"],
                "receiver_user_id": r["receiver_user_id"],
                "sender_name": r["sender_name"],
                "sender_email": r["sender_email"],
                "receiver_name": r["receiver_name"],
                "receiver_email": r["receiver_email"],
                "amount": f"{Decimal(str(r['amount'])):.2f}",
                "status": r["status"],
                "idempotency_key": r["idempotency_key"],
                "created_at": str(r["created_at"])
            })

        return {
            "transactions": formatted,
            "pagination": {
                "page": page,
                "limit": limit,
                "total_count": total_count,
                "total_pages": total_pages
            }
        }, None, 200

    @classmethod
    def get_transaction_detail(cls, cursor, user_id: int, transaction_id: int) -> tuple[dict | None, str | None, int]:
        """
        Retrieves complete transaction detail for authorized parties.
        Authorization rules:
        - Sender: Authorized for all statuses (SUCCESS, FAILED, FLAGGED).
        - Receiver: Authorized ONLY if status == 'SUCCESS'.
        - Third party or unapproved receiver status: Returns 404 (prevents information disclosure).
        """
        tx = TransactionRepository.find_detail_by_id(cursor, transaction_id)
        if not tx:
            return None, "Transaction not found.", 404

        is_sender = (tx["sender_user_id"] == user_id)
        is_receiver = (tx["receiver_user_id"] == user_id)

        # Authorization check:
        # Sender can see all their attempts.
        # Receiver can ONLY see SUCCESS.
        if not is_sender:
            if not is_receiver or tx["status"] != "SUCCESS":
                # Treat unauthorized the same as missing to prevent ID enumeration
                return None, "Transaction not found.", 404

        direction = "SENT" if is_sender else "RECEIVED"
        fraud_reason = tx["fraud_reason"] if (is_sender and tx["status"] == "FLAGGED") else None

        detail = {
            "transaction_id": tx["transaction_id"],
            "direction": direction,
            "sender_user_id": tx["sender_user_id"],
            "sender_name": tx["sender_name"],
            "sender_email": tx["sender_email"],
            "receiver_user_id": tx["receiver_user_id"],
            "receiver_name": tx["receiver_name"],
            "receiver_email": tx["receiver_email"],
            "amount": f"{Decimal(str(tx['amount'])):.2f}",
            "status": tx["status"],
            "idempotency_key": tx["idempotency_key"],
            "created_at": str(tx["created_at"]),
            "fraud_reason": fraud_reason
        }

        return detail, None, 200
