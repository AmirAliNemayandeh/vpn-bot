"""The free test as one of the customer's services: see it, name it, renew it on the same link."""
from datetime import datetime, timedelta, timezone
from html import escape

from menu import button, copy_button, fa
from pasarguard import GIB, PasarGuardError

MIB = 1024 ** 2
STATES = {'on_hold': '🕓 هنوز وصل نشده‌اید', 'active': '🟢 فعال', 'limited': '🔴 حجم تمام شده', 'expired': '🔴 زمان تمام شده',
          'disabled': '⛔️ قطع'}


async def find(store, user_id):
    """The test account, until a paid order has taken it over."""
    return await store.db.prepare(
        'SELECT * FROM trial_accounts WHERE user_id=? AND NOT EXISTS '
        '(SELECT 1 FROM panel_clients p WHERE p.username=trial_accounts.username)').bind(user_id).first()


def label(trial):
    return trial['name'] or 'اکانت تست'


async def _stop_asking(store, user_id):
    await store.db.prepare('UPDATE trial_accounts SET name_asked_at=NULL WHERE user_id=?').bind(user_id).run()


async def show(user_id, store, telegram, settings):
    trial = await find(store, user_id)
    if not trial:
        await telegram.send_message(user_id, 'اکانت تست شما به سرویس اصلی تبدیل شده است.',
                                    {'inline_keyboard': [[button('📦 سرویس‌هایم', 'mine:0', 'primary')]]})
        return
    text = f'🧪 <b>{escape(label(trial))}</b>\n\n'
    rows = []
    user = None
    if settings.panel is not None:
        try:
            user = await settings.panel.get_user(trial['username'])
        except Exception as error:
            print('trial read failed:', type(error).__name__)
    if user:
        text += (f'<blockquote>وضعیت: <b>{STATES.get(user.status, user.status)}</b>\n'
                 f'📊 مصرف: <b>{fa(user.current_bytes // MIB)}</b> از <b>{fa(user.limit_bytes // MIB)}</b> مگابایت</blockquote>\n\n'
                 f'🔗 <b>لینک اتصال</b>\n<code>{escape(user.subscription_url)}</code>\n\n')
        if len(user.subscription_url) <= 256:
            rows.append([copy_button('📋 کپی لینک', user.subscription_url)])
    else:
        text += 'وضعیت زنده الان از سرور نیامد.\n\n'
    text += 'با «تمدید»، پلنی که می‌خرید روی همین لینک فعال می‌شود و لازم نیست چیزی را عوض کنید.'
    rows += [[button('🔄 تمدید روی همین لینک', 'tr:up', 'success')], [button('✏️ تغییر نام', 'tr:name'), button('📖 راهنما', 'menu:help')],
             [button('↩️ سرویس‌های من', 'mine:0')]]
    await telegram.send_message(user_id, text, {'inline_keyboard': rows})


