"""One friendly nudge to people who tried the service or let it lapse."""
from datetime import datetime, timezone
from html import escape

import club
from menu import button
from reports import TEHRAN

BATCH = 8
TRIAL_TEXT = ('🎁 <b>اکانت تست را امتحان کردید؟</b>\n\n'
              'اگر راضی بودید، اشتراک کامل با چند لمس آماده می‌شود.')
ENDED_TEXT = ('👋 <b>جای شما خالی است</b>\n\n'
              'سرویس‌تان تمام شده است؛ هر وقت خواستید دوباره وصل شوید.')


async def _candidates(store):
    trial = await store.db.prepare(
        "SELECT t.user_id AS user_id, 'trial' AS kind, 'first' AS ref FROM trial_accounts t "
        "WHERE t.created_at<=datetime('now','-20 hours') AND t.created_at>datetime('now','-7 days') "
        "AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.buyer_id=t.user_id) "
        "AND NOT EXISTS (SELECT 1 FROM reminders_sent r WHERE r.user_id=t.user_id AND r.kind='trial') "
        "AND t.user_id NOT IN (SELECT user_id FROM blocked_users) LIMIT ?"
    ).bind(BATCH).run()
    ended = await store.db.prepare(
        "SELECT o.buyer_id AS user_id, 'ended' AS kind, o.id AS ref FROM usage_alerts a "
        "JOIN orders o ON o.id=a.order_id "
        "WHERE a.kind='ended' AND a.sent_at<=datetime('now','-3 days') AND a.sent_at>datetime('now','-14 days') "
        "AND NOT EXISTS (SELECT 1 FROM orders n WHERE n.buyer_id=o.buyer_id AND n.created_at>a.sent_at) "
        "AND NOT EXISTS (SELECT 1 FROM renewals w WHERE w.order_id=o.id AND w.created_at>a.sent_at) "
        "AND NOT EXISTS (SELECT 1 FROM reminders_sent r WHERE r.user_id=o.buyer_id AND r.kind='ended' AND r.ref=o.id) "
        "AND o.buyer_id NOT IN (SELECT user_id FROM blocked_users) LIMIT ?"
    ).bind(BATCH).run()
    offered = (await club.config(store))['comeback_on']  # The personal offer replaces this nudge.
    return [*([] if offered else trial.results), *ended.results][:BATCH]


async def send_reminders(store, telegram, settings, now=None):
    now = now or datetime.now(timezone.utc)
    if not settings.sales_open or not 10 <= now.astimezone(TEHRAN).hour < 21:
        return 0
    sent = 0
    for row in await _candidates(store):
        claimed = await store.db.prepare(
            'INSERT OR IGNORE INTO reminders_sent(user_id,kind,ref) VALUES(?,?,?)'
        ).bind(row['user_id'], row['kind'], row['ref']).run()
        if not claimed.meta.changes:
            continue
        action = (button('🔄 تمدید اشتراک', f'renew:ask:{row["ref"]}', 'success') if row['kind'] == 'ended'
                  else button('⚡ دیدن پلن‌ها', 'menu:plans', 'primary'))
        try:
            await telegram.send_message(row['user_id'], ENDED_TEXT if row['kind'] == 'ended' else TRIAL_TEXT,
                                        {'inline_keyboard': [[action]]})
            sent += 1
        except Exception as error:
            print('reminder failed:', type(error).__name__, error)
    return sent


async def send_unpaid(store, telegram, settings):
    """Half an hour after an order with no receipt, once."""
    if not settings.sales_open:
        return 0
    rows = await store.db.prepare(
        "SELECT o.id,o.buyer_id,o.plan_name,o.amount_toman FROM orders o WHERE o.status='awaiting_receipt' "
        "AND o.cancelled_at IS NULL AND o.receipt_file_id IS NULL AND o.created_at<=datetime('now','-30 minutes') "
        "AND o.created_at>datetime('now','-1 day') "
        "AND NOT EXISTS (SELECT 1 FROM reminders_sent r WHERE r.user_id=o.buyer_id AND r.kind='unpaid' AND r.ref=o.id) "
        "AND o.buyer_id NOT IN (SELECT user_id FROM blocked_users) ORDER BY o.created_at DESC LIMIT ?"
    ).bind(BATCH).run()
    sent = 0
    for row in rows.results:
        claimed = await store.db.prepare(
            "INSERT OR IGNORE INTO reminders_sent(user_id,kind,ref) VALUES(?,'unpaid',?)"
        ).bind(row['buyer_id'], row['id']).run()
        if not claimed.meta.changes:
            continue
        try:
            await telegram.send_message(row['buyer_id'],
                f'🙂 سفارش <b>{escape(str(row["plan_name"]))}</b> هنوز منتظر رسید است.\nعکس رسید را همین‌جا بفرستید.',
                {'inline_keyboard': [[button('💳 دیدن شماره کارت', f'pay:{row["id"]}', 'success')],
                                     [button('انصراف از سفارش', f'cancel:ask:{row["id"]}')]]})
            sent += 1
        except Exception as error:
            print('unpaid reminder failed:', type(error).__name__)
    return sent
