# PayTrack — Technical Interview Preparation Guide (Days 1 to 3)

This document contains all core interview questions, conceptual explanations, architectural justifications, and model answers covering the foundations of PayTrack from **Day 1 to Day 3**.

---

## Table of Contents
1. [Day 1: Architecture, HTTP, and Security Boundaries](#day-1-architecture-http-and-security-boundaries)
2. [Day 2: Relational Database Design, MySQL, and Data Integrity](#day-2-relational-database-design-mysql-and-data-integrity)
3. [Day 3: Transaction Atomicity, Authentication, and Password Security](#day-3-transaction-atomicity-authentication-and-password-security)
4. [Quick-Fire Summary for Mock Interviews](#quick-fire-summary-for-mock-interviews)

---

## Day 1: Architecture, HTTP, and Security Boundaries

### Q1. What is the difference between Frontend, Backend, and Database?
- **Frontend (Client Layer):** Runs in the user's browser (HTML, CSS, JavaScript). Its only job is to provide an interface, capture user inputs, send network requests, and render responses. It is **untrusted** because any user can open browser developer tools, manipulate variables, or bypass client-side validation.
- **Backend (Application/Business Logic Layer):** Runs securely on the server (Python + Flask). It is the authoritative gatekeeper. It validates credentials, verifies JWTs, enforces business rules (e.g., fraud thresholds, balance checks), orchestrates database transactions, and sanitizes output.
- **Database (Persistence Layer):** Runs as an ACID-compliant engine (MySQL 8 with InnoDB). It safely commits state to disk, enforces relational integrity (foreign keys, unique constraints, check constraints), and handles concurrency via row-level locks.

### Q2. What is an HTTP Request and HTTP Response?
- **HTTP Request:** A structured message sent from the client to the server containing:
  - **Method / Verb:** Indicates the desired action (`GET` to retrieve, `POST` to create/process).
  - **Endpoint / URL:** The path identifying the resource (e.g., `/api/payments`).
  - **Headers:** Metadata such as `Content-Type: application/json` or `Authorization: Bearer <token>`.
  - **Body:** Data payload sent in the request (e.g., JSON containing receiver and amount).
- **HTTP Response:** The server’s reply containing:
  - **Status Code:** Standardized 3-digit number indicating the outcome:
    - `200 OK` / `201 Created`: Request succeeded.
    - `400 Bad Request`: Client sent invalid or malformed data.
    - `401 Unauthorized`: Missing or invalid authentication token.
    - `404 Not Found`: Target resource does not exist (or user is unauthorized to see it).
    - `409 Conflict`: Conflict with current state (e.g., duplicate idempotency key with conflicting payload).
    - `500 Internal Server Error`: Unhandled server exception.
  - **Headers:** Server metadata (e.g., `Content-Type: application/json`).
  - **Body:** Data returned (typically JSON).

### Q3. Why must the frontend never be trusted in a financial or payment system?
- **Answer:** The frontend runs in a completely hostile, user-controlled environment. An attacker can easily:
  - Edit JavaScript variables in the browser console.
  - Disable form validation (e.g., changing negative numbers or bypassing length limits).
  - Send direct raw HTTP requests via cURL or Postman with a modified `sender_user_id`.
- **PayTrack rule:** The backend derives the sender's identity **exclusively from the cryptographically verified JWT token**, never from the request body or URL parameters.

### Q4. What is a 3-Tier Layered Architecture and why use Routes, Services, and Repositories?
- **Routes / Controllers (`routes/`):** Own the HTTP transport layer. They parse incoming JSON, read HTTP headers, call appropriate services, and return HTTP status codes and JSON responses. They contain **no database queries** and **no business rules**.
- **Services (`services/`):** Own the business logic and orchestration. They evaluate fraud rules (frequency, repeated receiver, amount > ₹10,000), verify balances, and coordinate transactions. They are independent of Flask or HTTP.
- **Repositories (`repositories/`):** Own data access. They construct and execute parameterized SQL queries against MySQL and map raw database rows into Python dictionaries.
- **Why this separation matters:**
  1. **Testability:** You can unit-test business logic in services without spinning up a live HTTP server.
  2. **Maintainability:** If the database schema changes, you only update the repository; routes and services remain unchanged.
  3. **Single Responsibility Principle (SRP):** Each file does exactly one job.

### Q5. Can you trace the lifecycle of a payment request in PayTrack?
1. **User Action:** Sender enters receiver email and amount on `send_money.html`.
2. **Client Script:** `send_money.js` fetches the resolved receiver, generates an idempotency key (UUID), and sends an HTTP `POST /api/payments` with the JWT in `Authorization: Bearer <token>`.
3. **Route Layer:** `payment_routes.py` verifies the JWT, parses JSON, and passes data to `payment_service.py`.
4. **Service Layer:** `payment_service.py` starts a database transaction:
   - Locks sender and receiver accounts in ascending numerical `account_id` order (`SELECT ... FOR UPDATE`).
   - Checks the idempotency key for prior execution.
   - Evaluates fraud rules: if any rule triggers (repeated receiver in 5m, frequency > 5 in 5m, or amount > ₹10,000), records `FLAGGED` transaction + fraud alert with zero money movement.
   - If fraud checks pass, verifies balance, debits sender, credits receiver, and inserts `SUCCESS` transaction.
5. **Database Commit:** MySQL InnoDB writes to redo log and commits all changes atomically.
6. **Response:** Flask returns `HTTP 200` with status `SUCCESS`. The browser renders the outcome using `.textContent`.

---

## Day 2: Relational Database Design, MySQL, and Data Integrity

### Q6. Why is money stored as `DECIMAL(12,2)` instead of `FLOAT` or `DOUBLE`?
- **Answer:** `FLOAT` and `DOUBLE` use binary floating-point representation (IEEE 754). Computers represent fractions as powers of 2, which cannot represent many base-10 decimals exactly.
  - For example, in Python: `0.1 + 0.2` results in `0.30000000000000004`.
  - In a financial ledger, rounding discrepancies accumulate over thousands of transactions, resulting in phantom money or balance mismatches.
- **`DECIMAL(12,2)`** is an exact fixed-point numeric type. It stores numbers as base-10 decimals with exact precision up to 12 total digits and 2 decimal places. In Python, we pair this with the `Decimal` class from the `decimal` module, **never using binary `float`**.

### Q7. Explain Primary Key, Foreign Key, and Unique Constraint.
- **Primary Key (PK):** A column (or set of columns) that uniquely identifies each row in a table. It cannot contain `NULL` values. In MySQL InnoDB, the primary key dictates the physical ordering of data on disk (the clustered index). Example: `users.user_id`.
- **Foreign Key (FK):** A column that establishes a link to the Primary Key of another table, enforcing referential integrity. MySQL will prevent adding an account for a `user_id` that does not exist in `users`.
- **Unique Constraint:** Ensures all values in a column (or combination of columns) are distinct across all rows. Unlike PKs, unique constraints can accept `NULL` (unless defined `NOT NULL`). Example: `users.email` and `(sender_user_id, idempotency_key)`.

### Q8. What is Database Normalization and why is it used?
- **Definition:** The process of structuring a relational database to minimize data redundancy and prevent update/deletion anomalies.
- **In PayTrack:**
  - `users` stores user profile information once.
  - `accounts` stores balance information linked by `user_id`.
  - `transactions` records money movement by referencing `sender_user_id` and `receiver_user_id`.
  - If a user changes their name, we update exactly one row in `users`. We don't have to update thousands of historical transaction rows.

### Q9. What is an Index, and what are its trade-offs?
- **What it is:** A secondary B-Tree data structure maintained on disk that maps column values to row locations. It allows MySQL to locate rows in $O(\log N)$ time rather than performing a full table scan ($O(N)$).
- **PayTrack Indexes:**
  - `INDEX idx_sender_history (sender_user_id, created_at)`: Accelerates sorting and filtering a user's transaction history.
- **Trade-off:**
  - *Read speed:* Much faster `SELECT` queries.
  - *Write overhead:* Every `INSERT`, `UPDATE`, or `DELETE` requires updating both the table and the B-Tree index, consuming extra disk space and slight write time.

### Q10. Why is InnoDB required rather than MyISAM in MySQL?
- **InnoDB:** Supports ACID transactions, row-level locking (`SELECT ... FOR UPDATE`), crash recovery (redo logs), and foreign key constraints.
- **MyISAM:** Does not support transactions, does not support foreign keys, and only supports table-level locking (locking the entire table during any write), making concurrent banking/payment operations impossible.

### Q11. Why do we use `ON DELETE RESTRICT` for financial tables?
- **Answer:** `ON DELETE CASCADE` would automatically delete all accounts and transactions if a user row is deleted. In financial systems, deleting financial audit trails is dangerous and illegal in regulatory environments.
- **`ON DELETE RESTRICT`** prevents deleting a row from `users` if there are existing rows in `accounts` or `transactions` referencing that user. The database protects the ledger from accidental deletion.

### Q12. Why have database `CHECK` constraints if the application already validates inputs?
- **Concept: Defense in Depth.**
- Application code can have bugs, regressions, or bypasses (e.g., developer running an ad-hoc migration or direct SQL script).
- A database constraint like `CHECK (balance >= 0.00)` guarantees at the lowest physical storage layer that a balance can never become negative under any circumstances.

---

## Day 3: Transaction Atomicity, Authentication, and Password Security

### Q13. What does "Atomicity" mean in database transactions?
- **Definition:** The "A" in ACID. An atomic transaction guarantees that a series of database operations either **all succeed together** or **all fail together**. There is no partial state.
- **PayTrack Registration Example:**
  1. Insert user into `users`.
  2. Insert account with ₹10,000 into `accounts`.
  - If step 2 fails (e.g., disk full, constraint violation), the transaction is **rolled back**. The user record from step 1 is erased. You will never have a registered user without an account.
- **PayTrack Payment Example:**
  - Debit sender, credit receiver, insert transaction. If any step fails, `ROLLBACK` restores all balances.

### Q14. Why do we hash passwords instead of encrypting them or saving them as plaintext?
- **Plaintext:** If the database is compromised or leaked, all user accounts across the web are immediately exposed.
- **Encryption (Two-Way):** Can be decrypted back into plaintext using a key. If an attacker gains access to the server codebase and key, they can decrypt all passwords.
- **Hashing (One-Way):** A mathematical one-way cryptographic function (e.g., Scrypt, PBKDF2, Argon2). It is computationally infeasible to reverse a hash back to the original password.
  - During login, the server hashes the user's submitted password and compares the new hash against the stored hash.

### Q15. What is a "Salt" in password hashing and why is it essential?
- **Definition:** A cryptographically random string generated uniquely for each user and concatenated with the password before hashing.
- **Why it matters:**
  1. **Prevents Rainbow Table Attacks:** Precomputed lookup tables of millions of hashed passwords cannot match salted passwords because every salt is unique.
  2. **Prevents Identical Hashes:** If User A and User B both choose `Password123!`, their hashes in the database will be completely different because their salts are different.

### Q16. What is a Timing Attack during login, and how does PayTrack prevent it?
- **The Vulnerability:**
  - When checking login credentials, if the code checks:
    ```python
    user = find_user(email)
    if not user:
        return "Invalid credentials" # Returns in 2 milliseconds
    if check_password(user.hash, password): # Cryptographic hash takes 80 milliseconds
        return "Success"
    ```
  - An attacker measures server response time. If it takes 2ms, they know the email does not exist. If it takes 80ms, they know the email exists! This allows automated user enumeration.
- **The PayTrack Fix (Dummy Hash):**
  - If the email is not found, the service runs `check_password_hash` against a dummy precomputed hash. Both code paths take the exact same amount of time (~80ms), eliminating the timing leak.

### Q17. How should database connection lifecycles be managed in Flask?
- **Rule:** A single MySQL connection cannot be safely shared across concurrent HTTP requests/threads without corrupting transaction states.
- **Best Practice:**
  - In Flask, a database connection is acquired for the duration of a request (stored in Flask's request context `g`) and cleanly closed/returned at the end of the request via `@app.teardown_appcontext`.
  - Auto-commit is disabled (`autocommit=False`) so every write operation is strictly controlled by explicit `conn.commit()` or `conn.rollback()`.

### Q18. How should application secrets (JWT secret, DB password) be managed?
- **Rule:** Secrets must **never** be hardcoded in Python files or committed to Git version control.
- **Implementation:**
  - Secrets are read from environment variables or a local `.env` file that is listed in `.gitignore`.
  - In `config.py`, the application validates that secrets are present on startup. If a required secret (e.g., `JWT_SECRET_KEY`) is missing or too short, the application immediately refuses to start.

---

## Quick-Fire Summary for Mock Interviews

| Question | 10-Second Executive Summary |
| :--- | :--- |
| *Why Python Decimal over Float?* | Floats cause binary rounding errors (`0.1 + 0.2 != 0.3`). `Decimal` provides exact base-10 arithmetic required for financial accuracy. |
| *Why InnoDB?* | It provides ACID transactions, row-level locking (`FOR UPDATE`), and foreign keys, unlike MyISAM. |
| *What happens if registration fails halfway?* | Wrapped in one database transaction; `ROLLBACK` executes, leaving zero orphaned users or accounts. |
| *Where does sender identity come from?* | Exclusively from the verified JWT token header; never trusted from the client payload. |
| *What is the fraud rule?* | Three behavior/value rules: repeated receiver in 5m, frequency > 5 in 5m, or amount > ₹10,000; flagged transactions move zero money. |
| *What is idempotency?* | Ensuring repeated identical payment requests return the original result without executing duplicate debits. |
