import asyncio
from types import SimpleNamespace
import pytest

from access import admin_ids_from_env, normalize_admin_ids
from admin_notify import notify_admins
from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from menu import REMOVE_KEYBOARD, MAIN_MENU, main_menu_for
from service import Settings, process_update
from store import Store


def context():
    return Store(FakeD1()), FakeTelegram(), Settings(999, '0'*16, 'fake holder', fake_vault(), (888,))


@pytest.mark.parametrize('raw', ['@second_admin','0','-2','999,,888','999,nan','9007199254740992'])
def test_invalid_admin_configuration_fails_closed(raw):
    with pytest.raises(ValueError):
        admin_ids_from_env(SimpleNamespace(ADMIN_ID='999', ADMIN_IDS=raw))


def test_legacy_primary_and_optional_additional_ids():
    assert admin_ids_from_env(SimpleNamespace(ADMIN_ID='999')) == (999,)
    assert admin_ids_from_env(SimpleNamespace(ADMIN_ID='999',ADMIN_IDS='888, 999,888')) == (999,888)
    with pytest.raises(ValueError):
        normalize_admin_ids((True,))


@pytest.mark.asyncio
@pytest.mark.parametrize('user_id', [999,888,42])
async def test_separate_admin_entry_tools_and_exit(user_id):
    store,tg,settings=context()
    await process_update(message('/start',user_id=user_id,message_id=1),store,tg,settings)
    assert tg.messages[-2][2] == REMOVE_KEYBOARD
    assert tg.messages[-1][2] == main_menu_for(user_id,settings.admin_ids)
    before=len(tg.messages)
    await process_update(message('🔐 ادمین',user_id=user_id,message_id=2),store,tg,settings)
    if user_id==42:
        assert len(tg.messages)==before+1 and 'فقط برای مدیر' in tg.messages[-1][1]
        assert not any('adm:list:' in str(markup) for _,_,markup in tg.messages)
    else:
        assert tg.messages[-2][2] == REMOVE_KEYBOARD
        assert 'مدیریت' in tg.messages[-1][1]
        assert 'adm:list:review:0' in str(tg.messages[-1][2])
        await process_update(message('🏠 منوی اصلی',user_id=user_id,message_id=3),store,tg,settings)
        assert tg.messages[-2][2] == REMOVE_KEYBOARD
        assert tg.messages[-1][2] == main_menu_for(user_id,settings.admin_ids)
    assert store.db.count_orders()==0


@pytest.mark.asyncio
@pytest.mark.parametrize('admin_id', [999,888])
async def test_each_admin_can_use_all_management_sections(admin_id):
    store,tg,settings=context()
    for i,text in enumerate(('🧾 بررسی پرداخت‌ها','⏳ سفارش‌های منتظر موجودی',
        '⚠️ ارسال‌های نیازمند بررسی','✉️ تیکت‌های باز','📦 مدیریت موجودی','/admin'),1):
        await process_update(message(text,user_id=admin_id,message_id=i),store,tg,settings)
        assert tg.messages[-1][0]==admin_id
    for i,data in enumerate(('adm:home','adm:list:review:0','adm:list:waiting:0',
        'adm:list:issues:0','adm:tickets:0','stock:home','stock:list:25:0'),1):
        await process_update(callback(data,user_id=admin_id,query_id='nav-'+str(i)),store,tg,settings)
        assert tg.answers[-1][2] is False and tg.messages[-1][0]==admin_id
    assert store.db.count_orders()==0


