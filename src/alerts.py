"""Tell the owners about trouble before a customer does."""
from datetime import datetime, timezone

from menu import fa

SERIOUS = ('unreachable', 'http_401', 'http_403', 'http_5')


async def report(store, telegram, settings, kind, text, now=None):
    """Each kind of trouble is reported at most once in three hours."""
    now = now or datetime.now(timezone.utc)
    claimed = await store.db.prepare('INSERT OR IGNORE INTO job_runs(job,day) VALUES(?,?)'
                                     ).bind(f'alert:{kind}', f'{now.date().isoformat()}:{now.hour // 3}').run()
    if not claimed.meta.changes:
        return False
    for admin_id in settings.admin_ids:
        try:
            await telegram.send_message(admin_id, f'🚨 <b>هشدار</b>\n\n{text}', None)
        except Exception as error:
            print('alert failed:', type(error).__name__)
    return True


async def _count(store, query):
    return (await store.db.prepare(query).bind().first())['n']


async def check(store, telegram, settings):
    if settings.panel is not None:
        client = await store.db.prepare('SELECT username FROM panel_clients ORDER BY rowid DESC LIMIT 1').bind().first()
        if client:
            try:
                await settings.panel.get_user(client['username'])
                code = ''
            except Exception as error:
                code = str(getattr(error, 'code', 'unreachable'))
            down = await store.db.prepare("SELECT value FROM app_settings WHERE key='panel_down'").bind().first()
            if code.startswith(SERIOUS):
                await store.db.prepare("INSERT OR REPLACE INTO app_settings(key,value,updated_by) VALUES('panel_down',?,?)"
                                       ).bind(code, settings.admin_id).run()
                await report(store, telegram, settings, 'panel',
                             f'پنل جواب نمی‌دهد (<code>{code}</code>). ساخت و تمدید سرویس الان ممکن است خطا بدهد.')
            elif down and not code:
                await store.db.prepare("DELETE FROM app_settings WHERE key='panel_down'").bind().run()
                for admin_id in settings.admin_ids:
                    await telegram.send_message(admin_id, '✅ <b>پنل دوباره در دسترس است.</b>', None)
    waiting = await _count(store, "SELECT (SELECT COUNT(*) FROM orders WHERE status='pending_review' AND cancelled_at IS NULL "
                                  "AND created_at<datetime('now','-2 hours'))+(SELECT COUNT(*) FROM wallet_topups "
                                  "WHERE status='pending_review' AND created_at<datetime('now','-2 hours')) AS n")
    if waiting:
        await report(store, telegram, settings, 'waiting', f'{fa(waiting)} رسید بیش از دو ساعت است منتظر تأیید مانده.')
    stuck = await _count(store, "SELECT COUNT(*) AS n FROM volume_addons WHERE status='paying' "
                                "AND created_at<datetime('now','-15 minutes')")
    if stuck:
        await report(store, telegram, settings, 'addon-stuck',
                     f'{fa(stuck)} خرید حجم اضافه نیمه‌کاره مانده؛ کیف پول و حجم مشتری را بررسی کنید.')
