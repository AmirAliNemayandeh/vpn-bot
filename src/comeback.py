"""A personal, short-lived code for someone who tried the service and did not buy."""
import secrets
from datetime import datetime, timezone

import club
from menu import button, fa
from reports import TEHRAN

BATCH = 8


async def send_offers(store, telegram, settings, now=None):
    now = now or datetime.now(timezone.utc)
    cfg = await club.config(store)
    if not cfg['comeback_on'] or not settings.sales_open or not 10 <= now.astimezone(TEHRAN).hour < 21:
        return 0
    people = await store.db.prepare(
        "SELECT t.user_id FROM trial_accounts t WHERE t.created_at<=datetime('now',?) "
        "AND t.created_at>datetime('now','-14 days') "
        "AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.buyer_id=t.user_id AND o.status<>'rejected' AND o.cancelled_at IS NULL) "
        "AND NOT EXISTS (SELECT 1 FROM reminders_sent r WHERE r.user_id=t.user_id AND r.kind='comeback') "
        "AND t.user_id NOT IN (SELECT user_id FROM blocked_users) LIMIT ?"
    ).bind(f'-{cfg["comeback_delay"]} hours', BATCH).run()
    sent = 0
    for row in people.results:
        user_id = row['user_id']
        claimed = await store.db.prepare("INSERT OR IGNORE INTO reminders_sent(user_id,kind,ref) VALUES(?,'comeback','first')"
                                         ).bind(user_id).run()
        if not claimed.meta.changes:
            continue
        code, hours, percent = 'GO' + secrets.token_hex(4).upper(), cfg['comeback_valid'], cfg['comeback_percent']
        await store.db.batch([
            store.db.prepare("INSERT INTO discount_codes(code,percent,max_uses,expires_at,admin_id) "
                             "VALUES(?,?,1,datetime('now',?),?)").bind(code, percent, f'+{hours} hours', settings.admin_id),
            store.db.prepare('INSERT INTO code_owners(code,user_id) VALUES(?,?)').bind(code, user_id),
            store.db.prepare('INSERT OR IGNORE INTO user_discounts(user_id,code) VALUES(?,?)').bind(user_id, code),
        ])
        try:
            await telegram.send_message(user_id,
                f'🎁 <b>{fa(percent)}٪ تخفیف، فقط برای شما</b>\n\nتا <b>{fa(hours)} ساعت</b> روی اولین خرید خودکار اعمال می‌شود.',
                {'inline_keyboard': [[button('⚡ دیدن پلن‌ها', 'menu:plans', 'success')]]})
            sent += 1
        except Exception as error:
            print('comeback offer failed:', type(error).__name__, error)
    return sent
