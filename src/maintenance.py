"""Periodic job: keep usage fresh and warn customers before a service ends."""
from datetime import datetime, timezone
from html import escape

import offers
from menu import button
from order_names import order_label, order_ref
from shop_settings import apply_overrides

BATCH = 40
GIB = 1024 ** 3


def days_left(expire, now=None):
    try:
        end = datetime.fromisoformat(expire.replace('Z', '+00:00'))
    except (AttributeError, ValueError):
        return None
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return (end - (now or datetime.now(timezone.utc))).total_seconds() / 86400


def warning(user):
    """(kind, message) for the most urgent problem of a panel user, or None."""
    if user.status in ('limited', 'expired'):
        reason = 'حجم آن تمام شده' if user.status == 'limited' else 'زمان آن تمام شده'
        return 'ended', f'🔴 <b>سرویس شما قطع شده است</b>\n{reason}. برای وصل شدن دوباره تمدید کنید.'
    if user.status != 'active':
        return None
    if user.limit_bytes and user.current_bytes >= user.limit_bytes * 0.8:
        left = max(0, user.limit_bytes - user.current_bytes) / GIB
        percent = min(100, round(user.current_bytes * 100 / user.limit_bytes))
        return 'volume', f'⚠️ <b>{percent}٪ حجم شما مصرف شده</b>\nفقط {left:,.2f} گیگ باقی مانده است.'
    left = days_left(user.expire)
    if left is not None and left <= 3:
        when = 'کمتر از یک روز' if left < 1 else f'حدود {round(left)} روز'
        return 'days', f'⏳ <b>سرویس شما رو به پایان است</b>\n{when} دیگر اعتبار دارد.'
    return None


async def run_maintenance(store, telegram, settings):
    settings = await apply_overrides(settings, store)
    if settings.panel is None:
        return
    for client in await store.panel_clients_to_sync(BATCH):
        try:
            user = await settings.panel.get_user(client['username'])
            await store.save_panel_usage(client['order_id'], user.used_bytes)
            await offers.save_state(store, client['order_id'], user)
            found = warning(user)
            if not found:
                continue
            order = await store.get_order(client['order_id'])
            if not order or order['status'] != 'delivered' or await store.open_renewal(order['id']):
                continue
            kind, text = found
            if not await store.claim_alert(order['id'], kind, f'{user.limit_bytes}:{user.expire}'):
                continue
            await telegram.send_message(order['buyer_id'],
                f'{text}\n\n📦 {escape(order_label(order))} · <code>{order_ref(order)}</code>',
                {'inline_keyboard': [[button('🔄 تمدید اشتراک', f'renew:ask:{order["id"]}', 'success')],
                                     *([[button('🔁 خرید دوباره', f'again:{order["id"]}')]] if kind == 'ended' else []),
                                     [button('📊 وضعیت مصرف', f'ord:{order["id"]}')]]})
        except Exception as error:
            print('maintenance failed for one client:', type(error).__name__, error)
    for trial in await store.trials_to_sync(BATCH):
        try:
            user = await settings.panel.get_user(trial['username'])
            await store.save_trial_usage(trial['user_id'], user.used_bytes)
        except Exception as error:
            print('maintenance failed for one trial:', type(error).__name__, error)
