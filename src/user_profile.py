"""The owners' view of one customer: purchases, wallet, gifts and blocking."""
from uuid import uuid4

from order_names import order_label, order_ref

DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


async def _all(store, query, *args):
    return list((await store.db.prepare(query).bind(*args).run()).results)


async def search_users(store, term):
    term = str(term or '').strip().translate(DIGITS)[:64]
    base = ("SELECT u.telegram_user_id AS id,u.created_at,w.balance_toman AS balance,"
            "(SELECT COUNT(*) FROM orders o WHERE o.buyer_id=u.telegram_user_id AND o.status='delivered') AS purchases,"
            "EXISTS (SELECT 1 FROM blocked_users b WHERE b.user_id=u.telegram_user_id) AS blocked,"
            "COALESCE(n.name,'') AS name,COALESCE(n.username,'') AS username "
            "FROM users u LEFT JOIN wallet_accounts w ON w.user_id=u.telegram_user_id "
            "LEFT JOIN user_names n ON n.user_id=u.telegram_user_id ")
    if not term:
        rows = await _all(store, base + 'ORDER BY u.created_at DESC LIMIT 20')
    else:
        like = f'%{term.lstrip("@")}%'
        rows = await _all(store, base + 'WHERE CAST(u.telegram_user_id AS TEXT) LIKE ? OR n.name LIKE ? OR n.username LIKE ? OR EXISTS '
                          '(SELECT 1 FROM orders o WHERE o.buyer_id=u.telegram_user_id AND (o.id LIKE ? '
                          'OR o.id IN (SELECT order_id FROM panel_clients WHERE username LIKE ?))) LIMIT 20',
                          like, like, like, like, like)
    return [{key: row[key] for key in ('id', 'name', 'username', 'created_at', 'balance', 'purchases', 'blocked')} for row in rows]


async def user_profile(store, user_id):
    found = await search_users(store, str(int(user_id)))
    profile = next((item for item in found if item['id'] == int(user_id)), None)
    if profile is None:
        raise ValueError('unknown user')
    orders = []
    for row in await _all(store, 'SELECT id FROM orders WHERE buyer_id=? ORDER BY created_at DESC LIMIT 10', profile['id']):
        order = await store.get_order(row['id'])
        orders.append({'ref': order_ref(order), 'name': order_label(order), 'amount': order['amount_toman'],
                       'status': 'cancelled' if order.get('cancelled_at') else order['status'],
                       'created_at': order['created_at']})
    trial = await store.db.prepare('SELECT created_at FROM trial_accounts WHERE user_id=?').bind(profile['id']).first()
    invited = await store.db.prepare('SELECT COUNT(*) AS n FROM users WHERE referred_by=?').bind(profile['id']).first()
    return {**profile, 'orders': orders, 'trial_at': trial['created_at'] if trial else None, 'invited': invited['n']}


async def gift_wallet(store, admin_id, user_id, amount):
    amount = str(amount or '').translate(DIGITS).replace(',', '').replace('٬', '').strip()
    if not amount.isdecimal() or not 0 < int(amount) <= 100_000_000:
        raise ValueError('invalid amount')
    await user_profile(store, user_id)
    await store.db.prepare('INSERT INTO wallet_gifts(id,user_id,amount_toman,admin_id) VALUES(?,?,?,?)'
                           ).bind(uuid4().hex, int(user_id), int(amount), admin_id).run()
    return int(amount)


async def set_blocked(store, admin_id, user_id, blocked, settings):
    user_id = int(user_id)
    if settings.is_admin(user_id):
        raise ValueError('owners cannot be blocked')
    if blocked:
        await store.db.prepare('INSERT OR IGNORE INTO blocked_users(user_id,admin_id) VALUES(?,?)'
                               ).bind(user_id, admin_id).run()
    else:
        await store.db.prepare('DELETE FROM blocked_users WHERE user_id=?').bind(user_id).run()


async def is_blocked(store, user_id):
    return await store.db.prepare('SELECT 1 AS x FROM blocked_users WHERE user_id=?').bind(user_id).first() is not None
