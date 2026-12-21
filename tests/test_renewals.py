import pytest

from fakes import FakeD1,FakeTelegram,add_fake_stock,callback,fake_vault,message
from service import Settings,process_update,fulfill_approved
from store import Store


@pytest.mark.asyncio
async def test_manual_renewal_receipt_review_completion_and_referral_once():
    db=FakeD1()
    store,tg,vault=Store(db),FakeTelegram(),fake_vault()
    settings=Settings(999,'1'*16,'نام کارت',vault,(), 'ExampleBot')
    await process_update(message('/start',user_id=10,message_id=1),store,tg,settings)
    await process_update(message('/start r10',user_id=42,message_id=2),store,tg,settings)
    link='vless://11111111-1111-4111-8111-111111111111@example.invalid:443?security=tls#home'
    await add_fake_stock(store,vault,25,link)
    order,created=await store.create_order('C'*32,42,25,'initial','خانه','خانه','SABC12345')
    assert created
    await store.attach_receipt(42,20,'initial-receipt',order['id'])
    await store.prompt_approval(order['id'])
    await store.review_order(order['id'],999,'approved')
    await fulfill_approved(order['id'],store,tg,settings)
    assert await store.wallet_balance(10)==35000

    await process_update(callback('menu:mine',user_id=42,query_id='mine'),store,tg,settings)
    text,markup=tg.messages[-1][1:]
    assert 'خانه' in str(markup) and 'مبلغ:' not in text
    await process_update(callback(f'ord:{order["id"]}',user_id=42,query_id='detail'),store,tg,settings)
    assert 'حجم باقی‌مانده' in tg.messages[-1][1]
    assert '175,000' not in tg.messages[-1][1]
    await process_update(callback(f'cfg:{order["id"]}',user_id=43,query_id='wrong-owner'),store,tg,settings)
    assert link not in tg.messages[-1][1]
    await process_update(callback(f'cfg:{order["id"]}',user_id=42,query_id='owner'),store,tg,settings)
    assert link in tg.messages[-1][1]
    assert '11111111-1111-4111-8111-111111111111' in tg.messages[-1][1]

    await process_update(callback(f'renew:ask:{order["id"]}',user_id=42,query_id='ask'),store,tg,settings)
    assert '175,000 تومان' in tg.messages[-1][1]
    create=callback(f'renew:create:{order["id"]}',user_id=42,query_id='create')
    await process_update(create,store,tg,settings)
    renewal=await store.open_renewal(order['id'])
    assert renewal['status']=='awaiting_receipt'
    assert any('نام کانفیگ: <b>خانه</b>' in text and 'آیدی خریدار: <code>42</code>' in text
               for chat,text,_ in tg.messages if chat==999)
    assert 'شماره کارت:' in tg.messages[-1][1]
    await process_update(create,store,tg,settings)
    assert db.connection.execute('SELECT COUNT(*) FROM renewals').fetchone()[0]==1
    photo=message(user_id=42,message_id=30,photo='renewal-receipt')
    await process_update(photo,store,tg,settings)
    await process_update(photo,store,tg,settings)
    assert len([row for row in tg.photos if row[0]==999 and row[1]=='renewal-receipt'])==1
    assert (await store.get_renewal(renewal['id']))['status']=='pending_review'

    await process_update(callback(f'renew:admin:confirm:{renewal["id"]}',user_id=42,query_id='unauth'),store,tg,settings)
    assert (await store.get_renewal(renewal['id']))['status']=='pending_review'
    await process_update(callback(f'renew:admin:approve:{renewal["id"]}',user_id=999,query_id='approve'),store,tg,settings)
    await process_update(callback(f'renew:admin:confirm:{renewal["id"]}',user_id=999,query_id='confirm'),store,tg,settings)
    assert (await store.get_renewal(renewal['id']))['status']=='payment_verified'
    assert await store.wallet_balance(10)==35000
    await process_update(callback(f'renew:admin:finish:{renewal["id"]}',user_id=999,query_id='too-early'),store,tg,settings)
    assert (await store.get_renewal(renewal['id']))['status']=='payment_verified'
    await process_update(callback(f'renew:admin:done:{renewal["id"]}',user_id=999,query_id='done'),store,tg,settings)
    await process_update(callback(f'renew:admin:finish:{renewal["id"]}',user_id=999,query_id='finish'),store,tg,settings)
    await process_update(callback(f'renew:admin:finish:{renewal["id"]}',user_id=999,query_id='retry'),store,tg,settings)
    assert (await store.get_renewal(renewal['id']))['status']=='completed'
    assert await store.wallet_balance(10)==70000
    assert db.connection.execute("SELECT COUNT(*) FROM wallet_transactions WHERE kind='referral'").fetchone()[0]==2
    await process_update(callback('menu:referral',user_id=10,query_id='ref'),store,tg,settings)
    assert '70,000 تومان' in tg.messages[-1][1]
