import pytest

from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from service import Settings, process_update
from service import fulfill_approved
from store import Store
from wallet import parse_amount


@pytest.fixture
def system():
    db=FakeD1()
    vault=fake_vault()
    return db,Store(db),FakeTelegram(),Settings(999,'0'*16,'آزمایشی',vault,(), 'ExampleBot'),vault


@pytest.mark.asyncio
async def test_referral_is_first_join_only_and_has_private_link(system):
    db,store,tg,settings,_=system
    await process_update(message('/start',user_id=10,message_id=1),store,tg,settings)
    await process_update(message('/start r10',user_id=42,message_id=2),store,tg,settings)
    assert db.connection.execute('SELECT referred_by FROM users WHERE telegram_user_id=42').fetchone()[0]==10
    assert sum('شناسهٔ <code>42</code>' in text for _,text,_ in tg.messages)==1
    await process_update(message('/start r11',user_id=42,message_id=3),store,tg,settings)
    await process_update(message('/start r10',user_id=10,message_id=4),store,tg,settings)
    assert db.connection.execute('SELECT referred_by FROM users WHERE telegram_user_id=42').fetchone()[0]==10
    assert db.connection.execute('SELECT referred_by FROM users WHERE telegram_user_id=10').fetchone()[0] is None
    await process_update(callback('menu:referral',user_id=10),store,tg,settings)
    assert 'https://t.me/ExampleBot?start=r10' in tg.messages[-1][1]
    assert '<code>42</code>' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_topup_review_wallet_purchase_and_commission_are_idempotent(system):
    db,store,tg,settings,vault=system
    await process_update(message('/start',user_id=10,message_id=1),store,tg,settings)
    await process_update(message('/start r10',user_id=42,message_id=2),store,tg,settings)
    await process_update(callback('wallet:add',user_id=42,query_id='add'),store,tg,settings)
    amount_msg=message('۳۵۰٬۰۰۰',user_id=42,message_id=11)
    await process_update(amount_msg,store,tg,settings)
    topup=await store.open_topup(42)
    assert topup['amount_toman']==350000 and topup['status']=='draft'
    assert not any('شماره کارت:' in text for _,text,_ in tg.messages)
    await process_update(callback(f'wallet:confirm:{topup["id"]}',user_id=42,query_id='confirm'),store,tg,settings)
    assert 'شماره کارت:' in tg.messages[-1][1]
    await process_update(message(user_id=42,message_id=12,photo='wallet-receipt'),store,tg,settings)
    await process_update(message(user_id=42,message_id=12,photo='wallet-receipt'),store,tg,settings)
    assert len(tg.photos)==1
    assert await store.wallet_balance(42)==0
    await process_update(callback(f'wallet:admin:approve:{topup["id"]}',user_id=42,query_id='unauth'),store,tg,settings)
    assert await store.wallet_balance(42)==0
    await process_update(callback(f'wallet:admin:approve:{topup["id"]}',user_id=999,query_id='approve'),store,tg,settings)
    await process_update(callback(f'wallet:admin:confirm:{topup["id"]}',user_id=999,query_id='final'),store,tg,settings)
    await process_update(callback(f'wallet:admin:confirm:{topup["id"]}',user_id=999,query_id='retry'),store,tg,settings)
    assert await store.wallet_balance(42)==350000
    assert db.connection.execute("SELECT COUNT(*) FROM wallet_transactions WHERE kind='topup'").fetchone()[0]==1

    await add_fake_stock(store,vault,25)
    purchase=callback('order:wallet:25',user_id=42,query_id='buy',message_id=50)
    await process_update(purchase,store,tg,settings)
    await process_update(message('خانه',user_id=42,message_id=51),store,tg,settings)
    order=await store.latest_order(42)
    assert order['status']=='delivered' and order['payment_method']=='wallet'
    assert await store.wallet_balance(42)==175000
    assert await store.wallet_balance(10)==35000
    await process_update(purchase,store,tg,settings)
    await process_update(message('خانه',user_id=42,message_id=51),store,tg,settings)
    assert await store.wallet_balance(42)==175000
    assert await store.wallet_balance(10)==35000
    assert db.connection.execute("SELECT COUNT(*) FROM wallet_transactions WHERE kind='purchase'").fetchone()[0]==1
    await process_update(callback('menu:referral',user_id=10,query_id='ref'),store,tg,settings)
    assert '۳۵٬۰۰۰ تومان' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_wallet_order_requires_available_balance_at_insert(system):
    db,store,tg,settings,vault=system
    await process_update(message('/start',user_id=42),store,tg,settings)
    await add_fake_stock(store,vault,25)
    order,created=await store.create_order('A'*32,42,25,'no-money','اول','اول','S12345678','wallet')
    assert order is None and not created
    assert db.count_orders()==0 and await store.wallet_balance(42)==0


def test_amount_accepts_persian_digits_but_rejects_invalid_values():
    assert parse_amount('۱٬۲۳۴٬۵۶۷')==1234567
    assert parse_amount('1,000')==1000
    assert parse_amount('0') is None
    assert parse_amount('1.5') is None
    assert parse_amount('1000000001') is None


@pytest.mark.asyncio
async def test_card_order_credits_referrer_only_after_delivery(system):
    _,store,tg,settings,vault=system
    await process_update(message('/start',user_id=10,message_id=1),store,tg,settings)
    await process_update(message('/start r10',user_id=42,message_id=2),store,tg,settings)
    await add_fake_stock(store,vault,25)
    order,created=await store.create_order('B'*32,42,25,'card-purchase','خانه','خانه','S87654321')
    assert created and order['payment_method']=='card'
    assert await store.wallet_balance(10)==0
    await store.attach_receipt(42,80,'receipt',order['id'])
    await store.prompt_approval(order['id'])
    order,reviewed=await store.review_order(order['id'],999,'approved')
    assert reviewed and await store.wallet_balance(10)==0
    await fulfill_approved(order['id'],store,tg,settings)
    assert await store.wallet_balance(10)==35000
    await fulfill_approved(order['id'],store,tg,settings)
    assert await store.wallet_balance(10)==35000
