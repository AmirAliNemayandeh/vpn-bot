"""A reseller buys from their own wallet at their own discount, for their customers."""
from html import escape

from menu import button, fa, toman


async def percent_of(store, user_id):
    row = await store.db.prepare('SELECT percent FROM resellers WHERE user_id=?').bind(user_id).first()
    return row['percent'] if row else 0


async def rule(store, user_id):
    percent = await percent_of(store, user_id)
    return {'code': '@reseller', 'percent': percent, 'fixed_toman': 0, 'cap_toman': 0,
            'label': '🤝 تخفیف نماینده'} if percent else None


async def set_percent(store, user_id, value):
    """0 removes the reseller."""
    percent = int(value)
    if not 0 <= percent <= 50:
        raise ValueError('bad percent')
    if not percent:
        await store.db.prepare('DELETE FROM resellers WHERE user_id=?').bind(int(user_id)).run()
    else:
        await store.db.prepare('INSERT INTO resellers(user_id,percent) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET '
                               'percent=excluded.percent,updated_at=CURRENT_TIMESTAMP').bind(int(user_id), percent).run()
    return percent


async def _wallet_renewal(callback, store, telegram, settings):
    """«rs:renew:ORDER» asks, «rs:renewok:ORDER» pays from the wallet at the reseller price."""
    import discounts
    from wallet_renew import _renew
    user_id, (_, action, order_id) = callback.user_id, callback.data.split(':', 2)
    order = await store.get_order(order_id)
    plan = order and await store.get_plan(order['plan_id'])
    back = [button('↩️ سرویس', f'ord:{order_id}')]
    if (not await percent_of(store, user_id) or not order or order['buyer_id'] != user_id or order['status'] != 'delivered'
            or not plan or settings.panel is None or not settings.sales_open or await store.open_renewal(order_id)):
        await telegram.send_message(user_id, 'تمدید این سرویس از کیف پول الان ممکن نیست.', {'inline_keyboard': [back]})
        return
    price = await discounts.payable(store, user_id, plan['price_toman'], True)
    if await store.wallet_balance(user_id) < price:
        await telegram.send_message(user_id, f'👛 موجودی کافی نیست. مبلغ تمدید: <b>{toman(price)}</b>',
                                    {'inline_keyboard': [[button('افزایش موجودی', 'menu:wallet', 'success')], back]})
    elif action == 'renew':
        await telegram.send_message(user_id, f'🔄 تمدید از کیف پول به قیمت <b>{toman(price)}</b>؟',
                                    {'inline_keyboard': [[button('✅ بله، تمدید کن', f'rs:renewok:{order_id}', 'success')], back]})
    # The confirmation message is the key: tapping it twice renews once.
    elif not await _renew(order, f'rs:{callback.message_id}', store, telegram, settings, automatic=False):
        await telegram.send_message(user_id, 'این درخواست قبلاً ثبت شده است.', {'inline_keyboard': [back]})


async def reseller_callback(callback, store, telegram, settings):
    if callback.data.startswith(('rs:renew:', 'rs:renewok:')):
        await telegram.answer_callback(callback.query_id, None, False)
        await _wallet_renewal(callback, store, telegram, settings)
        return True
    if callback.data != 'rs:home':
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id = callback.user_id
    percent = await percent_of(store, user_id)
    if not percent:
        await telegram.send_message(user_id, 'این بخش برای نماینده‌هاست.',
                                    {'inline_keyboard': [[button('↩️ منوی اصلی', 'menu:home')]]})
        return True
    month = await store.db.prepare(
        "SELECT COUNT(*) AS n,COALESCE(SUM(amount_toman),0) AS total FROM orders WHERE buyer_id=? "
        "AND status IN ('approved','delivery_started','delivered') AND created_at>=date('now','start of month')"
    ).bind(user_id).first()
    await telegram.send_message(user_id,
        f'🤝 <b>پنل نماینده</b> · تخفیف {fa(percent)}٪\n\n<blockquote>👛 کیف پول: <b>{toman(await store.wallet_balance(user_id))}</b>\n'
        f'🧾 این ماه: <b>{fa(month["n"])}</b> سرویس · {toman(month["total"])}</blockquote>\n'
        'تخفیف روی خرید از کیف پول اعمال می‌شود.',
        {'inline_keyboard': [[button('➕ ساخت برای مشتری', 'menu:plans', 'primary')],
                             [button('👥 مشتری‌هایم', 'menu:mine'), button('👛 شارژ', 'menu:wallet')],
                             [button('↩️ منوی اصلی', 'menu:home')]]})
    return True


SOLD = "status IN ('approved','delivery_started','delivered')"


async def _rows(store, query, *args):
    return [dict(row) for row in (await store.db.prepare(query).bind(*args).run()).results]


