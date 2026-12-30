import base64

import pytest

import shop_api
from delivery_card import send_delivery
from test_accounting_panel import ADMIN, panel_context

PICTURE = base64.b64encode(b'\xff\xd8\xff' + b'x' * 50).decode()


def photo_sender(tg):
    sent = []

    async def send_photo_bytes(chat_id, content, caption, markup, result=False):
        sent.append((chat_id, content, caption, markup))
        return {'message_id': 5000 + len(sent), 'photo': [{'file_id': f'f{len(sent)}'}]} if result else 5000 + len(sent)

    tg.send_photo_bytes = send_photo_bytes
    return sent


@pytest.mark.asyncio
async def test_buy_in_the_app_then_upload_the_receipt_for_owner_review():
    server, store, tg, settings = panel_context()
    photo_sender(tg)
    order = await shop_api.create(42, {'plan_id': 10, 'name': 'home', 'method': 'card'}, store, tg, settings)
    assert order['status'] == 'awaiting_receipt' and order['card'] == settings.card_number
    done = await shop_api.upload_receipt(42, {'id': order['id'], 'image': PICTURE}, store, tg, settings)
    assert done['status'] == 'pending_review' and done['card'] is None
    assert any(chat == ADMIN for chat, *_ in tg.photos)
    with pytest.raises(shop_api.ShopError, match='not_waiting'):
        await shop_api.upload_receipt(42, {'id': order['id'], 'image': PICTURE}, store, tg, settings)


@pytest.mark.asyncio
async def test_app_purchase_rejects_bad_input_and_other_peoples_orders():
    server, store, tg, settings = panel_context()
    photo_sender(tg)

    async def fails(code, data, user=42):
        with pytest.raises(shop_api.ShopError, match=code):
            await shop_api.create(user, data, store, tg, settings)

    await fails('bad_name', {'plan_id': 10, 'name': 'نام فارسی', 'method': 'card'})
    await fails('bad_plan', {'plan_id': 999, 'name': 'a', 'method': 'card'})
    await fails('low_balance', {'plan_id': 10, 'name': 'w', 'method': 'wallet'})
    await fails('bad_plan', {'volume': 30, 'months': 3, 'name': 'c', 'method': 'card'})
    order = await shop_api.create(42, {'volume': 30, 'months': 2, 'name': 'custom', 'method': 'card'}, store, tg, settings)
    assert order['amount'] == 30 * 6000 * 4 // 3
    await fails('name_taken', {'plan_id': 10, 'name': 'custom', 'method': 'card'})
    for code, user, image in (('unknown_order', 43, PICTURE), ('bad_image', 42, 'aGVsbG8=')):
        with pytest.raises(shop_api.ShopError, match=code):
            await shop_api.upload_receipt(user, {'id': order['id'], 'image': image}, store, tg, settings)


@pytest.mark.asyncio
async def test_delivery_is_a_qr_picture_with_thanks():
    server, store, tg, settings = panel_context()
    sent = photo_sender(tg)
    order = {'id': 'A' * 32, 'volume_gb': 10, 'unlimited': 0, 'duration_days': 30, 'display_name': 'home',
             'public_code': 'S1', 'amount_toman': 1}
    await send_delivery(tg, 42, order, 'https://panel.example.invalid/sub/abc')
    assert sent[0][1].startswith(b'\x89PNG') and 'ممنون' in sent[0][2] and sent[0][2].startswith('🎉')
