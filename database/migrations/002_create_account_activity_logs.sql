-- 002_create_account_activity_logs.sql
-- Create account_activity_logs table to track balance deltas
USE conditional_engine;

CREATE TABLE IF NOT EXISTS account_activity_logs (
  log_id        INT           PRIMARY KEY AUTO_INCREMENT,
  account_id    INT           NOT NULL,
  old_balance   DECIMAL(12,2) NOT NULL,
  new_balance   DECIMAL(12,2) NOT NULL,
  change_amount DECIMAL(12,2) NOT NULL,
  created_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_activity_account 
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) 
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_activity_account ON account_activity_logs(account_id);
CREATE INDEX idx_activity_created ON account_activity_logs(created_at);
