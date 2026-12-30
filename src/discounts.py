"""Percentage codes for new purchases; one use per customer."""
import re

from menu import fa

# An order that was cancelled or rejected gives its use back.
USED = ("SELECT COUNT(*) FROM order_discounts d JOIN orders o ON o.id=d.order_id "
        "WHERE d.code=c.code AND o.cancelled_at IS NULL AND o.status<>'rejected'")


def normalize(value):
    code = str(value or '').strip().upper()
    return code if re.fullmatch(r'[A-Z0-9_-]{3,24}', code) else None


async def percent_for(store, code, user_id):
    """The discount this customer can still get with the code, or None."""
    row = await store.db.prepare(
        f"SELECT c.percent FROM discount_codes c WHERE c.code=? AND c.active=1 "
        f"AND (c.expires_at IS NULL OR c.expires_at>datetime('now')) AND ({USED})<c.max_uses "
        f"AND NOT EXISTS ({USED.replace('COUNT(*)', '1')} AND d.user_id=?)"
    ).bind(code, user_id).first()
    return row['percent'] if row else None


async def remember(store, user_id, value):
    code = normalize(value)
    percent = await percent_for(store, code, user_id) if code else None
    if percent is not None:
        await store.db.prepare('INSERT INTO user_discounts(user_id,code) VALUES(?,?) '
                               'ON CONFLICT(user_id) DO UPDATE SET code=excluded.code').bind(user_id, code).run()
    return percent


async def reserve(store, order_id, user_id):
    """Attach the waiting code to the order about to be created."""
    waiting = await store.db.prepare('SELECT code FROM user_discounts WHERE user_id=?').bind(user_id).first()
    percent = await percent_for(store, waiting['code'], user_id) if waiting else None
    if percent is not None:
        await store.db.prepare('INSERT OR IGNORE INTO order_discounts(order_id,code,user_id,percent) VALUES(?,?,?,?)'
                               ).bind(order_id, waiting['code'], user_id, percent).run()


async def consume(store, order_id, user_id):
    await store.db.prepare('DELETE FROM user_discounts WHERE user_id=? AND EXISTS '
                           '(SELECT 1 FROM order_discounts WHERE order_id=?)').bind(user_id, order_id).run()


async def code_command(message, store, telegram):
    text = message.get('text')
    if not isinstance(text, str) or text.split(maxsplit=1)[0:1] != ['/code']:
        return False
    user_id = message['from']['id']
    await store.insert_user(user_id)
    parts = text.split()
    percent = await remember(store, user_id, parts[1]) if len(parts) == 2 else None
    if percent is None:
        await telegram.send_message(user_id, 'کد تخفیف معتبر نیست. به این شکل بفرستید:\n<code>/code CODE</code>', None)
    else:
        await telegram.send_message(user_id, f'🎟 <b>{fa(percent)}٪ تخفیف</b> ثبت شد و روی خرید بعدی شما اعمال می‌شود.',
                                    {'inline_keyboard': [[{'text': '⚡ دیدن پلن‌ها', 'callback_data': 'menu:plans'}]]})
    return True


async def save_code(store, admin_id, data):
    code = normalize(data.get('code'))
    percent, uses, days = (int(data.get(key) or 0) for key in ('percent', 'max_uses', 'days'))
    if code is None or not 1 <= percent <= 90 or not 1 <= uses <= 100000 or not 0 <= days <= 3650:
        raise ValueError('bad code')
    await store.db.prepare(
        "INSERT INTO discount_codes(code,percent,max_uses,expires_at,admin_id) "
        "VALUES(?,?,?,CASE WHEN ?=0 THEN NULL ELSE datetime('now',?) END,?) "
        "ON CONFLICT(code) DO UPDATE SET percent=excluded.percent,max_uses=excluded.max_uses,"
        "expires_at=excluded.expires_at,active=1"
    ).bind(code, percent, uses, days, f'+{days} days', admin_id).run()
    return code


async def list_codes(store):
    result = await store.db.prepare(
        f'SELECT c.code,c.percent,c.max_uses,c.expires_at,c.active,({USED}) AS used '
        'FROM discount_codes c ORDER BY c.active DESC,c.created_at DESC LIMIT 30').bind().run()
    return [dict(row) for row in result.results]


async def turn_off(store, code):
    await store.db.prepare('UPDATE discount_codes SET active=0 WHERE code=?').bind(normalize(code)).run()
