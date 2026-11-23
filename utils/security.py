"""
PayTrack Security Utilities
Provides password hashing and cryptographic verification using Werkzeug.
"""

from werkzeug.security import generate_password_hash, check_password_hash

# Pre-computed dummy hash used to prevent timing attacks during login (Day 4)
# When a requested user does not exist, check against this dummy hash so
# response times are identical.
DUMMY_PASSWORD_HASH = generate_password_hash("PayTrackDummyPassword123!")


def hash_password(password: str) -> str:
    """
    Hashes a plaintext password using Werkzeug's secure hashing algorithm (scrypt/pbkdf2).
    Generates a cryptographically secure random salt automatically.
    """
    return generate_password_hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    """
    Verifies a plaintext password against a stored cryptographic hash.
    Constant-time comparison is used internally by Werkzeug to prevent timing attacks.
    """
    if not stored_hash or not password:
        return False
    return check_password_hash(stored_hash, password)