@pytest.mark.asyncio
async def test_admin_stock_input_is_independent_and_records_actual_actor():
    store,tg,settings=context()
    await process_update(message('/stock add 25',user_id=999,message_id=1),store,tg,settings)
    await process_update(callback('stock:add:50',user_id=888),store,tg,settings)
    await process_update(message('vless://synthetic-second@example.invalid',user_id=888,message_id=2),store,tg,settings)
    row=store.db.connection.execute('SELECT id,created_by,plan_id FROM inventory_items').fetchone()
    assert row['created_by']==888 and row['plan_id']==50
    assert (await store.get_stock_input(999))['plan_id']==25
    assert (await store.get_stock_input(888))['plan_id']==50
    assert 'stock:exit:' in str(tg.messages[-1][2])
    assert (888,2) in tg.deleted and (999,2) not in tg.deleted
    await process_update(callback('stock:disable:50:'+row['id'],user_id=888,query_id='disable'),store,tg,settings)
    row=store.db.connection.execute('SELECT disabled_by,status FROM inventory_items').fetchone()
    assert row['disabled_by']==888 and row['status']=='disabled'
    await process_update(message('/stock cancel',user_id=999,message_id=3),store,tg,settings)
    assert await store.get_stock_input(999) is None


@pytest.mark.asyncio
async def test_receipt_fanout_once_and_two_admin_approval_race_delivers_once():
    store,tg,settings=context()
    await add_fake_stock(store,settings.vault,25)
    order,_=await store.create_order('A'*32,42,25,'fake-buy')
    receipt=message(photo='fake-receipt',message_id=20)
    await process_update(receipt,store,tg,settings)
    await process_update(receipt,store,tg,settings)
    assert [chat for chat,_,_,_ in tg.photos]==[999,888]
    await process_update(callback('review:approve:'+order['id'],user_id=888,query_id='prompt'),store,tg,settings)
    assert tg.messages[-1][0]==888
    await asyncio.gather(*[process_update(callback('review:confirm:'+order['id'],user_id=admin,query_id='confirm-'+str(admin)),
        store,tg,settings) for admin in (888,999)])
    fresh=await store.get_order(order['id'])
    assert fresh['reviewed_by']==888 and fresh['delivered_by']==888 and fresh['status']=='delivered'
    assert sum(chat==42 and 'vless://' in text for chat,text,_ in tg.messages)==1
    assert store.db.connection.execute("SELECT COUNT(*) FROM inventory_items WHERE status='delivered'").fetchone()[0]==1
    await process_update(callback('review:confirm:'+order['id'],user_id=999,query_id='again'),store,tg,settings)
    await process_update(message('/deliver '+order['id']+' fake replacement',user_id=999,message_id=30),store,tg,settings)
    assert not any('fake replacement' in text for chat,text,_ in tg.messages if chat==42)
    assert sum(chat==42 and 'vless://' in text for chat,text,_ in tg.messages)==1


@pytest.mark.asyncio
async def test_second_admin_can_reject_reply_close_and_rescue_without_primary_impersonation():
    store,tg,settings=context()
    await add_fake_stock(store,settings.vault,25)
    order,_=await store.create_order('A'*32,42,25,'fake-buy')
    await process_update(message(photo='fake',message_id=2),store,tg,settings)
    await process_update(callback('review:reject:'+order['id'],user_id=888),store,tg,settings)
    assert (await store.get_order(order['id']))['reviewed_by']==888
    await process_update(message('/support',message_id=3),store,tg,settings)
    await process_update(message('fake question <unsafe>',message_id=4),store,tg,settings)
    assert {chat for chat,text,_ in tg.messages if '<b>پیام پشتیبانی</b>' in text}=={999,888}
    ticket=(await store.buyer_tickets(42,0))[0]['id']
    await process_update(callback('adm:reply:'+ticket,user_id=888,query_id='answer'),store,tg,settings)
    assert await store.get_interaction(999) is None
    await process_update(message('fake answer <safe>',user_id=888,message_id=5),store,tg,settings)
    row=await store.support_source(888,5)
    assert row['sender_id']==888 and row['delivery_state']=='sent'
    assert any(chat==42 and 'fake answer &lt;safe&gt;' in text for chat,text,_ in tg.messages)
    await process_update(callback('adm:close:'+ticket,user_id=888,query_id='close'),store,tg,settings)
    assert (await store.get_ticket(ticket))['closed_by']==888
    order,_=await store.create_order('B'*32,42,25,'second-buy')
    await store.attach_receipt(42,10,'fake-photo')
    await store.prompt_approval(order['id'])
    await store.review_order(order['id'],999,'approved')
    # Synthetic/manual rescue test only; no bank or real service is used.
    store.db.connection.execute("UPDATE inventory_items SET status='disabled'")
    delivery=message('/deliver '+order['id']+' fake manual service',user_id=888,message_id=11)
    await process_update(delivery,store,tg,settings)
    await process_update(message('/deliver '+order['id']+' second fake service',user_id=999,message_id=12),store,tg,settings)
    assert (await store.get_order(order['id']))['delivered_by']==888
    assert sum(chat==42 and 'fake manual service' in text for chat,text,_ in tg.messages)==1
    assert not any(chat==42 and 'second fake service' in text for chat,text,_ in tg.messages)


