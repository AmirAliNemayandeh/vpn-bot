"""Photo replacement must be explicit, owned, replay-safe and stop at review."""
import asyncio
import sqlite3
from pathlib import Path

import pytest

from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from service import Settings, fulfill_approved, process_update
from store import Store


async def setup_payment(kind):
    store, tg = Store(FakeD1()), FakeTelegram()
    settings = Settings(999, '0'*16, 'نام کارت', fake_vault(), (888,))

    async def send(update):
        return await process_update(update, store, tg, settings)

    if kind == 'wallet':
        await send(callback('wallet:add', query_id='add'))
        await send(message('175000', message_id=10))
        payment = await store.open_topup(42)
        await send(callback('wallet:confirm:'+payment['id'], query_id='amount'))
        get_payment = store.get_topup
        receipt = 'wallet:receipt:'+payment['id']
        approve = 'wallet:admin:approve:'+payment['id']
        confirm = 'wallet:admin:confirm:'+payment['id']
    else:
        await add_fake_stock(store, settings.vault, 25)
        await send(callback('order:create:25', query_id='buy'))
        await send(message('خانه', message_id=10))
        payment = await store.find_order('خانه', 42)
        if kind == 'order':
            get_payment = store.get_order
            receipt = 'receipt:for:'+payment['id']
            approve = 'review:approve:'+payment['id']
            confirm = 'review:confirm:'+payment['id']
        else:
            await store.attach_receipt(42, 20, 'original-purchase', payment['id'])
            await store.prompt_approval(payment['id'])
            await store.review_order(payment['id'], 999, 'approved')
            await fulfill_approved(payment['id'], store, tg, settings)
            await send(callback('renew:create:'+payment['id'], query_id='renew'))
            payment = await store.open_renewal(payment['id'])
            get_payment = store.get_renewal
            receipt = 'renew:receipt:'+payment['id']
            approve = 'renew:admin:approve:'+payment['id']
            confirm = 'renew:admin:confirm:'+payment['id']
    tg.photos.clear()
    return store, tg, send, payment, get_payment, receipt, approve, confirm


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['order', 'wallet', 'renewal'])
async def test_receipt_button_prompts_for_new_photo_and_preserves_old_replays(kind):
    store, tg, send, payment, get_payment, receipt, approve, confirm = await setup_payment(kind)
    assert 'شماره کارت:' in tg.messages[-1][1]
    # The payment screen takes the photo without a button; its first row copies the card and the amount.
    assert all('copy_text' in item for item in tg.messages[-1][2]['inline_keyboard'][0])
    await send(callback(receipt, query_id='first-photo'))
    original = message(photo='first-receipt', message_id=100)
    await send(original)
    assert tg.messages[-1][2]['inline_keyboard'][0][0] == {
        'text': 'ارسال رسید', 'callback_data': receipt, 'style': 'success'}
    assert len(tg.photos) == 2

    # A new photo without pressing the button cannot replace the accepted one.
    await send(message(photo='unsolicited', message_id=101))
    assert (await get_payment(payment['id']))['receipt_file_id'] == 'first-receipt'
    await send(callback(approve, user_id=999, query_id='old-prompt'))
    before_button = len(tg.photos)
    await send(callback(receipt, query_id='new-photo'))
    assert 'عکس رسید را بفرستید' in tg.messages[-1][1]
    assert len(tg.photos) == before_button
    replacement = message(photo='second-receipt', message_id=102)
    await send(replacement)
    fresh = await get_payment(payment['id'])
    assert fresh['receipt_file_id'] == 'second-receipt'
    assert fresh['receipt_message_id'] == 102 and fresh['approval_prompted_at'] is None
    assert fresh['status'] == 'pending_review'
    assert [(chat, photo) for chat, photo, _, _ in tg.photos if photo=='second-receipt'] == [
        (999, 'second-receipt'), (888, 'second-receipt')]
    before_replay = len(tg.photos)

    # Repeated webhook deliveries cannot reuse old photos for support or a new mode.
    await send(message('/support', message_id=103))
    await send(original)
    await send(replacement)
    assert len(tg.photos) == before_replay
    assert (await get_payment(payment['id']))['receipt_file_id'] == 'second-receipt'
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0] == 0

    # The old confirmation must no longer approve the replacement photo.
    await send(callback(confirm, user_id=999, query_id='old-confirm'))
    assert (await get_payment(payment['id']))['status'] == 'pending_review'
    await send(callback(approve, user_id=999, query_id='fresh-prompt'))
    await send(callback(confirm, user_id=999, query_id='fresh-confirm'))
    assert (await get_payment(payment['id']))['status'] != 'pending_review'
    if kind == 'wallet':
        assert await store.wallet_balance(42) == 175000
    await send(callback('menu:home', query_id='leave-support'))
    before_late = len(tg.photos)
    await send(callback(receipt, query_id='too-late'))
    await send(message(photo='too-late', message_id=104))
    assert (await get_payment(payment['id']))['receipt_file_id'] == 'second-receipt'
    assert len(tg.photos) == before_late


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['order', 'wallet', 'renewal'])
async def test_other_buyer_and_group_cannot_select_replacement(kind):
    store, tg, send, payment, get_payment, receipt, _, _ = await setup_payment(kind)
    await send(callback(receipt, query_id='first'))
    await send(message(photo='owned-receipt', message_id=100))
    await send(message('/support', user_id=43, message_id=100))
    other_input = await store.get_interaction(43)
    for update in [callback(receipt, user_id=43, query_id='other'),
                   callback(receipt, chat_type='group', query_id='group'),
                   message(photo='other-photo', user_id=44, message_id=101),
                   message(photo='group-photo', chat_type='group', message_id=102)]:
        await send(update)
    assert (await get_payment(payment['id']))['receipt_file_id'] == 'owned-receipt'
    assert await store.get_interaction(43) == other_input
    assert len(tg.photos) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['order', 'wallet', 'renewal'])
