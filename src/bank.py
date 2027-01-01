"""Reads the bank's deposit text, finds the payment it belongs to and asks the owner; approving stays by hand."""
import hmac
import json
import re
import secrets
from hashlib import sha256
from html import escape

from admin_api import rows
from menu import button, toman

DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩كي', '01234567890123456789کی')


def amount_of(text):
    """Toman of a deposit message, or None. The bank writes Rial followed by a plus sign."""
    text = str(text).translate(DIGITS)
    if 'مانده' not in text or 'رمز' in text:
        return None
    found = re.search(r'(?<![\d,])(\d[\d,]{3,})\s*\+', text)
    if not found:
        return None
    rial = int(found.group(1).replace(',', ''))
    return rial // 10 if rial >= 10 and rial % 10 == 0 else None


async def new_key(store):
    key = secrets.token_urlsafe(24)
    await store.db.prepare('INSERT INTO bank_config(id,key_hash) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET key_hash=excluded.key_hash,last_at=NULL'
                           ).bind(sha256(key.encode()).hexdigest()).run()
    return {'key': key}


async def off(store):
    await store.db.prepare('DELETE FROM bank_config').bind().run()
    return {'ok': True}


async def info(store):
    found = await rows(store, 'SELECT last_at FROM bank_config WHERE id=1')
    return {'on': bool(found), 'last_at': found[0]['last_at'] if found else None, 'seen': await seen(store)}


async def seen(store):
    """Waiting payments whose exact amount arrived in the last two days."""
    found = await rows(store,
        "WITH waiting(id,kind,amount,state,created_at) AS ("
        "SELECT id,'order',amount_toman,status,created_at FROM orders WHERE status IN ('awaiting_receipt','pending_review') AND cancelled_at IS NULL "
        "UNION ALL SELECT id,'topup',amount_toman,status,created_at FROM wallet_topups WHERE status IN ('awaiting_receipt','pending_review') "
        "UNION ALL SELECT id,'renewal',amount_toman,status,created_at FROM renewals WHERE status IN ('awaiting_receipt','pending_review')) "
        "SELECT id,kind,amount,state FROM waiting WHERE created_at>datetime('now','-2 days') AND amount IN "
        "(SELECT amount_toman FROM bank_deposits WHERE received_at>datetime('now','-2 days'))")
    return found


BUTTONS = {'order': ('review:approve:', 'سفارش'), 'topup': ('wallet:admin:approve:', 'شارژ کیف پول'),
           'renewal': ('renew:admin:approve:', 'تمدید')}


async def receive(key, body, store, telegram, settings):
    """(status, answer) for the phone's automation."""
    config = await rows(store, 'SELECT key_hash FROM bank_config WHERE id=1')
    if not config or not hmac.compare_digest(sha256(str(key or '').encode()).hexdigest(), config[0]['key_hash']):
        return 403, {'error': 'forbidden'}
    if len(body or '') > 2000:
        return 400, {'error': 'too_long'}
    try:
        text = json.loads(body)['text']
        assert isinstance(text, str)
    except (ValueError, KeyError, TypeError, AssertionError):
        return 400, {'error': 'bad_request'}
    await store.db.prepare('UPDATE bank_config SET last_at=CURRENT_TIMESTAMP WHERE id=1').bind().run()
    amount = amount_of(text)
    if amount is None:
        return 200, {'result': 'ignored'}
    added = await store.db.prepare('INSERT OR IGNORE INTO bank_deposits(hash,amount_toman) VALUES(?,?)'
                                   ).bind(sha256(text.strip().encode()).hexdigest(), amount).run()
    await store.db.prepare("DELETE FROM bank_deposits WHERE received_at<=datetime('now','-2 days')").bind().run()
    if not added.meta.changes:
        return 200, {'result': 'duplicate'}
    matches = [m for m in await seen(store) if m['amount'] == amount]
    if not matches:
        return 200, {'result': 'no_match'}
    lines, keyboard = [f'🏦 <b>واریز {toman(amount)} رسید</b>'], []
    for m in matches[:8]:
        prefix, title = BUTTONS[m['kind']]
        short = escape(m['id'][:8])
        if m['state'] == 'pending_review':
            lines.append(f'• {title} <code>{short}</code>: منتظر تأیید')
            keyboard.append([button(f'✅ بررسی {title} {m["id"][:8]}', prefix + m['id'], 'success')])
        else:
            lines.append(f'• {title} <code>{short}</code>: مشتری هنوز رسید نفرستاده')
    if len(matches) > 1:
        lines.append('چند مورد هم‌مبلغ است؛ رسیدها را بررسی کنید.')
    await telegram.send_message(settings.admin_id, '\n'.join(lines), {'inline_keyboard': keyboard} if keyboard else None)
    return 200, {'result': 'matched'}
