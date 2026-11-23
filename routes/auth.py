"""
PayTrack Authentication Routes
HTTP endpoints for user registration and authentication handling.
"""

from flask import Blueprint, request, jsonify
from database.connection import get_db
from services.auth_service import AuthService

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register():
    """
    POST /api/auth/register
    Public endpoint to register a new user and create their demo account.
    """
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({
            "success": False,
            "error": "Invalid JSON in request body."
        }), 400

    conn = get_db()
    user, error, status_code = AuthService.register_user(conn, data)

    if error:
        return jsonify({
            "success": False,
            "error": error
        }), status_code

    return jsonify({
        "success": True,
        "message": "User registered successfully.",
        "user": user
    }), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    """
    POST /api/auth/login
    Public endpoint to verify credentials and issue a signed JWT access token.
    """
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({
            "success": False,
            "error": "Invalid JSON in request body."
        }), 400

    conn = get_db()
    result, error, status_code = AuthService.login_user(conn, data)

    if error:
        return jsonify({
            "success": False,
            "error": error
        }), status_code

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "access_token": result["access_token"],
        "token_type": result["token_type"],
        "expires_in": result["expires_in"],
        "user": result["user"]
    }), 200