async def listing(store, user_id=None):
    """Every reseller with what the owners need to judge them, busiest first."""
    where = 'WHERE r.user_id=? ' if user_id else ''
    return await _rows(store,
        "SELECT r.user_id AS id,r.percent,COALESCE(n.name,'') AS name,COALESCE(n.username,'') AS username,"
        'COALESCE(w.balance_toman,0) AS balance,'
        f"(SELECT COUNT(*) FROM orders o WHERE o.buyer_id=r.user_id AND o.{SOLD}) AS services,"
        f"(SELECT COUNT(*) FROM orders o WHERE o.buyer_id=r.user_id AND o.{SOLD} AND o.created_at>=date('now','start of month')) AS month_count,"
        f"(SELECT COALESCE(SUM(amount_toman),0) FROM orders o WHERE o.buyer_id=r.user_id AND o.{SOLD} AND o.created_at>=date('now','start of month')) AS month_total,"
        f"(SELECT COALESCE(SUM(amount_toman),0) FROM orders o WHERE o.buyer_id=r.user_id AND o.{SOLD}) AS total,"
        "(SELECT COALESCE(SUM(d.off_toman),0) FROM order_discounts d WHERE d.user_id=r.user_id AND d.code='@reseller') AS discounted "
        'FROM resellers r LEFT JOIN wallet_accounts w ON w.user_id=r.user_id LEFT JOIN user_names n ON n.user_id=r.user_id '
        f'{where}ORDER BY month_total DESC,total DESC LIMIT 50', *([user_id] if user_id else []))


async def detail(store, user_id):
    found = await listing(store, int(user_id))
    if not found:
        raise ValueError('not a reseller')
    orders = await _rows(store,
        'SELECT display_name AS name,plan_name AS plan,amount_toman AS amount,payment_method AS method,'
        "CASE WHEN cancelled_at IS NULL THEN status ELSE 'cancelled' END AS status,created_at "
        'FROM orders WHERE buyer_id=? ORDER BY created_at DESC,rowid DESC LIMIT 50', int(user_id))
    return dict(found[0], orders=orders)


def _title(row):
    return row['name'] or ('@' + row['username'] if row['username'] else str(row['id']))


async def owner_callback(callback, store, telegram, settings):
    """«rs:all», «rs:view:ID» and «rs:pct:ID:N» for the owners."""
    parts = callback.data.split(':')
    if parts[:1] != ['rs'] or parts[1:2] not in (['all'], ['view'], ['pct']):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    admin_id = callback.user_id
    if not settings.is_admin(admin_id):
        return True
    back = [button('↩️ مدیریت', 'adm:home')]
    if parts[1] == 'all':
        rows = await listing(store)
        total = sum(row['month_total'] for row in rows)
        text = (f'🤝 <b>نمایندگان</b> · {fa(len(rows))} نفر\nفروش این ماه: <b>{toman(total)}</b>' if rows else
                '🤝 <b>نمایندگان</b>\n\nهنوز نماینده‌ای ندارید. از پنل کاربری ← مدیریت ← نمایندگان اضافه کنید.')
        keys = [[button(f"{_title(row)[:22]} · {fa(row['percent'])}٪ · {fa(row['month_count'])} این ماه", f"rs:view:{row['id']}")]
                for row in rows]
        await telegram.send_message(admin_id, text, {'inline_keyboard': keys + [back]})
        return True
    if len(parts) < 3 or not parts[2].isdecimal():
        return True
    user_id = int(parts[2])
    if parts[1] == 'pct' and len(parts) == 4 and parts[3].isdecimal() and admin_id == settings.admin_id \
            and await percent_of(store, user_id):
        await set_percent(store, user_id, parts[3])
    rows = await listing(store, user_id)
    if not rows:
        await telegram.send_message(admin_id, 'این کاربر دیگر نماینده نیست.',
                                    {'inline_keyboard': [[button('🤝 نمایندگان', 'rs:all')], back]})
        return True
    row = rows[0]
    orders = (await detail(store, user_id))['orders'][:8]
    lines = [f"• {escape(str(o['name'] or '—'))} · {escape(str(o['plan']))} · {toman(o['amount'])}" for o in orders]
    text = (f'🤝 <b>{escape(_title(row))}</b> · <code>{user_id}</code>\n\n<blockquote>تخفیف: <b>{fa(row["percent"])}٪</b>\n'
            f'👛 کیف پول: {toman(row["balance"])}\nاین ماه: {fa(row["month_count"])} سرویس · {toman(row["month_total"])}\n'
            f'کل: {fa(row["services"])} سرویس · {toman(row["total"])}\nتخفیف داده‌شده: {toman(row["discounted"])}</blockquote>'
            + ('\n<b>آخرین سفارش‌ها</b>\n' + '\n'.join(lines) if lines else ''))
    keys = []
    if admin_id == settings.admin_id:
        keys = [[button(f'{fa(n)}٪', f'rs:pct:{user_id}:{n}') for n in (10, 15, 20, 25, 30)],
                [button('⛔️ لغو نمایندگی', f'rs:pct:{user_id}:0', 'danger')]]
    await telegram.send_message(admin_id, text, {'inline_keyboard': keys + [[button('↩️ نمایندگان', 'rs:all')]]})
    return True
