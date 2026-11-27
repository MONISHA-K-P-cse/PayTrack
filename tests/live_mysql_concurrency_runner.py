"""
PayTrack Day 9: Live MySQL Concurrency & Rollback Integration Runner
Demonstrates:
1. Strict database safety guard (refuses to run against non-test database).
2. Live MySQL rollback proof under injected write failures.
3. Live multi-threaded concurrency using threading.Barrier against actual InnoDB row locks.
"""

import sys
import os
import threading
from decimal import Decimal

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mysql.connector
from config import Config
from services.payment_service import PaymentService
from repositories.user_repository import UserRepository


def verify_database_safety(db_name: str):
    """Safety guard: Guarantees destructive integration tests never run against prod/dev."""
    if "test" not in db_name.lower():
        raise RuntimeError(
            f"SAFETY GUARD TRIGGERED: Refusing to execute integration tests against '{db_name}'. "
            "Integration tests may ONLY target a database containing 'test' (e.g. paytrack_test)."
        )


def run_live_mysql_integration():
    verify_database_safety(Config.TEST_DB_NAME)

    print("======================================================================")
    print("PAYTRACK LIVE MYSQL CONCURRENCY & ROLLBACK INTEGRATION RUNNER")
    print(f"Target Database: {Config.TEST_DB_NAME} (Safety Guard: PASSED)")
    print("======================================================================")

    try:
        conn = mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.TEST_DB_NAME,
            autocommit=False
        )
    except Exception as e:
        print(f"\n[INFO] Real MySQL connection to '{Config.TEST_DB_NAME}' not available:")
        print(f"       {e}")
        print("\nTo run this test against live MySQL:")
        print("1. Ensure MySQL is running: mysqld")
        print(f"2. Ensure '{Config.TEST_DB_NAME}' database exists")
        print("3. Set DB_PASSWORD in .env, then run: .venv/bin/python tests/live_mysql_concurrency_runner.py\n")
        return

    cursor = conn.cursor(dictionary=True)
    try:
        print("\n[STEP 1] Initializing isolated test schema...")
        with open("database/schema.sql") as f:
            schema_sql = f.read()
        for statement in schema_sql.split(";"):
            stmt = statement.strip()
            if stmt:
                cursor.execute(stmt)
        conn.commit()

        # Clean any prior test rows
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
        cursor.execute("TRUNCATE TABLE fraud_alerts;")
        cursor.execute("TRUNCATE TABLE transactions;")
        cursor.execute("TRUNCATE TABLE accounts;")
        cursor.execute("TRUNCATE TABLE users;")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
        conn.commit()

        print("[STEP 2] Seeding test users (Alice = User 1, Bob = User 2, initial balance = ₹10,000.00)...")
        cursor.execute(
            "INSERT INTO users (user_id, full_name, email, password_hash, created_at) VALUES "
            "(1, 'Alice Test', 'alice@test.com', 'dummy_hash', NOW()), "
            "(2, 'Bob Test', 'bob@test.com', 'dummy_hash', NOW());"
        )
        cursor.execute(
            "INSERT INTO accounts (account_id, user_id, balance, created_at) VALUES "
            "(1, 1, 10000.00, NOW()), "
            "(2, 2, 10000.00, NOW());"
        )
        conn.commit()

        # TEST 1: Live Rollback Fault Injection
        print("\n[STEP 3] Running Live Rollback Fault Injection Test...")
        try:
            # Simulate failure: debit Alice, then throw before credit Bob
            cursor.execute("SELECT * FROM accounts WHERE user_id = 1 FOR UPDATE;")
            cursor.fetchone()  # Consume result set to prevent unread result error
            cursor.execute("UPDATE accounts SET balance = balance - 1000.00 WHERE user_id = 1;")
            # Simulated crash
            raise RuntimeError("Simulated mid-transaction server failure!")
            conn.commit()
        except RuntimeError:
            conn.rollback()

        # Verify Alice balance remains intact at ₹10,000.00
        cursor.execute("SELECT balance FROM accounts WHERE user_id = 1;")
        alice_bal = cursor.fetchone()["balance"]
        assert Decimal(str(alice_bal)) == Decimal("10000.00"), f"Rollback failed! Alice balance is {alice_bal}"
        print(f"       PASSED: Injected failure rolled back cleanly. Alice balance = ₹{alice_bal}")

        # TEST 2: Live Multi-Threaded Concurrency & Overspend Prevention
        print("\n[STEP 4] Running Live Multi-Threaded Concurrency Test (5 Threads x ₹4,000)...")
        print("       Total balance = ₹10,000.00 | Total requested = ₹20,000.00")

        thread_count = 5
        barrier = threading.Barrier(thread_count)
        results = []

        def live_payment_worker(idx):
            thread_conn = mysql.connector.connect(
                host=Config.DB_HOST,
                port=Config.DB_PORT,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.TEST_DB_NAME,
                autocommit=False
            )
            data = {
                "receiver_user_id": 2,
                "amount": "4000.00",
                "idempotency_key": f"live-barrier-key-test-{idx}-12345"
            }
            barrier.wait() # Fire all 5 threads simultaneously
            res, err, status = PaymentService.process_payment(thread_conn, sender_user_id=1, data=data)
            results.append((idx, res, status))
            thread_conn.close()

        threads = [threading.Thread(target=live_payment_worker, args=(i,)) for i in range(thread_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        successes = [r for r in results if r[1] and r[1]["status"] == "SUCCESS"]
        failures = [r for r in results if r[1] and r[1]["status"] == "FAILED"]
        flagged = [r for r in results if r[1] and r[1]["status"] == "FLAGGED"]
        non_successes = [r for r in results if r[1] and r[1]["status"] in ("FAILED", "FLAGGED")]

        print(f"       Results: {len(successes)} transfers SUCCEEDED, {len(failures)} transfers FAILED, {len(flagged)} transfers FLAGGED")

        # Refresh REPEATABLE READ isolation snapshot to see other threads' committed writes
        conn.commit()

        # Verify final balances in MySQL
        cursor.execute("SELECT balance FROM accounts WHERE user_id = 1;")
        final_alice = cursor.fetchone()["balance"]
        cursor.execute("SELECT balance FROM accounts WHERE user_id = 2;")
        final_bob = cursor.fetchone()["balance"]

        print(f"       Final Balances -> Alice: ₹{final_alice} | Bob: ₹{final_bob}")

        assert len(successes) == 2, f"Expected exactly 2 successes, got {len(successes)}"
        assert len(non_successes) == 3, f"Expected exactly 3 non-successes, got {len(non_successes)}"
        assert Decimal(str(final_alice)) == Decimal("2000.00"), f"Expected Alice = ₹2000.00, got {final_alice}"
        assert Decimal(str(final_bob)) == Decimal("18000.00"), f"Expected Bob = ₹18000.00, got {final_bob}"

        print("       PASSED: Real MySQL row locks prevented overspending under high thread contention!")
        print("\n======================================================================")
        print("ALL LIVE MYSQL INTEGRATION TESTS COMPLETED SUCCESSFULLY!")
        print("======================================================================\n")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_live_mysql_integration()
