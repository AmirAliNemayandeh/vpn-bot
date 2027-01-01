"""Nightly sales report and database backup for the owners."""
import json
from datetime import datetime, timedelta, timezone

from menu import fa, toman
import preferences
import web_push

TEHRAN = timezone(timedelta(hours=3, minutes=30))
REPORT_HOUR = 23
BACKUP_ROWS = 5000
# Sales records only; half-typed input states are not worth restoring.
BACKUP_TABLES = ('users', 'plans', 'orders', 'renewals', 'wallet_accounts', 'wallet_transactions', 'wallet_topups',
                 'wallet_gifts', 'accounting_entries', 'panel_clients', 'trial_accounts', 'inventory_items',
                 'volume_addons', 'resellers', 'revocations', 'crm_notes', 'incidents', 'ratings', 'support_tickets', 'support_messages', 'app_settings', 'admin_log', 'blocked_users')


async def claim(store, job, day):
    result = await store.db.prepare('INSERT OR IGNORE INTO job_runs(job,day) VALUES(?,?)').bind(job, day).run()
    return result.meta.changes > 0


async def report_text(store, settings, now):
    start = now.astimezone(TEHRAN).replace(hour=0, minute=0, second=0, microsecond=0)
    since = start.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    row = await store.db.prepare(
        "SELECT (SELECT COUNT(*) FROM users WHERE created_at>=?) AS users,"
        "(SELECT COUNT(*) FROM trial_accounts WHERE created_at>=?) AS trials,"
        "(SELECT COUNT(*) FROM orders WHERE created_at>=? AND status IN ('approved','delivery_started','delivered')) AS sales,"
        "(SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE created_at>=? AND payment_method='card' "
        " AND status IN ('approved','delivery_started','delivered')) AS amount,"
        "(SELECT COUNT(*) FROM orders WHERE status='pending_review') AS waiting,"
        "(SELECT COUNT(*) FROM support_tickets WHERE status='open') AS tickets"
    ).bind(since, since, since, since).first()
    total = await store.accounting_report(settings.cost_per_gb)
    return ('🌙 <b>گزارش امروز</b>\n\n'
            f'<blockquote>🛒 فروش: <b>{fa(row["sales"])}</b> سفارش · <b>{toman(row["amount"])}</b> کارتی\n'
            f'👥 کاربر تازه: <b>{fa(row["users"])}</b> · 🎁 تست: <b>{fa(row["trials"])}</b></blockquote>\n'
            f'<blockquote>🧾 رسید منتظر: <b>{fa(row["waiting"])}</b>\n💬 تیکت باز: <b>{fa(row["tickets"])}</b></blockquote>\n'
            f'📈 سود کل: <b>{toman(total["profit"])}</b>\n⏳ منتظر تسویه: <b>{toman(total["pending"])}</b>')


async def backup_json(store, now):
    tables = {}
    for name in BACKUP_TABLES:
        result = await store.db.prepare(f'SELECT * FROM {name} ORDER BY rowid DESC LIMIT {BACKUP_ROWS}').run()
        tables[name] = [{key: row[key] for key in _keys(row)} for row in result.results]
    return json.dumps({'created_at': now.isoformat(), 'tables': tables}, ensure_ascii=False, default=_plain)


def _keys(row):
    return row.keys() if hasattr(row, 'keys') else row.to_py().keys()


def _plain(value):
    # D1 returns blobs as buffers; keep them restorable as hex.
    if hasattr(value, 'to_py'):
        value = value.to_py()
    return bytes(value).hex()


async def push_summary(store, settings, local):
    """The day in one line on the owner's lock screen; the full report is in Telegram."""
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    row = await store.db.prepare(
        "SELECT (SELECT COUNT(*) FROM orders WHERE status IN ('approved','delivery_started','delivered') AND created_at>=?) AS n,"
        "(SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status IN ('approved','delivery_started','delivered') AND created_at>=?) AS total,"
        "(SELECT COUNT(*) FROM orders WHERE status='pending_review')+(SELECT COUNT(*) FROM wallet_topups WHERE status='pending_review')"
        "+(SELECT COUNT(*) FROM renewals WHERE status='pending_review') AS waiting,"
        "(SELECT COUNT(*) FROM support_tickets WHERE status='open') AS tickets,"
        "(SELECT COUNT(*) FROM crm_notes WHERE follow_up<=date('now','+1 day')) AS followups"
    ).bind(*[midnight.strftime('%Y-%m-%d %H:%M:%S')] * 2).first()
    body = f"{row['n']} فروش · {row['total']:,} تومان"
    if row['waiting'] or row['tickets']:
        body += f"\nمانده: {row['waiting']} رسید، {row['tickets']} تیکت"
    if row['followups']:
        body += f"\nپیگیری: {row['followups']} مشتری"
    if (await preferences.notices(store))['nightly']:
        await web_push.send(store, settings, '🌙 خلاصهٔ امروز', body, 'dash')


async def nightly(store, telegram, settings, now=None):
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(TEHRAN)
    if local.hour < REPORT_HOUR or not await claim(store, 'nightly', local.date().isoformat()):
        return False
    text = await report_text(store, settings, now)
    try:
        await push_summary(store, settings, local)
    except Exception as error:
        print('nightly push failed:', type(error).__name__)
    backup = await backup_json(store, now)
    for admin_id in settings.admin_ids:
        try:
            await telegram.send_message(admin_id, text, None)
            await telegram.send_document(admin_id, f'backup-{local.date().isoformat()}.json', backup,
                                         '💾 پشتیبان امروز. این فایل را برای کسی نفرستید.')
        except Exception as error:
            print('nightly report failed:', type(error).__name__, error)
    return True
