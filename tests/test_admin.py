import asyncio
import pytest
from fakes import FakeD1, FakeTelegram, add_fake_stock, fake_vault, callback, message
from store import Store
from service import Settings, process_update, check_stock_alert, fulfill_approved


def context():
    store, tg = Store(FakeD1()), FakeTelegram()
    return store, tg, Settings(999,'dummy','dummy',fake_vault())


@pytest.mark.asyncio
async def test_admin_authorization_for_every_callback_and_private_command():
    store,tg,settings=context()
    for data in ('adm:home','adm:list:review:0','adm:list:waiting:0','adm:list:issues:0',
                 'adm:order:'+'A'*32+':0','adm:tickets:0','adm:ticket:'+'A'*16+':0',
                 'adm:reply:'+'A'*16,'adm:close:'+'A'*16,'adm:seen:'+'A'*16):
        await process_update(callback(data,user_id=42),store,tg,settings)
        assert tg.answers[-1][2] is True
    await process_update(message('/admin',user_id=42),store,tg,settings)
    before=len(tg.messages)
    await process_update(message('/admin',user_id=999,chat_type='group'),store,tg,settings)
    await process_update(callback('adm:home',user_id=999,chat_type='group'),store,tg,settings)
    assert len(tg.messages)==before and await store.get_interaction(42) is None


@pytest.mark.asyncio
async def test_admin_order_pages_audit_and_no_secrets():
    store,tg,settings=context()
    await add_fake_stock(store,settings.vault,25)
    for i in range(7):
        row,_=await store.create_order(f'{i:032X}',42+i,25,str(i))
        await store.attach_receipt(42+i,20,'synthetic-receipt-id')
    await process_update(message('/admin',user_id=999),store,tg,settings)
    assert tg.messages[-1][2]['inline_keyboard'][0][0]['text']=='🧾 بررسی پرداخت‌ها · 7'
    await process_update(callback('adm:list:review:0',user_id=999),store,tg,settings)
    assert tg.messages[-1][1].count('شناسه:')==5
    assert 'adm:list:review:1' in str(tg.messages[-1][2])
    await process_update(callback('adm:list:review:1',user_id=999),store,tg,settings)
    assert tg.messages[-1][1].count('شناسه:')==2
    await store.review_order(row['id'],999,'rejected')
    await process_update(message('/admin order '+row['id'],user_id=999),store,tg,settings)
    assert 'مدیر بررسی‌کننده: <code>999</code>' in tg.messages[-1][1]
    assert 'ثبت سفارش' in tg.messages[-1][1] and 'رسید رد شده' in tg.messages[-1][1]
    assert not any('synthetic-receipt-id' in text or 'vless://' in text for _,text,_ in tg.messages)


@pytest.mark.asyncio
async def test_ticket_pages_reply_mode_close_and_stale_input_replay():
    store,tg,settings=context()
    for i in range(7):
        await process_update(message('/support',user_id=42+i,message_id=10),store,tg,settings)
        await process_update(message('question',user_id=42+i,message_id=11),store,tg,settings)
    # A replay of the initial command cannot open support mode again.
    await process_update(message('/support',message_id=10),store,tg,settings)
    assert await store.get_interaction(42) is None
    await process_update(callback('adm:tickets:0',user_id=999),store,tg,settings)
    assert 'adm:tickets:1' in str(tg.messages[-1][2])
    ticket=(await store.buyer_tickets(42,0))[0]['id']
    await process_update(callback('adm:reply:'+ticket,user_id=999,query_id='reply-input'),store,tg,settings)
    await process_update(message('answer',user_id=999,message_id=200),store,tg,settings)
    await process_update(callback('adm:reply:'+ticket,user_id=999,query_id='reply-input'),store,tg,settings)
    assert await store.get_interaction(999) is None
    await process_update(callback('adm:close:'+ticket,user_id=999),store,tg,settings)
    assert (await store.get_ticket(ticket))['status']=='closed'


