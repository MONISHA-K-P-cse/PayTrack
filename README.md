# PayTrack — High-Concurrency Financial Ledger & Payment Tracking Engine

[![Tests](https://img.shields.io/badge/Tests-87%20Passed-brightgreen.svg)]()
[![Python](https://img.shields.io/badge/Python-3.13-blue.svg)]()
[![Flask](https://img.shields.io/badge/Flask-3.1-black.svg)]()
[![MySQL](https://img.shields.io/badge/MySQL-8.0%20InnoDB-orange.svg)]()
[![Security](https://img.shields.io/badge/Auth-JWT%20HS256%20%7C%20Salted%20Hash-blueviolet.svg)]()

> **Portfolio Project:** Built by **Monisha K P** for the **Software Engineering Intern** technical interview at **Dell Technologies**.

PayTrack is a simulated peer-to-peer payment processing and transaction ledger system designed to demonstrate core backend engineering principles: **ACID transaction guarantees**, **pessimistic row locking**, **deadlock elimination via ascending lock ordering**, **transient error retry resilience**, **idempotency protection**, and **rule-based fraud detection**.

---

## Architecture & System Design

PayTrack follows a strict **3-Tier Layered Architecture** with unidirectional dependency flow, decoupling presentation from business rules and database storage.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        PRESENTATION TIER (Browser)                      │
│   HTML5 + Vanilla CSS + Vanilla JS (DOM XSS Defense via textContent)   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ HTTP / REST JSON
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        APPLICATION TIER (Flask)                         │
│                                                                         │
│  [Routes / Controllers]        routes/auth.py, payments.py, users.py    │
│            │                   routes/transactions.py                   │
│            ▼                                                            │
│  [Middleware / Security]       @require_jwt (HS256), email normalization│
│            │                   regex amount validation                  │
│            ▼                                                            │
│  [Business Service Layer]      services/payment_service.py              │
│            │                   services/auth_service.py                 │
│            │                   services/fraud_service.py                │
│            ▼                   services/transaction_service.py          │
│  [Repository / Data Access]    repositories/user_repository.py          │
│                                repositories/transaction_repository.py   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ Parameterized SQL
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        DATABASE TIER (MySQL 8)                          │
│   InnoDB Engine | autocommit=False | UTC Timestamps | DECIMAL(12,2)    │
│   Tables: users, accounts, transactions, fraud_alerts                   │
│   Constraints: FOREIGN KEY (ON DELETE RESTRICT), CHECK constraints     │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Core Engineering Features

### 1. ACID Transaction Atomicity & Rollback Fault Tolerance
- Database connections use `autocommit=False`.
- Money movements (sender debit, receiver credit, and audit record creation) are bound into a single atomic transaction.
- If a server or database error occurs mid-transfer, an immediate `conn.rollback()` executes, guaranteeing zero partial writes and zero lost money.

### 2. Pessimistic Row Locking (`SELECT ... FOR UPDATE`)
- Eliminates the **Lost Update Anomaly** under high concurrent load.
- Balance mutations acquire an exclusive row lock (`X-lock`) on the `accounts` table, serializing access at the database engine level.

### 3. Deadlock Elimination via Deterministic Ascending Lock Ordering
- Eliminates **AB-BA Circular Deadlocks** (e.g. Alice transfers to Bob while Bob simultaneously transfers to Alice).
- User IDs are numerically sorted before acquiring locks: `first_id, second_id = sorted([sender_id, receiver_id])`.
- Because all concurrent transactions acquire locks in identical global order ($ID_{min} \to ID_{max}$), the **Circular Wait** condition is broken.

### 4. Bounded Deadlock Retry Loop with Exponential Backoff
- Transient index collisions (MySQL Error 1213) trigger an automatic bounded retry loop (up to 2 retries; 50ms, 100ms backoff).
- Retries reuse the exact same idempotency key and payload without burdening upstream clients.
- If exhausted, fails fast with **HTTP 503 Service Unavailable** to prevent thread starvation.
- MySQL Error 1205 (Lock Wait Timeout) triggers defensive rollback and returns **HTTP 504 Gateway Timeout**.

### 5. Idempotency Protection
- Every transfer requires a client-generated UUID key (16–100 characters).
- Enforced via database constraint `UNIQUE (sender_user_id, idempotency_key)` and locking reads (`FOR UPDATE`).
- Replay requests return the original outcome with `idempotent_replay: true` without moving money a second time.
- Payload conflicts return **HTTP 409 Conflict**.

### 6. Real-Time Behavior & Value Fraud Engine
Payments are checked against three synchronized fraud rules before balance modification:
1. **Rule 1 (Repeated Transfers):** 3 or more transfers to the same receiver within 5 minutes $\to$ `FLAGGED`.
2. **Rule 2 (Rapid Frequency):** More than 5 total transfers within 5 minutes $\to$ `FLAGGED`.
3. **Rule 3 (High Value):** Transfer amount strictly exceeds ₹10,000.00 $\to$ `FLAGGED`.
*Flagged transfers persist with a linked `fraud_alerts` record without moving funds.*

### 7. Ledger Truth & Asymmetric History Visibility
- **Dashboard Totals:** `total_sent` and `total_received` strictly calculate from `SUCCESS` transactions only, reconciling mathematically with actual balances.
- **Asymmetric Visibility:** Senders see all attempts (`SUCCESS`, `FAILED`, `FLAGGED`); receivers see `SUCCESS` only.
- **Zero-Information-Leakage:** Unauthorized transaction detail requests return **HTTP 404** (not 403), preventing ID enumeration.

### 8. Exact Base-10 Monetary Representation
- Stores all currency using MySQL `DECIMAL(12,2)` and Python `Decimal`.
- Prevents IEEE 754 binary floating-point rounding errors (`0.1 + 0.2 != 0.3`).

---

## Tech Stack

| Component | Technology | Rationale |
| :--- | :--- | :--- |
| **Backend** | Python 3.13, Flask 3.1 | Lightweight, thread-safe, modular WSGI application. |
| **Database** | MySQL 8.0, InnoDB | ACID transactions, row-level locking, enforced CHECK constraints. |
| **Driver** | `mysql-connector-python` | Official pure-Python driver; explicit transaction control. |
| **Authentication** | PyJWT (HS256) | Stateless token verification with cryptographic signature validation. |
| **Password Security** | Werkzeug (`scrypt`/`pbkdf2`) | Cryptographically salted one-way hashing; dummy timing-attack mitigation. |
| **Frontend** | HTML5, CSS3, Vanilla JS | Flat static architecture; DOM XSS defense via `textContent`. |
| **Testing** | Python `unittest`, `unittest.mock` | 87 automated unit/integration tests with fault injection. |

---

## Project Structure

```text
PayTrack/
├── app.py                               # Flask application factory, error handlers, static delivery
├── config.py                            # Central environment configuration & security validation
├── requirements.txt                     # Pinned runtime dependencies
├── .env.example                         # Environment configuration template
│
├── database/
│   ├── connection.py                    # Flask request-context DB lifecycle (get_db, close_db)
│   └── schema.sql                       # Authoritative 4-table schema with constraints & indexes
│
├── routes/
│   ├── auth.py                          # POST /api/auth/register, POST /api/auth/login
│   ├── payments.py                      # POST /api/payments
│   ├── users.py                         # GET /api/users/me, /account, /lookup
│   └── transactions.py                  # GET /api/transactions/summary, /sent, /received, /<id>
│
├── services/
│   ├── auth_service.py                  # Registration atomicity & login timing-attack defense
│   ├── payment_service.py               # 2PL locking, deadlock retry loop, transfer execution
│   ├── fraud_service.py                 # Real-time fraud detection engine (Rules 1, 2, 3)
│   └── transaction_service.py           # Dashboard metrics, pagination, and detail authorization
│
├── repositories/
│   ├── user_repository.py               # User and account parameterized queries (FOR UPDATE)
│   └── transaction_repository.py        # Ledger queries, indexed summaries, and history pagination
│
├── utils/
│   ├── security.py                      # Salted password hashing & dummy verification
│   ├── jwt_utils.py                     # Token creation, decode, and @require_jwt decorator
│   └── validators.py                    # Strict amount regex, email normalization, input validation
│
├── frontend/
│   ├── index.html                       # Public landing page & demo disclosure
│   ├── register.html                    # User registration form
│   ├── login.html                       # User login form
│   ├── dashboard.html                   # Balance, metrics, latest 5 transactions
│   ├── send_money.html                  # Receiver lookup & idempotent payment submission
│   ├── transactions.html                # Tabbed history (Sent/Received/All) & inline inspection
│   ├── css/style.css                    # Responsive design system
│   └── js/
│       ├── api.js                       # Centralized fetch wrapper with Bearer token injection
│       ├── auth.js                      # sessionStorage token manager & route guards
│       ├── dashboard.js                 # Dashboard view controller (DOM XSS safe)
│       ├── send_money.js                # Send money controller & outcome renderer
│       └── transactions.js              # History controller with pagination & detail drawer
│
└── tests/
    ├── test_auth_jwt.py                 # JWT lifecycle, signature tampering, timing attacks
    ├── test_registration.py             # Field validation, duplicate email 409, salt hashing
    ├── test_payment_validation.py       # Amount regex, limits, self-transfer rejection
    ├── test_concurrency_retries.py      # Deadlock 1213 bounded retries, timeout 1205
    ├── test_fraud_detection.py          # Fraud rules 1, 2, and 3, alert table insertion
    ├── test_dashboard_and_transactions.py # SUCCESS-only metrics, asymmetric visibility, 404 auth
    ├── test_frontend_routes.py          # Static assets and template routing verification
    ├── test_rollback_and_concurrency.py # Fault injection, overspending prevention, thread barrier
    └── live_mysql_concurrency_runner.py # Real MySQL multi-threaded runner with safety guards
```

---

## Installation & Local Setup

### 1. Prerequisites
- Python 3.11+ (Python 3.13 recommended)
- MySQL Server 8.0.16+ (InnoDB engine)
- Git

### 2. Clone Repository & Setup Virtual Environment
```bash
git clone https://github.com/MONISHA-K-P-cse/PayTrack.git
cd PayTrack

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Database Initialization
Log into MySQL and execute:
```sql
CREATE DATABASE IF NOT EXISTS paytrack CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS paytrack_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
Apply the schema:
```bash
mysql -u root -p paytrack < database/schema.sql
mysql -u root -p paytrack_test < database/schema.sql
```

### 4. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Ensure `.env` contains valid credentials:
```ini
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=paytrack
TEST_DB_NAME=paytrack_test
JWT_SECRET_KEY=paytrack_super_secret_jwt_key_at_least_32_chars_long!
INITIAL_DEMO_BALANCE=10000.00
```

### 5. Run the Application
```bash
python app.py
```
Open your browser and navigate to: **`http://localhost:5000`**

---

## Running Automated Tests

PayTrack contains **87 automated unit, integration, and fault injection tests** running in **~1.0 second**:

```bash
# Run all tests
python -m unittest discover tests

# Output
.......................................................................................
----------------------------------------------------------------------
Ran 87 tests in 1.029s

OK
```

To run the live multi-threaded concurrency runner against real MySQL:
```bash
python tests/live_mysql_concurrency_runner.py
```

---

## API Contract Reference

All protected endpoints require header: `Authorization: Bearer <JWT>`.

| Method | Endpoint | Auth | Purpose | Success Status | Error Codes |
| :--- | :--- | :---: | :--- | :---: | :---: |
| `POST` | `/api/auth/register` | No | Atomically create user and demo wallet (₹10,000) | `201 Created` | `400`, `409`, `500` |
| `POST` | `/api/auth/login` | No | Verify password & issue signed JWT | `200 OK` | `400`, `401`, `500` |
| `GET` | `/api/users/me` | Yes | Authenticated user profile | `200 OK` | `401`, `404` |
| `GET` | `/api/users/me/account` | Yes | Current user account & balance | `200 OK` | `401`, `404` |
| `GET` | `/api/users/lookup?email=...` | Yes | Exact normalized email lookup | `200 OK` | `400`, `401`, `404` |
| `POST` | `/api/payments` | Yes | Process peer-to-peer transfer | `200 OK` | `400`, `404`, `409`, `503`, `504` |
| `GET` | `/api/transactions/summary` | Yes | Dashboard totals (SUCCESS only) & latest 5 | `200 OK` | `401`, `404` |
| `GET` | `/api/transactions/sent` | Yes | Paginated sent attempts (SUCCESS/FAILED/FLAGGED) | `200 OK` | `401` |
| `GET` | `/api/transactions/received`| Yes | Paginated incoming transfers (SUCCESS only) | `200 OK` | `401` |
| `GET` | `/api/transactions/<id>` | Yes | Authorized transaction detail (404 on probe) | `200 OK` | `401`, `404` |

---

## Explicit Demo Limitations & Architectural Trade-offs

In enterprise engineering, acknowledging design boundaries and trade-offs is critical. PayTrack intentionally documents the following design decisions:

1. **Stateless JWT Tokens (No Revocation / Blacklist):**
   - *Trade-off:* Tokens expire in 30 minutes. To maintain zero server-side session state and eliminate Redis dependencies, tokens cannot be revoked before expiry. In commercial banking, a distributed Redis token-revocation blacklist or short-lived token + refresh token rotation is used.
2. **In-Memory / Single-Node Ledger (No Real Banking Rails):**
   - *Trade-off:* PayTrack acts as an authoritative internal double-entry ledger. Payments settle synchronously within MySQL. There are no asynchronous clearing rails (ACH, NEFT, SWIFT), which eliminates the need for an intermediate `PENDING` state.
3. **Application-Level Concurrency Control vs. Distributed Locking:**
   - *Trade-off:* Ascending row locks (`SELECT ... FOR UPDATE`) provide ACID serializability on a single MySQL instance. Under horizontally scaled multi-master database clusters, distributed locking (e.g. Redlock or etcd) would be required.
4. **Email Lookup Enumeration vs. User Convenience:**
   - *Trade-off:* `/api/users/lookup` enables friendly receiver confirmation before transfer, similar to UPI/PayPal. While this permits registered email discovery, it prevents misdirected fund transfers.

---

## 60-Second Dell Interview Walkthrough

> *"PayTrack is a simulated peer-to-peer payment processing and transaction ledger system built with Python Flask and MySQL 8. Every registered user receives a demo wallet initialized with ₹10,000.00. The primary technical focus is backend data integrity under high concurrent load.*
>
> *When a transfer is initiated, the system validates the payload, extracts user identity exclusively from a cryptographically verified JWT, and executes an ACID transaction. To prevent lost updates and double-spending, it uses pessimistic row locking (`SELECT ... FOR UPDATE`). To eliminate AB-BA circular deadlocks between concurrent cross-transfers, it enforces deterministic ascending lock ordering on account IDs. If transient secondary index collisions occur, an automatic bounded retry loop with exponential backoff resolves the collision without failing the user's request.*
>
> *Transfers are protected by client-generated idempotency keys, real-time fraud rules, and asymmetric history visibility. The architecture is verified by 87 automated unit, integration, and fault injection tests."*

---

## Author
- **Monisha K P**
- Computer Science & Engineering
- GitHub: [MONISHA-K-P-cse](https://github.com/MONISHA-K-P-cse)
- Repository: [PayTrack](https://github.com/MONISHA-K-P-cse/PayTrack)
