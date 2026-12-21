import pytest
from fakes import FakeD1, FakeTelegram, add_fake_stock, fake_vault, callback, message
from store import Store
from service import Settings, process_update


def context():
    store, tg = Store(FakeD1()), FakeTelegram()
    return store, tg, Settings(999, 'dummy', 'dummy', fake_vault())


@pytest.mark.asyncio
async def test_support_photo_not_receipt_and_duplicate_webhook():
    store, tg, settings = context()
    await add_fake_stock(store, settings.vault, 25)
    order, _ = await store.create_order('A'*32,42,25,'create')
    await process_update(callback('sup:order:'+order['id']), store,tg,settings)
    photo = message(photo='fake-support-photo',message_id=20)
    photo['message']['caption'] = '<b>question & details</b>'
    await process_update(photo,store,tg,settings)
    await process_update(photo,store,tg,settings)
    assert (await store.get_order(order['id']))['status']=='awaiting_receipt'
    assert len(tg.photos)==1 and '&lt;b&gt;' in tg.photos[0][2]
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_tickets').fetchone()[0]==1
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0]==1
    await process_update(message(photo='fake-receipt',message_id=21),store,tg,settings)
    assert (await store.get_order(order['id']))['status']=='pending_review'


@pytest.mark.asyncio
async def test_support_ownership_text_callbacks_and_admin_reply_replay():
    store,tg,settings = context()
    await process_update(message('/support'),store,tg,settings)
    await process_update(message('hello <script>',message_id=11),store,tg,settings)
    ticket = store.db.connection.execute('SELECT id FROM support_tickets').fetchone()[0]
    for update in (message('/ticket '+ticket,user_id=43),callback('sup:view:'+ticket+':0',user_id=43),
                   callback('sup:follow:'+ticket,user_id=43), message('/reply '+ticket+' bad',user_id=43)):
        await process_update(update,store,tg,settings)
    assert await store.get_interaction(43) is None
    update = message('/reply '+ticket+' answer <b>&',user_id=999,message_id=22)
    await process_update(update,store,tg,settings)
    before = len(tg.messages)
    await process_update(update,store,tg,settings)
    assert len(tg.messages)==before
    replies=[text for chat,text,_ in tg.messages if chat==42 and '<b>پاسخ مدیر</b>' in text]
    assert len(replies)==1 and 'answer &lt;b&gt;&amp;' in replies[0]
    assert await store.close_ticket(ticket,999)
    assert not await store.close_ticket(ticket,999)


@pytest.mark.asyncio
async def test_unknown_reply_remains_flagged_and_never_blindly_retried():
    store,tg,settings = context()
    await process_update(message('/support'),store,tg,settings)
    await process_update(message('question',message_id=11),store,tg,settings)
    ticket = store.db.connection.execute('SELECT id FROM support_tickets').fetchone()[0]
    original = tg.send_message
    attempts=[]
    async def uncertain(chat,text,markup):
        if chat==42 and 'پاسخ مدیر' in text:
            attempts.append(text)
            raise RuntimeError('synthetic timeout')
        await original(chat,text,markup)
    tg.send_message=uncertain
    update=message('/reply '+ticket+' answer',user_id=999,message_id=22)
    await process_update(update,store,tg,settings)
    await process_update(update,store,tg,settings)
    await process_update(message('/reply '+ticket+' another',user_id=999,message_id=23),store,tg,settings)
    assert len(attempts)==1
    row=await store.support_source(999,22)
    assert row['delivery_state']=='needs_review'
    assert not await store.close_ticket(ticket,999)
    assert (await store.get_ticket(ticket))['status']=='open'


@pytest.mark.asyncio
async def test_group_access_and_closed_ticket_followup():
    store,tg,settings=context()
    await process_update(callback('sup:new',chat_type='group'),store,tg,settings)
    await process_update(message('/support',chat_type='group'),store,tg,settings)
    assert await store.get_interaction(42) is None
    await process_update(callback('sup:new'),store,tg,settings)
    await process_update(message('question',message_id=11),store,tg,settings)
    ticket=store.db.connection.execute('SELECT id FROM support_tickets').fetchone()[0]
    assert await store.close_ticket(ticket,999)
    await process_update(callback('sup:follow:'+ticket),store,tg,settings)
    assert await store.get_interaction(42) is None
