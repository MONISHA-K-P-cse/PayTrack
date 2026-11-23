-- PayTrack Database Schema
-- Target: MySQL 8.0.16+ (InnoDB, utf8mb4, UTC timestamps)
-- All financial references use ON DELETE RESTRICT to preserve audit integrity.

-- Table 1: users
-- Stores user identity and authentication credentials.
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table 2: accounts
-- Stores simulated account balances. Exactly one account per user.
CREATE TABLE IF NOT EXISTS accounts (
    account_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    balance DECIMAL(12, 2) NOT NULL DEFAULT 10000.00,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_accounts_user
        FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_balance_non_negative
        CHECK (balance >= 0.00)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table 3: transactions
-- Stores all transfer attempts (SUCCESS, FAILED, FLAGGED).
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    sender_user_id INT NOT NULL,
    receiver_user_id INT NOT NULL,
    amount DECIMAL(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    idempotency_key VARCHAR(100) NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_transactions_sender
        FOREIGN KEY (sender_user_id) REFERENCES users(user_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_transactions_receiver
        FOREIGN KEY (receiver_user_id) REFERENCES users(user_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_positive_amount
        CHECK (amount > 0.00),
    CONSTRAINT chk_valid_status
        CHECK (status IN ('SUCCESS', 'FAILED', 'FLAGGED')),
    CONSTRAINT chk_distinct_parties
        CHECK (sender_user_id <> receiver_user_id),
    CONSTRAINT uq_sender_idempotency
        UNIQUE (sender_user_id, idempotency_key),
    INDEX idx_sender_history (sender_user_id, created_at),
    INDEX idx_receiver_history (receiver_user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table 4: fraud_alerts
-- Records alerts for FLAGGED transactions. Maximum one alert per transaction.
CREATE TABLE IF NOT EXISTS fraud_alerts (
    fraud_alert_id INT AUTO_INCREMENT PRIMARY KEY,
    transaction_id INT NOT NULL UNIQUE,
    reason VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_fraud_alerts_transaction
        FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id)
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
