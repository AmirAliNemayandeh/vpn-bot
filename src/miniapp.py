"""Telegram Mini App API, shared by the Worker and the standalone server.

Every request proves who it is with Telegram's signed initData. The app only
reads data; buying, renewing and the free trial continue in the bot chat.
"""
import hmac
import json
import secrets
import time
import trial_service
from hashlib import sha256
from urllib.parse import parse_qsl
from uuid import uuid4

from maintenance import days_left
from miniapp_page import PAGE, HEADERS
from connect_page import PAGE as CONNECT_PAGE
import addons
import club
import ratings
from web_admin import handle_panel
import reseller
from user_names import remember
import gifts
import weekly
from menu import connect_url
from admin_api import handle_admin
from shop_settings import apply_overrides
from support import app_send, app_thread
from faq import FAQ
from custom_plans import MONTHS, TOMAN_PER_GB
from wallet import referral_link
from ui_state import leave_input_mode
from order_names import order_label, order_ref
from user_profile import is_blocked
from shop_api import UPLOAD_BODY_LIMIT
import shop_api
import wallet_renew

MAX_AGE = 86400
ADMIN_MAX_AGE = 6 * 3600
GIB = 1024 ** 3
LIVE_LIMIT = 6  # Panel reads per request.
JSON = 'application/json; charset=utf-8'


def verify_init_data(init_data, bot_token, now=None, max_age=MAX_AGE):
    """The signed-in Telegram user id, or None."""
    if not isinstance(init_data, str) or not 0 < len(init_data) <= 4096:
        return None
    fields = dict(parse_qsl(init_data, keep_blank_values=True))
    supplied = fields.pop('hash', '')
    check = '\n'.join(f'{key}={fields[key]}' for key in sorted(fields))
    secret = hmac.new(b'WebAppData', bot_token.encode(), sha256).digest()
    if not hmac.compare_digest(hmac.new(secret, check.encode(), sha256).hexdigest().encode(), supplied.encode()):
        return None
    try:
        age = (now or time.time()) - int(fields['auth_date'])
        user_id = json.loads(fields['user'])['id']
    except (KeyError, TypeError, ValueError):
        return None
    return user_id if -60 <= age <= max_age and type(user_id) is int and user_id > 0 else None


async def _service(order, store, settings):
    item = {'auto': await wallet_renew.enabled(store, order['id']), 'id': order['id'], 'name': order_label(order), 'ref': order_ref(order), 'live': None, 'link': None}
    stored = await store.delivered_item(order['id'], order['buyer_id'])
    if stored and settings.vault is not None:
        try:
            item['link'] = await settings.vault.open(stored)
        except Exception:
            pass
    client = await store.panel_client(order['id']) if settings.panel else None
    if client:
        try:
            user = await settings.panel.get_user(client['username'])
            await store.save_panel_usage(order['id'], user.used_bytes)
            left = days_left(user.expire)
            item['live'] = {'status': user.status, 'used': user.current_bytes / GIB,
                            'total': user.limit_bytes / GIB,
                            'days': None if left is None else max(0, round(left, 1))}
        except Exception as error:
            print('mini app usage read failed:', type(error).__name__)
    return item


async def _finance(store, settings, user_id):
    report = await store.accounting_report(settings.cost_per_gb)
    rows = await store.db.prepare(
        "SELECT substr(created_at,1,10) AS day,SUM(amount_toman) AS total FROM orders "
        "WHERE payment_method='card' AND status IN ('approved','delivery_started','delivered') "
        "AND created_at>=date('now','-13 days') GROUP BY day ORDER BY day"
    ).bind().run()
    owner = user_id == settings.admin_id
    return {'income': report['income'], 'traffic': report['traffic_cost'], 'expenses': report['expenses'],
            'profit': report['profit'], 'settled': report['settled'], 'pending': report['pending'],
            'mine': report['profit'] - report['partner_share'] if owner else report['partner_share'],
            'days': [dict(day=row['day'], total=row['total']) for row in rows.results]}


async def _referral(user_id, store, telegram, settings):
    try:
        link = await referral_link(user_id, telegram, settings)
    except Exception as error:  # The rest of the app must open without it.
        print('mini app referral link failed:', type(error).__name__)
        link = None
    total = await store.referral_total(user_id)
    return {'link': link, 'members': total['members'], 'earned': total['earned_toman']}


