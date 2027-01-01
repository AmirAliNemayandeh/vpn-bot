"""The main owner's web panel: signing in through Telegram, and everything behind it."""
import json
import secrets
from hashlib import sha256
from html import escape

import admin_api
import revoke
from menu import button
from order_names import order_label, order_ref
from web_page import PAGE

JSON = 'application/json; charset=utf-8'
SESSION = '+12 hours'
PAGE_SIZE = 25
NAME = "COALESCE(NULLIF(n.name,''),CASE WHEN COALESCE(n.username,'')<>'' THEN '@'||n.username ELSE 'کاربر '||{id} END)"
SOLD = "('approved','delivery_started','delivered')"


def _hash(token):
    return sha256(token.encode()).hexdigest()


async def _issue(store, kind, ttl):
    token = secrets.token_urlsafe(32)
    await store.db.prepare("DELETE FROM panel_tokens WHERE expires_at<=datetime('now')").bind().run()
    await store.db.prepare("INSERT INTO panel_tokens(hash,kind,expires_at) VALUES(?,?,datetime('now',?))"
                           ).bind(_hash(token), kind, ttl).run()
    return token


async def send_link(store, telegram, settings):
    """A one-time sign-in link, sent to the main owner and nobody else."""
    base = settings.miniapp_url
    if not base or not base.endswith('/app'):
        return False
    recent = await store.db.prepare("SELECT COUNT(*) AS n FROM panel_tokens WHERE kind='link' "
                                    "AND created_at>datetime('now','-10 minutes')").bind().first()
    if recent['n'] >= 5:
        return False
    url = base[:-4] + '/panel#k=' + await _issue(store, 'link', '+10 minutes')
    await telegram.send_message(settings.admin_id,
        '🖥 <b>ورود به پنل وب</b>\n\nاین لینک یک‌بار مصرف است و تا ۱۰ دقیقه کار می‌کند. آن را برای کسی نفرستید.\n'
        'اگر شما درخواست نداده‌اید، بازش نکنید.', {'inline_keyboard': [[{'text': '🔐 باز کردن پنل', 'url': url}]]})
    return True


async def panel_command(callback_or_id, store, telegram, settings):
    if callback_or_id != settings.admin_id:
        return False
    if not await send_link(store, telegram, settings):
        await telegram.send_message(settings.admin_id, 'لینک الان ساخته نشد؛ چند دقیقه دیگر دوباره امتحان کنید.', None)
    return True


async def _signed_in(store, session):
    if not session or len(session) > 100:
        return False
    return await store.db.prepare("SELECT 1 AS x FROM panel_tokens WHERE hash=? AND kind='session' "
                                  "AND expires_at>datetime('now')").bind(_hash(session)).first() is not None


async def _rows(store, query, *args):
    return [dict(row) for row in (await store.db.prepare(query).bind(*args).run()).results]


async def overview(store, telegram, settings):
    base = await admin_api.handle_admin(settings.admin_id, {'op': 'overview'}, store, telegram, settings)
    ids = {row['user'] for key in ('receipts', 'todo', 'tickets') for row in base[key]} | {row['admin_id'] for row in base['log']}
    found = await _rows(store, 'SELECT user_id,name,username FROM user_names WHERE user_id IN '
                        f"({','.join('?' * len(ids))})", *ids) if ids else []
    return dict(base, names={row['user_id']: row['name'] or '@' + row['username'] for row in found if row['name'] or row['username']})


async def dashboard(store, telegram, settings):
    base = await overview(store, telegram, settings)
    days = await _rows(store,
        f"SELECT date(created_at) AS day,COUNT(*) AS n,SUM(amount_toman) AS total FROM orders WHERE status IN {SOLD} "
        "AND created_at>=date('now','-29 days') GROUP BY date(created_at)")
    top = await _rows(store,
        f"SELECT plan_name AS name,COUNT(*) AS n,SUM(amount_toman) AS total FROM orders WHERE status IN {SOLD} "
        "AND created_at>=date('now','-29 days') GROUP BY plan_name ORDER BY n DESC LIMIT 6")
    extra = (await _rows(store,
        "SELECT (SELECT COUNT(*) FROM users WHERE created_at>=date('now','-6 days')) AS new_users,"
        "(SELECT COUNT(*) FROM orders WHERE status='awaiting_receipt' AND cancelled_at IS NULL) AS unpaid,"
        "(SELECT COUNT(*) FROM revocations WHERE restored_at IS NULL) AS revoked,"
        "(SELECT COUNT(DISTINCT buyer_id) FROM orders WHERE status='delivered') AS customers"))[0]
    return dict(base, days=days, top=top, extra=extra, report=await store.accounting_report(settings.cost_per_gb))