@pytest.mark.asyncio
async def test_unknown_ticket_can_be_reconciled_without_resending():
    store,tg,settings=context()
    await process_update(message('/support'),store,tg,settings)
    await process_update(message('question',message_id=11),store,tg,settings)
    ticket=(await store.buyer_tickets(42,0))[0]['id']
    original=tg.send_message
    async def uncertain(chat,text,markup):
        if chat==42 and '<b>پاسخ مدیر</b>' in text:
            raise RuntimeError('synthetic timeout')
        await original(chat,text,markup)
    tg.send_message=uncertain
    await process_update(message('/reply '+ticket+' answer',user_id=999,message_id=20),store,tg,settings)
    row=await store.support_source(999,20)
    await process_update(callback('adm:seen:'+row['id'],user_id=42),store,tg,settings)
    assert (await store.get_support_row(row['id']))['delivery_state']=='needs_review'
    await process_update(callback('adm:ticket:'+ticket+':0',user_id=999),store,tg,settings)
    assert 'adm:reconcile:'+row['id'] in str(tg.messages[-1][2])
    await process_update(callback('adm:reconcile:'+row['id'],user_id=999),store,tg,settings)
    before=len(tg.messages)
    await process_update(callback('adm:seen:'+row['id'],user_id=999),store,tg,settings)
    assert len(tg.messages)==before+1  # manager confirmation only, no buyer resend
    reconciled=await store.get_support_row(row['id'])
    assert reconciled['reconciled_by']==999 and reconciled['reconciled_at']
    assert await store.close_ticket(ticket,999)


@pytest.mark.asyncio
async def test_low_stock_latch_concurrency_refill_and_uncertain_notification():
    store,tg,settings=context()
    for i in range(3):
        await add_fake_stock(store,settings.vault,25,f'vless://fake-{i}@example.invalid')
    await check_stock_alert(25,store,tg,settings)
    assert not tg.messages
    item=store.db.connection.execute("SELECT id FROM inventory_items LIMIT 1").fetchone()[0]
    await store.disable_stock(item,25,999)
    await asyncio.gather(*[check_stock_alert(25,store,tg,settings) for _ in range(3)])
    assert len(tg.messages)==1
    store.db.connection.execute("UPDATE inventory_items SET status='disabled'")
    await check_stock_alert(25,store,tg,settings)
    assert len(tg.messages)==1
    for i in range(3):
        await add_fake_stock(store,settings.vault,25,f'vless://refill-{i}@example.invalid')
    await check_stock_alert(25,store,tg,settings)
    item=store.db.connection.execute("SELECT id FROM inventory_items WHERE status='available' LIMIT 1").fetchone()[0]
    await store.disable_stock(item,25,999)
    attempts=[]
    async def fail(*args):
        attempts.append(args)
        raise RuntimeError('synthetic timeout')
    tg.send_message=fail
    await check_stock_alert(25,store,tg,settings)
    await check_stock_alert(25,store,tg,settings)
    assert len(attempts)==1 and len(await store.stock_alert_issues())==1


@pytest.mark.asyncio
async def test_waiting_notifications_claim_before_send_and_dashboard_keeps_order():
    store,tg,settings=context()
    await add_fake_stock(store,settings.vault,25)
    order,_=await store.create_order('A'*32,42,25,'buy')
    await store.attach_receipt(42,30,'fake-photo')
    await store.prompt_approval(order['id'])
    await store.review_order(order['id'],999,'approved')
    store.db.connection.execute("UPDATE inventory_items SET status='disabled'")
    attempts=[]
    async def fail(*args):
        attempts.append(args)
        raise RuntimeError('synthetic timeout')
    tg.send_message=fail
    await asyncio.gather(*[fulfill_approved(order['id'],store,tg,settings) for _ in range(3)])
    assert len(attempts)==2  # once each for admin and buyer
    assert (await store.admin_counts())['waiting']==1
