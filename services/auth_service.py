"""
PayTrack Authentication Service
Implements business rules, input orchestration, and transaction atomicity
for registration and account initialization.
"""

from mysql.connector import Error, IntegrityError
from config import Config
from utils.validators import normalize_email, validate_registration_input
from utils.security import hash_password, verify_password, DUMMY_PASSWORD_HASH
from utils.jwt_utils import generate_access_token
from repositories.user_repository import UserRepository


class AuthService:

    @classmethod
    def register_user(cls, conn, data: dict) -> tuple[dict | None, str | None, int]:
        """
        Atomically registers a new user and creates their demo account with ₹10,000.00.
        
        Guarantees:
        - Validates fields and password rules.
        - Hashes password; never stores plaintext.
        - Uses single ACID database transaction.
        - On any failure, rolls back to prevent orphaned users without accounts.
        - Never returns passwords or password hashes.

        Returns: (user_dict, error_message, http_status_code)
        """
        # 1. Validate request payload structure and constraints
        is_valid, validation_error = validate_registration_input(data)
        if not is_valid:
            return None, validation_error, 400

        full_name = data["full_name"].strip()
        email = normalize_email(data["email"])
        password = data["password"]

        cursor = conn.cursor()
        try:
            # 2. Check if email already exists
            existing_user = UserRepository.find_by_email(cursor, email)
            if existing_user:
                return None, "Email is already registered.", 409

            # 3. Hash password using secure salt
            pwd_hash = hash_password(password)

            # 4. Atomically insert user and demo account
            user_id = UserRepository.create_user(cursor, full_name, email, pwd_hash)
            UserRepository.create_account(cursor, user_id, Config.INITIAL_DEMO_BALANCE)

            # 5. Commit atomic transaction
            conn.commit()

            # 6. Return sanitized user data (no password or hash!)
            return {
                "user_id": user_id,
                "full_name": full_name,
                "email": email,
            }, None, 201

        except IntegrityError as ie:
            conn.rollback()
            # MySQL error 1062 is duplicate entry for key
            return None, "Email is already registered.", 409
        except Error as db_err:
            conn.rollback()
            return None, "An internal database error occurred while creating the account.", 500
        except Exception as e:
            conn.rollback()
            return None, f"Registration failed: {str(e)}", 500
        finally:
            cursor.close()

    @classmethod
    def login_user(cls, conn, data: dict) -> tuple[dict | None, str | None, int]:
        """
        Authenticates a user and issues a signed JWT access token.
        
        Guarantees:
        - Validates email and password presence.
        - Uses constant-time comparison and dummy hash verification
          for nonexistent users to prevent timing attack enumeration.
        - Generates HS256 JWT access token with expiration.
        - Never returns password or password hash.

        Returns: (login_result_dict, error_message, http_status_code)
        """
        if not isinstance(data, dict):
            return None, "Request body must be a valid JSON object.", 400

        email = data.get("email")
        password = data.get("password")

        if not email or not isinstance(email, str) or not email.strip():
            return None, "Email is required.", 400
        if not password or not isinstance(password, str):
            return None, "Password is required.", 400

        clean_email = normalize_email(email)
        cursor = conn.cursor()
        try:
            user = UserRepository.find_by_email(cursor, clean_email)

            if not user:
                # TIMING ATTACK MITIGATION:
                # Perform dummy hash verification so execution time is identical
                # whether the email exists or not.
                verify_password(DUMMY_PASSWORD_HASH, password)
                return None, "Invalid email or password.", 401

            # Verify password against stored Werkzeug cryptographic hash
            if not verify_password(user["password_hash"], password):
                return None, "Invalid email or password.", 401

            # Credentials valid: generate JWT token
            token = generate_access_token(user["user_id"], user["email"])

            return {
                "access_token": token,
                "token_type": "Bearer",
                "expires_in": Config.JWT_EXPIRY_MINUTES * 60,
                "user": {
                    "user_id": user["user_id"],
                    "full_name": user["full_name"],
                    "email": user["email"]
                }
            }, None, 200

        except Error as db_err:
            return None, "Database error during authentication.", 500
        except Exception as e:
            return None, f"Login failed: {str(e)}", 500
        finally:
            cursor.close()

