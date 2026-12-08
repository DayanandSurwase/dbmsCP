"""
tests/test_triggers_notifications.py
Unit tests for MySQL triggers and notification endpoints.
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import app
from config import DB_TEST_NAME
from database import get_connection
from transaction_engine import execute_transfer
from migrate import apply_migrations


class TestTriggersAndNotifications(unittest.TestCase):
    def setUp(self):
        # Ensure schema & migrations applied to test db
        apply_migrations(DB_TEST_NAME)

        self.conn = get_connection(DB_TEST_NAME)
        cur = self.conn.cursor()

        # Clean tables
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for tbl in ("notifications", "account_activity_logs", "audit_logs",
                    "transactions", "contract_conditions", "contracts", "accounts"):
            cur.execute(f"TRUNCATE TABLE {tbl}")
        cur.execute("SET FOREIGN_KEY_CHECKS=1")

        # Insert Alice (₹5,000) and Bob (₹2,000)
        cur.execute("INSERT INTO accounts (account_name, balance) VALUES (%s, %s)", ("Alice", "5000.00"))
        self.alice_id = cur.lastrowid

        cur.execute("INSERT INTO accounts (account_name, balance) VALUES (%s, %s)", ("Bob", "2000.00"))
        self.bob_id = cur.lastrowid

        # Insert Contract (min 1000, max 5000, active)
        cur.execute(
            """INSERT INTO contracts 
               (contract_name, description, min_sender_balance, max_transfer_amount, is_active)
               VALUES (%s, %s, %s, %s, %s)""",
            ("Standard Contract", "Test rules", "1000.00", "5000.00", True)
        )
        self.contract_id = cur.lastrowid

        self.conn.commit()
        cur.close()

        app.config['DATABASE'] = DB_TEST_NAME
        app.config['TESTING'] = True
        self.client = app.test_client()

    def tearDown(self):
        cur = self.conn.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for tbl in ("notifications", "account_activity_logs", "audit_logs",
                    "transactions", "contract_conditions", "contracts", "accounts"):
            cur.execute(f"TRUNCATE TABLE {tbl}")
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        self.conn.commit()
        cur.close()
        self.conn.close()

    def test_01_successful_transaction_trigger(self):
        """Successful transfer triggers a TRANSACTION_SUCCESS notification."""
        result = execute_transfer(self.alice_id, self.bob_id, self.contract_id, 1000, db_name=DB_TEST_NAME)
        self.assertEqual(result["status"], "SUCCESS")

        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM notifications WHERE transaction_id = %s", (result["transaction_id"],))
        notifs = cur.fetchall()
        cur.close()

        self.assertEqual(len(notifs), 1)
        notif = notifs[0]
        self.assertEqual(notif["notification_type"], "TRANSACTION_SUCCESS")
        self.assertEqual(notif["account_id"], self.alice_id)
        self.assertFalse(bool(notif["is_read"]))
        self.assertIn("1,000.00", notif["message"])

    def test_02_rejected_transaction_trigger(self):
        """Rejected transfer triggers a TRANSACTION_REJECTED notification."""
        result = execute_transfer(self.alice_id, self.bob_id, self.contract_id, 4500, db_name=DB_TEST_NAME)
        # Alice only has 5000, 5000-4500 = 500 < 1000 min balance -> REJECTED
        self.assertEqual(result["status"], "REJECTED")

        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM notifications WHERE transaction_id = %s", (result["transaction_id"],))
        notifs = cur.fetchall()
        cur.close()

        self.assertEqual(len(notifs), 1)
        notif = notifs[0]
        self.assertEqual(notif["notification_type"], "TRANSACTION_REJECTED")
        self.assertEqual(notif["account_id"], self.alice_id)
        self.assertIn("rejected", notif["title"].lower())
        self.assertIn("4,500.00", notif["message"])

    def test_03_account_balance_activity_log_trigger(self):
        """Balance changes trigger account_activity_logs entries with exact old and new balance."""
        cur = self.conn.cursor(dictionary=True)
        # Update balance
        cur.execute("UPDATE accounts SET balance = balance + 500.00 WHERE account_id = %s", (self.alice_id,))
        self.conn.commit()

        cur.execute("SELECT * FROM account_activity_logs WHERE account_id = %s", (self.alice_id,))
        logs = cur.fetchall()
        self.assertEqual(len(logs), 1)
        log = logs[0]
        self.assertEqual(Decimal(str(log["old_balance"])), Decimal("5000.00"))
        self.assertEqual(Decimal(str(log["new_balance"])), Decimal("5500.00"))
        self.assertEqual(Decimal(str(log["change_amount"])), Decimal("500.00"))

        # Unchanged balance update should NOT trigger new entry
        cur.execute("UPDATE accounts SET balance = balance WHERE account_id = %s", (self.alice_id,))
        self.conn.commit()

        cur.execute("SELECT * FROM account_activity_logs WHERE account_id = %s", (self.alice_id,))
        logs_after = cur.fetchall()
        self.assertEqual(len(logs_after), 1)  # Count remains 1!
        cur.close()

    def test_04_contract_status_change_trigger(self):
        """Toggling contract is_active triggers an entry in audit_logs."""
        cur = self.conn.cursor(dictionary=True)
        # Change status from True to False
        cur.execute("UPDATE contracts SET is_active = FALSE WHERE contract_id = %s", (self.contract_id,))
        self.conn.commit()

        cur.execute("SELECT * FROM audit_logs WHERE action = 'CONTRACT_STATUS_CHANGE'")
        audits = cur.fetchall()
        self.assertEqual(len(audits), 1)
        self.assertIn("ACTIVE to INACTIVE", audits[0]["details"])

        # Update without changing is_active should NOT add another audit log
        cur.execute("UPDATE contracts SET description = 'Updated description' WHERE contract_id = %s", (self.contract_id,))
        self.conn.commit()

        cur.execute("SELECT * FROM audit_logs WHERE action = 'CONTRACT_STATUS_CHANGE'")
        audits_after = cur.fetchall()
        self.assertEqual(len(audits_after), 1)
        cur.close()

    def test_05_trigger_rollback_atomicity(self):
        """Trigger-generated rows roll back when the parent transaction is rolled back."""
        cur = self.conn.cursor()
        self.conn.start_transaction()

        cur.execute("UPDATE accounts SET balance = 9999.00 WHERE account_id = %s", (self.alice_id,))
        # Trigger should have inserted into account_activity_logs in this transaction
        cur.execute("SELECT COUNT(*) FROM account_activity_logs WHERE account_id = %s", (self.alice_id,))
        (count_in_tx,) = cur.fetchone()
        self.assertEqual(count_in_tx, 1)

        # Rollback parent transaction
        self.conn.rollback()

        # Activity log must now be 0
        cur.execute("SELECT COUNT(*) FROM account_activity_logs WHERE account_id = %s", (self.alice_id,))
        (count_after_rollback,) = cur.fetchone()
        self.assertEqual(count_after_rollback, 0)
        cur.close()

    def test_06_notifications_api_endpoints(self):
        """Test GET notifications, unread count, and PATCH mark-read / read-all."""
        # Generate 2 transactions (1 success, 1 rejected)
        execute_transfer(self.alice_id, self.bob_id, self.contract_id, 1000, db_name=DB_TEST_NAME)
        execute_transfer(self.alice_id, self.bob_id, self.contract_id, 4500, db_name=DB_TEST_NAME)

        # 1. Unread count
        res = self.client.get('/api/notifications/unread-count')
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.get_json()["unread_count"], 2)

        # 2. List notifications
        res = self.client.get('/api/notifications')
        self.assertEqual(res.status_code, 200)
        notifs = res.get_json()
        self.assertGreaterEqual(len(notifs), 2)
        first_id = notifs[0]["notification_id"]

        # 3. Mark single as read
        patch_res = self.client.patch(f'/api/notifications/{first_id}/read')
        self.assertEqual(patch_res.status_code, 200)
        self.assertTrue(patch_res.get_json()["success"])

        # 4. Mark all as read
        patch_all_res = self.client.patch('/api/notifications/read-all')
        self.assertEqual(patch_all_res.status_code, 200)
        self.assertTrue(patch_all_res.get_json()["success"])

        # Unread count should now be 0
        res_zero = self.client.get('/api/notifications/unread-count')
        self.assertEqual(res_zero.get_json()["unread_count"], 0)


if __name__ == '__main__':
    unittest.main()
