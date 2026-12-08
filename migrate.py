"""
migrate.py
Applies database migrations safely to a specified database or default DB.
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import DB_NAME, DB_TEST_NAME
from database import get_connection

def apply_migrations(target_db=None):
    db_to_use = target_db or DB_NAME
    conn = get_connection(db_to_use)
    cursor = conn.cursor()

    # 1. notifications table
    cursor.execute("""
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
    """)

    for idx_stmt in [
        "CREATE INDEX idx_notifications_is_read ON notifications(is_read)",
        "CREATE INDEX idx_notifications_account ON notifications(account_id)",
        "CREATE INDEX idx_notifications_created ON notifications(created_at)"
    ]:
        try:
            cursor.execute(idx_stmt)
            conn.commit()
        except Exception as e:
            if "duplicate key name" in str(e).lower() or "already exists" in str(e).lower():
                conn.rollback()
            else:
                conn.rollback()

    # 2. account_activity_logs table
    cursor.execute("""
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
    """)

    for idx_stmt in [
        "CREATE INDEX idx_activity_account ON account_activity_logs(account_id)",
        "CREATE INDEX idx_activity_created ON account_activity_logs(created_at)"
    ]:
        try:
            cursor.execute(idx_stmt)
            conn.commit()
        except Exception as e:
            if "duplicate key name" in str(e).lower() or "already exists" in str(e).lower():
                conn.rollback()
            else:
                conn.rollback()

    # 3. Triggers
    triggers = [
        ("DROP TRIGGER IF EXISTS trg_after_insert_transaction_rejected", None),
        ("DROP TRIGGER IF EXISTS trg_after_insert_transaction_success", None),
        ("DROP TRIGGER IF EXISTS trg_after_update_account_balance", None),
        ("DROP TRIGGER IF EXISTS trg_after_update_contract_status", None),
        (
            """
            CREATE TRIGGER trg_after_insert_transaction_rejected
            AFTER INSERT ON transactions
            FOR EACH ROW
            BEGIN
                IF NEW.status = 'REJECTED' THEN
                    INSERT INTO notifications (
                        transaction_id,
                        account_id,
                        notification_type,
                        title,
                        message
                    ) VALUES (
                        NEW.transaction_id,
                        NEW.sender_id,
                        'TRANSACTION_REJECTED',
                        'Transaction Rejected',
                        CONCAT(
                            'Transfer of ₹', FORMAT(NEW.amount, 2), 
                            ' to Account #', NEW.receiver_id, 
                            ' was rejected. Reason: ', COALESCE(NEW.message, 'Condition violation')
                        )
                    );
                END IF;
            END
            """,
            "trg_after_insert_transaction_rejected"
        ),
        (
            """
            CREATE TRIGGER trg_after_insert_transaction_success
            AFTER INSERT ON transactions
            FOR EACH ROW
            BEGIN
                IF NEW.status = 'SUCCESS' THEN
                    INSERT INTO notifications (
                        transaction_id,
                        account_id,
                        notification_type,
                        title,
                        message
                    ) VALUES (
                        NEW.transaction_id,
                        NEW.sender_id,
                        'TRANSACTION_SUCCESS',
                        'Transaction Successful',
                        CONCAT(
                            'Transfer of ₹', FORMAT(NEW.amount, 2), 
                            ' to Account #', NEW.receiver_id, 
                            ' completed successfully.'
                        )
                    );
                END IF;
            END
            """,
            "trg_after_insert_transaction_success"
        ),
        (
            """
            CREATE TRIGGER trg_after_update_account_balance
            AFTER UPDATE ON accounts
            FOR EACH ROW
            BEGIN
                IF NEW.balance <> OLD.balance THEN
                    INSERT INTO account_activity_logs (
                        account_id,
                        old_balance,
                        new_balance,
                        change_amount
                    ) VALUES (
                        NEW.account_id,
                        OLD.balance,
                        NEW.balance,
                        NEW.balance - OLD.balance
                    );
                END IF;
            END
            """,
            "trg_after_update_account_balance"
        ),
        (
            """
            CREATE TRIGGER trg_after_update_contract_status
            AFTER UPDATE ON contracts
            FOR EACH ROW
            BEGIN
                IF NEW.is_active <> OLD.is_active THEN
                    INSERT INTO audit_logs (
                        transaction_id,
                        action,
                        details
                    ) VALUES (
                        NULL,
                        'CONTRACT_STATUS_CHANGE',
                        CONCAT(
                            'Contract "', NEW.contract_name, 
                            '" (ID: ', NEW.contract_id, ') status changed from ',
                            IF(OLD.is_active, 'ACTIVE', 'INACTIVE'), 
                            ' to ', 
                            IF(NEW.is_active, 'ACTIVE', 'INACTIVE')
                        )
                    );
                END IF;
            END
            """,
            "trg_after_update_contract_status"
        ),
    ]

    for stmt, name in triggers:
        cursor.execute(stmt)
        conn.commit()

    conn.commit()
    cursor.close()
    conn.close()

if __name__ == "__main__":
    apply_migrations(DB_NAME)
    apply_migrations(DB_TEST_NAME)
    print("Migrations applied successfully.")
