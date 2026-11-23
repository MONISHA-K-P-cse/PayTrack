# PayTrack — Project Context & Build Companion
**Purpose:** Keep this file in the root of the PayTrack project and provide it to Antigravity at the start of each work session. It is the shared source of truth for scope, architecture, build sequence, explanations, and interview preparation.

> **Owner's learning goal:** Build a working, small, explainable backend project. The frontend is only a basic interface. The owner wants to understand every implemented feature, file, data flow, input, processing step, database change, output, and failure mode—not become a frontend specialist.

---

## 1. Project summary

**PayTrack** is a simulated payment/transaction tracking application between registered users. It is a learning and interview demonstration project.

- It does **not** move real money.
- It is **not** a real payment gateway or a clone of a commercial payments app.
- Each registered user receives a demo account with an initial balance of **₹10,000.00**.
- Users can find a registered receiver by email, confirm the receiver, and initiate a simulated payment.
- The backend validates and processes every payment. The browser is never the authority for money or payment status.
- The project is deliberately small, safe to explain, and focused on backend fundamentals.

## 2. Primary learning and interview objective

The owner should be able to explain the whole system without relying on generated code as a black box:

1. What each folder and file is for.
2. How a user action becomes an HTTP request.
3. Which Flask route receives it.
4. What validation/authentication occurs.
5. Which service-layer business rules run.
6. Which repository/database operations run.
7. What is committed or rolled back.
8. What response is returned and shown.
9. What happens for invalid input, errors, duplicate requests, or concurrent payments.
10. Why the design was chosen and what its limitations are.

**Priority:** Backend, SQL, authentication, payment processing, database transactions, concurrency, idempotency, and tests are the main focus. Frontend effort should be small and intentional.

Suggested effort split: roughly **80–90% backend/database/testing and 10–20% frontend understanding and integration**. This is a guideline, not a rigid schedule.

---

## 3. Fixed technology choices

- **Backend:** Python 3 + Flask
- **Database:** MySQL 8, InnoDB
- **Database driver:** MySQL Connector/Python
- **Database language:** SQL
- **Frontend:** HTML + CSS + vanilla JavaScript
- **Authentication:** Password hashing + JWT access token
- **Testing:** Python `unittest`; real MySQL integration tests for transaction, rollback, and concurrency behavior
- **Money representation:** MySQL `DECIMAL(12,2)` and Python `Decimal`
- **Version control:** Git / GitHub if used in the project workflow

Do not silently add React, an ORM, Redis, Docker, a cloud service, another frontend server, or a new library. Any dependency or architectural change requires the owner's explicit approval first.

---

## 4. Scope: included

- User registration and login
- Unique normalized email address
- Secure password hashing; never store plaintext passwords
- JWT access token for authenticated requests
- One demo account per user, initialized with ₹10,000.00
- Receiver lookup by email
- Payment initiation between registered users
- Dashboard values derived from database data
- Transaction history
- Payment states: `SUCCESS`, `FAILED`, `FLAGGED`
- Idempotency key to prevent duplicate processing on retries
- Basic rule-based fraud check: behavior and value-based fraud detection rules (repeated transfers to same receiver within 5m, rapid transfer frequency within 5m, and high-value transfers exceeding ₹10,000); flagged payments do not move money
- Fraud alert record for flagged payments
- Database transaction handling, rollback, and concurrency protection
- Unit tests and real-MySQL integration tests

## 5. Explicitly out of scope

Do not add these unless the owner explicitly approves a scope change:

- Real payment processing or payment gateway integration
- OTP, email verification, password recovery, refresh-token flow, or token revocation
- Machine-learning fraud detection
- Admin panel
- Notifications
- External APIs
- Complex analytics or chart dashboards
- React or another frontend framework
- ORM
- Redis, Docker, cloud deployment as part of core development
- Native mobile application
- Elaborate UI animations or complex visual design

Deployment and an installable/mobile-friendly PWA may be considered only as a final-stage extension, not as a core requirement.

---

## 6. Frontend: deliberately basic

### The goal

The frontend is a thin interface for demonstrating backend behavior. The owner only needs practical, interview-level frontend knowledge. Do not spend substantial time polishing it or introducing complicated design patterns.

### Basic screens

1. **Register / Login:** collect the user's credentials and show success or a useful error.
2. **Dashboard:** display current balance, successful sent/received totals, successful transaction count, and the latest five transactions.
3. **Send Money:** enter receiver email and amount; show the resolved receiver for confirmation and display the backend's `SUCCESS`, `FAILED`, or `FLAGGED` result inline.
4. **Transaction history:** show sent/received records and inline details returned by the backend.

