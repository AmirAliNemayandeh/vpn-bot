"""The first screen: a newcomer is invited to try, a customer sees their service."""
from html import escape

from access import is_admin
from menu import TRIAL_ROW, button, fa, main_menu_for, with_app
import reseller
from order_names import order_label
from usage import bar, time_left

GIB = 1024 ** 3
BANNERS = {
    'degraded': '🟡 <b>بعضی سرورها اختلال دارند.</b>\nدر حال رفع است؛ تیکت لازم نیست.',
    'down': '🔴 <b>سرویس موقتاً قطع است.</b>\nدر حال رفع است؛ تیکت لازم نیست.',
}
HELP_ROW = [button('📖 راهنما', 'menu:help'), button('🎧 پشتیبانی', 'menu:support')]
BUY_ROW = [button('🛒 خرید سرویس', 'menu:plans', 'primary')]
ACCOUNT = button('👤 حساب من', 'me:show')


async def latest_service(user_id, store):
    row = await store.db.prepare("SELECT id FROM orders WHERE buyer_id=? AND status='delivered' "
                                 'ORDER BY created_at DESC,rowid DESC LIMIT 1').bind(user_id).first()
    return await store.get_order(row['id']) if row else None


async def live(order, store, settings):
    """The panel's view of one service, or None when it cannot be read right now."""
    if settings.panel is None:
        return None
    client = await store.panel_client(order['id'])
    if client is None:
        return None
    try:
        return await settings.panel.get_user(client['username'])
    except Exception as error:
        print('usage read failed:', type(error).__name__)
        return None


def status_lines(order, user):
    if user is None:
        return 'برای دیدن مصرف، «سرویس‌های من» را بزنید.'
    if user.status in ('limited', 'expired'):
        return '🔴 ' + ('حجم تمام شده است' if user.status == 'limited' else 'زمان تمام شده است')
    if user.limit_bytes:
        left = max(0, user.limit_bytes - user.current_bytes)
        volume = f'{bar(left / user.limit_bytes, 10)} <b>{fa(left / GIB, ",.1f")} گیگ</b> مانده'
    else:
        volume = '♾️ حجم نامحدود'
    return f'{volume}\n⏳ {time_left(user.expire, order["duration_days"], user.status)} تا پایان'


async def screen(user_id, store, settings, trial, notes=''):
    """(text, keyboard) of the home screen."""
    admin_ids = settings.admin_ids
    order = await latest_service(user_id, store)
    name = await store.db.prepare('SELECT name FROM user_names WHERE user_id=?').bind(user_id).first()
    hello = f'سلام {escape(name["name"].split()[0])} 👋' if name and name['name'].split() else 'سلام 👋'
    if order is None:
        text = (f'{hello}\n\n🌌 <b>به AF VPN خوش آمدید</b>\nاینترنت پرسرعت، تحویل خودکار در همین چت.'
                + ('\n\n🎁 اول رایگان امتحان کنید.' if trial else ''))
        rows = ([TRIAL_ROW] if trial else []) + main_menu_for(user_id, admin_ids)['inline_keyboard']
    else:
        user = await live(order, store, settings)
        text = (f'{hello}\n\n<blockquote>📶 <b>{escape(order_label(order))}</b>\n'
                f'{status_lines(order, user)}</blockquote>')
        renew = button('🔄 تمدید', f'renew:ask:{order["id"]}', 'primary')
        if user is not None and user.status in ('limited', 'expired'):
            rows = [[renew, button('🔁 خرید دوباره', f'again:{order["id"]}')]]
        else:
            rows = [[button('⚡ اتصال', f'cfg:{order["id"]}', 'success'), renew]]
        second = [button('📦 سرویس‌هایم', 'menu:mine')]
        if user is not None and user.limit_bytes and user.status in ('active', 'limited', 'on_hold') and await _addons_on(store):
            second.insert(0, button('➕ حجم اضافه', f'add:{order["id"]}'))
        rows += [second, BUY_ROW, [ACCOUNT], HELP_ROW]
        if is_admin(user_id, admin_ids):
            rows.append([button('🔐 مدیریت', 'adm:home')])
    if await reseller.percent_of(store, user_id):
        rows.insert(0, [button('🤝 پنل نماینده', 'rs:home')])
    if notes:
        text += '\n\n' + notes
    menu = with_app({'inline_keyboard': rows}, settings.miniapp_url)
    return text, menu


async def _addons_on(store):
    import club
    return (await club.config(store))['addon_on']
