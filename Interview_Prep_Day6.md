# PayTrack — Technical Interview Preparation Guide (Day 6: Concurrency, Deadlocks & Lock Ordering)

This guide contains all core interview questions, deep conceptual explanations, architectural justifications, code snippets, and model answers covering **Day 6 (Deadlock Bounded Retries, Lock Wait Timeouts, Pessimistic Row Locking, and Ascending Lock Ordering)** for your Dell Technologies Software Engineering Intern interview.

---

## Table of Contents
1. [Day 6 Core Theme: Concurrency & Transaction Isolation](#day-6-core-theme-concurrency--transaction-isolation)
2. [Pessimistic Row Locking & Two-Phase Locking (`SELECT ... FOR UPDATE`)](#pessimistic-row-locking--two-phase-locking-select--for-update)
3. [Deadlock Elimination via Deterministic Ascending Lock Ordering](#deadlock-elimination-via-deterministic-ascending-lock-ordering)
4. [Handling MySQL Deadlock (Error 1213) with Bounded Retries & Backoff](#handling-mysql-deadlock-error-1213-with-bounded-retries--backoff)
5. [Handling MySQL Lock Wait Timeout (Error 1205) & HTTP Status Codes](#handling-mysql-lock-wait-timeout-error-1205--http-status-codes)
6. [Concurrent Idempotency & Locking Reads](#concurrent-idempotency--locking-reads)
7. [Quick-Fire Summary for Mock Interviews (Day 6)](#quick-fire-summary-for-mock-interviews-day-6)

---

## Day 6 Core Theme: Concurrency & Transaction Isolation

### Q1. What happens when two users pay each other at the exact same millisecond without concurrency control?
- **Scenario (Cross-Transfer Deadlock / Race Condition):**
  - Alice (User ID 10) transfers ₹500 to Bob (User ID 2) on Thread A.
  - Bob (User ID 2) transfers ₹300 to Alice (User ID 10) on Thread B.
- **Without Concurrency Protection:**
  - Thread A locks Alice's account and attempts to lock Bob's account.
  - Thread B locks Bob's account and attempts to lock Alice's account.
  - **Result:** Both threads wait indefinitely on each other's locks. This is a classic **AB-BA circular deadlock**.
- **Without Row Locking (Lost Update Anomaly):**
  - If two transfers debit Alice at the same time:
    1. Thread 1 reads Alice's balance = ₹10,000.
    2. Thread 2 reads Alice's balance = ₹10,000.
    3. Thread 1 debits ₹1,000 and writes ₹9,000.
    4. Thread 2 debits ₹2,000 and overwrites with ₹8,000.
    - **Lost Update:** Alice spent ₹3,000, but her balance only dropped by ₹2,000. ₹1,000 vanished from the ledger!

---

## Pessimistic Row Locking & Two-Phase Locking (`SELECT ... FOR UPDATE`)

### Q2. Why did PayTrack choose Pessimistic Locking (`SELECT ... FOR UPDATE`) over Optimistic Concurrency Control (OCC / Version Column)?
- **Optimistic Concurrency Control (OCC):**
  - Records have a `version_number`. The application reads without locking and updates with `WHERE version = current_version`.
  - If another transaction updated the record first, the update affects 0 rows, triggering an application-level retry.
  - **Drawback in High-Contention Banking:** If 10 requests hit a single merchant or account simultaneously, 9 transactions fail their OCC check and must loop/retry, wasting CPU and DB connections.
- **Pessimistic Locking (`SELECT ... FOR UPDATE`):**
  - Acquires an exclusive row-level lock (`X-lock`) on InnoDB immediately upon reading the balance.
  - Any other transaction attempting to read that account for update will wait until the first transaction commits or rolls back.
  - **Why PayTrack uses Pessimistic Locking:** In financial ledger systems, money balances cannot afford optimistic write-conflicts. Row locks guarantee strict serializability of balance updates per account.

---

## Deadlock Elimination via Deterministic Ascending Lock Ordering

### Q3. How does PayTrack eliminate AB-BA circular deadlocks using Ascending Lock Ordering?
- **The Coffman Conditions for Deadlock:**
  Deadlock requires 4 conditions: (1) Mutual Exclusion, (2) Hold and Wait, (3) No Preemption, and (4) **Circular Wait**.
  If you break any one condition, deadlocks are mathematically impossible.
- **Breaking Circular Wait:**
  - If all transactions acquire locks in the **exact same global order**, a cycle can never form in the Wait-For Graph.
- **PayTrack Implementation (`services/payment_service.py`):**
  ```python
  # Deterministic Lock Ordering: Always lock the smaller User ID first
  first_id, second_id = sorted([sender_user_id, receiver_user_id])
  acc1 = UserRepository.find_account_for_update(cursor, first_id)
  acc2 = UserRepository.find_account_for_update(cursor, second_id)

  sender_account = acc1 if first_id == sender_user_id else acc2
  receiver_account = acc2 if first_id == sender_user_id else acc1
  ```
- **Interview Walkthrough:**
  - When User 10 sends to User 2 (Thread A): locks 2, then locks 10.
  - When User 2 sends to User 10 (Thread B): locks 2, then locks 10.
  - Both threads compete for Lock 2 first. One thread wins Lock 2 and proceeds to Lock 10; the other waits peacefully. **Circular wait is eliminated.**

---

## Handling MySQL Deadlock (Error 1213) with Bounded Retries & Backoff

### Q4. If lock ordering prevents AB-BA deadlocks between accounts, why do we still need Error 1213 handling in MySQL?
- **The Reality of Relational Databases:**
  - Account row locks are not the only locks InnoDB acquires.
  - During payment processing, MySQL also acquires locks on:
    1. Secondary indexes (e.g., `idx_sender_created` on `transactions`).
    2. Gap locks and Next-Key locks on the `transactions` table when checking for unique idempotency keys or recent transfer frequency.
    3. Gap locks during concurrent `INSERT` operations.
  - Even with ordered account locks, index gap locks or concurrent fraud rule queries can occasionally produce a transient deadlock (MySQL Error 1213).
- **InnoDB Deadlock Detection:**
  - MySQL's background thread detects the cycle in the lock graph, selects the transaction that has modified the fewest rows as the "victim", rolls it back, and throws:
    `mysql.connector.errors.DatabaseError: 1213 (40001): Deadlock found when trying to get lock; try restarting transaction`
- **PayTrack Solution — Bounded Retry Loop with Exponential Backoff (`services/payment_service.py`):**
  ```python
  MAX_DEADLOCK_RETRIES = 2

  for attempt in range(cls.MAX_DEADLOCK_RETRIES + 1):
      cursor = conn.cursor(dictionary=True)
      try:
          # ... execute payment inside transaction ...
          conn.commit()
          return success_response, None, 200
      except Error as db_err:
          conn.rollback()
          if getattr(db_err, "errno", None) == 1213:
              if attempt < cls.MAX_DEADLOCK_RETRIES:
                  # Exponential backoff: 50ms, 100ms
                  time.sleep(0.05 * (2 ** attempt))
                  continue
              return None, "Transaction deadlock encountered after maximum retries. Please retry.", 503
  ```
- **Key Design Rules:**
  1. **Bounded:** At most 2 retries (3 total attempts). Never retry indefinitely to prevent thread starvation under heavy load.
  2. **Reuses Same Idempotency Key:** The retried attempt reuses the exact same idempotency key and payload.
  3. **Cursor and Transaction Cleanup:** The connection is rolled back and the cursor closed before sleeping and retrying.
  4. **Safe Error Masking:** If exhausted, returns **HTTP 503 Service Unavailable** with a clean message—never leaking raw MySQL error codes or stack traces to clients.

---

## Handling MySQL Lock Wait Timeout (Error 1205) & HTTP Status Codes

### Q5. What is MySQL Error 1205 (Lock Wait Timeout) and how should a backend handle it?
- **The Cause:**
  - A transaction requests an exclusive row lock (`FOR UPDATE`), but another long-running transaction holds that lock.
  - InnoDB will wait up to `innodb_lock_wait_timeout` (default 50 seconds in MySQL).
  - If the lock is not released before the timer expires, InnoDB aborts the statement with:
    `1205 (HY000): Lock wait timeout exceeded; try restarting transaction`
- **Crucial Difference: Deadlock (1213) vs. Lock Wait Timeout (1205):**
  - **Deadlock (1213):** MySQL immediately detects the cycle and terminates the victim instantly (zero wait). Retrying almost always succeeds because the competing transaction finishes within milliseconds.
  - **Lock Wait Timeout (1205):** The system already stalled for the full timeout duration (e.g., 50s). Retrying immediately is counterproductive because the blocking transaction is hung or very slow.
- **PayTrack Handling:**
  - Immediate `conn.rollback()` to free any partial locks held.
  - Do **not** blindly loop-retry.
  - Return **HTTP 504 Gateway Timeout** with message: `"Transaction lock wait timeout exceeded. Please retry."`
  - Shields database table names, SQL statements, and host details from the public response.

---

## Concurrent Idempotency & Locking Reads

### Q6. Why did PayTrack add `FOR UPDATE` to the idempotency key check in `TransactionRepository`?
- **The Race Condition:**
  - Suppose a user rapidly double-clicks "Submit" within 2 milliseconds on two separate browser tabs.
  - Request 1 and Request 2 arrive simultaneously on different Flask worker threads.
  - If both execute a standard read `SELECT ... WHERE sender_user_id = 1 AND idempotency_key = 'xyz'`:
    - Neither sees an existing transaction because neither has committed yet.
    - Both proceed to evaluate fraud rules and attempt to lock accounts.
- **The Fix (`repositories/transaction_repository.py`):**
  ```python
  @classmethod
  def find_by_sender_and_idempotency_key(cls, cursor, sender_user_id, idempotency_key, for_update: bool = False):
      query = """
          SELECT transaction_id, sender_user_id, receiver_user_id, amount,
                 status, idempotency_key, created_at
          FROM transactions
          WHERE sender_user_id = %s AND idempotency_key = %s
      """
      if for_update:
          query += " FOR UPDATE"
      cursor.execute(query, (sender_user_id, idempotency_key))
      return cursor.fetchone()
  ```
- **Defense-in-Depth:**
  1. **Locking Read:** Blocks subsequent identical requests during processing.
  2. **Database Constraint:** `UNIQUE (sender_user_id, idempotency_key)` acts as the immutable hardware gate. If a race condition slips past the read, the second insert triggers `IntegrityError`, rolls back, and replays the first transaction's outcome.

---

## Quick-Fire Summary for Mock Interviews (Day 6)

| Interview Question | 10-Second Executive Summary |
| :--- | :--- |
| *What is an AB-BA deadlock?* | Thread 1 holds lock A and wants B; Thread 2 holds lock B and wants A. Both freeze waiting on each other. |
| *How do you prevent AB-BA deadlocks?* | Enforce deterministic lock ordering: always acquire account locks in ascending User ID order (`min(ID)`, then `max(ID)`). |
| *Why use Pessimistic Locking in banking?* | `SELECT ... FOR UPDATE` ensures serialized balance access; prevents lost updates when multiple transfers hit one account. |
| *What is MySQL Error 1213?* | Deadlock detected by InnoDB; the engine chooses a victim transaction and rolls it back immediately. |
| *How does PayTrack handle Error 1213?* | Bounded retry loop (at most 2 retries) with exponential backoff (50ms, 100ms) reusing the same idempotency key. |
| *What happens if retries are exhausted?* | Returns HTTP 503 Service Unavailable with a clean message; avoids infinite thread starvation. |
| *What is MySQL Error 1205?* | Lock wait timeout exceeded (waiting on another transaction longer than `innodb_lock_wait_timeout`). |
| *How does PayTrack handle Error 1205?* | Rolls back immediately and returns HTTP 504 Gateway Timeout without retrying or leaking database internals. |
| *Why add FOR UPDATE to idempotency lookup?* | Prevents two concurrent requests with identical keys from racing past the pre-check before either commits. |
| *What is the fallback if two identical requests insert simultaneously?* | MySQL `UNIQUE (sender_user_id, idempotency_key)` triggers `IntegrityError`; server rolls back and replays original result. |