Keep the layout clean, readable, and responsive enough for a laptop and phone-sized viewport. No animation, elaborate chart, theme system, or complex UI is required.

### Simple implementation approach

Serve static HTML pages through Flask (same origin) and use JavaScript to call Flask API endpoints. Keep HTML, CSS, and JavaScript separate enough to understand, but do not create abstractions just for abstraction's sake.

Use the approved flat static frontend structure (no `templates/` or `static/` subfolders):

```text
frontend/
  index.html
  register.html
  login.html
  dashboard.html
  send_money.html
  transactions.html
  css/style.css
  js/
    api.js
    auth.js
    dashboard.js
    send_money.js
    transactions.js
```

Flask serves these static pages from the `frontend/` directory. `api.js` centralizes fetch requests, Bearer-token headers, JSON parsing, and consistent error handling. Payment results appear inline on `send_money.html`; transaction details appear inline in history. Do not add a separate `payment.html` or move files into template/static folders without approval.

### Frontend concepts to know (not master)

- **HTML:** page structure, forms, input fields, buttons, labels.
- **CSS:** colors, spacing, simple layout, responsive basics.
- **JavaScript:** read form values, handle clicks/submission, call APIs, display results/errors.
- **HTTP:** browser sends a request; Flask sends a response.
- **API:** a defined endpoint through which the frontend asks the backend to perform an operation or return data.
- **JSON:** common format for request and response data.
- **JWT:** token sent with authenticated requests; backend validates it and determines the user.
- **Error handling:** show a useful message when the backend returns an error or the request fails.

### Frontend must not be trusted

- Browser code does not connect directly to MySQL.
- Do not accept a sender/user ID from the browser as the authenticated identity.
- Do not let the frontend decide the authoritative balance or payment outcome.
- Do not treat a button click or optimistic UI as proof that a payment succeeded.
- The backend validates all values and returns the actual result.

### Example payment data flow

```text
User enters receiver email + amount
        ↓
HTML form / JavaScript
        ↓ HTTP request (JSON)
Flask API route
        ↓
JWT authentication + request validation
        ↓
Payment service: business rules and fraud check
        ↓
Repository layer: SQL statements
        ↓
MySQL transaction / row locks / commit or rollback
        ↓
Flask response (JSON)
        ↓
JavaScript displays status and refreshes balance/history
```

The sender identity comes from the validated JWT, not from the request body. The backend remains the source of truth.

---

## 7. Architecture and responsibility boundaries

```text
Frontend (HTML/CSS/JavaScript)
        ↓ HTTP
Flask routes / controllers
        ↓
Service layer (business rules)
        ↓
Repository layer (SQL / database access)
        ↓
MySQL (InnoDB)
```

- **Frontend:** collect input and display backend output.
- **Routes/controllers:** receive HTTP requests, authenticate/validate request shape, call services, format responses.
- **Services:** enforce business rules and coordinate operations.
- **Repositories:** execute SQL and map database records.
- **Database:** persist users, accounts, transactions, and fraud alerts; enforce constraints and transaction guarantees.

Do not move business rules into frontend JavaScript. Do not bypass the service/repository boundaries without explaining why and obtaining approval if it changes the approved design.

---

## 8. Database: four tables only

The approved core schema has exactly four tables:

1. `users`
2. `accounts`
3. `transactions`
4. `fraud_alerts`

Use the detailed schema in the PRD as the source of truth for columns, types, keys, and constraints. Do not invent extra tables or columns without asking. Target MySQL 8.0.16+ (enforced CHECK constraints), InnoDB, `utf8mb4`, UTC timestamps, and `ON DELETE RESTRICT` for financial records. Include CHECK constraints for nonnegative account balance, positive transaction amount, distinct sender/receiver, and valid status. Index history by `(sender_user_id, created_at)` and `(receiver_user_id, created_at)`; use `created_at DESC, transaction_id DESC` for stable ordering. `transactions` idempotency keys are 16–100 characters matching `[A-Za-z0-9_-]`.

Important database rules:

- Unique constraint on normalized user email.
- One account per user, as defined by the PRD.
- Money uses `DECIMAL(12,2)`; Python calculations use `Decimal`, never binary `float`.
- Idempotency uniqueness: `(sender_user_id, idempotency_key)`.
- Keep SQL constraints and application validation complementary; a validation check alone does not replace a database constraint.

