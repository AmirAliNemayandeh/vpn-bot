"""Extra gigabytes for a metered service, paid instantly from the wallet."""
from hashlib import sha256
from html import escape

import club
from custom_plans import TOMAN_PER_GB
from alerts import report
from menu import button, fa, toman
from order_names import order_label

GIB = 1024 ** 3
SIZES = (5, 10, 20)


def price(store, gb):
    return gb * getattr(store, 'custom_gb_price', TOMAN_PER_GB)


async def _service(store, settings, user_id, order_id):
    """(order, panel username, panel user, None), or a reason it cannot take more volume."""
    order = await store.get_order(order_id)
    if not (await club.config(store))['addon_on'] or settings.panel is None or not settings.sales_open:
        return None, None, None, 'خرید حجم اضافه فعلاً فعال نیست.'
    if not order or order['buyer_id'] != user_id or order['status'] != 'delivered':
        return None, None, None, 'این سرویس در دسترس نیست.'
    client = await store.panel_client(order_id)
    if not client:
        return None, None, None, 'برای این سرویس حجم اضافه ممکن نیست.'
    if await store.open_renewal(order_id):
        return None, None, None, 'اول تمدید باز این سرویس را کامل کنید.'
    try:
        user = await settings.panel.get_user(client['username'])
    except Exception:
        return None, None, None, 'وضعیت سرویس الان خوانده نشد؛ کمی بعد دوباره امتحان کنید.'
    if not user.limit_bytes or user.status not in ('active', 'limited', 'on_hold'):
        return None, None, None, 'برای این سرویس حجم اضافه ممکن نیست؛ تمدیدش کنید.'
    return order, client['username'], user, None


async def buy(store, telegram, settings, user_id, order_id, gb, key):
    """(True, message) once the volume is added; otherwise (False, reason) with nothing charged."""
    if gb not in SIZES:
        return False, 'اندازهٔ حجم درست نیست.'
    order, username, user, reason = await _service(store, settings, user_id, order_id)
    if reason:
        return False, reason
    amount, target = price(store, gb), user.limit_bytes + gb * GIB
    addon = sha256(f'{user_id}:{order_id}:{key}'.encode()).hexdigest()[:32]
    # One purchase at a time per service, so two taps cannot compute the same new limit.
    made = await store.db.prepare(
        'INSERT OR IGNORE INTO volume_addons(id,order_id,user_id,volume_gb,amount_toman,target_bytes) '
        "SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM volume_addons WHERE order_id=? AND status='paying' "
        "AND created_at>datetime('now','-5 minutes'))").bind(addon, order_id, user_id, gb, amount, target, order_id).run()
    if not made.meta.changes:
        return False, 'این درخواست قبلاً ثبت شده است.'
    await store.db.prepare(
        "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
        "SELECT ?,?,?,'purchase',? FROM wallet_accounts WHERE user_id=? AND balance_toman>=?"
    ).bind('buy-add:' + addon, user_id, -amount, 'addon:' + addon, user_id, amount).run()
    if not await store.db.prepare('SELECT 1 AS x FROM wallet_transactions WHERE id=?').bind('buy-add:' + addon).first():
        await store.db.prepare('DELETE FROM volume_addons WHERE id=?').bind(addon).run()
        return False, f'موجودی کیف پول کافی نیست. مبلغ لازم: {amount:,} تومان.'
    changes = {'data_limit': target}
    if user.status == 'limited':
        changes['status'] = 'active'
    try:
        await settings.panel.modify_user(username, changes)
        added = True
    except Exception as error:
        print('addon failed:', type(error).__name__, error)
        try:  # A lost answer can hide a change that did happen.
            added = (await settings.panel.get_user(username)).limit_bytes >= target
        except Exception:
            added = False
    if not added:
        await store.db.batch([
            store.db.prepare("UPDATE volume_addons SET status='failed' WHERE id=?").bind(addon),
            store.db.prepare("INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                             "VALUES(?,?,?,'topup',?)").bind('back-add:' + addon, user_id, amount, 'addon-refund:' + addon),
        ])
        await report(store, telegram, settings, 'addon', 'افزودن حجم روی پنل انجام نشد و مبلغ به کیف پول برگشت. '
                     'دسترسی ویرایش کاربر (users → update) کلید پنل را بررسی کنید.')
        return False, 'حجم روی سرور اضافه نشد و مبلغ به کیف پول‌تان برگشت.'
    await store.db.batch([
        store.db.prepare("UPDATE volume_addons SET status='done' WHERE id=?").bind(addon),
        # The inviter's share applies to this purchase like any other.
        store.db.prepare(
            "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
            "SELECT ?,referred_by,?,'referral',? FROM users WHERE telegram_user_id=? AND referred_by IS NOT NULL "
            'AND referred_by<>telegram_user_id AND ?>=5').bind('ref-add:' + addon, amount // 5, 'addon:' + addon, user_id, amount),
    ])
    return True, f'{fa(gb)} گیگ به «{order_label(order)}» اضافه شد.'


async def addon_callback(callback, store, telegram, settings):
    parts = callback.data.split(':')
    if parts[0] not in ('add', 'addb', 'addy'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id, order_id = callback.user_id, parts[-1]
    back = [button('↩️ سرویس', f'ord:{order_id}')]

    async def say(text, *rows):
        await telegram.send_message(user_id, text, {'inline_keyboard': [*rows, back]})

    order, _, _, reason = await _service(store, settings, user_id, order_id)
    if reason:
        await say(reason)
        return True
    balance = await store.wallet_balance(user_id)
    gb = int(parts[1]) if len(parts) == 3 and parts[1] in map(str, SIZES) else None
    if parts[0] == 'add':
        await say(f'➕ <b>حجم اضافه برای {escape(order_label(order))}</b>\n\nپرداخت فوری از کیف پول.\n'
                  f'موجودی: <b>{toman(balance)}</b>',
                  *[[button(f'{fa(size)} گیگ · {price(store, size):,} تومان', f'addb:{size}:{order_id}')] for size in SIZES])
    elif gb is None:
        await say('درخواست نامعتبر است.')
    elif balance < price(store, gb):
        await say(f'👛 موجودی کافی نیست.\nمبلغ: <b>{toman(price(store, gb))}</b> · موجودی: <b>{toman(balance)}</b>',
                  [button('افزایش موجودی', 'menu:wallet', 'success')])
    elif parts[0] == 'addb':
        await say(f'<b>{fa(gb)} گیگ</b> به قیمت <b>{toman(price(store, gb))}</b> از کیف پول خریده شود؟',
                  [button('✅ بله، بخر', f'addy:{gb}:{order_id}', 'success')])
    else:
        # The confirmation message is the key: tapping it twice buys once.
        ok, text = await buy(store, telegram, settings, user_id, order_id, gb, callback.message_id)
        await say(('🎉 ' if ok else '') + escape(text))
    return True
