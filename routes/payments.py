"""
PayTrack Payment Routes
HTTP endpoint for simulated peer-to-peer payment processing.
"""

from flask import Blueprint, request, jsonify, g
from database.connection import get_db
from services.payment_service import PaymentService
from utils.jwt_utils import require_jwt

payments_bp = Blueprint("payments", __name__, url_prefix="/api/payments")


@payments_bp.route("", methods=["POST"])
@require_jwt
def process_payment():
    """
    POST /api/payments (Protected)
    Initiates and processes a simulated payment between registered users.
    Sender identity is derived strictly from verified JWT (g.current_user_id).
    """
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({
            "success": False,
            "error": "Invalid JSON in request body."
        }), 400

    conn = get_db()
    sender_user_id = g.current_user_id

    result, error, status_code = PaymentService.process_payment(conn, sender_user_id, data)

    if error:
        return jsonify({
            "success": False,
            "error": error
        }), status_code

    return jsonify(result), status_code