---

## 9. Payment rules and status meaning

### Basic payment

- Authenticated sender is derived from the JWT.
- Receiver is resolved using their registered email.
- Validate amount is positive and valid for the money representation.
- Verify sender and receiver are valid and follow the PRD's self-transfer rules.
- Verify available balance.
- Perform sender debit, receiver credit, and successful transaction record atomically.
- Commit only if the complete operation succeeds; otherwise roll back.
- Failed and flagged outcomes are persisted with no balance movement. Receiver history and dashboard successful totals/count include only `SUCCESS`; sender history may include all own attempts.
- Registration user + account creation is one atomic transaction. A flagged transaction + its fraud alert are also one atomic transaction.

### Statuses

- `SUCCESS`: valid payment completed and money movement was committed.
- `FAILED`: payment could not complete; no partial debit/credit should remain.
- `FLAGGED`: the simple fraud rule triggered; no balance movement occurs and a fraud alert is recorded.

Do not label a payment successful before the database transaction commits.

### Three Fraud Detection Rules

PayTrack executes three behavior and value-based fraud detection rules before any money movement:

1. **Rule 1: Repeated Transactions to the Same Receiver:**
   - If the same sender initiates 3 or more transactions to the same receiver within a rolling 5-minute window, the 3rd (and subsequent) attempt is flagged.
   - Fraud Reason: `"Repeated transactions between the same sender and receiver within 5 minutes."`

2. **Rule 2: Rapid Transaction Frequency:**
   - If the same sender initiates more than 5 transactions within a rolling 5-minute window (regardless of receiver), the 6th (and subsequent) attempt is flagged.
   - Fraud Reason: `"Unusually high transaction frequency within 5 minutes."`

3. **Rule 3: High-Value Transaction:**
   - If a transaction amount strictly exceeds ₹10,000.00, it is flagged as suspicious.
   - Amounts up to and including ₹10,000.00 do not trigger this rule.
   - Fraud Reason: `"Transaction amount exceeds the configured high-value threshold of ₹10,000."`

**Key Invariant:** There is **no hard upper transaction amount limit** in PayTrack. Amounts exceeding ₹10,000 are accepted for validation and evaluated by the fraud detection system rather than being rejected with HTTP 400. If any rule triggers:
- Create transaction record with status `FLAGGED`.
- Create corresponding `fraud_alerts` record storing the specific reason.
- Do not debit the sender; do not credit the receiver.
- Commit atomically and return HTTP 200 with `status: "FLAGGED"`.
- If no fraud rule triggers, balance validation and transfer processing proceed as normal.

### Idempotency

A client-generated idempotency key identifies a payment attempt. If the same authenticated sender retries with the same key, return the original result rather than processing the payment again. The key is reused only for retrying that exact attempt; a new attempt gets a new key. Keep the in-flight key in `sessionStorage` so a refresh does not lose retry identity.

The payment flow is: validate request → begin transaction → lock sender/receiver account rows in stable ascending `account_id` order → perform a locking read for the sender/key idempotency record → if found, compare stored receiver and amount and return the stored result (same payload) or return HTTP 409 (different payload) → apply fraud rule → check balance → write outcome and any related records → commit. The database unique constraint on `(sender_user_id, idempotency_key)` is the final guard. On a unique-key race, roll back and read/return the winning request's result. Use a locking read or an explicitly chosen isolation strategy; do not rely on a stale snapshot read.

### ACID and concurrency

- Use an InnoDB database transaction.
- Explicitly commit or roll back.
- Debit sender, credit receiver, and create the successful transaction record as one atomic unit.
- Use `SELECT ... FOR UPDATE` to lock account rows during payment.
- Lock multiple accounts in stable ascending `account_id` order to reduce deadlock risk.
- Retry MySQL deadlock error 1213 only a small bounded number of times (1–2), reusing the same idempotency key; handle lock wait timeout 1205 safely.
- Store the transaction outcome and related fraud alert atomically.
- Ensure concurrent payments cannot spend the same balance twice.
- A real MySQL integration test is needed to verify locking/concurrency behavior; mocks alone cannot prove database locking.

---

## 10. Security basics to understand

- Passwords are hashed, not encrypted for later recovery and not stored as plaintext.
- JWT is an access credential; do not log or expose it unnecessarily.
- Authentication answers “who is making this request?”; authorization answers “is this user allowed to access this resource?”
- Every user-specific query must be scoped to the authenticated user.
- Validate request data on the server, even if the browser also validates it.
- Use parameterized SQL queries; do not concatenate untrusted input into SQL.
- Do not return secrets, password hashes, or raw database errors to the browser.
- The app is a demo and does not process real money; state that honestly in an interview.

