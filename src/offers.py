"""The owner's win-back tools: services about to end and test accounts that have not bought."""
import secrets
from html import escape

from admin_api import rows
from menu import button, fa
from order_names import order_label

GIB = 1024 ** 3
NAME = "COALESCE(NULLIF(n.name,''),'@'||NULLIF(n.username,''),'کاربر '||{id})"


async def save_state(store, order_id, user):
    await store.db.prepare(
        'UPDATE panel_clients SET status=?,expire=?,limit_bytes=?,current_bytes=? WHERE order_id=?'
    ).bind(user.status, user.expire, user.limit_bytes, user.current_bytes, order_id).run()


async def expiring(store, settings):
    """Delivered services that ended lately, end within a week, or have used most of their volume."""
    found = await rows(store,
        f"SELECT o.id,o.buyer_id AS user,{NAME.format(id='o.buyer_id')} AS who,o.display_name,o.public_code,o.plan_name AS plan,"
        "COALESCE(p.price_toman,o.amount_toman) AS price,c.status,c.expire,c.limit_bytes AS limit_bytes,c.current_bytes AS used,"
        "c.synced_at,c.nudged_at,julianday(c.expire)-julianday('now') AS days,"
        "EXISTS (SELECT 1 FROM renewals r WHERE r.order_id=o.id AND r.status IN ('awaiting_receipt','pending_review','payment_verified')) AS renewing "
        "FROM panel_clients c JOIN orders o ON o.id=c.order_id LEFT JOIN plans p ON p.id=o.plan_id "
        "LEFT JOIN user_names n ON n.user_id=o.buyer_id WHERE o.status='delivered' AND ("
        "(c.status IN ('limited','expired') AND (c.expire IS NULL OR julianday(c.expire)>julianday('now','-30 days'))) "
        "OR (c.status='active' AND (julianday(c.expire)<=julianday('now','+7 days') "
        "OR (c.limit_bytes>0 AND c.current_bytes*10>=c.limit_bytes*8)))) "
        "ORDER BY c.status='active',julianday(c.expire) LIMIT 300")
    unread = await rows(store, 'SELECT COUNT(*) AS n FROM panel_clients WHERE status IS NULL')
    return {'services': found, 'unread': unread[0]['n'], 'connected': settings.panel is not None}


async def make_code(store, admin_id, user_id, percent, hours, replace=True):
    """A one-use code only this customer can spend, applied to their next payment by itself."""
    code = 'GO' + secrets.token_hex(4).upper()
    keep = ('ON CONFLICT(user_id) DO UPDATE SET code=excluded.code' if replace else 'ON CONFLICT(user_id) DO NOTHING')
    await store.db.batch([
        store.db.prepare("INSERT INTO discount_codes(code,percent,max_uses,expires_at,admin_id) "
                         "VALUES(?,?,1,datetime('now',?),?)").bind(code, percent, f'+{hours} hours', admin_id),
        store.db.prepare('INSERT INTO code_owners(code,user_id) VALUES(?,?)').bind(code, user_id),
        store.db.prepare(f'INSERT INTO user_discounts(user_id,code) VALUES(?,?) {keep}').bind(user_id, code),
    ])
    return code


async def contacted(store, user_id):
    await store.db.prepare(
        "INSERT INTO crm_notes(user_id,stage) VALUES(?,'contacted') ON CONFLICT(user_id) DO UPDATE SET "
        "stage='contacted',updated_at=CURRENT_TIMESTAMP WHERE crm_notes.stage='new'").bind(user_id).run()


def _terms(percent, hours):
    percent, hours = int(percent or 0), int(hours or 48)
    if not 0 <= percent <= 90 or not 1 <= hours <= 720:
        raise ValueError('bad offer')
    return percent, hours


def _offer_line(percent, hours):
    return f'\n\n🎁 <b>{fa(percent)}٪ تخفیف، فقط برای شما</b>\nتا {fa(hours)} ساعت خودکار اعمال می‌شود.'


async def _blocked(store, user_id):
    return bool(await rows(store, 'SELECT 1 AS x FROM blocked_users WHERE user_id=?', user_id))


