import pytest
from fakes import FakeD1, FakeTelegram, add_fake_stock, fake_vault, callback, message
from store import Store
from service import Settings, process_update


@pytest.mark.asyncio
async def test_cancel_ownership_confirmation_receipt_and_replay():
    store, tg = Store(FakeD1()), FakeTelegram()
    settings = Settings(999, 'dummy', 'dummy', fake_vault())
    await add_fake_stock(store, settings.vault, 25)
    order, _ = await store.create_order('A'*32, 42, 25, 'original')
    assert not await store.cancel_order(order['id'], 42)
    for data in ('cancel:ask:', 'cancel:yes:'):
        await process_update(callback(data + order['id'], user_id=43), store, tg, settings)
    assert (await store.get_order(order['id']))['cancelled_at'] is None
    await process_update(message('/cancel ' + order['id']), store, tg, settings)
    await process_update(callback('cancel:yes:' + order['id']), store, tg, settings)
    assert await store.active_order(42) is None
    events = await store.db.prepare("SELECT id FROM order_events WHERE event = 'cancelled'").run()
    assert len(events.results) == 1
    await process_update(callback('order:create:25', query_id='original'), store, tg, settings)
    assert store.db.count_orders() == 1
    new, created = await store.create_order('B'*32, 42, 25, 'new')
    assert created
    await store.attach_receipt(42, 88, 'fake-receipt')
    assert not await store.prompt_cancel(new['id'], 42)
    assert not await store.cancel_order(new['id'], 42)


@pytest.mark.asyncio
async def test_history_pagination_private_access_no_credentials():
    store, tg = Store(FakeD1()), FakeTelegram()
    settings = Settings(999, 'dummy', 'dummy', fake_vault())
    await add_fake_stock(store, settings.vault, 25)
    for i in range(7):
        row, _ = await store.create_order(f'{i:032X}', 42, 25, str(i))
        await store.prompt_cancel(row['id'], 42)
        await store.cancel_order(row['id'], 42)
    await process_update(callback('menu:mine'), store, tg, settings)
    text, markup = tg.messages[-1][1:]
    assert text.count('شناسه:') == 0 and 'mine:1' in str(markup)
    assert sum(btn['callback_data'].startswith('ord:') for row in markup['inline_keyboard'] for btn in row)==5
    await process_update(callback('mine:1'), store, tg, settings)
    assert sum(btn['callback_data'].startswith('ord:') for row in tg.messages[-1][2]['inline_keyboard'] for btn in row)==2
    await process_update(message('/order ' + row['id'], user_id=43), store, tg, settings)
    assert 'در دسترس نیست' in tg.messages[-1][1]
    before = len(tg.messages)
    await process_update(callback('menu:mine', chat_type='group'), store, tg, settings)
    assert len(tg.messages) == before
    assert not any('vless://' in text for _, text, _ in tg.messages)
