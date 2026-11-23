# PayTrack — Technical Interview Preparation Guide (Days 3 to 5)

This guide contains all core interview questions, conceptual explanations, architectural justifications, code snippets, and model answers covering **Day 3 (Flask Setup, DB Lifecycle & Registration)**, **Day 4 (Login, JWT & Route Protection)**, and **Day 5 (Payment Validation & Business Outcomes)**.

---

## Table of Contents
1. [Day 3: Flask Architecture, Connection Lifecycle & Atomic Registration](#day-3-flask-architecture-connection-lifecycle--atomic-registration)
2. [Day 4: Authentication, JWT Security & Protected Routes](#day-4-authentication-jwt-security--protected-routes)
3. [Day 5: Payment Validation, Floating-Point Risks & Business Outcomes](#day-5-payment-validation-floating-point-risks--business-outcomes)
4. [Quick-Fire Summary for Mock Interviews (Days 3 to 5)](#quick-fire-summary-for-mock-interviews-days-3-to-5)

---

## Day 3: Flask Architecture, Connection Lifecycle & Atomic Registration

### Q1. How should a database connection lifecycle be managed in Flask, and why is `autocommit=False` mandatory for financial applications?
- **The Problem:**
  - Sharing a single global MySQL connection across multiple HTTP threads corrupts transaction states (e.g., Request A executes `COMMIT` while Request B is halfway through writing records).
  - Leaving `autocommit=True` automatically commits every single SQL `INSERT`/`UPDATE` statement immediately. If step 1 succeeds and step 2 fails, partial data is permanently written to the database.
- **PayTrack Implementation (`database/connection.py`):**
  - Uses Flask's request context `flask.g`:
    ```python
    def get_db():
        if "db_conn" not in g:
            g.db_conn = create_connection()
        return g.db_conn
    ```
  - **`autocommit=False`** is explicitly configured on the MySQL connection so that writes are only persisted when `conn.commit()` is called.
  - Flask's `@app.teardown_appcontext(close_db)` automatically closes the connection when the HTTP request finishes. If an unhandled exception occurred, it triggers `conn.rollback()` defensively before closing.

### Q2. What is Database Transaction Atomicity ("All-or-Nothing") during Registration?
- **Scenario:**
  - A new user signs up. The system must create:
    1. A record in the `users` table.
    2. A demo wallet in the `accounts` table with **₹10,000.00**.
- **The Failure Mode:**
  - If user insertion succeeds, but the account insertion fails (e.g., disk error, constraint error), without a transaction, you get an **orphaned user** who can log in but has no wallet and crashes every payment query.
- **PayTrack Solution (`services/auth_service.py`):**
  - Both statements execute inside one atomic database transaction:
    ```python
    try:
        user_id = UserRepository.create_user(cursor, full_name, email, pwd_hash)
        UserRepository.create_account(cursor, user_id, Config.INITIAL_DEMO_BALANCE)
        conn.commit()  # Both persist together
    except Exception:
        conn.rollback()  # If account fails, user creation is erased
    ```

### Q3. How does Werkzeug password hashing work, and why is a random "Salt" essential?
- **Plaintext / Reversible Encryption:** Plaintext is catastrophic if breached. Two-way encryption can be decrypted if server keys leak.
- **One-Way Cryptographic Hashing:**
  - Werkzeug uses secure algorithms (`scrypt` or `pbkdf2:sha256`).
  - **Cryptographic Salt:** A randomly generated string unique to every user that is appended to the password before hashing.
  - **Why Salts Matter in Interviews:**
    1. **Stops Rainbow Table Attacks:** Precomputed tables of billions of hashed passwords cannot match salted passwords.
    2. **Prevents Identical Hashes:** If Alice and Bob both choose `Password123!`, their database hashes will look completely different because their salts are unique.

### Q4. How do you handle duplicate email registration, and what is the difference between HTTP 400 and HTTP 409?
- **HTTP 400 Bad Request:** Used when the client sends malformed data (missing fields, invalid email format, short password).
- **HTTP 409 Conflict:** Used when the client's request is syntactically valid, but cannot be processed because it conflicts with the current state of the resource (i.e. email already exists).
- **Defense in Depth:**
  - Application check: `UserRepository.find_by_email()` returns HTTP 409 before attempting insert.
  - Database constraint: `email VARCHAR(255) NOT NULL UNIQUE` catches race conditions and raises `IntegrityError` (MySQL error 1062), which rolls back and returns HTTP 409.

---

## Day 4: Authentication, JWT Security & Protected Routes

### Q5. What is a JWT (JSON Web Token), what does it consist of, and how does signature verification work?
- **Structure:** A JWT is a string of three base64url-encoded parts separated by dots: `Header.Payload.Signature`.
  1. **Header:** Algorithm and token type (`{"alg": "HS256", "typ": "JWT"}`).
  2. **Payload (Claims):** Information about the user and token:
     - `sub`: Subject user ID.
     - `user_id`: Numeric user ID.
     - `email`: User email.
     - `iat`: Issued-at UTC timestamp.
     - `exp`: Expiration UTC timestamp (30 minutes).
  3. **Signature:** Cryptographic hash of `(Header + "." + Payload)` using `Config.JWT_SECRET_KEY` with HMAC-SHA256.
- **Verification:**
  - The server does **not** query the database to verify a JWT. It recalculates the signature using its private secret. If the token was tampered with (e.g. changing `user_id: 1` to `user_id: 2`), the signature becomes invalid, and PyJWT rejects it instantly.

### Q6. Why must the sender identity ALWAYS come from the verified JWT and NEVER from the request body?
- **The Vulnerability (Insecure Direct Object Reference - IDOR):**
  - If your payment endpoint accepted `{"sender_user_id": 1, "receiver_user_id": 2, "amount": "500.00"}`, an attacker logged in as User 42 could send `sender_user_id: 1` in Postman or browser DevTools and drain User 1's funds!
- **PayTrack Solution:**
  - The request body only contains `receiver_user_id` and `amount`.
  - The `@require_jwt` decorator extracts `sender_user_id = g.current_user_id` strictly from the cryptographically verified JWT token header.

### Q7. What is a Timing Attack during login, and how does PayTrack prevent user enumeration?
- **The Vulnerability:**
  - Hashing algorithms (like Scrypt) are intentionally slow (taking ~80ms of CPU time) to resist brute-force attacks.
  - If a backend checks:
    ```python
    user = find_by_email(email)
    if not user:
        return 401  # Returns in 2 milliseconds
    if verify_password(user.hash, password): # Takes 80 milliseconds
        return 200
    ```
  - An attacker measures the HTTP response time. If the request finishes in 2ms, the email does NOT exist. If it takes 80ms, the email DOES exist! This allows automated scanning to discover all registered users.
- **PayTrack Fix (Dummy Hash Verification):**
  - In [services/auth_service.py](file:///Users/monisha/Desktop/PayTrack/services/auth_service.py):
    ```python
    if not user:
        # Runs cryptographic hash check against a precomputed dummy hash
        verify_password(DUMMY_PASSWORD_HASH, password)
        return None, "Invalid email or password.", 401
    ```
  - Both code paths take ~80ms, eliminating the timing leak.

### Q8. What is the difference between Authentication and Authorization?
- **Authentication (AuthN):** "Who are you?"
  - Example: Submitting credentials to `POST /api/auth/login` and verifying the password to receive a JWT.
- **Authorization (AuthZ):** "What are you permitted to do?"
  - Example: Ensuring User 1 can only view their own account balance (`/api/users/me/account`) and cannot view or transfer another user's funds.

---

## Day 5: Payment Validation, Floating-Point Risks & Business Outcomes

### Q9. Why must payment amounts be received as a JSON string (`"500.00"`) instead of a JSON number (`500.00`), and why use Python `Decimal` over `float`?
- **The Binary Floating-Point Flaw (IEEE-754):**
  - Computers represent `float` using powers of 2. Decimal fractions like `0.1` or `0.2` cannot be represented exactly in binary:
    ```python
    0.1 + 0.2 == 0.3  # Returns FALSE! (0.30000000000000004)
    ```
  - In a financial ledger processing millions of transactions, these fractional rounding errors compound into "phantom money" or balance discrepancies.
- **PayTrack Solution:**
  1. The API strictly requires the amount as a string matching `^\d+(\.\d{1,2})?$` and explicitly rejects numeric JSON types.
  2. Python's `Decimal` class performs exact base-10 arithmetic, matching MySQL's `DECIMAL(12, 2)`.

### Q10. What are the three fraud detection rules and their exact boundary conditions?
PayTrack implements three behavior and value-based fraud detection rules that execute before any money movement:

1. **Rule 1: Repeated Transactions to the Same Receiver:**
   - If the same sender initiates **3 or more transactions** to the same receiver within a **rolling 5-minute window**, the 3rd (and subsequent) attempt is flagged.
   - Fraud Reason: `"Repeated transactions between the same sender and receiver within 5 minutes."`

2. **Rule 2: Rapid Transaction Frequency:**
   - If the same sender initiates **more than 5 transactions** within a **rolling 5-minute window** (across all receivers), the 6th (and subsequent) attempt is flagged.
   - Fraud Reason: `"Unusually high transaction frequency within 5 minutes."`

3. **Rule 3: High-Value Transaction:**
   - If a transaction amount **strictly exceeds ₹10,000.00**, it is flagged as suspicious.
   - Amounts up to and including ₹10,000.00 do not trigger this rule.
   - Fraud Reason: `"Transaction amount exceeds the configured high-value threshold of ₹10,000."`

#### Exact Boundary Conditions for Value-Based Transfers:
| Amount | Status | Balance Movement | Fraud Alert Created? | HTTP Code | Explanation |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **₹9,999.99** | `SUCCESS` | Debits sender, credits receiver | No | `200` | Within limits, standard transfer |
| **₹10,000.00** | `SUCCESS` | Debits sender, credits receiver | No (Rule is strictly `>`) | `200` | Exactly at high-value threshold; not flagged |
| **₹10,000.01** | `FLAGGED` | **Zero balance movement** | **Yes (Atomic)** | `200` | Strictly exceeds ₹10,000; flagged by Rule 3 |
| **₹25,000.00** | `FLAGGED` | **Zero balance movement** | **Yes (Atomic)** | `200` | Flagged by Rule 3 (NOT rejected with 400) |

- **Interview Concept:** Why remove the hard ₹10,000 upper limit? In production financial architecture, high-value transfers represent legitimate business activity that requires risk scoring and fraud review, not malformed payloads. PayTrack routes transactions above ₹10,000 to the fraud detection engine (`FLAGGED` status + `fraud_alerts` record) rather than rejecting them at the API gateway level with HTTP 400.

### Q11. Why does PayTrack have only 3 transaction statuses (`SUCCESS`, `FAILED`, `FLAGGED`) and NO `PENDING` status?
- Commercial systems have `PENDING` because real money moves over external banking rails (NEFT, RTGS, ACH, credit card gateways) that take seconds, hours, or days to confirm via webhooks.
- PayTrack is an **authoritative internal ledger**. Payments are processed synchronously within an ACID MySQL transaction. The moment `conn.commit()` executes, the outcome is final. There are no asynchronous external gateways, so a `PENDING` status would add unnecessary complexity.

### Q12. What is an Idempotency Key and how does PayTrack handle duplicate requests?
- **The Problem:**
  - A user clicks "Send Money", the server processes the payment and debits the account, but a network blip drops the HTTP response before reaching the browser.
  - The user clicks "Send Money" again. Without protection, they get charged twice!
- **PayTrack Solution:**
  - The client generates a unique UUID `idempotency_key` (16–100 characters).
  - MySQL enforces `UNIQUE (sender_user_id, idempotency_key)`.
  - **Same Key + Same Payload:** The server detects the existing record and replays the original stored result with `idempotent_replay: true` (HTTP 200). **No second debit occurs.**
  - **Same Key + Different Payload:** The client tried to use the same key for a different receiver or amount. The server rejects it with **HTTP 409 Conflict**.

### Q13. Why do processed outcomes (`SUCCESS`, `FAILED`, `FLAGGED`) return HTTP 200 instead of HTTP 4xx/5xx?
- **HTTP Transport Layer vs. Business Domain Layer:**
  - HTTP status codes indicate whether the **HTTP request was received and processed successfully** by the server.
  - If a user attempts to send money with insufficient balance, the client's HTTP request was completely valid, and the server successfully evaluated business rules and committed a `FAILED` record to the audit ledger. The business operation completed, so the HTTP status is **`200 OK`**, while the JSON body reflects `{"status": "FAILED"}`.
  - **HTTP 4xx** is reserved for malformed requests, authentication failures, or constraint violations (e.g., negative amount, missing token, or 409 idempotency conflict).

---

## Quick-Fire Summary for Mock Interviews (Days 3 to 5)

| Interview Question | 10-Second Executive Summary |
| :--- | :--- |
| *Why `autocommit=False`?* | Prevents partial writes; ensures all steps in a transfer commit together or roll back on error. |
| *What is registration atomicity?* | Creating user and demo account in one transaction; rollback prevents orphaned users without wallets. |
| *Why use salts in password hashing?* | Unique random string per user prevents rainbow table lookups and ensures identical passwords have different hashes. |
| *How do you stop timing attacks on login?* | Run a dummy password verification when an email doesn't exist so response time is identical (~80ms). |
| *Where does sender identity come from?* | Exclusively from the verified JWT token header; never trusted from the client payload. |
| *Why accept amount as a string?* | Avoids binary floating-point rounding errors (`0.1 + 0.2 != 0.3`); allows exact base-10 arithmetic via Python `Decimal`. |
| *What are the 3 fraud rules?* | 1) 3+ transfers to same receiver in 5m; 2) >5 total transfers in 5m; 3) Amount strictly > ₹10,000. |
| *What happens at ₹10,000.00 vs ₹10,000.01?* | ₹10,000.00 is `SUCCESS` (moves money); ₹10,000.01 is `FLAGGED` (zero money moved, fraud alert created). |
| *Are amounts > ₹10,000 rejected with 400?* | No; there is no hard cap. High-value amounts are processed and marked `FLAGGED` (HTTP 200) by fraud detection. |
| *Why no PENDING status?* | Transactions execute synchronously in ACID MySQL transactions; outcomes are immediate and final. |
| *How does idempotency prevent double charging?* | Composite unique key `(sender_user_id, idempotency_key)` replays original result on duplicate submission. |
| *Same key with different payload?* | Returns HTTP 409 Conflict to prevent payload tampering under a reused idempotency key. |