async def _data(user_id, store, telegram, settings):
    store.auto_provision = settings.panel is not None
    await store.insert_user(user_id)
    rows = await store.buyer_orders(user_id)
    orders = [row for row in rows if row['status'] == 'delivered']
    waiting = [{'id': row['id'], 'name': order_label(row), 'plan': row['plan_name'], 'amount': row['amount_toman'], 'status': row['status']}
               for row in rows if row['status'] not in ('delivered', 'rejected') and not row['cancelled_at']]
    services = []
    for row in orders[:LIVE_LIMIT]:
        order = await store.get_order(row['id'])
        services.append(await _service(order, store, settings))
    for item in services:
        item['connect'] = connect_url(settings.miniapp_url, item['link']) if item['link'] else None
    growth = await club.config(store)
    test = await trial_service.find(store, user_id)
    plans = [{'id': p['id'], 'name': p['name'], 'price': p['price_toman'], 'days': p['duration_days'],
              'volume': p['volume_gb'], 'category': p['category']} for p in await store.list_plans()]
    return {'services': services, 'waiting': waiting, 'plans': plans,
            'test': trial_service.label(test) if test else None,
            'trial': settings.trial_enabled and not await store.has_trial(user_id),
            'card': {'number': settings.card_number, 'holder': settings.card_holder},
            'wallet': await store.wallet_balance(user_id),
            'referral': await _referral(user_id, store, telegram, settings),
            'club': await club.status(store, user_id), 'gift_on': growth['gift_on'],
            'weekly': await weekly.wanted(store, user_id) if growth['weekly_on'] else None,
            'owner': user_id == settings.admin_id,
            'reseller': await reseller.percent_of(store, user_id),
            'addons': [[gb, addons.price(store, gb)] for gb in addons.SIZES] if growth['addon_on'] else None,
            'sales_open': settings.sales_open, 'gb_price': getattr(store, 'custom_gb_price', TOMAN_PER_GB), 'notice': settings.notice, 'status': settings.service_status, 'admin': settings.is_admin(user_id),
            'finance': await _finance(store, settings, user_id) if settings.is_admin(user_id) else None}


async def _custom_quote(user_id, payload, store, telegram):
    """Prepares the bot's own custom-plan quote for the chosen volume and months."""
    volume, months = payload.get('volume'), payload.get('months')
    if type(volume) is not int or not 1 <= volume <= 1000 or months not in MONTHS:
        return None
    await leave_input_mode(user_id, store, telegram)
    token = uuid4().hex
    await store.start_custom_plan(user_id, token, None)
    if not await store.submit_custom_volume(user_id, token, -secrets.randbits(48) - 1, volume):
        return None
    return f'custom:quote:{token}:{months}'


def _chat_action(payload):
    """Only these buttons can be pressed on the user's behalf."""
    kind, target = payload.get('action'), payload.get('id')
    if kind == 'plan' and type(target) is int:
        return f'plan:{target}'
    if kind == 'renew' and isinstance(target, str) and len(target) == 32 and all(c in '0123456789ABCDEF' for c in target):
        return f'renew:ask:{target}'
    if kind == 'trial':
        return 'trial:get'
    if kind == 'mytrial':
        return 'tr:show'
    if kind in ('support', 'wallet', 'mine'):
        return f'menu:{kind}'
    return None


