"""
PayTrack Validation Helpers
Provides centralized input validation and normalization rules.
"""

import re

EMAIL_REGEX = re.compile(r"^[\w\.-]+@([\w-]+\.)+[\w-]{2,4}$")


def normalize_email(email: str) -> str:
    """Trims whitespace and converts email to lowercase."""
    if not email:
        return ""
    return email.strip().lower()


def validate_registration_input(data: dict) -> tuple[bool, str]:
    """
    Validates registration payload according to PRD rules:
    - full_name: required, 1-100 characters
    - email: required, valid email format
    - password: required, 8-128 characters
    - confirm_password: must match password

    Returns (is_valid, error_message).
    """
    if not isinstance(data, dict):
        return False, "Request body must be a valid JSON object."

    full_name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")
    confirm_password = data.get("confirm_password")

    # 1. Required fields presence check
    if not full_name or not isinstance(full_name, str) or not full_name.strip():
        return False, "Full name is required."
    if len(full_name.strip()) > 100:
        return False, "Full name must not exceed 100 characters."

    if not email or not isinstance(email, str) or not email.strip():
        return False, "Email is required."
    
    clean_email = normalize_email(email)
    if not EMAIL_REGEX.match(clean_email) or len(clean_email) > 255:
        return False, "Invalid email address format."

    # 2. Password constraints
    if not password or not isinstance(password, str):
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."

    # 3. Confirmation check
    if password != confirm_password:
        return False, "Passwords do not match."

    return True, ""


# PRD rules for payment validation:
# - Amount must be a JSON string matching ^\d+(\.\d{1,2})?$
# - Strictly reject numeric JSON types (int/float), NaN, Infinity, exponent notation
AMOUNT_REGEX = re.compile(r"^\d+(\.\d{1,2})?$")

# Idempotency key: 16-100 characters matching [A-Za-z0-9_-]
IDEMPOTENCY_KEY_REGEX = re.compile(r"^[A-Za-z0-9_-]{16,100}$")


def validate_amount_string(amount_raw) -> tuple[bool, str, object]:
    r"""
    Validates payment amount strictly per PRD specification:
    - Must be a JSON string (reject numeric JSON values, bools, None).
    - Must match regex ^\d+(\.\d{1,2})?$ (reject exponents, signs, multiple dots).
    - Converted safely to Python Decimal.
    - Must be strictly positive (amount > 0.00).
    - No fixed upper transaction limit (high amounts are evaluated by fraud rules).

    Returns: (is_valid, error_message, Decimal_amount_or_None)
    """
    from decimal import Decimal, InvalidOperation

    if not isinstance(amount_raw, str):
        return False, "Amount must be provided as a string matching pattern '^\\d+(\\.\\d{1,2})?$' (numeric types rejected).", None

    amount_str = amount_raw.strip()
    if not AMOUNT_REGEX.match(amount_str):
        return False, "Invalid amount format. Must be positive with at most two decimal places.", None

    try:
        amount_decimal = Decimal(amount_str)
    except InvalidOperation:
        return False, "Invalid monetary amount.", None

    if amount_decimal <= Decimal("0.00"):
        return False, "Amount must be strictly greater than 0.00.", None

    return True, "", amount_decimal


def validate_idempotency_key(key_raw) -> tuple[bool, str]:
    """
    Validates client-supplied idempotency key per PRD specification:
    - Must be a string.
    - Length between 16 and 100 characters.
    - Characters matching [A-Za-z0-9_-].

    Returns: (is_valid, error_message)
    """
    if not isinstance(key_raw, str):
        return False, "Idempotency key must be a string."

    key = key_raw.strip()
    if not IDEMPOTENCY_KEY_REGEX.match(key):
        return False, "Idempotency key must be 16-100 characters matching [A-Za-z0-9_-]."

    return True, ""

