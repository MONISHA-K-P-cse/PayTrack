"""
PayTrack Fraud Detection Service
Implements the three behavior and value-based fraud detection rules:
- Rule 1: Repeated Transactions to the Same Receiver (3 or more within 5 minutes)
- Rule 2: Rapid Transaction Frequency (more than 5 transactions within 5 minutes)
- Rule 3: High-Value Transaction (amount strictly exceeding ₹10,000)
"""

from datetime import datetime, timezone, timedelta
from decimal import Decimal
from config import Config
from repositories.transaction_repository import TransactionRepository


class FraudService:
    RULE_1_REASON = "Repeated transactions between the same sender and receiver within 5 minutes."
    RULE_2_REASON = "Unusually high transaction frequency within 5 minutes."
    RULE_3_REASON = "Transaction amount exceeds the configured high-value threshold of ₹10,000."

    @classmethod
    def evaluate(
        cls,
        cursor,
        sender_user_id: int,
        receiver_user_id: int,
        amount: Decimal,
        current_time: datetime | None = None
    ) -> tuple[bool, str | None]:
        """
        Evaluates the three fraud detection rules before executing a transfer.
        
        Returns:
            (True, reason) if any fraud rule triggers.
            (False, None) if all fraud checks pass.
        """
        now = current_time or datetime.now(timezone.utc)

        # ---------------------------------------------------------------------
        # Rule 1: Repeated Transactions to the Same Receiver
        # If the same sender initiates 3 or more transactions to the same
        # receiver within a rolling 5-minute window, flag the latest transaction.
        # ---------------------------------------------------------------------
        window_r1 = (now - timedelta(minutes=Config.FRAUD_RULE_1_WINDOW_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
        attempts_to_receiver = TransactionRepository.count_recent_transfers_to_receiver(
            cursor, sender_user_id, receiver_user_id, window_r1
        )
        if attempts_to_receiver >= Config.FRAUD_RULE_1_THRESHOLD_COUNT:
            return True, cls.RULE_1_REASON

        # ---------------------------------------------------------------------
        # Rule 2: Rapid Transaction Frequency
        # If the same sender initiates more than 5 transactions within a rolling
        # 5-minute window, flag the latest transaction, regardless of receiver.
        # ---------------------------------------------------------------------
        window_r2 = (now - timedelta(minutes=Config.FRAUD_RULE_2_WINDOW_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
        total_recent_attempts = TransactionRepository.count_recent_transfers_by_sender(
            cursor, sender_user_id, window_r2
        )
        if total_recent_attempts >= Config.FRAUD_RULE_2_THRESHOLD_COUNT:
            return True, cls.RULE_2_REASON

        # ---------------------------------------------------------------------
        # Rule 3: High-Value Transaction
        # If a transaction amount exceeds ₹10,000, flag it as suspicious.
        # Amounts <= ₹10,000 do not trigger this rule.
        # ---------------------------------------------------------------------
        if amount > Config.HIGH_VALUE_THRESHOLD:
            return True, cls.RULE_3_REASON

        return False, None