async def orders(store, data):
    status, term = str(data.get('status') or ''), str(data.get('term') or '').strip()[:64]
    page = max(0, min(int(data.get('page') or 0), 1000))
    where, args = [], []
    if status == 'paid':
        where.append(f'o.status IN {SOLD}')
    elif status == 'revoked':
        where.append('EXISTS (SELECT 1 FROM revocations r WHERE r.order_id=o.id AND r.restored_at IS NULL)')
    elif status:
        where.append('o.status=? AND o.cancelled_at IS NULL')
        args.append(status)
    if term:
        where.append('(o.display_name LIKE ? OR o.public_code LIKE ? OR o.id LIKE ? OR CAST(o.buyer_id AS TEXT) LIKE ? '
                     'OR n.name LIKE ? OR n.username LIKE ?)')
        args += [f'%{term.lstrip("@#")}%'] * 6
    clause = ('WHERE ' + ' AND '.join(where)) if where else ''
    rows = await _rows(store,
        'SELECT o.id,o.public_code AS code,o.display_name AS name,o.plan_name AS plan,o.amount_toman AS amount,'
        'o.payment_method AS method,o.status,o.cancelled_at,o.created_at,o.buyer_id AS user,'
        + NAME.format(id='o.buyer_id') + ' AS buyer,'
        'EXISTS (SELECT 1 FROM revocations r WHERE r.order_id=o.id AND r.restored_at IS NULL) AS revoked '
        f'FROM orders o LEFT JOIN user_names n ON n.user_id=o.buyer_id {clause} '
        f'ORDER BY o.created_at DESC,o.rowid DESC LIMIT {PAGE_SIZE + 1} OFFSET ?', *args, page * PAGE_SIZE)
    return {'orders': rows[:PAGE_SIZE], 'more': len(rows) > PAGE_SIZE, 'page': page}


async def order(store, settings, order_id):
    found = await store.get_order(str(order_id))
    if not found:
        raise ValueError('unknown order')
    buyer = await _rows(store, 'SELECT ' + NAME.format(id='?') + ' AS name,n.username FROM (SELECT 1) LEFT JOIN user_names n ON n.user_id=?',
                        found['buyer_id'], found['buyer_id'])
    link, live = None, None
    item = await store.delivered_item(found['id'], found['buyer_id']) if found['status'] == 'delivered' else None
    if item and settings.vault:
        try:
            link = await settings.vault.open(item)
        except Exception:
            pass
    client = await store.panel_client(found['id'])
    if client and settings.panel:
        try:
            user = await settings.panel.get_user(client['username'])
            live = {'status': user.status, 'used': user.current_bytes, 'limit': user.limit_bytes, 'expire': user.expire}
        except Exception as error:
            print('panel read failed:', type(error).__name__)
    keys = ('id', 'public_code', 'display_name', 'plan_name', 'amount_toman', 'payment_method', 'status', 'cancelled_at',
            'created_at', 'buyer_id', 'volume_gb', 'duration_days', 'unlimited')
    return {'order': {key: found.get(key) for key in keys}, 'receipt': bool(found.get('receipt_file_id')),
            'buyer': buyer[0], 'link': link, 'live': live, 'username': client['username'] if client else None,
            'renewals': await _rows(store, 'SELECT amount_toman AS amount,status,created_at FROM renewals WHERE order_id=? '
                                    'ORDER BY created_at DESC', found['id']),
            'events': await _rows(store, 'SELECT * FROM order_events WHERE order_id=? ORDER BY id', found['id']),
            'revocations': await _rows(store, 'SELECT reason,mode,refund_toman,created_at,restored_at FROM revocations '
                                       'WHERE order_id=? ORDER BY created_at DESC', found['id'])}


