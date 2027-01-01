"""One free trial per Telegram account."""
from alerts import report
from hashlib import sha256
from html import escape

from menu import BACK_MENU, REMOVE_KEYBOARD, button, connect_url, copy_button, fa

MIB = 1024 ** 2


ASK_PHONE = ('📱 <b>یک قدم تا اکانت تست</b>\n\nتست برای هر نفر فقط یک بار است. '
             'با دکمهٔ پایین، شمارهٔ موبایل خودتان را بفرستید.')
PHONE_KEYBOARD = {'keyboard': [[{'text': '📱 ارسال شمارهٔ من', 'request_contact': True}]],
                  'resize_keyboard': True, 'one_time_keyboard': True}
USED_MENU = {'inline_keyboard': [[button('⚡ خرید اشتراک', 'menu:plans', 'primary')]] + BACK_MENU['inline_keyboard']}
USED_TEXT = 'اکانت تست هر نفر فقط یک بار است و قبلاً گرفته شده.'


def _off(settings):
    return settings.panel is None or settings.trial_mb <= 0


async def trial_callback(callback, store, telegram, settings):
    if callback.data != 'trial:get':
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id = callback.user_id
    if _off(settings):
        await telegram.send_message(user_id, 'اکانت تست فعلاً فعال نیست.', BACK_MENU)
    elif await store.has_trial(user_id):
        await telegram.send_message(user_id, USED_TEXT, USED_MENU)
    elif not await store.db.prepare('SELECT 1 AS found FROM trial_phones WHERE user_id=?').bind(user_id).first():
        await telegram.send_message(user_id, ASK_PHONE, PHONE_KEYBOARD)
    else:
        await _give(user_id, store, telegram, settings)
    return True


async def trial_contact(message, store, telegram, settings):
    contact = message.get('contact')
    if not isinstance(contact, dict):
        return False
    user_id = message['from']['id']
    # Only Telegram's own "share my number" carries the sender's id; a forwarded contact does not.
    if contact.get('user_id') != user_id:
        await telegram.send_message(user_id, 'فقط شمارهٔ خودتان را با دکمهٔ «ارسال شمارهٔ من» بفرستید.', PHONE_KEYBOARD)
        return True
    digits = ''.join(c for c in str(contact.get('phone_number', '')) if c.isdigit())
    if not (len(digits) == 12 and digits.startswith('989')):
        await telegram.send_message(user_id, 'اکانت تست فقط برای شماره‌های موبایل ایران است.', REMOVE_KEYBOARD)
        return True
    if _off(settings):
        await telegram.send_message(user_id, 'اکانت تست فعلاً فعال نیست.', REMOVE_KEYBOARD)
        return True
    await store.insert_user(user_id)
    phone_hash = sha256(digits.encode()).hexdigest()
    await store.db.prepare('INSERT OR IGNORE INTO trial_phones(phone_hash,user_id) VALUES(?,?)').bind(phone_hash, user_id).run()
    owner = await store.db.prepare('SELECT user_id FROM trial_phones WHERE phone_hash=?').bind(phone_hash).first()
    if not owner or owner['user_id'] != user_id:
        await telegram.send_message(user_id, USED_TEXT, REMOVE_KEYBOARD)
        return True
    await telegram.send_message(user_id, '✅ شماره تأیید شد.', REMOVE_KEYBOARD)
    await _give(user_id, store, telegram, settings)
    return True


async def _give(user_id, store, telegram, settings):
    username = f'test_{user_id}'
    if not await store.claim_trial(user_id, username):
        await telegram.send_message(user_id, USED_TEXT, USED_MENU)
        return
    try:
        user = await settings.panel.create_user(username, 0, 1, False, f'trial:{user_id}', settings.trial_mb * MIB)
    except Exception as error:
        print('trial failed:', type(error).__name__, error)
        await report(store, telegram, settings, 'trial', 'ساخت اکانت تست روی پنل ناموفق بود.')
        await store.release_trial(user_id)
        await telegram.send_message(user_id, 'ساخت اکانت تست الان ممکن نشد؛ کمی بعد دوباره امتحان کنید.', BACK_MENU)
        return
    link = user.subscription_url
    rows = [[dict(copy_button('📋 کپی لینک', link), style='success')]] if len(link) <= 256 else []
    connect = connect_url(settings.miniapp_url, link)
    if connect:
        rows.insert(0, [{'text': '⚡ اتصال با یک لمس', 'url': connect}])
    rows.append([button('📖 راهنمای اتصال', 'menu:help'), button('⚡ خرید اشتراک', 'menu:plans')])
    await telegram.send_message(user_id,
        '🎉 <b>اکانت تست شما آماده است</b>\n\n'
        f'<blockquote>📦 حجم: <b>{fa(settings.trial_mb)} مگابایت</b>\n⏳ مدت: <b>۱ روز از اولین اتصال</b></blockquote>\n\n'
        f'🔗 <b>لینک اتصال</b> (با لمس کپی می‌شود)\n<code>{escape(link)}</code>', {'inline_keyboard': rows})
