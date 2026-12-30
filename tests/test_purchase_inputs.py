"""Synthetic integration tests for names, multiple purchases and explicit receipts."""
import asyncio
import sqlite3

import pytest

from bot import callback_query
from order_names import clean_name
from service import Settings, process_update
from store import Store
from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message


@pytest.fixture
def system():
    store = Store(FakeD1())
    tg = FakeTelegram()
    settings = Settings(999, '0'*16, 'fake holder', fake_vault(), (888,))
    return store, tg, settings


async def send(system, update):
    store, tg, settings = system
    return await process_update(update, store, tg, settings)


async def buy(system, name, source, buyer=42, plan=25, bot_message_id=None):
    await send(system, callback(f'order:create:{plan}', user_id=buyer,
        query_id=f'buy-{buyer}-{source}', message_id=bot_message_id))
    await send(system, message(name, user_id=buyer, message_id=source))
    return await system[0].find_order(name, buyer)


@pytest.mark.parametrize('value', ['', 'a', 'x'*41, '<b>test</b>', 'vless://fake', '\x00test', '__'])
def test_invalid_names(value):
    with pytest.raises(ValueError):
        clean_name(value)


def test_names_are_normalized_without_inventing_panel_identifiers():
    assert clean_name('  اینترنت   خانه  ') == ('اینترنت خانه', 'اینترنت خانه')
    assert clean_name('ＨＯＭＥ_1') == ('HOME_1', 'home_1')
    assert clean_name('نام\u200cمن')[1] == 'ناممن'


@pytest.mark.asyncio
async def test_multiple_named_open_purchases_and_source_retries(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'اینترنت خانه', 100)
    await send(system, callback('order:create:25', query_id='buy-42-100'))
    await send(system, message('اینترنت خانه', message_id=100))
    second = await buy(system, 'اینترنت همراه', 101)
    assert store.db.count_orders() == 2
    assert first['id'] != second['id'] and first['public_code'] != second['public_code']
    assert len(first['public_code']) == 9 and len(first['id']) == 32
    assert first['status'] == second['status'] == 'awaiting_receipt'
    assert first['amount_toman'] == second['amount_toman'] == 175000
    await send(system, message('/orders', message_id=102))
    text,markup = tg.messages[-1][1:]
    labels=' '.join(btn['text'] for row in markup['inline_keyboard'] for btn in row)
    assert first['public_code'] in labels and second['public_code'] in labels
    assert first['id'] not in text and second['id'] not in text
    assert 'اینترنت خانه' in labels and 'اینترنت همراه' in labels
    assert not tg.photos and not any('vless://' in text for _, text, _ in tg.messages)