async def nudge(store, telegram, settings, order_id, percent, hours):
    """One reminder to renew, with an optional personal discount; at most one in twelve hours."""
    percent, hours = _terms(percent, hours)
    order = await store.get_order(str(order_id))
    client = order and await store.panel_client(order['id'])
    if not client or order['status'] != 'delivered' or await store.open_renewal(order['id']):
        return {'ok': False, 'why': 'gone'}
    if await _blocked(store, order['buyer_id']):
        return {'ok': False, 'why': 'blocked'}
    state = None
    if settings.panel is not None:
        try:
            state = await settings.panel.get_user(client['username'])
            await save_state(store, order['id'], state)
        except Exception as error:
            print('panel read failed:', type(error).__name__)
    if state and state.status in ('disabled', 'on_hold'):
        return {'ok': False, 'why': 'gone'}
    claimed = await store.db.prepare(
        "UPDATE panel_clients SET nudged_at=datetime('now') WHERE order_id=? AND "
        "(nudged_at IS NULL OR nudged_at<=datetime('now','-12 hours'))").bind(order['id']).run()
    if not claimed.meta.changes:
        return {'ok': False, 'why': 'recent'}
    ended = state is not None and state.status in ('limited', 'expired')
    text = (f'{"🔴" if ended else "⏳"} <b>سرویس {escape(order_label(order))} '
            f'{"تمام شده است" if ended else "رو به پایان است"}</b>\nبا تمدید، همین لینک بدون تغییر کار می‌کند.')
    plan = await rows(store, 'SELECT 1 AS x FROM plans WHERE id=? AND active=1', order['plan_id'])
    action = (button('🔄 تمدید سرویس', f'renew:ask:{order["id"]}', 'success') if plan
              else button('⚡ دیدن پلن‌ها', 'menu:plans', 'success'))
    if percent:
        await make_code(store, settings.admin_id, order['buyer_id'], percent, hours)
        text += _offer_line(percent, hours)
    try:
        await telegram.send_message(order['buyer_id'], text, {'inline_keyboard': [[action]]})
    except Exception as error:
        print('nudge failed:', type(error).__name__)
        await store.db.prepare('UPDATE panel_clients SET nudged_at=NULL WHERE order_id=?').bind(order['id']).run()
        return {'ok': False, 'why': 'unreachable'}
    return {'ok': True}


async def trial_offer(store, telegram, settings, user_id, percent, hours):
    """A personal code for someone who took the test and has not bought."""
    percent, hours = _terms(percent, hours)
    user_id = int(user_id)
    if not percent:
        raise ValueError('bad offer')
    if not await rows(store, 'SELECT 1 AS x FROM trial_accounts WHERE user_id=?', user_id):
        raise ValueError('no trial')
    if await rows(store, "SELECT 1 AS x FROM orders WHERE buyer_id=? AND status IN ('approved','delivery_started','delivered')", user_id):
        return {'ok': False, 'why': 'bought'}
    if await _blocked(store, user_id):
        return {'ok': False, 'why': 'blocked'}
    if await rows(store, "SELECT 1 AS x FROM code_owners o JOIN discount_codes c ON c.code=o.code "
                  "WHERE o.user_id=? AND c.active=1 AND c.expires_at>datetime('now')", user_id):
        return {'ok': False, 'why': 'recent'}
    code = await make_code(store, settings.admin_id, user_id, percent, hours)
    try:
        await telegram.send_message(user_id, '👋 <b>اکانت تست چطور بود؟</b>' + _offer_line(percent, hours),
                                    {'inline_keyboard': [[button('⚡ دیدن پلن‌ها', 'menu:plans', 'success')]]})
    except Exception as error:
        print('trial offer failed:', type(error).__name__)
        await store.db.prepare('UPDATE discount_codes SET active=0 WHERE code=?').bind(code).run()
        return {'ok': False, 'why': 'unreachable'}
    # The automatic offer must not follow this one.
    await store.db.prepare("INSERT OR IGNORE INTO reminders_sent(user_id,kind,ref) VALUES(?,'comeback','first')").bind(user_id).run()
    await contacted(store, user_id)
    return {'ok': True}
