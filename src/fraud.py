"""Warn the owners when a customer photo was already seen before."""


async def check_photo(message, store, telegram, settings):
    photos = message.get('photo')
    if not isinstance(photos, list) or not photos or not isinstance(photos[-1], dict):
        return
    unique, user_id, message_id = photos[-1].get('file_unique_id'), message['from']['id'], message.get('message_id')
    if not isinstance(unique, str) or type(message_id) is not int or settings.is_admin(user_id):
        return
    added = await store.db.prepare(
        'INSERT OR IGNORE INTO receipt_photos(user_id,message_id,unique_id) VALUES(?,?,?)'
    ).bind(user_id, message_id, unique).run()
    if not added.meta.changes:
        return
    earlier = await store.db.prepare(
        'SELECT user_id FROM receipt_photos WHERE unique_id=? AND NOT (user_id=? AND message_id=?) LIMIT 1'
    ).bind(unique, user_id, message_id).first()
    if not earlier:
        return
    for admin_id in settings.admin_ids:
        try:
            await telegram.send_message(admin_id,
                '🚨 <b>عکس تکراری</b>\n'
                f'کاربر <code>{user_id}</code> عکسی فرستاد که قبلاً <code>{earlier["user_id"]}</code> فرستاده بود.\n'
                'اگر رسید پرداخت است، پیش از تأیید حتماً واریز را در بانک ببینید.', None)
        except Exception:
            pass
