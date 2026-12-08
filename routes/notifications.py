import logging
from flask import Blueprint, jsonify, request
from database import get_connection

logger = logging.getLogger(__name__)

notifications_bp = Blueprint('notifications', __name__, url_prefix='/api')


def _serialize_notification(row, columns):
    notif = dict(zip(columns, row))
    if 'is_read' in notif:
        notif['is_read'] = bool(notif['is_read'])
    if notif.get('created_at') and hasattr(notif['created_at'], 'isoformat'):
        notif['created_at'] = notif['created_at'].isoformat()
    return notif


@notifications_bp.route('/notifications', methods=['GET'])
def list_notifications():
    account_id = request.args.get('account_id', type=int)
    is_read_arg = request.args.get('is_read')
    limit = request.args.get('limit', 50, type=int)
    if limit > 200:
        limit = 200

    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        sql = (
            "SELECT notification_id, transaction_id, account_id, "
            "notification_type, title, message, is_read, created_at "
            "FROM notifications"
        )
        conditions = []
        params = []

        if account_id is not None:
            conditions.append("account_id = %s")
            params.append(account_id)

        if is_read_arg is not None and is_read_arg != '':
            is_read_bool = is_read_arg.lower() in ('true', '1', 'yes')
            conditions.append("is_read = %s")
            params.append(is_read_bool)

        if conditions:
            sql += " WHERE " + " AND ".join(conditions)

        sql += " ORDER BY created_at DESC, notification_id DESC LIMIT %s"
        params.append(limit)

        cursor.execute(sql, params)
        columns = [d[0] for d in cursor.description]
        notifications = [_serialize_notification(r, columns) for r in cursor.fetchall()]
        cursor.close()
        return jsonify(notifications)
    except Exception as exc:
        logger.error('list_notifications error: %s', exc, exc_info=True)
        return jsonify({'error': 'Failed to retrieve notifications'}), 500
    finally:
        if conn:
            conn.close()


@notifications_bp.route('/notifications/unread-count', methods=['GET'])
def get_unread_count():
    account_id = request.args.get('account_id', type=int)
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        sql = "SELECT COUNT(*) FROM notifications WHERE is_read = FALSE"
        params = []
        if account_id is not None:
            sql += " AND account_id = %s"
            params.append(account_id)

        cursor.execute(sql, params)
        (count,) = cursor.fetchone()
        cursor.close()
        return jsonify({'unread_count': int(count)})
    except Exception as exc:
        logger.error('get_unread_count error: %s', exc, exc_info=True)
        return jsonify({'error': 'Failed to get unread count'}), 500
    finally:
        if conn:
            conn.close()


@notifications_bp.route('/notifications/<int:notification_id>/read', methods=['PATCH'])
def mark_as_read(notification_id):
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE notifications SET is_read = TRUE WHERE notification_id = %s",
            (notification_id,)
        )
        if cursor.rowcount == 0:
            cursor.close()
            return jsonify({'error': 'Notification not found'}), 404
        conn.commit()
        cursor.close()
        return jsonify({'success': True, 'notification_id': notification_id})
    except Exception as exc:
        logger.error('mark_as_read error: %s', exc, exc_info=True)
        if conn:
            conn.rollback()
        return jsonify({'error': 'Failed to update notification'}), 500
    finally:
        if conn:
            conn.close()


@notifications_bp.route('/notifications/read-all', methods=['PATCH'])
def mark_all_as_read():
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE notifications SET is_read = TRUE WHERE is_read = FALSE")
        updated = cursor.rowcount
        conn.commit()
        cursor.close()
        return jsonify({'success': True, 'updated_count': updated})
    except Exception as exc:
        logger.error('mark_all_as_read error: %s', exc, exc_info=True)
        if conn:
            conn.rollback()
        return jsonify({'error': 'Failed to mark all as read'}), 500
    finally:
        if conn:
            conn.close()