async def handle_miniapp(method, path, init_data, body, store, telegram, settings, bot_token):
    """(status, content type, text), or None when the path is not the Mini App's."""
    if path == '/panel' or path.startswith('/panel/'):
        # For the web panel the header argument carries its own session, not Telegram data.
        return await handle_panel(method, path, init_data, body, store, telegram, await apply_overrides(settings, store))
    if path == '/connect' and method == 'GET':
        return 200, 'text/html; charset=utf-8', CONNECT_PAGE
    if path == '/app' and method == 'GET':
        return 200, 'text/html; charset=utf-8', PAGE
    if not path.startswith('/app/api/'):
        return None
    user_id = verify_init_data(init_data, bot_token)
    if user_id is None:
        return 401, JSON, '{"error":"unauthorized"}'
    settings = await apply_overrides(settings, store)
    await remember(store, json.loads(dict(parse_qsl(init_data))['user']))
    if not settings.is_admin(user_id) and await is_blocked(store, user_id):
        return 403, JSON, '{"error":"blocked"}'
    if path in ('/app/api/buy', '/app/api/receipt', '/app/api/code') and method == 'POST':
        if len(body) > UPLOAD_BODY_LIMIT:
            return 400, JSON, '{"error":"too_large"}'
        try:
            payload = json.loads(body)
            if path == '/app/api/code':
                result = await shop_api.quote(user_id, payload, store)
            else:
                run = shop_api.create if path == '/app/api/buy' else shop_api.upload_receipt
                result = await run(user_id, payload, store, telegram, settings)
        except shop_api.ShopError as error:
            return 400, JSON, json.dumps({'error': str(error)})
        except (ValueError, KeyError, TypeError, AttributeError):
            return 400, JSON, '{"error":"bad_request"}'
        return 200, JSON, json.dumps(result, ensure_ascii=False)
    if path == '/app/api/gift' and method == 'POST':
        try:
            order_id = str(json.loads(body)['id'])
        except (ValueError, KeyError, TypeError):
            return 400, JSON, '{"error":"bad_request"}'
        link, reason = await gifts.create_link(store, telegram, settings, user_id, order_id)
        return ((200, JSON, json.dumps({'link': link})) if link
                else (400, JSON, json.dumps({'error': 'gift', 'reason': reason}, ensure_ascii=False)))
    if path == '/app/api/addon' and method == 'POST':
        try:
            data = json.loads(body)
            order_id, gb, key = str(data['id']), int(data['gb']), str(data['key'])[:40]
        except (ValueError, KeyError, TypeError):
            return 400, JSON, '{"error":"bad_request"}'
        ok, text = await addons.buy(store, telegram, settings, user_id, order_id, gb, key)
        return 200 if ok else 400, JSON, json.dumps({'ok': ok, 'error': None if ok else 'addon', 'reason': text}, ensure_ascii=False)
    if path == '/app/api/rate' and method == 'POST':
        try:
            stars = int(json.loads(body)['stars'])
        except (ValueError, KeyError, TypeError):
            return 400, JSON, '{"error":"bad_request"}'
        await store.insert_user(user_id)
        ok = await ratings.save(store, telegram, settings, user_id, stars)
        return (200, JSON, '{"ok":true}') if ok else (400, JSON, '{"error":"bad_request"}')
    if path == '/app/api/weekly' and method == 'POST':
        try:
            on = json.loads(body)['on'] is True
        except (ValueError, KeyError, TypeError):
            return 400, JSON, '{"error":"bad_request"}'
        await store.insert_user(user_id)
        await weekly.set_wanted(store, user_id, on)
        return 200, JSON, '{"ok":true}'
    if path == '/app/api/autorenew' and method == 'POST':
        try:
            payload = json.loads(body)
            done = await wallet_renew.set_enabled(store, user_id, str(payload['id']), payload['on'] is True)
        except (ValueError, KeyError, TypeError):
            done = False
        return (200, JSON, '{"ok":true}') if done else (400, JSON, '{"error":"bad_request"}')
    if path == '/app/api/support':
        if method == 'POST':
            try:
                sent = await app_send(user_id, json.loads(body)['text'], store, telegram, settings)
            except (ValueError, KeyError, TypeError):
                return 400, JSON, '{"error":"bad_request"}'
            if not sent:
                return 429, JSON, '{"error":"slow_down"}'
        thread = await app_thread(user_id, store)
        thread['faq'] = [{'title': title, 'steps': steps} for title, steps in FAQ.values()]
        return 200, JSON, json.dumps(thread, ensure_ascii=False)
    if path == '/app/api/admin' and method == 'POST':
        if not settings.is_admin(user_id):
            return 403, JSON, '{"error":"forbidden"}'
        try:
            payload = json.loads(body)
            changes = payload.get('op') not in ('overview', 'ticket', 'receipt', 'users', 'user', 'broadcasts')
            if changes and verify_init_data(init_data, bot_token, max_age=ADMIN_MAX_AGE) is None:
                return 401, JSON, '{"error":"reopen"}'
            result = await handle_admin(user_id, payload, store, telegram, settings)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            print('admin request rejected:', type(error).__name__, error)
            return 400, JSON, '{"error":"bad_request"}'
        return 200, JSON, json.dumps(result, ensure_ascii=False)
    if path == '/app/api/data' and method == 'GET':
        return 200, JSON, json.dumps(await _data(user_id, store, telegram, settings), ensure_ascii=False)
    if path == '/app/api/action' and method == 'POST':
        try:
            payload = json.loads(body)
            data = (await _custom_quote(user_id, payload, store, telegram) if payload.get('action') == 'custom'
                    else _chat_action(payload))
        except (ValueError, AttributeError):
            data = None
        if data is None:
            return 400, JSON, '{"error":"bad_request"}'
        from service import process_update
        await process_update({'callback_query': {
            'id': 'app-' + uuid4().hex, 'data': data, 'from': {'id': user_id},
            'message': {'chat': {'id': user_id, 'type': 'private'}}}}, store, telegram, settings)
        return 200, JSON, '{"ok":true}'
    return 404, JSON, '{"error":"not_found"}'
