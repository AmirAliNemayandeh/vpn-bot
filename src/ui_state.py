"""Navigation only consumes transient input modes, never sales records."""


async def leave_input_mode(user_id, store, telegram, keyboard=None):
    state = await store.get_interaction(user_id)
    stock = await store.get_stock_input(user_id)
    purchase = await store.get_purchase_input(user_id)
    custom_plan = await store.custom_plan_input(user_id)
    receipt = await store.get_receipt_input(user_id)
    wallet_amount = await store.wallet_amount_input(user_id)
    wallet_receipt = await store.db.prepare('SELECT topup_id FROM wallet_receipt_inputs WHERE user_id=?').bind(user_id).first()
    renewal_receipt = await store.db.prepare('SELECT renewal_id FROM renewal_receipt_inputs WHERE user_id=?').bind(user_id).first()
    accounting = await store.get_accounting_input(user_id)
    if not any((state, stock, purchase, custom_plan, receipt, wallet_amount, wallet_receipt, renewal_receipt, accounting)):
        return False
    statements = []
    if state is not None:
        statements.append(store.db.prepare(
            'DELETE FROM interaction_state WHERE user_id=? AND kind=? AND target_id=? AND started_at=?'
        ).bind(user_id, state['kind'], state['target_id'], state['started_at']))
    if stock is not None:
        statements.append(store.db.prepare(
            'DELETE FROM admin_stock_input WHERE admin_id=? AND session_id=?'
        ).bind(user_id, stock['session_id']))
    if purchase is not None:
        statements.append(store.db.prepare('DELETE FROM purchase_inputs WHERE user_id=? AND draft_id=?').bind(user_id,purchase['draft_id']))
    if receipt is not None:
        statements.append(store.db.prepare('DELETE FROM receipt_inputs WHERE user_id=? AND order_id=?').bind(user_id,receipt['order_id']))
    if wallet_amount is not None:
        statements.append(store.db.prepare('DELETE FROM wallet_amount_inputs WHERE user_id=?').bind(user_id))
    if wallet_receipt is not None:
        statements.append(store.db.prepare('DELETE FROM wallet_receipt_inputs WHERE user_id=? AND topup_id=?').bind(user_id,wallet_receipt['topup_id']))
    if renewal_receipt is not None:
        statements.append(store.db.prepare('DELETE FROM renewal_receipt_inputs WHERE user_id=? AND renewal_id=?').bind(user_id,renewal_receipt['renewal_id']))
    if accounting is not None:
        statements.append(store.db.prepare('DELETE FROM accounting_inputs WHERE admin_id=?').bind(user_id))
    # Leaving a half-typed admin task or purchase is worth a word; plain browsing is not.
    notify = any((stock, purchase, accounting, state is not None and state['kind'] == 'admin_reply'))
    if custom_plan is not None:
        statements.append(store.db.prepare(
            'DELETE FROM custom_plan_inputs WHERE user_id=? AND token=?'
        ).bind(user_id,custom_plan['token']))
    await store.db.batch(statements)
    if notify:
        await telegram.send_message(user_id,
            'از حالت ورود قبلی خارج شدید. چیزهایی که پیش‌تر ثبت شده‌اند سر جایشان هستند.', keyboard)
    return True
