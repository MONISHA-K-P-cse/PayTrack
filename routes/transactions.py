"""
PayTrack Transaction & Dashboard Routes
Exposes protected endpoints for:
- Dashboard summary & metrics: GET /api/transactions/summary
- Sent transaction history: GET /api/transactions/sent
- Received transaction history: GET /api/transactions/received
- Combined transaction history: GET /api/transactions
- Authorized transaction detail: GET /api/transactions/<transaction_id>
"""

from flask import Blueprint, request, jsonify, g
from database.connection import get_db
from services.transaction_service import TransactionService
from utils.jwt_utils import require_jwt

transactions_bp = Blueprint("transactions", __name__, url_prefix="/api/transactions")


@transactions_bp.route("/summary", methods=["GET"])
@require_jwt
def get_dashboard_summary():
    """
    GET /api/transactions/summary (Protected)
    Retrieves current balance, successful sent/received totals,
    successful transaction count, and the latest 5 transactions.
    """
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        data, error, status_code = TransactionService.get_dashboard_summary(cursor, g.current_user_id)
        if error:
            return jsonify({
                "success": False,
                "error": error
            }), status_code

        return jsonify({
            "success": True,
            "summary": data
        }), status_code
    finally:
        cursor.close()


@transactions_bp.route("/sent", methods=["GET"])
@require_jwt
def get_sent_transactions():
    """
    GET /api/transactions/sent?page=1&limit=10 (Protected)
    Retrieves paginated transactions initiated by the authenticated user.
    Includes all statuses: SUCCESS, FAILED, FLAGGED.
    """
    page = request.args.get("page")
    limit = request.args.get("limit") or request.args.get("per_page")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        data, error, status_code = TransactionService.get_sent_history(
            cursor, g.current_user_id, page_param=page, limit_param=limit
        )
        if error:
            return jsonify({
                "success": False,
                "error": error
            }), status_code

        return jsonify({
            "success": True,
            **data
        }), status_code
    finally:
        cursor.close()


@transactions_bp.route("/received", methods=["GET"])
@require_jwt
def get_received_transactions():
    """
    GET /api/transactions/received?page=1&limit=10 (Protected)
    Retrieves paginated transactions received by the authenticated user.
    Visibility rule: SUCCESS only.
    """
    page = request.args.get("page")
    limit = request.args.get("limit") or request.args.get("per_page")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        data, error, status_code = TransactionService.get_received_history(
            cursor, g.current_user_id, page_param=page, limit_param=limit
        )
        if error:
            return jsonify({
                "success": False,
                "error": error
            }), status_code

        return jsonify({
            "success": True,
            **data
        }), status_code
    finally:
        cursor.close()


@transactions_bp.route("", methods=["GET"])
@require_jwt
def get_all_transactions():
    """
    GET /api/transactions?type=sent|received|all&page=1&limit=10 (Protected)
    Retrieves paginated transaction history. Supports filtering by type.
    """
    tx_type = (request.args.get("type") or "all").lower()
    page = request.args.get("page")
    limit = request.args.get("limit") or request.args.get("per_page")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        if tx_type == "sent":
            data, error, status_code = TransactionService.get_sent_history(
                cursor, g.current_user_id, page_param=page, limit_param=limit
            )
        elif tx_type == "received":
            data, error, status_code = TransactionService.get_received_history(
                cursor, g.current_user_id, page_param=page, limit_param=limit
            )
        else:
            data, error, status_code = TransactionService.get_all_history(
                cursor, g.current_user_id, page_param=page, limit_param=limit
            )

        if error:
            return jsonify({
                "success": False,
                "error": error
            }), status_code

        return jsonify({
            "success": True,
            **data
        }), status_code
    finally:
        cursor.close()


@transactions_bp.route("/<int:transaction_id>", methods=["GET"])
@require_jwt
def get_transaction_detail(transaction_id: int):
    """
    GET /api/transactions/<transaction_id> (Protected)
    Retrieves transaction detail for authorized parties.
    Returns 404 if missing or unauthorized to prevent ID enumeration.
    """
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        detail, error, status_code = TransactionService.get_transaction_detail(
            cursor, g.current_user_id, transaction_id
        )
        if error:
            return jsonify({
                "success": False,
                "error": error
            }), status_code

        return jsonify({
            "success": True,
            "transaction": detail
        }), status_code
    finally:
        cursor.close()