async def topups(store):
    return {'topups': await _rows(store,
        'SELECT t.id,t.user_id AS user,t.amount_toman AS amount,t.status,t.created_at,' + NAME.format(id='t.user_id') + ' AS buyer '
        "FROM wallet_topups t LEFT JOIN user_names n ON n.user_id=t.user_id WHERE t.status IN ('approved','pending_review','rejected') "
        'ORDER BY t.created_at DESC LIMIT 60')}


async def revoke_topup(store, telegram, settings, topup_id, reason):
    """A wallet charge approved by mistake: the money leaves the wallet and the income."""
    reason = str(reason or '').strip()
    found = await store.get_topup(str(topup_id))
    if not found or found['status'] != 'approved' or not 3 <= len(reason) <= 500:
        raise revoke.RevokeError('این شارژ قابل لغو نیست، یا علت را ننوشته‌اید.')
    if await store.wallet_balance(found['user_id']) < found['amount_toman']:
        raise revoke.RevokeError('مشتری این پول را خرج کرده است؛ اول سفارش‌هایش را لغو کنید.')
    key = 'untopup:' + found['id']
    await store.db.batch([
        store.db.prepare("INSERT OR IGNORE INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                         "VALUES(?,?,?,'purchase',?)").bind(key, found['user_id'], -found['amount_toman'], key),
        store.db.prepare("UPDATE wallet_topups SET status='rejected' WHERE id=? AND status='approved'").bind(found['id']),
    ])
    await revoke._tell(telegram, found['user_id'], f'⛔️ <b>شارژ کیف پول لغو شد</b>\n{found["amount_toman"]:,} تومان\n\n'
                                                   f'<b>علت:</b> {escape(reason)}')
    return {'ok': True}


async def adjust_wallet(store, telegram, settings, user_id, amount, reason):
    user_id, amount, reason = int(user_id), int(amount), str(reason or '').strip()[:300]
    if not amount or abs(amount) > 100_000_000 or len(reason) < 3:
        raise revoke.RevokeError('مبلغ و علت را درست وارد کنید.')
    if amount < 0 and await store.wallet_balance(user_id) < -amount:
        raise revoke.RevokeError('موجودی کیف پول کافی نیست.')
    key = 'adjust:' + secrets.token_hex(12)
    await store.db.prepare("INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) VALUES(?,?,?,?,?)"
                           ).bind(key, user_id, amount, 'topup' if amount > 0 else 'purchase', key).run()
    await revoke._tell(telegram, user_id, f'👛 <b>{abs(amount):,} تومان</b> {"به کیف پول شما اضافه شد" if amount > 0 else "از کیف پول شما کم شد"}.'
                                          f'\n<b>علت:</b> {escape(reason)}')
    return {'ok': True, 'balance': await store.wallet_balance(user_id)}


async def message_user(store, telegram, user_id, text):
    text = str(text or '').strip()
    if not 1 <= len(text) <= 2000:
        raise ValueError('bad message')
    await telegram.send_message(int(user_id), f'📣 <b>پیام پشتیبانی</b>\n\n{escape(text)}',
                                {'inline_keyboard': [[button('🎧 پاسخ', 'menu:support', 'primary')]]})
    return {'ok': True}


EXPORTS = {
    'orders': ('SELECT public_code,display_name,buyer_id,plan_name,amount_toman,payment_method,status,created_at FROM orders '
               'ORDER BY created_at DESC LIMIT 5000'),
    'users': ('SELECT u.telegram_user_id,n.name,n.username,w.balance_toman,u.created_at FROM users u '
              'LEFT JOIN user_names n ON n.user_id=u.telegram_user_id LEFT JOIN wallet_accounts w ON w.user_id=u.telegram_user_id '
              'ORDER BY u.created_at DESC LIMIT 5000'),
    'finance': 'SELECT kind,amount_toman,title,created_at,voided_at FROM accounting_entries ORDER BY created_at DESC LIMIT 5000',
}


def _cell(value):
    text = '' if value is None else str(value)
    # A name beginning with = would run as a formula in a spreadsheet.
    if text[:1] in ('=', '+', '-', '@', '\t') and not text.lstrip('-').isdigit():
        text = "'" + text
    return '"' + text.replace('"', '""') + '"'


async def export(store, what):
    if what not in EXPORTS:
        raise ValueError('unknown export')
    rows = await _rows(store, EXPORTS[what])
    lines = [','.join(map(_cell, rows[0].keys()))] if rows else []
    lines += [','.join(map(_cell, row.values())) for row in rows]
    return {'name': f'{what}.csv', 'csv': '\ufeff' + '\r\n'.join(lines)}


async def operate(data, store, telegram, settings):
    op, owner = data.get('op'), settings.admin_id
    if op == 'overview':
        return await overview(store, telegram, settings)
    if op == 'dashboard':
        return await dashboard(store, telegram, settings)
    if op == 'orders':
        return await orders(store, data)
    if op == 'order':
        return await order(store, settings, data.get('id'))
    if op == 'topups':
        return await topups(store)
    if op == 'export':
        return await export(store, data.get('what'))
    if op == 'logout':
        await store.db.prepare('DELETE FROM panel_tokens').bind().run()
        return {'ok': True}
    if op in ('revoke', 'restore', 'topup_revoke', 'wallet_adjust', 'message'):
        if op == 'revoke':
            result = await revoke.revoke(store, telegram, settings, str(data.get('id')), data.get('reason'),
                                         data.get('mode'), data.get('refund'))
        elif op == 'restore':
            result = await revoke.restore(store, telegram, settings, str(data.get('id')))
        elif op == 'topup_revoke':
            result = await revoke_topup(store, telegram, settings, data.get('id'), data.get('reason'))
        elif op == 'wallet_adjust':
            result = await adjust_wallet(store, telegram, settings, data.get('id'), data.get('amount'), data.get('reason'))
        else:
            result = await message_user(store, telegram, data.get('id'), data.get('text'))
        labels = {'revoke': 'لغو سفارش', 'restore': 'برگرداندن سفارش', 'topup_revoke': 'لغو شارژ',
                  'wallet_adjust': 'تغییر کیف پول', 'message': 'پیام به کاربر'}
        await admin_api.log(store, owner, f'{labels[op]} {str(data.get("id"))[:8]}')
        return result
    return await admin_api.handle_admin(owner, data, store, telegram, settings)


def _answer(status, value):
    return status, JSON, json.dumps(value, ensure_ascii=False)


async def handle_panel(method, path, session, body, store, telegram, settings):
    if path in ('/panel', '/panel/') and method == 'GET':
        return 200, 'text/html; charset=utf-8', PAGE
    if method != 'POST' or not path.startswith('/panel/api/') or len(body or '') > 20000:
        return _answer(404, {'error': 'not_found'})
    try:
        data = json.loads(body or '{}')
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        return _answer(400, {'error': 'bad_request'})
    if path == '/panel/api/request':  # Anyone may press it; the link only ever reaches the owner.
        await send_link(store, telegram, settings)
        return _answer(200, {'ok': True})
    if path == '/panel/api/login':
        used = await store.db.prepare("DELETE FROM panel_tokens WHERE hash=? AND kind='link' AND expires_at>datetime('now')"
                                      ).bind(_hash(str(data.get('key'))[:100])).run()
        if not used.meta.changes:
            return _answer(401, {'error': 'expired'})
        token = await _issue(store, 'session', SESSION)
        await telegram.send_message(settings.admin_id, '🔓 یک ورود تازه به پنل وب ثبت شد.', {'inline_keyboard': [
            [button('خروج از همهٔ دستگاه‌ها', 'web:out', 'danger')]]})
        return _answer(200, {'session': token})
    if not await _signed_in(store, session):
        return _answer(401, {'error': 'unauthorized'})
    try:
        store.auto_provision = settings.panel is not None
        return _answer(200, await operate(data, store, telegram, settings))
    except revoke.RevokeError as error:
        return _answer(400, {'error': 'refused', 'reason': str(error)})
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        print('panel request refused:', type(error).__name__, error)
        return _answer(400, {'error': 'bad_request'})


async def web_callback(callback, store, telegram, settings):
    if callback.data not in ('web:link', 'web:out'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    if callback.user_id != settings.admin_id:
        return True
    if callback.data == 'web:link':
        await panel_command(callback.user_id, store, telegram, settings)
    else:
        await store.db.prepare('DELETE FROM panel_tokens').bind().run()
        await telegram.send_message(settings.admin_id, '✅ همهٔ ورودها و لینک‌های پنل وب باطل شدند.', None)
    return True
