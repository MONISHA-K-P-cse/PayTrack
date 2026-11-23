"""
PayTrack User Profile & Account Routes
Protected endpoints requiring valid JWT Bearer authentication.
"""

from decimal import Decimal
from flask import Blueprint, request, jsonify, g
from database.connection import get_db
from repositories.user_repository import UserRepository
from utils.jwt_utils import require_jwt
from utils.validators import normalize_email

users_bp = Blueprint("users", __name__, url_prefix="/api/users")


@users_bp.route("/me", methods=["GET"])
@require_jwt
def get_current_user_profile():
    """
    GET /api/users/me (Protected)
    Retrieves the authenticated user's profile.
    Identity is derived strictly from g.current_user_id (from verified JWT).
    """
    conn = get_db()
    cursor = conn.cursor()
    try:
        user = UserRepository.find_by_id(cursor, g.current_user_id)
        if not user:
            return jsonify({
                "success": False,
                "error": "User profile not found."
            }), 404

        return jsonify({
            "success": True,
            "user": {
                "user_id": user["user_id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "created_at": str(user["created_at"])
            }
        }), 200
    finally:
        cursor.close()


@users_bp.route("/me/account", methods=["GET"])
@require_jwt
def get_current_user_account():
    """
    GET /api/users/me/account (Protected)
    Retrieves the authenticated user's account and balance.
    Money is always serialized as a two-decimal string (e.g. "10000.00").
    """
    conn = get_db()
    cursor = conn.cursor()
    try:
        account = UserRepository.find_account_by_user_id(cursor, g.current_user_id)
        if not account:
            return jsonify({
                "success": False,
                "error": "Account not found for user."
            }), 404

        balance_val = account["balance"]
        if not isinstance(balance_val, Decimal):
            balance_val = Decimal(str(balance_val))
        balance_str = f"{balance_val:.2f}"

        return jsonify({
            "success": True,
            "account": {
                "account_id": account["account_id"],
                "user_id": account["user_id"],
                "balance": balance_str,
                "created_at": str(account["created_at"])
            }
        }), 200
    finally:
        cursor.close()


@users_bp.route("/lookup", methods=["GET"])
@require_jwt
def lookup_receiver():
    """
    GET /api/users/lookup?email=... (Protected)
    Exact normalized email lookup for resolving a payment receiver.
    Returns only public info (user_id, full_name, email).
    Never exposes balances or password hashes.
    """
    email_query = request.args.get("email")
    if not email_query or not email_query.strip():
        return jsonify({
            "success": False,
            "error": "Email parameter is required."
        }), 400

    clean_email = normalize_email(email_query)
    conn = get_db()
    cursor = conn.cursor()
    try:
        user = UserRepository.find_by_email(cursor, clean_email)
        if not user:
            return jsonify({
                "success": False,
                "error": "User not found with the specified email."
            }), 404

        return jsonify({
            "success": True,
            "user": {
                "user_id": user["user_id"],
                "full_name": user["full_name"],
                "email": user["email"]
            }
        }), 200
    finally:
        cursor.close()
