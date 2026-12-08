-- 001_create_notifications.sql
-- Create notifications table for database event alerts
USE conditional_engine;

CREATE TABLE IF NOT EXISTS notifications (
  notification_id   INT           PRIMARY KEY AUTO_INCREMENT,
  transaction_id    INT           NULL,
  account_id        INT           NULL,
  notification_type VARCHAR(50)   NOT NULL,
  title             VARCHAR(150)  NOT NULL,
  message           VARCHAR(500)  NOT NULL,
  is_read           BOOLEAN       NOT NULL DEFAULT FALSE,
  created_at        TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_notif_transaction 
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id) 
    ON DELETE SET NULL,
  CONSTRAINT fk_notif_account 
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) 
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_notifications_is_read ON notifications(is_read);
CREATE INDEX idx_notifications_account ON notifications(account_id);
CREATE INDEX idx_notifications_created ON notifications(created_at);