@pytest.mark.asyncio
async def test_invalid_duplicate_name_and_other_buyer_same_name(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    await buy(system, 'HOME', 100)
    await send(system, callback('order:create:25', query_id='next'))
    for source, name in ((101, '<b>wrong</b>'), (102, 'home')):
        await send(system, message(name, message_id=source))
        assert store.db.count_orders() == 1
        assert await store.get_purchase_input(42)
    await send(system, message('دیگر', message_id=103))
    await buy(system, 'HOME', 100, buyer=43)
    assert store.db.count_orders() == 3
    assert not any('<b>wrong</b>' in text for _, text, _ in tg.messages)


@pytest.mark.asyncio
async def test_name_cannot_commit_after_stock_is_removed(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    await send(system, callback('order:create:25', query_id='choose'))
    store.db.connection.execute("UPDATE inventory_items SET status='disabled'")
    await send(system, message('خرید تست', message_id=100))
    assert store.db.count_orders() == 0
    assert await store.get_purchase_input(42)
    assert 'ثبت خرید انجام نشد' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_concurrent_name_submissions_consume_one_draft(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    await send(system, callback('order:create:25', query_id='one-draft'))
    await asyncio.gather(send(system, message('نام اول', message_id=100)),
                         send(system, message('نام دوم', message_id=101)))
    assert store.db.count_orders() == 1
    assert await store.get_purchase_input(42) is None
    assert sum('💳 <b>پرداخت کارت‌به‌کارت</b>' in text for _, text, _ in tg.messages) == 1


@pytest.mark.asyncio
async def test_same_buyer_parallel_approvals_receive_distinct_links_once(system):
    store,tg,settings=system
    links=['vless://synthetic-a@example.invalid','vless://synthetic-b@example.invalid']
    for link in links:
        await add_fake_stock(store,settings.vault,25,link)
    orders=[await buy(system,'خرید '+str(i),100+i) for i in range(2)]
    for i,order in enumerate(orders):
        await send(system,callback('receipt:for:'+order['id'],query_id='target-'+str(i)))
        await send(system,message(photo='fake-photo-'+str(i),message_id=110+i))
        await send(system,callback('review:approve:'+order['id'],user_id=999,query_id='prompt-'+str(i)))
    confirms=[callback('review:confirm:'+order['id'],user_id=999,query_id='confirm-'+str(i)) for i,order in enumerate(orders)]
    await asyncio.gather(*(send(system,update) for update in confirms))
    for update in confirms:
        await send(system,update)
    for order in orders:
        assert (await store.get_order(order['id']))['status']=='delivered'
        await send(system,message('/deliver '+order['public_code']+' fake second service',user_id=999,message_id=150))
    for link in links:
        assert sum(chat==42 and link in text for chat,text,_ in tg.messages)==1
    assert not any(chat==42 and 'fake second service' in text for chat,text,_ in tg.messages)
    assigned=store.db.connection.execute("SELECT order_id FROM inventory_items WHERE status='delivered'").fetchall()
    assert len({row['order_id'] for row in assigned})==2


@pytest.mark.asyncio
async def test_stale_name_and_cancel_preserve_new_input_and_cannot_enter_support(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خرید اول', 100)
    await send(system, callback('order:create:25', query_id='new-draft'))
    state = await store.get_purchase_input(42)
    await send(system, message('خرید اول', message_id=100))
    await send(system, callback('purchase:cancel:'+first['id'], query_id='stale-cancel'))
    assert await store.get_purchase_input(42) == state
    await send(system, message('/support', message_id=101))
    await send(system, message('خرید اول', message_id=100))
    assert await store.get_purchase_input(42) is None
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0] == 0


@pytest.mark.asyncio
async def test_group_and_other_buyer_cannot_name_or_cancel_draft(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    await send(system, callback('order:create:25', query_id='new'))
    state = await store.get_purchase_input(42)
    await send(system, callback('purchase:cancel:'+state['draft_id'], user_id=43))
    await send(system, message('خرید گروه', chat_type='group', message_id=100))
    await send(system, message('خرید دیگر', user_id=43, message_id=100))
    assert await store.get_purchase_input(42) == state
    assert store.db.count_orders() == 0


@pytest.mark.asyncio
async def test_receipt_with_multiple_orders_waits_for_explicit_choice(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    second = await buy(system, 'همراه', 101)
    photo = message(photo='synthetic-photo', message_id=110)
    await send(system, photo)
    assert not tg.photos
    assert (await store.get_order(first['id']))['status'] == 'awaiting_receipt'
    choices = tg.messages[-1][2]['inline_keyboard']
    assert all(len(row[0]['callback_data'].encode())<=64 for row in choices)
    upload = await store.receipt_upload_source(42,110)
    select = callback(f"rcpt:{upload['token']}:{second['id']}", query_id='select')
    await send(system, select)
    await send(system, select)
    await send(system, photo)
    assert (await store.get_order(first['id']))['status'] == 'awaiting_receipt'
    assert (await store.get_order(second['id']))['status'] == 'pending_review'
    assert [chat for chat, _, _, _ in tg.photos] == [999,888]
    assert store.db.connection.execute("SELECT COUNT(*) FROM inventory_items WHERE status='available'").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_explicit_receipt_button_and_replay_cannot_be_support_photo(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    second = await buy(system, 'همراه', 101)
    await send(system, callback('receipt:for:'+first['id'], query_id='target'))
    photo = message(photo='synthetic-photo', message_id=110)
    await send(system, photo)
    await send(system, message('/support', message_id=111))
    await send(system, photo)
    assert (await store.get_order(first['id']))['status'] == 'pending_review'
    assert (await store.get_order(second['id']))['status'] == 'awaiting_receipt'
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0] == 0
    await send(system, message(photo='support-photo', message_id=112))
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0] == 1
    assert (await store.get_order(second['id']))['status'] == 'awaiting_receipt'


@pytest.mark.asyncio
async def test_forged_receipt_owner_and_token_cannot_attach(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    await buy(system, 'همراه', 101)
    other = await buy(system, 'دیگر', 100, buyer=43)
    await send(system, message(photo='fake-photo', message_id=110))
    upload = await store.receipt_upload_source(42,110)
    await send(system, callback('receipt:for:'+first['id'], user_id=43, query_id='forge-input'))
    assert await store.get_receipt_input(43) is None
    await send(system, callback(f"rcpt:{upload['token']}:{first['id']}", user_id=43, query_id='forge-token'))
    await send(system, callback(f"rcpt:{upload['token']}:{other['id']}", query_id='forge-order'))
    assert not tg.photos
    assert (await store.receipt_upload_source(42,110))['selected_order_id'] is None


@pytest.mark.asyncio
async def test_same_photo_concurrent_choices_attach_once(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    second = await buy(system, 'همراه', 101)
    await send(system, message(photo='fake-photo', message_id=110))
    upload = await store.receipt_upload_source(42,110)
    await asyncio.gather(*[send(system, callback(f"rcpt:{upload['token']}:{o['id']}", query_id='pick-'+str(i)))
        for i,o in enumerate((first,second))])
    assert store.db.connection.execute("SELECT COUNT(*) FROM orders WHERE receipt_message_id=110").fetchone()[0] == 1
    assert len(tg.photos) == 2  # One photo notification to each authorized admin.
    statuses=[(await store.get_order(o['id']))['status'] for o in (first,second)]
    assert sorted(statuses) == ['awaiting_receipt','pending_review']


@pytest.mark.asyncio
async def test_receipt_cancellation_race_and_stale_input_never_guess_another_order(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    second = await buy(system, 'همراه', 101)
    await send(system, callback('receipt:for:'+first['id'], query_id='target'))
    await store.prompt_cancel(first['id'],42)
    await store.cancel_order(first['id'],42)
    await send(system, message(photo='fake-photo', message_id=110))
    assert not tg.photos
    assert (await store.get_order(second['id']))['status'] == 'awaiting_receipt'
    assert 'rcpt:' in str(tg.messages[-1][2])


@pytest.mark.asyncio
async def test_receipt_pagination_only_owned_orders_and_old_worker_guard(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    orders = [await buy(system, 'خرید '+str(i), 100+i) for i in range(7)]
    await send(system, message(photo='fake-photo', message_id=120))
    upload = await store.receipt_upload_source(42,120)
    assert sum(row[0]['callback_data'].startswith('rcpt:') for row in tg.messages[-1][2]['inline_keyboard']) == 5
    await send(system, callback(f"rlist:{upload['token']}:1", query_id='page'))
    assert sum(row[0]['callback_data'].startswith('rcpt:') for row in tg.messages[-1][2]['inline_keyboard']) == 2
    with pytest.raises(sqlite3.IntegrityError, match='Explicit receipt target'):
        store.db.connection.execute("UPDATE orders SET receipt_message_id=121,receipt_file_id='fake',status='pending_review' WHERE id=?", (orders[0]['id'],))
    assert store.db.connection.execute("SELECT COUNT(*) FROM orders WHERE status='pending_review'").fetchone()[0] == 0


@pytest.mark.asyncio
async def test_resume_prebound_receipt_after_interruption_uses_same_order(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    first = await buy(system, 'خانه', 100)
    second = await buy(system, 'همراه', 101)
    await store.save_receipt_upload(42,110,'fake-photo')
    store.db.connection.execute('UPDATE receipt_uploads SET selected_order_id=?', (first['id'],))
    await store.set_receipt_input(42,second['id'])
    await send(system, message(photo='fake-photo', message_id=110))
    assert (await store.get_order(first['id']))['status'] == 'pending_review'
    assert (await store.get_order(second['id']))['status'] == 'awaiting_receipt'
    assert (await store.get_receipt_input(42))['order_id'] == second['id']


@pytest.mark.asyncio
async def test_plan_navigation_edits_only_same_bot_message(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    await send(system, callback('menu:plans', query_id='plans', message_id=500))
    await send(system, callback('plan:25', query_id='detail', message_id=500))
    await send(system, callback('menu:plans', query_id='back', message_id=500))
    assert [item[1] for item in tg.edits] == [500,500,500]
    assert 'فروشگاه اشتراک' in tg.edits[0][2] and '۳۰' not in tg.edits[0][2]
    order = await buy(system, 'خرید تست', 100, bot_message_id=500)
    assert [item[1] for item in tg.edits] == [500]*5
    assert order['public_code'] in tg.edits[-1][2] and order['id'] not in tg.edits[-1][2]
    before = len(tg.edits)
    await send(system, message(photo='fake-photo', message_id=110))
    await send(system, callback('review:reject:'+order['id'], user_id=999, query_id='reject', message_id=700))
    assert len(tg.edits) == before and not tg.deleted


@pytest.mark.asyncio
async def test_edit_failure_does_not_block_plan_selection(system):
    store, tg, settings = system
    async def failed(*args):
        raise RuntimeError('synthetic edit failure')
    tg.edit_message = failed
    await send(system, callback('plan:25', message_id=500))
    assert '۲۵' in tg.messages[-1][1]
    assert not tg.deleted


def test_callback_message_id_validation():
    assert callback_query(callback('plan:25',message_id=500)).message_id == 500
    assert callback_query(callback('plan:25',message_id=True)).message_id is None
    assert callback_query(callback('plan:25',message_id=-1)).message_id is None


@pytest.mark.asyncio
async def test_short_code_and_full_name_resolve_only_owner_and_manual_rescue(system):
    store, tg, settings = system
    await add_fake_stock(store, settings.vault, 25)
    order = await buy(system, 'اینترنت خانه', 100)
    await send(system, message('/order اینترنت خانه', message_id=111))
    assert order['public_code'] in tg.messages[-1][1]
    await send(system, message('/order '+order['public_code'], user_id=43, message_id=111))
    assert 'در دسترس نیست' in tg.messages[-1][1]
    await send(system, message('/cancel '+order['public_code'], message_id=112))
    assert 'cancel:yes:'+order['id'] in str(tg.messages[-1][2])
    await send(system, message(photo='fake-photo', message_id=113))
    await store.prompt_approval(order['id'])
    await store.review_order(order['id'],999,'approved')
    store.db.connection.execute("UPDATE inventory_items SET status='disabled'")
    await send(system, message('/deliver '+order['public_code']+' fake manual service', user_id=888, message_id=114))
    assert (await store.get_order(order['id']))['status'] == 'delivered'
    assert sum('fake manual service' in text for _, text, _ in tg.messages) == 1
