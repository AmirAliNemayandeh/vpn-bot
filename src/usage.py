"""Live volume and time left for a panel-provisioned subscription."""
from datetime import datetime, timezone
from html import escape
from math import ceil

from menu import fa
from order_names import order_label, order_ref

GIB = 1024 ** 3
STATUS = {'on_hold': '🕓 منتظر اولین اتصال', 'active': '🟢 فعال', 'limited': '🔴 حجم تمام شده',
          'expired': '🔴 منقضی شده', 'disabled': '⚫️ غیرفعال'}


def bar(fraction, width=12):
    filled = min(width, max(0, round(fraction * width)))
    return '▰' * filled + '▱' * (width - filled)


def time_left(expire, duration_days, status, now=None):
    if status == 'on_hold':
        return f'{fa(duration_days)} روز از اولین اتصال'
    try:
        end = datetime.fromisoformat(expire.replace('Z', '+00:00'))
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
    except (AttributeError, ValueError):
        return 'نامشخص'
    return f"{fa(max(0, ceil((end - (now or datetime.now(timezone.utc))).total_seconds() / 86400)))} روز"


async def usage_card(order, store, settings):
    """The card text, or None when live data is not available."""
    if settings is None or settings.panel is None:
        return None
    client = await store.panel_client(order['id'])
    if client is None:
        return None
    try:
        user = await settings.panel.get_user(client['username'])
    except Exception as error:
        print('usage read failed:', type(error).__name__, error)
        return None
    await store.save_panel_usage(order['id'], user.used_bytes)
    used = user.current_bytes / GIB
    if user.limit_bytes:
        total = user.limit_bytes / GIB
        # The bar shows what is left, exactly like the meter in the Mini App.
        volume = (f'📦 مانده: <b>{fa(max(0, total - used), ",.2f")} گیگ</b> از {fa(total, ",.0f")} گیگ\n'
                  f'{bar(max(0, 1 - used / total))}\n'
                  f'مصرف: {fa(used, ",.2f")} گیگ ({fa(min(100, round(used / total * 100)))}٪)')
    else:
        volume = f'♾️ <b>حجم نامحدود</b>\nمصرف: {fa(used, ",.2f")} گیگ'
    return (f'💎 <b>سرویس {escape(order_label(order))}</b> · <code>{order_ref(order)}</code>\n'
            f'{STATUS.get(user.status, "⚪️ نامشخص")}\n\n'
            f'<blockquote>{volume}\n\n'
            f'⏳ زمان مانده: <b>{time_left(user.expire, order["duration_days"], user.status)}</b></blockquote>')