async def callback(callback, store, telegram, settings):
    data, user_id = callback.data, callback.user_id
    if data != 'tr:name':
        await _stop_asking(store, user_id)
    if data in ('menu:plans', 'menu:home', 'mine:0', 'menu:mine'):  # They left the renewal, so a later purchase is a new service.
        await store.db.prepare('UPDATE trial_accounts SET upgrade_wanted_at=NULL WHERE user_id=?').bind(user_id).run()
        return False
    if data not in ('tr:show', 'tr:up', 'tr:name'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    if data == 'tr:show' or not await find(store, user_id):
        await show(user_id, store, telegram, settings)
    elif data == 'tr:name':
        await store.db.prepare("UPDATE trial_accounts SET name_asked_at=datetime('now') WHERE user_id=?").bind(user_id).run()
        await telegram.send_message(user_id, '✏️ نام تازهٔ این سرویس را بفرستید (تا ۳۲ نویسه).',
                                    {'inline_keyboard': [[button('↩️ بازگشت', 'tr:show')]]})
    else:
        await store.db.prepare("UPDATE trial_accounts SET upgrade_wanted_at=datetime('now') WHERE user_id=?").bind(user_id).run()
        plans = await store.db.prepare(
            "SELECT id,name,price_toman FROM plans WHERE active=1 AND category!='custom' ORDER BY category,volume_gb,id LIMIT 12"
        ).bind().run()
        rows = [[button(f"{p['name']} · {fa(p['price_toman'])} تومان", f"plan:{p['id']}")] for p in plans.results]
        rows.append([button('↩️ بازگشت', 'tr:show')])
        await telegram.send_message(user_id, '🔄 <b>تمدید اکانت تست</b>\n\nپلن را انتخاب کنید. بعد از پرداخت، روی همین لینک فعال می‌شود.',
                                    {'inline_keyboard': rows})
    return True


async def name_typed(message, store, telegram, settings):
    text, user_id = message.get('text'), message['from']['id']
    if not isinstance(text, str):
        return False
    asked = await store.db.prepare(
        "SELECT 1 AS x FROM trial_accounts WHERE user_id=? AND name_asked_at>datetime('now','-5 minutes')").bind(user_id).first()
    if not asked:
        return False
    if text.startswith('/'):
        await _stop_asking(store, user_id)
        return False
    name = ' '.join(text.split())
    if not 1 <= len(name) <= 32:
        await telegram.send_message(user_id, 'نام باید ۱ تا ۳۲ نویسه باشد. دوباره بفرستید.', None)
        return True
    await store.db.prepare('UPDATE trial_accounts SET name=?,name_asked_at=NULL WHERE user_id=?').bind(name, user_id).run()
    await show(user_id, store, telegram, settings)
    return True


async def upgrade(order, store, settings):
    """For an order that renews a test: raise that panel user instead of making a new one.

    Returns (username, panel user), or None when a new user should be created.
    """
    trial = await store.db.prepare('SELECT * FROM trial_accounts WHERE upgrade_order=?').bind(order['id']).first()
    if not trial or trial['user_id'] != order['buyer_id']:
        return None
    try:
        user = await settings.panel.get_user(trial['username'])
        if user.status == 'disabled':
            return None
        # The goal is stored first, so a retry never adds the volume or days twice.
        if not trial['up_saved']:
            seconds = order['duration_days'] * 86400
            limit = 0 if order['unlimited'] else user.current_bytes + order['volume_gb'] * GIB
            expire = hold = None
            if user.status == 'on_hold':
                hold = seconds
            else:
                now = datetime.now(timezone.utc)
                end = datetime.fromisoformat(user.expire.replace('Z', '+00:00')) if user.expire else now
                end = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
                expire = (max(end, now) + timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')
            await store.db.prepare('UPDATE trial_accounts SET up_saved=1,up_limit=?,up_expire=?,up_hold=? WHERE user_id=?'
                                   ).bind(limit, expire, hold, trial['user_id']).run()
            trial = await store.db.prepare('SELECT * FROM trial_accounts WHERE user_id=?').bind(trial['user_id']).first()
        changes = {'data_limit': trial['up_limit']}
        if trial['up_hold']:
            changes['on_hold_expire_duration'] = trial['up_hold']
        if trial['up_expire']:
            changes['expire'] = trial['up_expire']
        if user.status in ('limited', 'expired'):
            changes['status'] = 'active'
        return trial['username'], await settings.panel.modify_user(trial['username'], changes)
    except PasarGuardError as error:
        if error.code in ('http_403', 'http_404'):  # No right to edit, or the test was removed: a fresh link instead.
            return None
        raise


async def keep_name(order_id, store):
    """The name given to the test stays on the service it became."""
    trial = await store.db.prepare('SELECT name FROM trial_accounts WHERE upgrade_order=?').bind(order_id).first()
    if trial and trial['name']:
        await store.db.prepare('UPDATE OR IGNORE orders SET display_name=?,display_name_key=? WHERE id=?'
                               ).bind(trial['name'], trial['name'].casefold(), order_id).run()