@pytest.mark.asyncio
async def test_unknown_notification_is_reserved_per_recipient_and_never_retried():
    store,tg,settings=context()
    original=tg.send_message
    attempts=[]
    async def uncertain(chat,text,markup):
        attempts.append(chat)
        if chat==999:
            raise RuntimeError('fake unknown send')
        await original(chat,text,markup)
    tg.send_message=uncertain
    await asyncio.gather(*[notify_admins('synthetic-event',store,tg,settings,'fake notice') for _ in range(3)])
    assert attempts==[999,888]
    assert await store.admin_notification_state('synthetic-event',999)=='needs_review'
    assert await store.admin_notification_state('synthetic-event',888)=='sent'
    assert not await notify_admins('synthetic-event',store,tg,settings,'fake notice')
    assert attempts==[999,888]
    assert await store.admin_notification_issues(999)==1


@pytest.mark.asyncio
async def test_partial_receipt_notification_failure_does_not_duplicate_photo():
    store,tg,settings=context()
    await add_fake_stock(store,settings.vault,25)
    order,_=await store.create_order('A'*32,42,25,'fake-buy')
    original=tg.send_photo
    attempts=[]
    async def uncertain(chat,*args):
        attempts.append(chat)
        if chat==888:
            raise RuntimeError('synthetic timeout')
        await original(chat,*args)
    tg.send_photo=uncertain
    receipt=message(photo='synthetic-photo',message_id=11)
    await process_update(receipt,store,tg,settings)
    await process_update(receipt,store,tg,settings)
    assert attempts==[999,888]
    assert (await store.get_order(order['id']))['status']=='pending_review'
    assert await store.admin_notification_issues(888)==1
    await process_update(message('🔐 ادمین',user_id=888,message_id=12),store,tg,settings)
    assert 'اعلان‌های این مدیر با نتیجهٔ نامعلوم: 1' in tg.messages[-1][1]
    assert store.db.connection.execute('SELECT status FROM inventory_items').fetchone()[0]=='available'


@pytest.mark.asyncio
async def test_regular_users_and_groups_cannot_obtain_admin_access():
    store,tg,settings=context()
    for text in ('ادمین','🔐 ادمین','/admin order '+'A'*32,'/stock add 25','/deliver '+'A'*32+' fake'):
        await process_update(message(text,user_id=42,message_id=len(tg.messages)+1),store,tg,settings)
        assert 'فقط برای مدیر' in tg.messages[-1][1]
    before=len(tg.messages)
    for admin in (999,888):
        assert not await process_update(message('🔐 ادمین',user_id=admin,chat_type='group'),store,tg,settings)
        await process_update(callback('adm:home',user_id=admin,chat_type='group'),store,tg,settings)
    assert len(tg.messages)==before
    assert store.db.connection.execute('SELECT COUNT(*) FROM admin_stock_input').fetchone()[0]==0


@pytest.mark.asyncio
async def test_second_admin_entry_exits_input_mode_without_affecting_first_admin():
    store,tg,settings=context()
    await store.set_stock_input(888,25)
    await store.set_stock_input(999,50)
    await process_update(message('🔐 ادمین',user_id=888,message_id=50),store,tg,settings)
    assert await store.get_stock_input(888) is None
    assert (await store.get_stock_input(999))['plan_id']==50
    await store.set_stock_input(888,100)
    await process_update(message('🔐 ادمین',user_id=888,message_id=50),store,tg,settings)
    assert (await store.get_stock_input(888))['plan_id']==100
