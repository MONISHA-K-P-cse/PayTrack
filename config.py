"""
PayTrack Application Configuration
Reads environment variables securely and enforces configuration constraints.
"""

import os
from decimal import Decimal
from dotenv import load_dotenv

# Load variables from .env file
load_dotenv(override=True)


class Config:
    # Flask settings
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "t")
    PORT = int(os.getenv("PORT", 5000))

    # Database settings
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "paytrack")
    TEST_DB_NAME = os.getenv("TEST_DB_NAME", "paytrack_test")

    # JWT Settings (Pinned to HS256)
    JWT_SECRET_KEY = os.getenv(
        "JWT_SECRET_KEY", "paytrack_super_secret_jwt_key_at_least_32_chars_long!"
    )
    JWT_ALGORITHM = "HS256"
    JWT_EXPIRY_MINUTES = int(os.getenv("JWT_EXPIRY_MINUTES", 30))

    # Core Financial Settings
    INITIAL_DEMO_BALANCE = Decimal(os.getenv("INITIAL_DEMO_BALANCE", "10000.00"))

    # Behavior-Based Fraud Detection Rule Parameters
    # Rule 1: Repeated Transactions to the Same Receiver (3 or more within 5 minutes)
    FRAUD_RULE_1_WINDOW_MINUTES = int(os.getenv("FRAUD_RULE_1_WINDOW_MINUTES", 5))
    FRAUD_RULE_1_THRESHOLD_COUNT = int(os.getenv("FRAUD_RULE_1_THRESHOLD_COUNT", 2))  # >= 2 previous makes current the 3rd

    # Rule 2: Rapid Transaction Frequency (more than 5 transactions within 5 minutes)
    FRAUD_RULE_2_WINDOW_MINUTES = int(os.getenv("FRAUD_RULE_2_WINDOW_MINUTES", 5))
    FRAUD_RULE_2_THRESHOLD_COUNT = int(os.getenv("FRAUD_RULE_2_THRESHOLD_COUNT", 5))  # >= 5 previous makes current > 5 (6th)

    # Rule 3: High-Value Transaction (exceeds ₹10,000)
    HIGH_VALUE_THRESHOLD = Decimal(os.getenv("HIGH_VALUE_THRESHOLD", "10000.00"))

    @classmethod
    def validate(cls):
        """Validates critical security settings upon startup."""
        if not cls.JWT_SECRET_KEY or len(cls.JWT_SECRET_KEY) < 32:
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: "
                "JWT_SECRET_KEY must be provided and must be at least 32 characters long."
            )


# Run validation at import time to fail fast on insecure configuration
Config.validate()
