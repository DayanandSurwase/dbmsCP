-- 003_create_transaction_triggers.sql
-- Automated database triggers for notifications and audit logging
USE conditional_engine;

DROP TRIGGER IF EXISTS trg_after_insert_transaction_rejected;
DROP TRIGGER IF EXISTS trg_after_insert_transaction_success;
DROP TRIGGER IF EXISTS trg_after_update_account_balance;
DROP TRIGGER IF EXISTS trg_after_update_contract_status;

DELIMITER //

-- Trigger 1: Rejected transaction notification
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
END//

-- Trigger 2: Successful transaction notification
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
END//

-- Trigger 3: Account balance activity log (detects change)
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
END//

-- Trigger 4: Contract status change (activation / deactivation in audit_logs)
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
END//

DELIMITER ;
