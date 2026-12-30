import pytest
from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from menu import REMOVE_KEYBOARD, MAIN_MENU
from service import Settings, process_update, ADMIN_SHORTCUTS
from store import Store


def system():
    return Store(FakeD1()), FakeTelegram(), Settings(999, '0'*16, 'نام ساختگی', fake_vault())


def labels(keyboard):
    return {item['text'] for row in keyboard['inline_keyboard'] for item in row}


@pytest.mark.asyncio
@pytest.mark.parametrize('user_id', [42, 999])
async def test_start_and_home_restore_role_keyboard_and_keep_inline(user_id):
    store, tg, settings = system()
    await process_update(message('/start', user_id=user_id), store, tg, settings)
    assert tg.messages[-2][2] == REMOVE_KEYBOARD
    keyboard = tg.messages[-1][2]
    assert {'⚡ خرید اشتراک','💎 سرویس‌های من','📖 راهنما','🎧 پشتیبانی'} <= labels(keyboard)
    assert all(item.get('style') in (None,'primary','success','danger') for row in keyboard['inline_keyboard'] for item in row)
    assert ('🔐 مدیریت' in labels(keyboard)) == (user_id==999)
    if user_id == 999:
        assert keyboard['inline_keyboard'][-1][0]['text'] == '🔐 مدیریت'
        assert '📦 مدیریت موجودی' not in labels(keyboard)
    assert 'inline_keyboard' in tg.messages[-1][2]
    if user_id==42:
        assert tg.messages[-1][2]==MAIN_MENU
    await process_update(callback('menu:home', user_id=user_id, query_id='return-home'), store, tg, settings)
    assert tg.messages[-1][2]==keyboard and 'منوی اصلی' in tg.messages[-1][1]
    assert not any('keyboard' in (markup or {}) for _,_,markup in tg.messages)


@pytest.mark.asyncio
@pytest.mark.parametrize('text,title', [
    ('⚡ خرید اشتراک','فروشگاه اشتراک'),('/buy','فروشگاه اشتراک'),
    ('💎 اشتراک‌های من','سرویس‌های من'),('/orders','سرویس‌های من'),
    ('✧ راهنما','راهنمای خرید'),('/help','راهنمای خرید'),
    ('✦ پشتیبانی','پشتیبانی'),('🏠 منوی اصلی','از کجا شروع کنیم'),
    ('/myid','شناسهٔ تلگرام'),
])
async def test_buyer_shortcuts_open_real_readonly_flows(text,title):
    store,tg,settings=system()
    await process_update(message(text),store,tg,settings)
    assert title in tg.messages[-1][1]
    assert store.db.count_orders()==0
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0]==0


@pytest.mark.asyncio
@pytest.mark.parametrize('text,title', [
    ('🔐 مدیریت','مدیریت'),('/admin','مدیریت'),
    ('🧾 بررسی پرداخت‌ها','در انتظار بررسی'),('/review','در انتظار بررسی'),
    ('⏳ سفارش‌های منتظر موجودی','در انتظار موجودی'),('/waiting','در انتظار موجودی'),
    ('⚠️ ارسال‌های نیازمند بررسی','نیازمند بررسی ارسال'),('/issues','نیازمند بررسی ارسال'),
    ('✉️ تیکت‌های باز','تیکت‌های باز'),('/tickets','تیکت‌های باز'),
    ('📦 مدیریت موجودی','مدیریت موجودی'),('/stock','مدیریت موجودی'),
])
async def test_admin_keyboard_and_commands_open_existing_sections(text,title):
    store,tg,settings=system()
    await process_update(message(text,user_id=999),store,tg,settings)
    assert title in tg.messages[-1][1]
    assert store.db.count_orders()==0


@pytest.mark.asyncio
@pytest.mark.parametrize('text', list(ADMIN_SHORTCUTS))
async def test_admin_label_or_command_cannot_be_used_or_stored_by_buyer(text):
    store,tg,settings=system()
    await process_update(message('/support',message_id=1),store,tg,settings)
    state=await store.get_interaction(42)
    await process_update(message(text,message_id=2),store,tg,settings)
    assert 'فقط برای مدیر' in tg.messages[-1][1]
    assert await store.get_interaction(42)==state
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0]==0


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['support_new','admin_reply','stock'])
async def test_navigation_exits_input_mode_without_storing_button_or_deleting_history(kind):
    store,tg,settings=system()
    if kind=='stock':
        await store.set_stock_input(999,25)
    else:
        await store.set_interaction(999,kind,'A'*16)
    nav=message('⚡ خرید اشتراک',user_id=999,message_id=20)
    await process_update(nav,store,tg,settings)
    assert await store.get_interaction(999) is None and await store.get_stock_input(999) is None
    # Only an unfinished admin task is worth a notice.
    assert any('از حالت ورود قبلی خارج شدید' in text for _,text,_ in tg.messages) == (kind!='support_new')
    assert store.db.connection.execute('SELECT COUNT(*) FROM inventory_items').fetchone()[0]==0
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0]==0
    await store.set_stock_input(999,50)
    before=len(tg.messages)
    await process_update(nav,store,tg,settings)
    assert (await store.get_stock_input(999))['plan_id']==50 and len(tg.messages)==before


@pytest.mark.asyncio
async def test_support_command_and_receipt_are_kept_separate_after_navigation():
    store,tg,settings=system()
    await add_fake_stock(store,settings.vault,25)
    order,_=await store.create_order('A'*32,42,25,'fake-create')
    await process_update(message('/support',message_id=1),store,tg,settings)
    assert (await store.get_interaction(42))['kind']=='support_new'
    await process_update(message('question',message_id=2),store,tg,settings)
    assert (await store.get_order(order['id']))['status']=='awaiting_receipt'
    await process_update(message('💎 اشتراک‌های من',message_id=3),store,tg,settings)
    await process_update(message(photo='fake-receipt',message_id=4),store,tg,settings)
    assert (await store.get_order(order['id']))['status']=='pending_review'
    await process_update(message('🏠 منوی اصلی',message_id=5),store,tg,settings)
    assert (await store.get_order(order['id']))['status']=='pending_review'
    assert store.db.connection.execute('SELECT status FROM inventory_items').fetchone()[0]=='available'


@pytest.mark.asyncio
async def test_group_navigation_and_stale_callback_cannot_exit_private_mode():
    store,tg,settings=system()
    for text in ('/start','⚡ خرید اشتراک','🔐 مدیریت','/review'):
        assert not await process_update(message(text,user_id=999,chat_type='group'),store,tg,settings)
    assert not tg.messages
    nav=callback('menu:home',query_id='home-once')
    await process_update(nav,store,tg,settings)
    await process_update(message('/support',message_id=21),store,tg,settings)
    state=await store.get_interaction(42)
    before=len(tg.messages)
    await process_update(nav,store,tg,settings)
    assert await store.get_interaction(42)==state and len(tg.messages)==before
    await process_update(callback('adm:list:review:0',user_id=42),store,tg,settings)
    assert tg.answers[-1][2] is True
