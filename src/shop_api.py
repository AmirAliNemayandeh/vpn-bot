"""Buying inside the Mini App, on the same order records the chat flow uses."""
import base64
import binascii
import hashlib
import re
from uuid import uuid4

import discounts
from custom_plans import CUSTOM_PLAN_ID_START, CUSTOM_PLAN_ID_STRIDE, MONTHS, TOMAN_PER_GB, custom_price
from order_names import clean_name, clean_panel_name, order_label, order_ref
from ui_state import leave_input_mode

UNPAID_LIMIT = 10
IMAGE_LIMIT = 1_500_000
UPLOAD_BODY_LIMIT = IMAGE_LIMIT * 4 // 3 + 1000


class ShopError(ValueError):
    """The code is shown to the customer as a specific message."""


def _image(value):
    if not isinstance(value, str):
        raise ShopError('bad_image')
    try:
        data = base64.b64decode(value.split(',', 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        raise ShopError('bad_image') from None
    if not (data.startswith(b'\xff\xd8\xff') or data.startswith(b'\x89PNG\r\n\x1a\n')):
        raise ShopError('bad_image')
    if len(data) > IMAGE_LIMIT:
        raise ShopError('too_large')
    return data


async def summary(order, store, settings):
    waiting = order['status'] == 'awaiting_receipt' and not order.get('cancelled_at')
    return {'id': order['id'], 'ref': order_ref(order), 'name': order_label(order), 'amount': order['amount_toman'],
            'status': 'cancelled' if order.get('cancelled_at') else order['status'],
            'method': order['payment_method'],
            'card': settings.card_number if waiting else None,
            'holder': settings.card_holder if waiting else None}


async def _custom_plan(user_id, data, store):
    volume, months = data.get('volume'), data.get('months')
    if type(volume) is not int or not 1 <= volume <= 1000 or months not in MONTHS:
        raise ShopError('bad_plan')
    token = uuid4().hex
    await store.start_custom_plan(user_id, token, None)
    if not await store.submit_custom_volume(user_id, token, -int(uuid4().int % 10 ** 14) - 1, volume):
        raise ShopError('bad_plan')
    plan_id = CUSTOM_PLAN_ID_START + (volume - 1) * CUSTOM_PLAN_ID_STRIDE + months
    price = custom_price(volume, months, getattr(store, 'custom_gb_price', TOMAN_PER_GB))
    await store.ensure_custom_plan(plan_id, f'دلخواه · {volume:,} گیگابایت · {months} ماه', price, months * 30, volume)
    return plan_id, token


async def quote(user_id, data, store):
    """What a code would take off the chosen plan; nothing is ordered."""
    if 'volume' in data:
        volume, months = data.get('volume'), data.get('months')
        if type(volume) is not int or not 1 <= volume <= 1000 or months not in MONTHS:
            raise ShopError('bad_plan')
        price = custom_price(volume, months, getattr(store, 'custom_gb_price', TOMAN_PER_GB))
    else:
        plan_id = data.get('plan_id')
        plan = await store.get_plan(plan_id) if type(plan_id) is int else None
        if plan is None:
            raise ShopError('bad_plan')
        price = plan['price_toman']
    await store.insert_user(user_id)
    rule, reason = await discounts.attempt(store, user_id, data.get('code'), price)
    if rule is None:
        return {'ok': False, 'reason': re.sub('<[^>]+>', '', reason)}
    best = await discounts.best(store, user_id, price) or rule
    return {'ok': True, 'price': price, 'off': discounts.amount_off(best, price)}


async def create(user_id, data, store, telegram, settings):
    if not settings.sales_open:
        raise ShopError('closed')
    method = data.get('method')
    if method not in ('card', 'wallet'):
        raise ShopError('bad_method')
    store.auto_provision = settings.panel is not None
    try:
        name, key = (clean_panel_name if settings.panel else clean_name)(data.get('name'))
    except ValueError:
        raise ShopError('bad_name') from None
    await store.insert_user(user_id)
    if await store.db.prepare('SELECT id FROM orders WHERE buyer_id=? AND display_name_key=?').bind(user_id, key).first():
        raise ShopError('name_taken')
    unpaid = await store.db.prepare("SELECT COUNT(*) AS n FROM orders WHERE buyer_id=? AND status='awaiting_receipt' "
                                    'AND cancelled_at IS NULL').bind(user_id).first()
    if unpaid['n'] >= UNPAID_LIMIT:
        raise ShopError('too_many')
    if str(data.get('code') or '').strip() and (await discounts.attempt(store, user_id, data['code']))[0] is None:
        raise ShopError('bad_code')
    await leave_input_mode(user_id, store, telegram)
    token = None
    if 'volume' in data:
        plan_id, token = await _custom_plan(user_id, data, store)
    else:
        plan_id = data.get('plan_id')
        plan = await store.get_plan(plan_id) if type(plan_id) is int else None
        if plan is None or plan['category'] == 'custom':
            raise ShopError('bad_plan')
    draft, _ = await store.new_purchase_draft(user_id, plan_id, 'app-' + uuid4().hex, None, method, token)
    if draft is None:
        raise ShopError('unavailable')
    order, _ = await store.create_order(draft['id'], user_id, plan_id, draft['source_callback_id'],
                                        name, key, draft['public_code'], method)
    await store.db.prepare('DELETE FROM purchase_inputs WHERE user_id=? AND draft_id=?').bind(user_id, draft['id']).run()
    if order is None:
        raise ShopError('low_balance' if method == 'wallet' else 'unavailable')
    if method == 'wallet':
        from service import fulfill_approved
        await fulfill_approved(order['id'], store, telegram, settings)
        order = await store.get_order(order['id'])
    return await summary(order, store, settings)


async def upload_receipt(user_id, data, store, telegram, settings):
    """Puts the picture in the customer's chat, then handles it like any receipt sent there."""
    image = _image(data.get('image'))
    order = await store.find_order(str(data.get('id')), user_id)
    if order is None or order['buyer_id'] != user_id:
        raise ShopError('unknown_order')
    order = await store.get_order(order['id'])
    if order['status'] != 'awaiting_receipt' or order.get('cancelled_at'):
        raise ShopError('not_waiting')
    sent = await telegram.send_photo_bytes(user_id, image, f'🧾 رسید شما · <code>{order_ref(order)}</code>', None,
                                           result=True)
    photo = sent['photo'][-1]
    await leave_input_mode(user_id, store, telegram)
    await store.set_receipt_input(user_id, order['id'])
    from service import process_update
    await process_update({'message': {
        'message_id': sent['message_id'], 'chat': {'id': user_id, 'type': 'private'}, 'from': {'id': user_id},
        # A content digest catches the same picture uploaded twice.
        'photo': [{'file_id': photo['file_id'], 'file_unique_id': 'sha:' + hashlib.sha256(image).hexdigest()}],
    }}, store, telegram, settings)
    order = await store.get_order(order['id'])
    if order['status'] == 'awaiting_receipt':
        raise ShopError('not_recorded')
    return await summary(order, store, settings)
