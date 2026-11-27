# PayTrack — Technical Interview Preparation Guide (Day 7: Dashboard, History, Pagination & Detail Authorization)

This guide contains all core interview questions, deep conceptual explanations, architectural justifications, code snippets, and model answers covering **Day 7 (Dashboard Metrics, Sent/Received History, Pagination Guardrails, and Authorized Detail Access)** for your Dell Technologies Software Engineering Intern interview.

---

## Table of Contents
1. [Day 7 Core Theme: Information Security, Data Exposure & Financial Integrity](#day-7-core-theme-information-security-data-exposure--financial-integrity)
2. [Financial Ledger Integrity: Why Dashboard Totals Exclude Non-Success Transactions](#financial-ledger-integrity-why-dashboard-totals-exclude-non-success-transactions)
3. [Asymmetric Visibility: Sender vs. Receiver History Rules](#asymmetric-visibility-sender-vs-receiver-history-rules)
4. [Security & Information Disclosure: Why 404 Instead of 403?](#security--information-disclosure-why-404-instead-of-403)
5. [Backend vs. Frontend Authorization ("Hiding a Button is Not Security")](#backend-vs-frontend-authorization-hiding-a-button-is-not-security)
6. [Pagination Guardrails & Stable Ordering](#pagination-guardrails--stable-ordering)
7. [Quick-Fire Summary for Mock Interviews (Day 7)](#quick-fire-summary-for-mock-interviews-day-7)

---

## Day 7 Core Theme: Information Security, Data Exposure & Financial Integrity

In financial software, exposing the right data to the right party is just as critical as preventing race conditions. A banking dashboard must present an uncompromised audit trail without leaking information to unauthorized users.

---

## Financial Ledger Integrity: Why Dashboard Totals Exclude Non-Success Transactions

### Q1. Why must dashboard totals (`total_sent` and `total_received`) strictly exclude `FAILED` and `FLAGGED` transfers?
- **The Financial Principle:**
  - `FAILED` transactions (e.g., insufficient balance) and `FLAGGED` transactions (halted by fraud detection) **never moved money**.
  - No balances were debited, and no accounts were credited.
- **The Bug if Included:**
  - If Alice attempts to transfer ₹50,000 with a balance of ₹10,000, the transfer fails.
  - If the dashboard summed all transaction rows, it would report:
    `"Total Sent: ₹50,000.00"` while Alice's balance remains `"₹10,000.00"`.
  - This violates fundamental accounting principles: **The sum of money moved in totals must reconcile with actual debits and credits on the account balance.**
- **PayTrack SQL Implementation (`repositories/transaction_repository.py`):**
  ```sql
  -- Strictly filter for status = 'SUCCESS'
  SELECT COALESCE(SUM(amount), 0.00) AS total_sent, COUNT(*) AS count_sent
  FROM transactions
  WHERE sender_user_id = %s AND status = 'SUCCESS';
  ```

---

## Asymmetric Visibility: Sender vs. Receiver History Rules

### Q2. What are the asymmetric visibility rules in PayTrack, and why does a receiver only see `SUCCESS` transfers?
- **The Business & Security Context:**
  - **Sender Visibility:** The sender initiated the transfer and needs complete transparency. If their payment failed due to insufficient funds (`FAILED`) or was held for suspicious activity (`FLAGGED`), the sender needs to see this on their statement to understand why their balance was unchanged or why the recipient has not received the funds.
  - **Receiver Visibility:** The receiver only receives funds when a payment actually succeeds.
- **Why Receivers Must Never See `FAILED` or `FLAGGED` Attempts:**
  1. **Fraud Prevention & Social Engineering:** A scammer could repeatedly initiate fake ₹10,000 transfers with zero balance to make the receiver believe money is "on the way" or "processing" to trick them into releasing goods.
  2. **Confidentiality:** Alice's insufficient funds or internal fraud flags are private financial details between Alice and the bank. Exposing them to Bob violates customer privacy.
- **PayTrack Architecture:**
  - `GET /api/transactions/sent`: Returns `SUCCESS`, `FAILED`, and `FLAGGED` records initiated by the authenticated user.
  - `GET /api/transactions/received`: Employs a strict database filter `WHERE receiver_user_id = %s AND status = 'SUCCESS'`. Non-success attempts never reach the receiver.

---

## Security & Information Disclosure: Why 404 Instead of 403?

### Q3. Why does `GET /api/transactions/<transaction_id>` return HTTP 404 (Not Found) instead of HTTP 403 (Forbidden) when an unauthorized user attempts to view a transaction?
- **The Vulnerability (Resource / ID Enumeration & Oracle Attack):**
  - Suppose transaction IDs are auto-incrementing integers (`101`, `102`, `103`...).
  - If Eve (an attacker) requests `/api/transactions/105`:
    - If the server returns **`403 Forbidden`**, Eve learns: *"Transaction 105 definitely exists in the system, but I don't own it."*
    - If the server returns **`404 Not Found`**, Eve learns: *"Transaction 105 does not exist (or doesn't exist for me)."*
- **Information Leakage via 403:**
  - An attacker can sequentially probe `/api/transactions/1` to `/api/transactions/100000`. By counting `403` vs `404` responses, they can measure total transaction volume, transaction creation rates, and infer business activity—even without reading transaction contents!
- **The PayTrack Defense-in-Depth Solution:**
  - Treat unauthorized access and non-existent records **identically** by returning **HTTP 404 Not Found** with `"Transaction not found."`:
  ```python
  if not is_sender:
      if not is_receiver or tx["status"] != "SUCCESS":
          return None, "Transaction not found.", 404
  ```
  - An attacker cannot tell the difference between an invalid ID and another user's private transaction.

---

## Backend vs. Frontend Authorization ("Hiding a Button is Not Security")

### Q4. In a technical interview, how do you explain why hiding UI buttons or links is not real security?
- **Client-Side Illusion:**
  - A frontend developer might write JavaScript: `if (!user.isAuthorized) detailButton.style.display = 'none';`.
  - While this provides a clean user interface, it provides **zero security**.
- **The Attack Vector:**
  - Any user can open Chrome DevTools, inspect network traffic, copy the `fetch` request or JWT token, and send direct HTTP requests via `curl` or Postman to `/api/transactions/123`.
  - If the backend blindly trusts the request or lacks ownership verification, the unauthorized user can view or manipulate data.
- **PayTrack Standard (Zero Trust Backend):**
  - The frontend is considered an untrusted public client.
  - Every protected route extracts user identity strictly from the cryptographically verified JWT (`g.current_user_id`).
  - The service layer performs explicit database authorization checks on every single request:
    `if tx.sender_user_id != current_user and tx.receiver_user_id != current_user: abort(404)`.

---

## Pagination Guardrails & Stable Ordering

### Q5. How does PayTrack handle pagination and prevent Denial-of-Service (DoS)?
- **Unbounded Queries Hazard:**
  - If an active user has 100,000 transactions and calls `GET /api/transactions`, executing `SELECT * FROM transactions WHERE sender_user_id = 1` fetches all 100,000 rows into server memory.
  - This exhausts Flask worker RAM, saturates database network bandwidth, and leads to server crashes (OOM).
- **PayTrack Defense (`services/transaction_service.py`):**
  1. **Enforced Limit Capping:**
     ```python
     MAX_PAGE_LIMIT = 50
     limit = min(int(limit_param), MAX_PAGE_LIMIT)
     ```
     Even if a malicious or bugged client requests `?limit=100000`, the server clamps it to `50`.
  2. **Safe Input Sanitization:**
     Non-integer, negative, or zero page values automatically fall back to `page = 1` and `limit = 10`.
  3. **Stable Sorting:**
     ```sql
     ORDER BY created_at DESC, transaction_id DESC
     ```
     Tying timestamp with `transaction_id DESC` guarantees deterministic row ordering. Without the primary key tie-breaker, records created in the exact same second can switch positions between page 1 and page 2, resulting in missing or duplicate items across pages.

---

## Quick-Fire Summary for Mock Interviews (Day 7)

| Interview Question | 10-Second Executive Summary |
| :--- | :--- |
| *Why exclude FAILED/FLAGGED from dashboard totals?* | Non-success transactions never moved money; including them produces false totals that fail balance reconciliation. |
| *What is asymmetric transaction visibility?* | Senders see all attempts (to understand outcomes); receivers see SUCCESS only (to prevent fraud and protect sender privacy). |
| *Why return 404 instead of 403 on unauthorized details?* | 403 confirms the resource exists (information leakage); 404 prevents ID enumeration and volume estimation attacks. |
| *Why isn't hiding a UI button sufficient security?* | Attackers can bypass the UI entirely and send HTTP requests directly using `curl` or DevTools; the backend must enforce authorization. |
| *Why cap pagination at 50 records?* | Prevents Denial of Service (DoS) and out-of-memory crashes from fetching massive datasets in one query. |
| *Why order by `created_at DESC, transaction_id DESC`?* | Stable sorting: if two transactions share the exact same timestamp, `transaction_id DESC` ensures deterministic pagination without duplicate or skipped rows. |
| *Why format money as a two-decimal string?* | Standardizes currency serialization, preserves exact cent precision, and prevents binary floating-point formatting bugs in client browsers. |
