import json

import pytest

from fakes import callback, message
from miniapp import handle_miniapp
from miniapp_page import HEADERS
from service import process_update
from support import LIMIT
from test_accounting_panel import ADMIN, panel_context
from test_miniapp import TOKEN, signed


def count(store, table):
    return store.db.connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


@pytest.mark.asyncio
async def test_one_tap_support_and_later_text_continues_the_same_ticket():
    server, store, tg, settings = panel_context()
    await process_update(callback('menu:support'), store, tg, settings)
    await process_update(message('وصل نمی‌شوم', message_id=50), store, tg, settings)
    await process_update(message('هنوز همان است', message_id=51), store, tg, settings)
    assert count(store, 'support_tickets') == 1 and count(store, 'support_messages') == 2


@pytest.mark.asyncio
async def test_unexpected_text_gets_a_way_to_support_without_opening_a_ticket():
    server, store, tg, settings = panel_context()
    await process_update(message('سلام', message_id=60), store, tg, settings)
    assert count(store, 'support_tickets') == 0 and 'menu:support' in str(tg.messages[-1][2])


@pytest.mark.asyncio
async def test_app_chat_is_private_and_rate_limited():
    server, store, tg, settings = panel_context()

    async def support(user, text=None):
        body = json.dumps({'text': text}) if text is not None else ''
        return await handle_miniapp('POST' if text is not None else 'GET', '/app/api/support', signed(user), body,
                                    store, tg, settings, TOKEN)

    for index in range(LIMIT):
        status, _, payload = await support(42, f'پیام {index}')
        assert status == 200
    assert len(json.loads(payload)['messages']) == LIMIT and json.loads(payload)['faq']
    assert count(store, 'support_tickets') == 1
    assert any(chat == ADMIN and 'پیام 0' in text for chat, text, _ in tg.messages)
    assert (await support(42, 'زیادی'))[0] == 429
    assert (await support(42, '  '))[0] == 400
    assert json.loads((await support(43))[2])['messages'] == []


@pytest.mark.asyncio
async def test_admin_changes_need_a_recently_opened_app():
    server, store, tg, settings = panel_context()

    async def admin(payload, age):
        return (await handle_miniapp('POST', '/app/api/admin', signed(ADMIN, age=age), json.dumps(payload),
                                     store, tg, settings, TOKEN))[0]

    old = 7 * 3600
    assert await admin({'op': 'overview'}, old) == 200
    assert await admin({'op': 'set', 'key': 'sales_open', 'value': False}, old) == 401
    assert await admin({'op': 'set', 'key': 'sales_open', 'value': False}, 0) == 200


@pytest.mark.asyncio
async def test_a_reused_photo_warns_the_owners_once():
    server, store, tg, settings = panel_context()
    first, again = message(photo='p', message_id=70), message(photo='p', user_id=43, message_id=71)
    for update in (first, again):
        update['message']['photo'][-1]['file_unique_id'] = 'same-picture'
        await process_update(update, store, tg, settings)
        await process_update(update, store, tg, settings)
    assert sum(chat == ADMIN and 'عکس تکراری' in text for chat, text, _ in tg.messages) == 1


def test_the_page_cannot_load_or_send_data_elsewhere():
    policy = HEADERS['Content-Security-Policy']
    assert "default-src 'none'" in policy and "connect-src 'self'" in policy and "form-action 'none'" in policy


@pytest.mark.asyncio
async def test_custom_plan_from_the_app_quotes_the_configured_price():
    server, store, tg, settings = panel_context()
    store.db.connection.execute("INSERT INTO app_settings(key,value,updated_by) VALUES('custom_gb_price','6500',999)")

    async def act(body):
        return (await handle_miniapp('POST', '/app/api/action', signed(42), json.dumps(body), store, tg, settings, TOKEN))[0]

    assert await act({'action': 'custom', 'volume': 30, 'months': 2}) == 200
    assert '۲۶۰٬۰۰۰' in tg.messages[-1][1] and 'custom:card:' in str(tg.messages[-1][2])
    assert await act({'action': 'custom', 'volume': 0, 'months': 1}) == 400
    assert await act({'action': 'custom', 'volume': 30, 'months': 3}) == 400
    await process_update(callback('menu:custom', query_id='c'), store, tg, settings)
    await process_update(message('30', message_id=900), store, tg, settings)
    assert '۱۹۵٬۰۰۰' in str(tg.messages[-1][2])