---

## 11. API and data contracts

Use the exact API contract in the PRD. Payment processing outcomes (`SUCCESS`, `FAILED`, `FLAGGED`) return HTTP 200 with a consistent response containing `success`, `status`, `transaction_id`, `amount` (two-decimal string), `message`, and `idempotent_replay`; invalid requests use appropriate 4xx responses. Transaction detail route is `GET /api/transactions/<transaction_id>`; return 404 both for nonexistent records and records the current user cannot access. History is capped at 50 records per request. Do not add, rename, or change endpoints or response fields without approval.

For every API, document:

- HTTP method and endpoint
- Whether authentication is required
- Request fields and their types
- Validation rules
- Service operation
- Database reads/writes
- Successful response shape
- Error response shape and status code
- Frontend behavior for success and failure

Keep request/response examples aligned with the implementation. Do not invent API details if the PRD does not specify them; identify the gap and ask or propose a clearly labeled option.

---

## 12. Testing requirements

Test at least:

- Registration with valid and invalid data
- Duplicate email registration
- Login success and failure
- Missing/invalid JWT
- Access to another user's data
- Receiver lookup for found/not-found email
- Valid payment
- Invalid, zero, or negative amount
- Insufficient balance
- Flagged transactions under Fraud Rules 1, 2, and 3 (frequency, repeated receiver, amount > ₹10,000)
- Duplicate idempotency key / retry
- Rollback when an operation fails partway
- Concurrent payments that together exceed available balance (real MySQL, separate connections, threads, and a synchronization barrier; repeat the test)
- Same idempotency key reused with a different receiver/amount (409)
- Failed/flagged transactions excluded from receiver history and successful dashboard totals
- Registration rollback if account creation fails
- Fraud transaction/alert atomicity
- Strict amount parsing: reject numeric JSON values, exponent notation, NaN/Infinity, and more than two decimal places
- Dashboard and history showing persisted data

Use unit tests for service logic where appropriate and integration tests against MySQL for constraints, transaction behavior, rollback, and locking. Integration tests must use a separate database such as `paytrack_test`; destructive setup must refuse to run unless the configured database name ends in `_test`. Include a deliberate failure seam between debit and credit to prove rollback.

---

## 13. Antigravity strict working agreement

### No silent changes

Antigravity must not silently introduce, change, or remove:

- Features or flows
- Files/folders
- Database tables/columns/constraints
- API endpoints or response shapes
- Libraries, frameworks, packages, or tools
- Authentication, security, payment, or data-processing mechanisms
- Architecture or scope

Before any unapproved change, stop and:
1. Explain the proposed change.
2. Explain why the current approved design may be insufficient.
3. Give alternatives, including doing nothing/keeping current design.
4. Explain impacts on files, dependencies, database, APIs, complexity, learning, and testing.
5. Ask for explicit approval. Silence is not approval.

### Before each implementation

Antigravity must state:
- Feature being implemented and acceptance criteria.
- Files to create or modify.
- Request/data flow: source → validation → processing → storage → response/output.
- Concepts the owner should understand.
- Tests and failure cases to verify.

### After each implementation

Antigravity must state:
- Exactly what changed (file-by-file).
- How each file works.
- Inputs, processing, database effects, and outputs.
- Failure/edge cases.
- Tests run and their results.
- A short interview-ready explanation and likely basic questions.

Do not make unrelated edits. Do not hide core logic behind abstractions the owner cannot explain. If a design change is required to fix a problem, ask first.

**The owner's silence is not permission. Antigravity is a tutor and implementation assistant, not an independent product designer.**

---

## 14. Suggested build order

Build and understand one feature at a time. The exact day-by-day schedule may change, but do not skip the learning/verification gates.

1. Project setup, configuration, and database connection.
2. Database schema and constraints.
3. Registration and account creation.
4. Login, password hashing, and JWT authentication.
5. Authenticated profile/dashboard data.
6. Receiver lookup.
7. Payment service and basic payment path.
8. ACID transaction, rollback, and concurrency locks.
9. Idempotency.
10. Fraud flag rule and fraud alert record.
11. Transaction history.
12. Unit and MySQL integration tests.
13. Minimal frontend pages and API connection.
14. Basic responsive cleanup.
15. Deployment only as a final-stage optional extension.

