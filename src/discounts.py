"""Discount codes for purchases and renewals; one use per customer."""
import re
import secrets
from html import escape

import club
import reseller
from menu import button, fa, toman

PROMPT = '🎟 کد تخفیف را در پاسخ به همین پیام بنویسید.'
TRIES_PER_HOUR = 10
# A cancelled order or a rejected receipt gives its use back.
LIVE = ("(EXISTS (SELECT 1 FROM orders o WHERE o.id=d.order_id AND o.cancelled_at IS NULL AND o.status<>'rejected') "
        "OR EXISTS (SELECT 1 FROM renewals r WHERE r.id=d.order_id AND r.status<>'rejected'))")
PAID = ("(EXISTS (SELECT 1 FROM orders o WHERE o.id=d.order_id AND o.status IN ('approved','delivery_started','delivered')) "
        "OR EXISTS (SELECT 1 FROM renewals r WHERE r.id=d.order_id AND r.status IN ('payment_verified','completed')))")


def normalize(value):
    code = str(value or '').strip().upper()
    return code if re.fullmatch(r'[A-Z0-9_-]{3,24}', code) else None


def amount_off(rule, price):
    """The same arithmetic as the order insert."""
    if rule['fixed_toman']:
        return min(rule['fixed_toman'], price * 9 // 10)
    off = price * rule['percent'] // 100
    return min(off, rule['cap_toman']) if rule['cap_toman'] else off


# Price expression for an INSERT ... SELECT; takes the order id as its one parameter.
def priced(column):
    return (f"{column} - COALESCE((SELECT CASE WHEN d.fixed_toman>0 THEN MIN(d.fixed_toman,{column}*9/10) "
            f"WHEN d.cap_toman>0 THEN MIN({column}*d.percent/100,d.cap_toman) ELSE {column}*d.percent/100 END "
            f"FROM order_discounts d WHERE d.order_id=?),0)")


def describe(rule):
    if rule['fixed_toman']:
        return f'{toman(rule["fixed_toman"])} تخفیف'
    cap = f' (تا سقف {toman(rule["cap_toman"])})' if rule['cap_toman'] else ''
    return f'{fa(rule["percent"])}٪ تخفیف{cap}'


async def check(store, code, user_id, price=None):
    """(rule, None) when this customer can use the code, else (None, reason)."""
    rule = await store.db.prepare('SELECT * FROM discount_codes WHERE code=?').bind(code or '').first()
    if not rule or not rule['active']:
        return None, 'کد تخفیف معتبر نیست.'
    if rule['expires_at'] and await store.db.prepare("SELECT 1 AS late WHERE ?<=datetime('now')").bind(rule['expires_at']).first():
        return None, 'مهلت این کد تمام شده است.'
    owner = await store.db.prepare('SELECT user_id FROM code_owners WHERE code=?').bind(code).first()
    if owner and owner['user_id'] != user_id:
        return None, 'کد تخفیف معتبر نیست.'
    used = await store.db.prepare(
        f'SELECT COUNT(*) AS n,COALESCE(SUM(d.user_id=?),0) AS mine FROM order_discounts d WHERE d.code=? AND {LIVE}'
    ).bind(user_id, code).first()
    if used['mine']:
        return None, 'این کد را قبلاً استفاده کرده‌اید.'
    if used['n'] >= rule['max_uses']:
        return None, 'ظرفیت این کد تمام شده است.'
    if rule['first_only'] and await store.db.prepare(
            "SELECT 1 AS found FROM orders WHERE buyer_id=? AND status IN ('approved','delivery_started','delivered') LIMIT 1"
    ).bind(user_id).first():
        return None, 'این کد فقط برای اولین خرید است.'
    if price is not None and price < rule['min_toman']:
        return None, f'این کد برای خرید از {toman(rule["min_toman"])} به بالاست.'
    return rule, None


async def attempt(store, user_id, value, price=None):
    """check() with a limit on wrong guesses; a usable code is remembered for the next payment."""
    recent = await store.db.prepare(
        "SELECT COUNT(*) AS n FROM discount_tries WHERE user_id=? AND at>datetime('now','-1 hour')").bind(user_id).first()
    if recent['n'] >= TRIES_PER_HOUR:
        return None, 'چند کد نادرست وارد کردید؛ یک ساعت دیگر دوباره امتحان کنید.'
    code = normalize(value)
    rule, reason = await check(store, code, user_id, price)
    if rule is None:
        await store.db.prepare('INSERT INTO discount_tries(user_id) VALUES(?)').bind(user_id).run()
        return None, reason
    await store.db.prepare('INSERT INTO user_discounts(user_id,code) VALUES(?,?) '
                           'ON CONFLICT(user_id) DO UPDATE SET code=excluded.code').bind(user_id, code).run()
    return rule, None


async def waiting(store, user_id, price=None):
    """The remembered code's rule, if it applies to this price."""
    row = await store.db.prepare('SELECT code FROM user_discounts WHERE user_id=?').bind(user_id).first()
    return (await check(store, row['code'], user_id, price))[0] if row else None


async def best(store, user_id, price, wallet=False):
    """The larger of the typed code and the club level; they never stack."""
    offers = [r for r in (await waiting(store, user_id, price), await club.rule(store, user_id),
                          await reseller.rule(store, user_id) if wallet else None) if r]
    return max(offers, key=lambda r: amount_off(r, price)) if offers else None


async def payable(store, user_id, price, wallet=False):
    rule = await best(store, user_id, price, wallet)
    return price - amount_off(rule, price) if rule else price


async def price_line(store, user_id, price):
    """A line for a price screen, or an empty string when no code applies."""
    rule = await best(store, user_id, price)
    partner = await reseller.rule(store, user_id)
    extra = (f'\n\n{partner["label"]} از کیف پول: <b>{toman(await payable(store, user_id, price, True))}</b>'
             if partner else '')
    if not rule:
        return extra
    title = rule['label'] if rule['code'] == '@club' else f'🎟 کد <code>{escape(rule["code"])}</code>'
    return (f'\n\n{title}: <s>{toman(price)}</s> ← '
            f'<b>{toman(price - amount_off(rule, price))}</b>' + extra)


async def reserve(store, order_id, user_id, price, wallet=False):
    """Attach the best discount to the order or renewal about to be created."""
    rule = await best(store, user_id, price, wallet)
    if rule:
        off = amount_off(rule, price)
        await store.db.prepare(
            'INSERT OR IGNORE INTO order_discounts(order_id,code,user_id,percent,fixed_toman,cap_toman,off_toman,paid_toman) '
            'VALUES(?,?,?,?,?,?,?,?)'
        ).bind(order_id, rule['code'], user_id, rule['percent'], rule['fixed_toman'], rule['cap_toman'], off, price - off).run()


async def consume(store, order_id, user_id):
    await store.db.prepare('DELETE FROM user_discounts WHERE user_id=? AND EXISTS (SELECT 1 FROM order_discounts d '
                           'WHERE d.order_id=? AND d.code=user_discounts.code)').bind(user_id, order_id).run()


async def _answer(user_id, value, store, telegram):
    rule, reason = await attempt(store, user_id, value)
    if rule is None:
        await telegram.send_message(user_id, f'❌ {reason}',
                                    {'inline_keyboard': [[button('🎟 کد دیگر', 'dc:ask'), button('↩️ فروشگاه', 'menu:plans')]]})
        return
    limits = ([f'برای خرید از {toman(rule["min_toman"])} به بالا'] if rule['min_toman'] else []) + (
        ['فقط اولین خرید'] if rule['first_only'] else [])
    await telegram.send_message(user_id,
        f'🎟 <b>{describe(rule)}</b> ثبت شد' + (f'\n{"، ".join(limits)}' if limits else '') +
        '\n\nروی پرداخت بعدی شما (خرید یا تمدید) خودکار اعمال می‌شود.',
        {'inline_keyboard': [[button('⚡ دیدن پلن‌ها', 'menu:plans', 'success')], [button('حذف کد', 'dc:off')]]})


async def code_callback(callback, store, telegram):
    if callback.data not in ('dc:ask', 'dc:off'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id = callback.user_id
    await store.insert_user(user_id)
    if callback.data == 'dc:ask':
        await telegram.send_message(user_id, PROMPT, {'force_reply': True, 'input_field_placeholder': 'کد تخفیف'})
    else:
        await store.db.prepare('DELETE FROM user_discounts WHERE user_id=?').bind(user_id).run()
        await telegram.send_message(user_id, 'کد تخفیف حذف شد.', {'inline_keyboard': [[button('↩️ فروشگاه', 'menu:plans')]]})
    return True


async def code_message(message, store, telegram):
    """A reply to the prompt, the /code command, or a shared t.me/...?start=code_X link."""
    text = message.get('text')
    if not isinstance(text, str):
        return False
    parts = text.split()
    if (message.get('reply_to_message') or {}).get('text') == PROMPT and not text.startswith('/'):
        value = text
    elif parts[:1] == ['/code']:
        value = parts[1] if len(parts) == 2 else ''
    elif parts[:1] == ['/start'] and len(parts) == 2 and parts[1].startswith('code_'):
        value = parts[1][5:]
    else:
        return False
    user_id = message['from']['id']
    await store.insert_user(user_id)
    await _answer(user_id, value, store, telegram)
    return True


async def save_code(store, admin_id, data):
    code = normalize(data.get('code') or 'AF' + secrets.token_hex(3))
    percent, fixed, cap, minimum, uses, days = (
        int(data.get(key) or 0) for key in ('percent', 'fixed_toman', 'cap_toman', 'min_toman', 'max_uses', 'days'))
    if (code is None or bool(percent) == bool(fixed) or not 0 <= percent <= 90 or not 0 <= fixed <= 100_000_000
            or not 0 <= cap <= 100_000_000 or not 0 <= minimum <= 100_000_000
            or not 1 <= uses <= 100000 or not 0 <= days <= 3650):
        raise ValueError('bad code')
    await store.db.prepare(
        "INSERT INTO discount_codes(code,percent,fixed_toman,cap_toman,min_toman,first_only,max_uses,expires_at,admin_id) "
        "VALUES(?,?,?,?,?,?,?,CASE WHEN ?=0 THEN NULL ELSE datetime('now',?) END,?) "
        "ON CONFLICT(code) DO UPDATE SET percent=excluded.percent,fixed_toman=excluded.fixed_toman,"
        "cap_toman=excluded.cap_toman,min_toman=excluded.min_toman,first_only=excluded.first_only,"
        "max_uses=excluded.max_uses,expires_at=excluded.expires_at,active=1"
    ).bind(code, percent, fixed, cap, minimum, int(data.get('first_only') is True), uses, days, f'+{days} days', admin_id).run()
    return code


async def list_codes(store):
    result = await store.db.prepare(
        'SELECT c.*,'
        f'(SELECT COUNT(*) FROM order_discounts d WHERE d.code=c.code AND {LIVE}) AS used,'
        f'(SELECT COALESCE(SUM(d.paid_toman),0) FROM order_discounts d WHERE d.code=c.code AND {PAID}) AS sales,'
        f'(SELECT COALESCE(SUM(d.off_toman),0) FROM order_discounts d WHERE d.code=c.code AND {PAID}) AS given '
        'FROM discount_codes c WHERE c.code NOT IN (SELECT code FROM code_owners) ORDER BY c.active DESC,c.created_at DESC LIMIT 30').bind().run()
    return [dict(row) for row in result.results]


async def set_active(store, code, on):
    await store.db.prepare('UPDATE discount_codes SET active=? WHERE code=?').bind(int(on), normalize(code)).run()
