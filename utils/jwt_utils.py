"""
PayTrack JWT Utilities
Handles token generation, signature verification, expiration checks,
and route protection decorators using PyJWT with HS256.
"""

from datetime import datetime, timezone, timedelta
from functools import wraps
import jwt
from flask import request, jsonify, g
from config import Config


def generate_access_token(user_id: int, email: str) -> str:
    """
    Generates a cryptographically signed JWT access token.
    Claims:
      - sub: user_id (standard subject claim)
      - user_id: user_id
      - email: normalized email
      - iat: issued-at timestamp (UTC)
      - exp: expiration timestamp (UTC)
    """
    now = datetime.now(timezone.utc)
    expiration = now + timedelta(minutes=Config.JWT_EXPIRY_MINUTES)

    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "email": email,
        "iat": now,
        "exp": expiration
    }

    # Pin algorithm strictly to HS256
    token = jwt.encode(payload, Config.JWT_SECRET_KEY, algorithm=Config.JWT_ALGORITHM)
    return token


def decode_access_token(token: str) -> dict:
    """
    Decodes and validates a JWT token.
    Raises:
      - jwt.ExpiredSignatureError if token expired
      - jwt.InvalidTokenError for invalid signatures or malformed tokens
    """
    payload = jwt.decode(
        token,
        Config.JWT_SECRET_KEY,
        algorithms=[Config.JWT_ALGORITHM],
        options={"require": ["exp", "iat", "user_id"]}
    )
    return payload


def require_jwt(f):
    """
    Flask route decorator that enforces JWT Bearer authentication.
    - Checks for 'Authorization: Bearer <token>' header.
    - Verifies token signature and expiration.
    - Stores the authenticated user identity in flask.g.current_user_id.
    - Returns HTTP 401 on missing, expired, or invalid tokens.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            return jsonify({
                "success": False,
                "error": "Authorization token required."
            }), 401

        parts = auth_header.strip().split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({
                "success": False,
                "error": "Invalid Authorization header format. Expected 'Bearer <token>'."
            }), 401

        token = parts[1]
        try:
            payload = decode_access_token(token)
            # Authoritative identity derived strictly from verified JWT
            g.current_user_id = payload["user_id"]
            g.current_user_email = payload.get("email")
        except jwt.ExpiredSignatureError:
            return jsonify({
                "success": False,
                "error": "Authentication token has expired. Please log in again."
            }), 401
        except jwt.InvalidTokenError:
            return jsonify({
                "success": False,
                "error": "Invalid or tampered authentication token."
            }), 401
        except Exception as e:
            return jsonify({
                "success": False,
                "error": "Authentication failed."
            }), 401

        return f(*args, **kwargs)

    return decorated_function
