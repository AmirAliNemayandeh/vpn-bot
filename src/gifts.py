"""Give a bought service to a friend with a one-time link."""
import secrets
from html import escape

import club
from menu import button, copy_button
from order_names import order_label

BACK = [button('↩️ سرویس‌های من', 'mine:0')]


async def create_link(store, telegram, settings, user_id, order_id):
    """(link, None), or (None, reason)."""
    from wallet import referral_link
    if not (await club.config(store))['gift_on']:
        return None, 'هدیه دادن فعلاً فعال نیست.'
    order = await store.get_order(order_id)
    if not order or order['buyer_id'] != user_id or order['status'] != 'delivered':
        return None, 'این سرویس قابل هدیه دادن نیست.'
    if await store.open_renewal(order_id):
        return None, 'اول تمدید باز این سرویس را کامل کنید.'
    await store.db.prepare('INSERT OR IGNORE INTO gifts(token,order_id,from_user) VALUES(?,?,?)'
                           ).bind(secrets.token_hex(12), order_id, user_id).run()
    gift = await store.db.prepare('SELECT * FROM gifts WHERE order_id=?').bind(order_id).first()
    if gift['to_user'] is not None:
        return None, 'این سرویس خودش هدیه بوده و دوباره هدیه داده نمی‌شود.'
    base = (await referral_link(user_id, telegram, settings)).split('?')[0]
    return f'{base}?start=gift_{gift["token"]}', None


async def claim(store, token, user_id):
    """(order, giver id, None), or (None, None, reason)."""
    gift = await store.db.prepare('SELECT * FROM gifts WHERE token=?').bind(token).first()
    if not gift or gift['to_user'] not in (None, user_id):
        return None, None, 'این هدیه دیگر در دسترس نیست.'
    if gift['from_user'] == user_id:
        return None, None, 'این لینک هدیهٔ خودتان است؛ آن را برای دوستتان بفرستید.'
    if gift['to_user'] == user_id:
        return None, None, 'این هدیه را قبلاً دریافت کرده‌اید.'
    order = await store.get_order(gift['order_id'])
    if not order or order['buyer_id'] != gift['from_user'] or order['status'] != 'delivered' or await store.open_renewal(order['id']):
        return None, None, 'این هدیه فعلاً قابل دریافت نیست.'
    await store.insert_user(user_id)
    taken = await store.db.prepare('UPDATE gifts SET to_user=?,claimed_at=CURRENT_TIMESTAMP '
                                   'WHERE token=? AND to_user IS NULL').bind(user_id, token).run()
    if not taken.meta.changes:
        return None, None, 'این هدیه دیگر در دسترس نیست.'
    # A name the friend already uses gets a short suffix in the uniqueness key only.
    await store.db.batch([
        store.db.prepare(
            'UPDATE orders SET buyer_id=?,display_name_key=CASE WHEN EXISTS (SELECT 1 FROM orders o WHERE o.buyer_id=? '
            "AND o.display_name_key=orders.display_name_key) THEN display_name_key||'#'||? ELSE display_name_key END "
            'WHERE id=?').bind(user_id, user_id, token[:6], order['id']),
        store.db.prepare('DELETE FROM auto_renew WHERE order_id=?').bind(order['id']),
    ])
    return await store.get_order(order['id']), gift['from_user'], None


async def gift_callback(callback, store, telegram, settings):
    parts = callback.data.split(':')
    if len(parts) != 3 or parts[0] != 'gift' or parts[1] not in ('ask', 'make'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id, order_id = callback.user_id, parts[2]
    order = await store.get_order(order_id)
    if not order or order['buyer_id'] != user_id:
        await telegram.send_message(user_id, 'این سرویس در دسترس نیست.', {'inline_keyboard': [BACK]})
        return True
    if parts[1] == 'ask':
        await telegram.send_message(user_id,
            f'🎁 <b>هدیه دادن {escape(order_label(order))}</b>\n\n'
            'یک لینک یک‌بارمصرف می‌گیرید. هر کس آن را باز کند، این سرویس مال او می‌شود و از فهرست شما حذف می‌شود.\n\n'
            '<blockquote>لینک اتصال سرویس عوض نمی‌شود؛ بعد از هدیه دادن از آن استفاده نکنید.</blockquote>',
            {'inline_keyboard': [[button('✅ ساخت لینک هدیه', f'gift:make:{order_id}', 'success')], BACK]})
        return True
    link, reason = await create_link(store, telegram, settings, user_id, order_id)
    if link is None:
        await telegram.send_message(user_id, reason, {'inline_keyboard': [BACK]})
        return True
    await telegram.send_message(user_id,
        f'🎁 <b>لینک هدیه آماده است</b>\nآن را فقط برای همان دوستتان بفرستید:\n<code>{escape(link)}</code>',
        {'inline_keyboard': [[copy_button('📋 کپی لینک هدیه', link)], BACK]})
    return True


async def gift_message(message, store, telegram, settings):
    """The friend opens t.me/...?start=gift_TOKEN."""
    parts = (message.get('text') or '').split()
    if len(parts) != 2 or parts[0] != '/start' or not parts[1].startswith('gift_'):
        return False
    user_id = message['from']['id']
    await store.insert_user(user_id)
    order, giver, reason = await claim(store, parts[1][5:], user_id)
    if order is None:
        await telegram.send_message(user_id, reason, {'inline_keyboard': [[button('↩️ منوی اصلی', 'menu:home')]]})
        return True
    await telegram.send_message(user_id,
        f'🎉 <b>یک سرویس هدیه گرفتید!</b>\n«{escape(order_label(order))}» حالا در سرویس‌های شماست.',
        {'inline_keyboard': [[button('🔗 لینک اتصال', f'cfg:{order["id"]}', 'success')],
                             [button('📊 وضعیت مصرف', f'ord:{order["id"]}'), button('↩️ منوی اصلی', 'menu:home')]]})
    try:
        await telegram.send_message(giver, f'🎁 دوستتان هدیهٔ «{escape(order_label(order))}» را دریافت کرد.', None)
    except Exception as error:
        print('gift notice failed:', type(error).__name__)
    return True
