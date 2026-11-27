"""
PayTrack Payment Processing Service
Enforces payment validation, fraud rules, idempotency replay,
and transaction outcome handling (SUCCESS, FAILED, FLAGGED).
"""

import time
from decimal import Decimal
from mysql.connector import Error, IntegrityError
from config import Config
from utils.validators import validate_amount_string, validate_idempotency_key
from repositories.user_repository import UserRepository
from repositories.transaction_repository import TransactionRepository
from services.fraud_service import FraudService


class PaymentService:
    MAX_DEADLOCK_RETRIES = 2

    @classmethod
    def process_payment(
        cls,
        conn,
        sender_user_id: int,
        data: dict,
        current_time=None
    ) -> tuple[dict | None, str | None, int]:
        r"""
        Orchestrates payment processing with behavior-based fraud detection.
        
        Guarantees:
        - Sender identity comes strictly from verified JWT (sender_user_id).
        - Receiver must be an existing user and must not be the sender.
        - Amount must match pattern ^\d+(\.\d{1,2})?$ (no fixed upper limit).
        - Idempotency key 16-100 chars; identical payload replays stored result;
          conflicting payload returns HTTP 409 Conflict.
        - Behavior and value fraud checks (Rule 1, Rule 2, Rule 3) run before money movement.
        - Triggered fraud creates FLAGGED transaction and fraud alert without moving money.
        - Insufficient balance records FAILED without moving money.
        - Successful transfer debits sender, credits receiver, commits atomically.
        - Bounded 1-2 retry for MySQL Deadlock (Error 1213); safe handling for Lock Timeout (Error 1205).
        - Returns (response_dict, error_message, http_status_code).
        """
        if not isinstance(data, dict):
            return None, "Request body must be a valid JSON object.", 400

        receiver_id_raw = data.get("receiver_user_id")
        amount_raw = data.get("amount")
        idempotency_key_raw = data.get("idempotency_key")

        # 1. Receiver validation
        if receiver_id_raw is None or not isinstance(receiver_id_raw, int) or receiver_id_raw <= 0:
            return None, "A valid positive integer receiver_user_id is required.", 400

        receiver_user_id = int(receiver_id_raw)
        if receiver_user_id == sender_user_id:
            return None, "Self-transfers are not permitted.", 400

        # 2. Amount format validation (strict string regex, positive Decimal)
        is_amount_valid, amount_err, amount = validate_amount_string(amount_raw)
        if not is_amount_valid:
            return None, amount_err, 400

        # 3. Idempotency key format validation
        is_key_valid, key_err = validate_idempotency_key(idempotency_key_raw)
        if not is_key_valid:
            return None, key_err, 400

        idempotency_key = idempotency_key_raw.strip()
        formatted_amount = f"{amount:.2f}"

        # Bounded retry loop for transient deadlock error 1213
        for attempt in range(cls.MAX_DEADLOCK_RETRIES + 1):
            cursor = conn.cursor()
            try:
                # 4. Check for existing idempotency record (locking read)
                existing_tx = TransactionRepository.find_by_sender_and_idempotency_key(
                    cursor, sender_user_id, idempotency_key, for_update=True
                )
                if existing_tx:
                    stored_receiver = existing_tx["receiver_user_id"]
                    stored_amount = Decimal(str(existing_tx["amount"]))

                    # Same key with DIFFERENT payload -> 409 Conflict
                    if stored_receiver != receiver_user_id or stored_amount != amount:
                        return None, "Idempotency key already used with different payment payload.", 409

                    # Same key with SAME payload -> Replay stored result without re-evaluating rules
                    status = existing_tx["status"]
                    message = "Payment successful (idempotent replay)." if status == "SUCCESS" else f"Payment {status.lower()} (idempotent replay)."
                    return {
                        "success": True,
                        "status": status,
                        "transaction_id": existing_tx["transaction_id"],
                        "amount": f"{stored_amount:.2f}",
                        "message": message,
                        "idempotent_replay": True
                    }, None, 200

                # 5. Verify receiver exists in the database
                receiver = UserRepository.find_by_id(cursor, receiver_user_id)
                if not receiver:
                    return None, "Receiver user does not exist.", 400

                # 6. Retrieve sender and receiver accounts with consistent lock order (deadlock prevention)
                first_id, second_id = sorted([sender_user_id, receiver_user_id])
                acc1 = UserRepository.find_account_for_update(cursor, first_id)
                acc2 = UserRepository.find_account_for_update(cursor, second_id)

                sender_account = acc1 if first_id == sender_user_id else acc2
                receiver_account = acc2 if first_id == sender_user_id else acc1

                if not sender_account:
                    return None, "Sender account not found.", 404
                if not receiver_account:
                    return None, "Receiver account not found.", 404

                # 7. Evaluate Fraud Detection Rules (Rule 1, Rule 2, Rule 3)
                is_fraud, fraud_reason = FraudService.evaluate(
                    cursor, sender_user_id, receiver_user_id, amount, current_time=current_time
                )
                if is_fraud:
                    # Insert FLAGGED transaction without moving funds
                    tx_id = TransactionRepository.create_transaction(
                        cursor, sender_user_id, receiver_user_id, amount, "FLAGGED", idempotency_key
                    )
                    TransactionRepository.create_fraud_alert(cursor, tx_id, fraud_reason)
                    conn.commit()

                    return {
                        "success": True,
                        "status": "FLAGGED",
                        "transaction_id": tx_id,
                        "amount": formatted_amount,
                        "message": f"Payment flagged: {fraud_reason}",
                        "idempotent_replay": False
                    }, None, 200

                # 8. Check sender balance
                sender_balance = Decimal(str(sender_account["balance"]))
                if sender_balance < amount:
                    # Insert FAILED transaction without moving funds
                    tx_id = TransactionRepository.create_transaction(
                        cursor, sender_user_id, receiver_user_id, amount, "FAILED", idempotency_key
                    )
                    conn.commit()

                    return {
                        "success": True,
                        "status": "FAILED",
                        "transaction_id": tx_id,
                        "amount": formatted_amount,
                        "message": "Payment failed: Insufficient account balance.",
                        "idempotent_replay": False
                    }, None, 200

                # 9. SUCCESS transfer: move balances and record transaction
                new_sender_balance = sender_balance - amount
                new_receiver_balance = Decimal(str(receiver_account["balance"])) + amount

                UserRepository.update_balance(cursor, sender_user_id, new_sender_balance)
                UserRepository.update_balance(cursor, receiver_user_id, new_receiver_balance)

                tx_id = TransactionRepository.create_transaction(
                    cursor, sender_user_id, receiver_user_id, amount, "SUCCESS", idempotency_key
                )

                conn.commit()

                return {
                    "success": True,
                    "status": "SUCCESS",
                    "transaction_id": tx_id,
                    "amount": formatted_amount,
                    "message": "Payment successful.",
                    "idempotent_replay": False
                }, None, 200

            except IntegrityError:
                conn.rollback()
                # Race condition on idempotency key
                existing = TransactionRepository.find_by_sender_and_idempotency_key(
                    cursor, sender_user_id, idempotency_key
                )
                if existing:
                    return {
                        "success": True,
                        "status": existing["status"],
                        "transaction_id": existing["transaction_id"],
                        "amount": f"{Decimal(str(existing['amount'])):.2f}",
                        "message": f"Payment {existing['status'].lower()} (idempotent replay).",
                        "idempotent_replay": True
                    }, None, 200
                return None, "Transaction conflict encountered. Please retry.", 409
            except Error as db_err:
                conn.rollback()
                # MySQL Deadlock (Error 1213): bounded retry (1-2 retries)
                if getattr(db_err, "errno", None) == 1213:
                    if attempt < cls.MAX_DEADLOCK_RETRIES:
                        time.sleep(0.05 * (2 ** attempt))
                        continue
                    return None, "Transaction deadlock encountered after maximum retries. Please retry.", 503

                # MySQL Lock Wait Timeout (Error 1205): safe error handling without leaking DB internals
                if getattr(db_err, "errno", None) == 1205:
                    return None, "Transaction lock wait timeout exceeded. Please retry.", 504

                return None, "Database error during payment processing.", 500
            except Exception as e:
                conn.rollback()
                return None, f"Payment processing error: {str(e)}", 500
            finally:
                cursor.close()

        return None, "Payment processing failed. Please retry.", 500
