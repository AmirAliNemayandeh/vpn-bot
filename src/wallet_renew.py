"""Opted-in services renew themselves from the wallet shortly before they stop."""
from html import escape

from admin_notify import notify_admins
from auto_renew import extend_service
import discounts
from maintenance import days_left
from menu import button, toman
from order_names import order_label, order_ref

BATCH = 5


async def enabled(store, order_id):
    return bool(await store.db.prepare('SELECT 1 AS found FROM auto_renew WHERE order_id=?').bind(order_id).first())


async def set_enabled(store, user_id, order_id, on):
    order = await store.get_order(order_id)
    if not order or order['buyer_id'] != user_id or order['status'] != 'delivered':
        return False
    if on:
        await store.db.prepare('INSERT OR IGNORE INTO auto_renew(order_id,user_id) VALUES(?,?)').bind(order_id, user_id).run()
    else:
        await store.db.prepare('DELETE FROM auto_renew WHERE order_id=?').bind(order_id).run()
    return True


async def callback(callback, store, telegram, settings):
    parts = callback.data.split(':')
    if len(parts) != 3 or parts[0] != 'auto' or parts[1] not in ('show', 'on', 'off'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id, action, order_id = callback.user_id, parts[1], parts[2]
    order = await store.get_order(order_id)
    if not order or order['buyer_id'] != user_id or order['status'] != 'delivered':
        await telegram.send_message(user_id, 'این سرویس در دسترس نیست.',
                                    {'inline_keyboard': [[button('↩️ سرویس‌های من', 'mine:0')]]})
        return True
    if action != 'show':
        await set_enabled(store, user_id, order_id, action == 'on')
    on = await enabled(store, order_id)
    plan = await store.get_plan(order['plan_id'])
    price = f'\nمبلغ هر تمدید: <b>{toman(plan["price_toman"])}</b>' if plan else ''
    await telegram.send_message(user_id,
        f'🔁 <b>تمدید خودکار {escape(order_label(order))}</b>\n\n'
        f'وضعیت: <b>{"روشن" if on else "خاموش"}</b>{price}\n'
        f'موجودی کیف پول: <b>{toman(await store.wallet_balance(user_id))}</b>\n\n'
        'وقتی روشن باشد، یک روز مانده به پایان (یا بعد از تمام شدن حجم) مبلغ از کیف پول کم و سرویس تمدید می‌شود.',
        {'inline_keyboard': [
            [button('خاموش کردن', f'auto:off:{order_id}') if on else button('✅ روشن کردن', f'auto:on:{order_id}', 'success')],
            [button('👛 کیف پول', 'menu:wallet'), button('↩️ سرویس', f'ord:{order_id}')]]})
    return True


async def _due(order, store, settings):
    """The panel's current end marker when the service is about to stop, else None."""
    client = await store.panel_client(order['id'])
    if not client:
        return None
    user = await settings.panel.get_user(client['username'])
    if user.status in ('limited', 'expired'):
        return f'{user.status}:{user.expire}:{user.limit_bytes}'
    left = days_left(user.expire)
    return str(user.expire) if user.status == 'active' and left is not None and left <= 1 else None


async def _renew(order, marker, store, telegram, settings, automatic=True):
    user_id = order['buyer_id']
    if await store.open_renewal(order['id']):
        return False
    plan = await store.get_plan(order['plan_id'])
    if not plan:
        return False
    price = await discounts.payable(store, user_id, plan['price_toman'], True)
    if await store.wallet_balance(user_id) < price:
        told = await store.db.prepare('INSERT OR IGNORE INTO reminders_sent(user_id,kind,ref) VALUES(?,?,?)'
                                      ).bind(user_id, 'auto_low', f'{order["id"]}:{marker}').run()
        if told.meta.changes:
            await telegram.send_message(user_id,
                f'👛 <b>موجودی برای تمدید خودکار کافی نیست</b>\n\nسرویس {escape(order_label(order))} رو به پایان است. '
                f'مبلغ تمدید: <b>{toman(price)}</b>',
                {'inline_keyboard': [[button('افزایش موجودی', 'menu:wallet', 'success')]]})
        return False
    renewal, created = await store.create_renewal(order['id'], user_id, f'auto:{order["id"]}:{marker}', True)
    if not renewal or not created:
        return False
    # The debit and the paid state are written together, and only if the balance still covers it.
    await store.db.batch([
        store.db.prepare(
            "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
            "SELECT ?,?,?,'purchase',? FROM wallet_accounts WHERE user_id=? AND balance_toman>=?"
        ).bind('buy-renew:' + renewal['id'], user_id, -renewal['amount_toman'], 'renew:' + renewal['id'],
               user_id, renewal['amount_toman']),
        store.db.prepare(
            "UPDATE renewals SET status=CASE WHEN EXISTS (SELECT 1 FROM wallet_transactions WHERE id=?) "
            "THEN 'payment_verified' ELSE 'rejected' END,reviewed_by=?,payment_verified_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND status='awaiting_receipt'"
        ).bind('buy-renew:' + renewal['id'], settings.admin_id, renewal['id']),
    ])
    renewal = await store.get_renewal(renewal['id'])
    if renewal['status'] != 'payment_verified':
        return False
    if await extend_service(renewal, store, settings):
        await store.prompt_renewal_completion(renewal['id'])
        await store.complete_renewal(renewal['id'], settings.admin_id)
        await telegram.send_message(user_id,
            f'🎉 <b>سرویس {escape(order_label(order))} {"خودکار " if automatic else ""}تمدید شد</b>\n'
            f'{toman(renewal["amount_toman"])} از کیف پول کم شد.',
            {'inline_keyboard': [[button('📊 وضعیت مصرف', f'ord:{order["id"]}')]]})
    else:
        await notify_admins('auto-renewal:' + renewal['id'], store, telegram, settings,
            f'⚠️ تمدید خودکار <code>{order_ref(order)}</code> از کیف پول پرداخت شد اما روی پنل انجام نشد.',
            {'inline_keyboard': [[button('مشاهده درخواست', f'renew:admin:view:{renewal["id"]}')]]})
    return True


async def renew_due(store, telegram, settings):
    if settings.panel is None or not settings.sales_open:
        return 0
    rows = await store.db.prepare(
        "SELECT a.order_id FROM auto_renew a JOIN orders o ON o.id=a.order_id WHERE o.status='delivered' "
        "AND a.user_id NOT IN (SELECT user_id FROM blocked_users) ORDER BY a.checked_at LIMIT ?").bind(BATCH).run()
    done = 0
    for row in rows.results:
        await store.db.prepare("UPDATE auto_renew SET checked_at=datetime('now') WHERE order_id=?"
                               ).bind(row['order_id']).run()
        try:
            order = await store.get_order(row['order_id'])
            marker = await _due(order, store, settings)
            if marker and await _renew(order, marker, store, telegram, settings):
                done += 1
        except Exception as error:
            print('wallet renewal failed:', type(error).__name__, error)
    return done