At every step: understand it, run it, test it, explain it, then proceed.

---

## 15. Daily session routine

### Start of session
- Read this context file and the relevant PRD section.
- State today's one feature and its acceptance criteria.
- Ask Antigravity for its implementation plan and file list.
- Check for any unapproved addition before code is written.

### During the session
For each file/feature, record:
- What the file owns
- Why it exists
- Inputs and outputs
- Functions/classes/routes and their purpose
- Database queries and effects
- Dependencies and why they are needed
- Error paths
- How to test it
- How to explain it aloud

### End of session
Ask Antigravity to provide:
- A concise summary of the changes
- A file-by-file explanation
- Data flow and persistence details
- Tests run and unresolved issues
- Concepts to review
- 3–5 basic interview questions with concise answers
- A progress note for the next session

Do not claim a feature is complete if it has not been run and tested.

---

## 16. Interview explanation template

A concise project description:

> “PayTrack is a simulated transaction-tracking application built with Python Flask and MySQL. Users register and receive a demo balance, then can initiate simulated transfers to registered users. The backend validates the request and uses MySQL transactions, row locking, and idempotency to avoid partial or duplicate processing. Three behavior and value-based rules flag suspicious transfers (frequency, repeated receiver, and amounts exceeding ₹10,000) without moving funds. The frontend is intentionally minimal HTML, CSS, and JavaScript; it collects input and displays backend responses. It does not handle real money.”

Be transparent about what is implemented, what is tested, and what remains a demo limitation.

---

## 17. Completion definition

A feature is done only when:

- It matches the PRD and no unapproved additions were made.
- The owner understands the purpose of each changed file.
- The owner can explain data flow, validation, processing, storage, and response.
- Relevant tests pass and results are reported.
- Error and edge cases are considered.
- The feature works end-to-end where applicable.
- The owner can give a short, accurate interview explanation.

**Source of truth:** PRD + this context file. If they disagree, do not guess—surface the conflict and ask the owner which approved requirement to follow.


---

## 18. Final approved implementation clarifications

These clarifications are part of the approved baseline and resolve earlier ambiguity:

- **Dashboard summary:** one summary response includes current balance, successful sent/received totals, successful transaction count, and the latest five transactions.
- **No hard maximum transfer limit:** There is no fixed upper transaction amount limit rejecting requests; ₹10,000.00 is a fraud detection threshold (Rule 3), not a hard cap. Amounts are accepted as JSON strings matching `^\d+(\.\d{1,2})?$`; use Python `Decimal`. Serialize all money as two-decimal strings.
- **Payment outcome HTTP behavior:** HTTP 200 for processed `SUCCESS`, `FAILED`, and `FLAGGED`; use 4xx for invalid/auth/authorization/conflict outcomes. Same key with different receiver or amount is HTTP 409.
- **History visibility:** sender may see all own attempts; receiver sees only successful incoming transfers. Successful dashboard totals/count exclude failed and flagged attempts.
- **Transaction detail authorization:** return 404 for both missing and unauthorized transaction IDs to avoid disclosing existence.
- **Static frontend:** flat HTML files in `frontend/`, served by Flask same-origin. No Flask-CORS is needed. Protected page JavaScript redirects to login when no token exists, but only API-side JWT verification provides security.
- **JWT:** explicitly allow `HS256`, require expiry, reject missing/short secret, and keep debug mode off. Login for unknown emails uses a dummy hash verification to reduce timing differences. JWT remains a learnable, library-backed access-token feature; no need to implement cryptography.
- **Passwords:** Werkzeug password hashing, 8-character minimum and 128-character maximum. Avoid introducing another hashing dependency.
- **Frontend safety:** use `textContent` for untrusted displayed data, not `innerHTML`; do not calculate authoritative balances or payment outcomes in JavaScript.
- **Receiver lookup:** exact normalized email only; no partial search. Reject self-payment.
- **API/data safety:** use parameterized SQL; JSON amount must be a string (not a numeric JSON value), reject NaN/Infinity/exponent notation, and validate finite positive Decimal precision.
- **Deadlock handling:** bounded 1–2 retry for MySQL 1213; handle 1205 lock wait timeout without leaking database errors. Any retry uses the same idempotency key.
- **Known demo limitations:** no rate limiting, no account enumeration protections beyond consistent login timing, no token revocation; disclose these as limitations in README/interview discussion.
- **No `PENDING` status, no CORS package, and no PWA/deployment work until optional final stage.**
