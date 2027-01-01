"""A short weekly usage note: only when the service was really used, and easy to turn off."""
from datetime import datetime, timezone
from html import escape

import club
from maintenance import days_left
from menu import button, fa
from order_names import order_label
from reports import TEHRAN

GIB = 1024 ** 3
BATCH = 8
QUIET_BYTES = 100 * 1024 ** 2


async def wanted(store, user_id):
    row = await store.db.prepare('SELECT opted_out FROM weekly_reports WHERE user_id=?').bind(user_id).first()
    return not (row and row['opted_out'])


async def set_wanted(store, user_id, on):
    await store.db.prepare('INSERT INTO weekly_reports(user_id,opted_out) VALUES(?,?) '
                           'ON CONFLICT(user_id) DO UPDATE SET opted_out=excluded.opted_out').bind(user_id, int(not on)).run()


async def _report(user_id, store, settings):
    """(text, rows, total bytes) for the customer's active services."""
    result = await store.db.prepare(
        "SELECT o.id FROM orders o JOIN panel_clients p ON p.order_id=o.id WHERE o.buyer_id=? AND o.status='delivered' "
        "ORDER BY o.created_at DESC LIMIT 4").bind(user_id).run()
    lines, rows, total = [], [], 0
    for item in result.results:
        order = await store.get_order(item['id'])
        client = await store.panel_client(order['id'])
        user = await settings.panel.get_user(client['username'])
        total += user.used_bytes
        if user.status != 'active':
            continue
        left = days_left(user.expire)
        volume = (f'{fa(max(0, user.limit_bytes - user.current_bytes) / GIB, ",.1f")} گیگ مانده' if user.limit_bytes
                  else f'{fa(user.current_bytes / GIB, ",.1f")} گیگ مصرف (نامحدود)')
        days = f'، {fa(max(0, round(left)))} روز' if left is not None else ''
        lines.append(f'• <b>{escape(order_label(order))}</b>: {volume}{days}')
        rows.append([button(f'🔄 تمدید {order_label(order)[:20]}', f'renew:ask:{order["id"]}')])
    return lines, rows, total


async def send_weekly(store, telegram, settings, now=None):
    now = (now or datetime.now(timezone.utc)).astimezone(TEHRAN)
    cfg = await club.config(store)
    if not cfg['weekly_on'] or settings.panel is None or now.weekday() != cfg['weekly_day'] or not 11 <= now.hour < 21:
        return 0
    week = '{}-{:02d}'.format(*now.isocalendar()[:2])
    people = await store.db.prepare(
        "SELECT DISTINCT o.buyer_id AS user_id FROM orders o JOIN panel_clients p ON p.order_id=o.id "
        "LEFT JOIN weekly_reports w ON w.user_id=o.buyer_id WHERE o.status='delivered' "
        "AND COALESCE(w.opted_out,0)=0 AND COALESCE(w.last_week,'')<>? "
        "AND o.buyer_id NOT IN (SELECT user_id FROM blocked_users) "
        # Someone who just got a low-volume or expiry warning is left alone.
        "AND NOT EXISTS (SELECT 1 FROM usage_alerts a JOIN orders x ON x.id=a.order_id "
        "WHERE x.buyer_id=o.buyer_id AND a.sent_at>datetime('now','-2 days')) LIMIT ?").bind(week, BATCH).run()
    sent = 0
    for person in people.results:
        user_id = person['user_id']
        await store.db.prepare('INSERT INTO weekly_reports(user_id,last_week) VALUES(?,?) '
                               'ON CONFLICT(user_id) DO UPDATE SET last_week=excluded.last_week').bind(user_id, week).run()
        try:
            lines, rows, total = await _report(user_id, store, settings)
            before = (await store.db.prepare('SELECT last_used FROM weekly_reports WHERE user_id=?').bind(user_id).first())
            await store.db.prepare('UPDATE weekly_reports SET last_used=? WHERE user_id=?').bind(total, user_id).run()
            if not lines or total - before['last_used'] < QUIET_BYTES:
                continue
            await telegram.send_message(user_id, '📊 <b>گزارش هفتگی شما</b>\n\n' + '\n'.join(lines),
                                        {'inline_keyboard': rows + [[button('دیگر نفرست', 'wr:off')]]})
            sent += 1
        except Exception as error:
            print('weekly report failed:', type(error).__name__, error)
    return sent
