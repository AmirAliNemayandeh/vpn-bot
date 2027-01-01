"""Take back a service after its payment was accepted, and undo that if it was a mistake."""
from html import escape
from uuid import uuid4

from menu import button, toman
from order_names import order_label, order_ref

PAID = ('approved', 'delivery_started', 'delivered')
MODES = ('wallet', 'returned', 'never', 'none')


class RevokeError(ValueError):
    """The text is shown to the owner."""


async def open_revocation(store, order_id):
    return await store.db.prepare('SELECT * FROM revocations WHERE order_id=? AND restored_at IS NULL').bind(order_id).first()


async def _set_panel(store, settings, order_id, status):
    client = await store.panel_client(order_id)
    if client is None:
        return
    if settings.panel is None:
        raise RevokeError('پنل وصل نیست؛ سرویس روی سرور قطع نمی‌شود.')
    try:
        await settings.panel.modify_user(client['username'], {'status': status})
    except Exception as error:
        raise RevokeError('پنل سرور تغییر را نپذیرفت و چیزی عوض نشد. دسترسی «ویرایش کاربر» کلید پنل را بررسی کنید '
                          f'({getattr(error, "code", type(error).__name__)}).') from None


async def _tell(telegram, user_id, text):
    try:
        await telegram.send_message(user_id, text, {'inline_keyboard': [[button('🎧 پیام به پشتیبانی', 'menu:support', 'primary')]]})
        return True
    except Exception as error:
        print('revoke notice failed:', type(error).__name__)
        return False


async def revoke(store, telegram, settings, order_id, reason, mode, refund=None):
    order = await store.get_order(order_id)
    reason = str(reason or '').strip()
    if not order or order['status'] not in PAID:
        raise RevokeError('فقط سفارش پرداخت‌شده را می‌شود لغو کرد.')
    if not 3 <= len(reason) <= 500:
        raise RevokeError('علت لغو را بنویسید (۳ تا ۵۰۰ نویسه).')
    if mode not in MODES:
        raise RevokeError('نوع برگشت پول را انتخاب کنید.')
    card = order['payment_method'] == 'card'
    if mode in ('never', 'returned') and not card:
        raise RevokeError('این سفارش از کیف پول پرداخت شده است.')
    amount = order['amount_toman']
    refund = (amount if refund in (None, '') else int(refund)) if mode in ('wallet', 'returned') else 0
    if not 0 <= refund <= amount:
        raise RevokeError('مبلغ برگشتی بیشتر از مبلغ سفارش است.')
    # What the shop still holds of a card payment stays in the income.
    kept = 0 if not card or mode == 'never' else amount - refund if mode == 'returned' else amount
    user_id, rid = order['buyer_id'], uuid4().hex
    claimed = await store.db.prepare(
        'INSERT OR IGNORE INTO revocations(id,order_id,user_id,reason,mode,refund_toman,kept_toman,previous_status) '
        'VALUES(?,?,?,?,?,?,?,?)').bind(rid, order_id, user_id, reason, mode, refund, kept, order['status']).run()
    if not claimed.meta.changes:
        raise RevokeError('این سفارش قبلاً لغو شده است.')
    try:
        await _set_panel(store, settings, order_id, 'disabled')
    except RevokeError:
        await store.db.prepare('DELETE FROM revocations WHERE id=?').bind(rid).run()
        raise
    statements = [
        store.db.prepare("UPDATE orders SET status='rejected',cancelled_at=CURRENT_TIMESTAMP,cancelled_by=? WHERE id=?"
                         ).bind(settings.admin_id, order_id),
        store.db.prepare("UPDATE renewals SET status='rejected' WHERE order_id=? "
                         "AND status IN ('awaiting_receipt','pending_review','payment_verified')").bind(order_id),
        store.db.prepare('DELETE FROM auto_renew WHERE order_id=?').bind(order_id),
        # The inviter's share of this sale goes back, when their wallet still holds it.
        store.db.prepare(
            "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
            "SELECT ?,t.user_id,-t.amount_toman,'purchase',? FROM wallet_transactions t JOIN wallet_accounts w "
            "ON w.user_id=t.user_id AND w.balance_toman>=t.amount_toman WHERE t.kind='referral' AND t.source_id=?"
        ).bind('unref:' + rid, 'unref:' + rid, 'order:' + order_id),
    ]
    if mode == 'wallet' and refund:
        statements.append(store.db.prepare(
            "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) VALUES(?,?,?,'topup',?)"
        ).bind('revoke:' + rid, user_id, refund, 'revoke:' + rid))
    await store.db.batch(statements)
    money = (f'\n💰 {toman(refund)} به کیف پول شما برگشت.' if mode == 'wallet' and refund else
             f'\n💰 {toman(refund)} به کارت شما برگشت داده شد.' if mode == 'returned' and refund else '')
    told = await _tell(telegram, user_id,
        f'⛔️ <b>سرویس «{escape(order_label(order))}» لغو شد</b>\n<code>{order_ref(order)}</code>\n\n'
        f'<b>علت:</b> {escape(reason)}{money}\n\nاگر فکر می‌کنید اشتباه شده، به پشتیبانی پیام دهید.')
    return {'ok': True, 'told': told}


async def restore(store, telegram, settings, order_id):
    found = await open_revocation(store, order_id)
    if not found:
        raise RevokeError('این سفارش لغو نشده است.')
    order = await store.get_order(order_id)
    user_id, rid = order['buyer_id'], found['id']
    refunded = found['refund_toman'] if found['mode'] == 'wallet' else 0
    if refunded and await store.wallet_balance(user_id) < refunded:
        raise RevokeError('مشتری پول برگشتی را خرج کرده است و کیف پولش کافی نیست.')
    await _set_panel(store, settings, order_id, 'active')
    statements = [
        store.db.prepare('UPDATE orders SET status=?,cancelled_at=NULL,cancelled_by=NULL WHERE id=?'
                         ).bind(found['previous_status'], order_id),
        store.db.prepare('UPDATE revocations SET restored_at=CURRENT_TIMESTAMP WHERE id=?').bind(rid),
    ]
    if refunded:
        statements.append(store.db.prepare(
            "INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) VALUES(?,?,?,'purchase',?)"
        ).bind('restore:' + rid, user_id, -refunded, 'restore:' + rid))
    await store.db.batch(statements)
    told = await _tell(telegram, user_id,
        f'✅ <b>سرویس «{escape(order_label(order))}» دوباره فعال شد</b>\n\nبابت اشتباه پیش‌آمده پوزش می‌خواهیم.')
    return {'ok': True, 'told': told}
