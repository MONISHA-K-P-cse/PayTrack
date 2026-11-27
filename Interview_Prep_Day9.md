# PayTrack — Technical Interview Preparation Guide (Day 9: Rollback Fault Injection & Concurrency Verification)

This guide contains all core interview questions, conceptual explanations, architectural justifications, code snippets, and model answers covering **Day 9 (Rollback Fault Injection, Atomicity Proofs, Concurrency Verification with Barriers, and Mock vs. Real DB Testing)** for your Dell Technologies Software Engineering Intern interview.

---

## Table of Contents
1. [Day 9 Core Theme: Verifying Transaction Guarantees & Failure Modes](#day-9-core-theme-verifying-transaction-guarantees--failure-modes)
2. [What is Rollback Fault Injection and Why is it Essential?](#what-is-rollback-fault-injection-and-why-is-it-essential)
3. [Proving Overspend Prevention Under High Contention](#proving-overspend-prevention-under-high-contention)
4. [Why Mocks Cannot Prove Concurrency Correctness](#why-mocks-cannot-prove-concurrency-correctness)
5. [Database Safety Guards in Automated Test Runners](#database-safety-guards-in-automated-test-runners)
6. [Quick-Fire Summary for Mock Interviews (Day 9)](#quick-fire-summary-for-mock-interviews-day-9)

---

## Day 9 Core Theme: Verifying Transaction Guarantees & Failure Modes

It is easy to write code that works on the "happy path" (when network is fast, balances are sufficient, and no simultaneous requests occur). In financial systems, true engineering maturity is proven by how the system behaves when components fail mid-operation.

---

## What is Rollback Fault Injection and Why is it Essential?

### Q1. How do you prove that PayTrack maintains Atomicity ("All-or-Nothing") when a database write fails halfway through?
- **The Problem:**
  - In a transfer, the server must execute three sequential mutations:
    1. `UPDATE accounts SET balance = balance - 500 WHERE user_id = 1` (Debit Alice)
    2. `UPDATE accounts SET balance = balance + 500 WHERE user_id = 2` (Credit Bob)
    3. `INSERT INTO transactions (...) VALUES (...)` (Record Audit Ledger)
  - If Step 1 succeeds, but Step 2 or Step 3 crashes (e.g. server crash, disk full, connection drop, constraint violation), what happens?
  - Without atomic transactions, Alice loses ₹500, but Bob never receives it. The money vanishes from the banking system.
- **PayTrack Fault Injection Test (`tests/test_rollback_and_concurrency.py`):**
  - We simulate an internal failure at Step 2 by mocking `UserRepository.update_balance` to succeed on call 1, but throw an unhandled `mysql.connector.Error` on call 2:
    ```python
    mock_update_balance.side_effect = [
        None, # Step 1: Sender debit succeeds
        Error(msg="Simulated disk write failure on receiver account") # Step 2: Receiver credit crashes!
    ]
    result, error, status = PaymentService.process_payment(mock_conn, sender_user_id=1, data=data)
    ```
  - **The Verification:**
    ```python
    mock_conn.rollback.assert_called_once() # PROVES partial writes were erased!
    mock_conn.commit.assert_not_called()    # PROVES uncommitted state was never saved!
    self.assertEqual(status, 500)
    ```

---

## Proving Overspend Prevention Under High Contention

### Q2. How do you test that concurrent transfers cannot drive an account balance negative?
- **The Scenario:**
  - Alice has a starting balance of **₹10,000.00**.
  - Two transfers are submitted simultaneously:
    - Transfer A: **₹7,000.00**
    - Transfer B: **₹6,000.00**
  - Total requested = ₹13,000.00 > ₹10,000.00.
- **The Execution Trace:**
  1. Transfer A acquires the row lock (`SELECT ... FOR UPDATE`).
  2. Transfer B attempts to acquire the row lock on Alice's account and is blocked by InnoDB.
  3. Transfer A checks balance (₹10,000 >= ₹7,000) $\to$ debits ₹7,000 $\to$ new balance = ₹3,000 $\to$ commits $\to$ releases lock.
  4. Transfer B is unblocked, reads the newly committed balance (₹3,000).
  5. Transfer B checks balance: ₹3,000 < ₹6,000 $\to$ **Insufficient Funds!**
  6. Transfer B records a `FAILED` transaction with zero balance movement and commits.
- **Test Result:**
  Alice's balance is exactly ₹3,000.00. Overspending is mathematically prevented.

---

## Why Mocks Cannot Prove Concurrency Correctness

### Q3. In a technical interview, why should you acknowledge that unit tests with mocks cannot prove concurrency correctness?
- **The Power of Unit Mocks:**
  - Unit tests with `unittest.mock` are fast (<1 second for 87 tests), deterministic, and verify application branching logic, error formatting, and retry loops without database dependencies.
- **The Blindspot of Unit Mocks:**
  - Mocks **do not execute the MySQL InnoDB storage engine**.
  - A mock cannot simulate:
    1. Real row-level exclusive locks (`X-locks`) and lock queueing.
    2. Next-Key and Gap locks on indexes that lead to Error 1213 deadlocks.
    3. `innodb_lock_wait_timeout` expiration (Error 1205).
    4. Hardware disk flush (`fsync`) and write-ahead logging (WAL).
- **The Complete Solution:**
  - PayTrack provides both:
    1. **87 Unit/Integration Tests:** Fast verification of application logic and fault injection.
    2. **Live MySQL Runner (`tests/live_mysql_concurrency_runner.py`):** Uses Python `threading.Barrier` across concurrent OS threads hitting a live MySQL InnoDB database to prove real row locking and overspend prevention.

---

## Database Safety Guards in Automated Test Runners

### Q4. Why is a database safety guard mandatory when running integration tests?
- **The Risk:**
  - Integration tests create, truncate, and drop database tables to maintain test isolation.
  - If a developer accidentally points test scripts at the development (`paytrack_dev`) or production (`paytrack`) database, all customer records and account balances are permanently destroyed!
- **PayTrack Safety Guard Implementation (`tests/live_mysql_concurrency_runner.py`):**
  ```python
  def verify_database_safety(db_name: str):
      if "test" not in db_name.lower():
          raise RuntimeError(
              f"SAFETY GUARD TRIGGERED: Refusing to execute integration tests against '{db_name}'. "
              "Integration tests may ONLY target a database containing 'test' (e.g. paytrack_test)."
          )
  ```
  Even if someone misconfigures `.env`, the script aborts before executing any write operations.

---

## Quick-Fire Summary for Mock Interviews (Day 9)

| Interview Question | 10-Second Executive Summary |
| :--- | :--- |
| *What is fault injection?* | Intentionally simulating hardware, network, or query failures during execution to verify that error handlers and rollbacks function correctly. |
| *How do you prove atomicity?* | Inject a failure between debit and credit writes; verify that `conn.rollback()` executes and `conn.commit()` is never called. |
| *What is `threading.Barrier`?* | A synchronization primitive that blocks multiple threads until all threads have arrived, releasing them simultaneously to simulate concurrent traffic spikes. |
| *Can mocks prove locking behavior?* | No; mocks verify Python code paths, but only a real MySQL InnoDB instance can execute physical row locks, gap locks, and deadlock detection. |
| *Why include a test DB safety guard?* | Enforces that destructive test setups (`TRUNCATE TABLE`) can only execute against database names containing `'test'`, preventing catastrophic production data loss. |
