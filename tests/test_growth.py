import json
from datetime import datetime, timezone

import pytest

from admin_api import handle_admin
from broadcast import deliver
from reminders import send_reminders
from reports import nightly
from telegram_api import TelegramAPI
from test_accounting_panel import ADMIN, buy, panel_context

NOON = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)      # 12:30 in Tehran
NIGHT = datetime(2026, 1, 5, 20, 0, tzinfo=timezone.utc)    # 23:30 in Tehran


@pytest.mark.asyncio
async def test_nightly_report_and_backup_go_to_owners_once_a_day():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    await buy(store, tg, settings)
    files = []

    async def send_document(chat_id, name, content, caption):
        files.append((chat_id, name, json.loads(content)))

    tg.send_document = send_document
    assert not await nightly(store, tg, settings, NOON)
    assert await nightly(store, tg, settings, NIGHT) and not await nightly(store, tg, settings, NIGHT)
    assert {chat for chat, _, _ in files} == set(settings.admin_ids)
    assert files[0][2]['tables']['orders'] and 'گزارش امروز' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_a_trial_user_is_reminded_once_and_only_in_daytime():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    store.db.connection.execute("INSERT INTO trial_accounts(user_id,username,created_at) VALUES(42,'t',datetime('now','-1 day'))")
    assert await send_reminders(store, tg, settings, NIGHT) == 0
    assert await send_reminders(store, tg, settings, NOON) == 1
    assert await send_reminders(store, tg, settings, NOON) == 0


@pytest.mark.asyncio
async def test_broadcast_reaches_its_segment_once_and_skips_blocked_users():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    await buy(store, tg, settings)
    for user in (43, 44):
        await store.insert_user(user)
    await handle_admin(ADMIN, {'op': 'block', 'id': 44, 'blocked': True}, store, tg, settings)
    before = len(tg.messages)
    state = await handle_admin(ADMIN, {'op': 'broadcast', 'segment': 'no_purchase', 'text': '<سلام>'}, store, tg, settings)
    await deliver(store, tg)
    assert [chat for chat, _, _ in tg.messages[before:]] == [43] and '&lt;سلام&gt;' in tg.messages[-1][1]
    assert state['recent'][0]['sent'] == 1
    with pytest.raises(ValueError):
        await handle_admin(ADMIN, {'op': 'broadcast', 'segment': 'x', 'text': 'a'}, store, tg, settings)


@pytest.mark.asyncio
async def test_owner_can_find_a_user_and_gift_wallet_credit_without_counting_income():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    await buy(store, tg, settings)
    before = (await store.accounting_report(settings.cost_per_gb))['income']
    found = await handle_admin(ADMIN, {'op': 'users', 'term': '۴۲'}, store, tg, settings)
    assert found['users'][0]['purchases'] == 1
    profile = await handle_admin(ADMIN, {'op': 'gift', 'id': 42, 'amount': '۵۰٬۰۰۰'}, store, tg, settings)
    assert profile['balance'] == 50000 and profile['orders'][0]['status'] == 'delivered'
    assert (await store.accounting_report(settings.cost_per_gb))['income'] == before
    with pytest.raises(ValueError):
        await handle_admin(ADMIN, {'op': 'block', 'id': ADMIN, 'blocked': True}, store, tg, settings)


@pytest.mark.asyncio
async def test_document_upload_is_well_formed():
    sent = {}

    async def fetch(url, **options):
        sent.update(options, url=url)

        class Response:
            status = 200
        return Response()

    await TelegramAPI('t', fetch).send_document(5, 'a.json', '{"x":1}', 'c')
    boundary = sent['headers']['Content-Type'].split('boundary=')[1]
    assert sent['url'].endswith('/sendDocument') and sent['body'].endswith(f'{{"x":1}}\r\n--{boundary}--\r\n')