async def test_replayed_receipt_button_preserves_new_support_input(kind):
    store, tg, send, payment, get_payment, receipt, _, _ = await setup_payment(kind)
    click = callback(receipt, query_id='select-photo')
    await send(click)
    await send(message(photo='receipt', message_id=100))
    await send(message('/support', message_id=101))
    state = await store.get_interaction(42)
    await send(click)
    assert await store.get_interaction(42) == state
    await send(message(photo='support-photo', message_id=102))
    assert (await get_payment(payment['id']))['receipt_file_id'] == 'receipt'
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['order', 'wallet', 'renewal'])
async def test_parallel_replacement_and_review_never_mutate_reviewed_receipt(kind):
    store, tg, send, payment, get_payment, receipt, approve, confirm = await setup_payment(kind)
    await send(callback(receipt, query_id='first'))
    await send(message(photo='first', message_id=100))
    await send(callback(approve, user_id=999, query_id='prompt'))
    await send(callback(receipt, query_id='replacement'))
    await asyncio.gather(send(message(photo='second', message_id=102)),
                         send(callback(confirm, user_id=999, query_id='confirm')))
    fresh = await get_payment(payment['id'])
    assert (fresh['receipt_file_id'], fresh['status']) in [
        ('second', 'pending_review'), ('first', {'order': 'delivered', 'wallet': 'approved',
                                              'renewal': 'payment_verified'}[kind])]
    if kind == 'wallet' and fresh['status'] == 'pending_review':
        assert await store.wallet_balance(42) == 0


def test_history_migration_retains_existing_photos_and_prevents_cross_payment_reuse():
    root = Path(__file__).resolve().parents[1]
    db = sqlite3.connect(':memory:', isolation_level=None)
    for path in sorted((root / 'migrations').glob('*.sql')):
        if path.name.startswith('0016'):
            break
        db.executescript(path.read_text(encoding='utf-8'))
    db.execute("INSERT INTO orders(id,buyer_id,plan_id,plan_name,amount_toman,duration_days,volume_gb,"
               "source_callback_id,receipt_message_id,receipt_file_id,status) "
               "VALUES(?,42,25,'home',175000,30,25,'old',100,'old-photo','pending_review')", ('A'*32,))
    db.execute("INSERT INTO admin_notifications(event_key,admin_id,state) VALUES(?,999,'sent')", ('receipt:'+'A'*32,))
    db.execute("INSERT INTO admin_notifications(event_key,admin_id,state) VALUES(?,888,'needs_review')", ('receipt:'+'A'*32,))
    db.executescript((root / 'migrations' / '0016_receipt_history.sql').read_text(encoding='utf-8'))
    assert db.execute('SELECT kind,file_id FROM payment_receipt_history').fetchall() == [('order', 'old-photo')]
    assert db.execute('SELECT admin_id,state FROM admin_notifications WHERE event_key=? ORDER BY admin_id',
                      ('receipt:'+'A'*32+':100',)).fetchall() == [(888, 'needs_review'), (999, 'sent')]
    db.execute("INSERT INTO wallet_topups(id,user_id,amount_toman,status,source_message_id) "
               "VALUES(?,42,1000,'awaiting_receipt',99)", ('B'*32,))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE wallet_topups SET receipt_message_id=100,receipt_file_id='old-photo',status='pending_review'")
    assert db.execute('SELECT status FROM wallet_topups').fetchone()[0] == 'awaiting_receipt'
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
