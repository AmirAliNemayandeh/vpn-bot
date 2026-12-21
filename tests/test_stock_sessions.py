import pytest

from fakes import FakeD1, FakeTelegram, callback, fake_vault, message
from service import Settings, process_update
from store import Store


@pytest.mark.asyncio
async def test_stock_text_file_invalid_duplicate_all_keep_mode_and_exit():
    store,tg=Store(FakeD1()),FakeTelegram()
    settings=Settings(999,'0'*16,'fake holder',fake_vault(),(888,))
    async def send(update):
        await process_update(update,store,tg,settings)
    await send(callback('stock:add:25',user_id=999,query_id='enter'))
    state=await store.get_stock_input(999)
    exit_data='stock:exit:'+state['session_id']
    link='vless://synthetic-one@example.invalid'
    tg.files['fake-file']='vless://synthetic-two@example.invalid'
    updates=[message(link,user_id=999,message_id=100),
        message(link,user_id=999,message_id=101),
        message('bad input',user_id=999,message_id=102),
        message(user_id=999,message_id=103,document={'file_id':'fake-file','file_name':'stock.txt','file_size':40})]
    for update in updates:
        await send(update)
        assert await store.get_stock_input(999)==state
        assert tg.messages[-1][2]['inline_keyboard'][0][0]['callback_data']==exit_data
        assert link not in tg.messages[-1][1]
    assert (await store.get_plan(25))['available_count']==2
    await send(callback(exit_data,user_id=42,query_id='unauthorized'))
    assert await store.get_stock_input(999)==state
    await send(callback(exit_data,user_id=999,chat_type='group',query_id='group'))
    assert await store.get_stock_input(999)==state
    await send(callback(exit_data,user_id=999,query_id='leave'))
    assert await store.get_stock_input(999) is None
    assert (await store.get_plan(25))['available_count']==2
    await send(message('/support',user_id=999,message_id=104))
    await send(updates[0])
    assert store.db.connection.execute('SELECT COUNT(*) FROM support_messages').fetchone()[0]==0


@pytest.mark.asyncio
async def test_stale_exit_or_entry_retry_cannot_close_or_reset_another_session():
    store,tg=Store(FakeD1()),FakeTelegram()
    settings=Settings(999,'0'*16,'fake holder',fake_vault(),(888,))
    entry=callback('stock:add:25',user_id=999,query_id='first')
    await process_update(entry,store,tg,settings)
    old=await store.get_stock_input(999)
    await process_update(callback('stock:add:50',user_id=999,query_id='second'),store,tg,settings)
    new=await store.get_stock_input(999)
    await store.set_stock_input(888,100)
    await process_update(entry,store,tg,settings)
    assert await store.get_stock_input(999)==new
    await process_update(callback('stock:exit:'+old['session_id'],user_id=999,query_id='old-exit'),store,tg,settings)
    assert await store.get_stock_input(999)==new
    await process_update(callback('stock:exit:'+new['session_id'],user_id=888,query_id='wrong-admin'),store,tg,settings)
    assert await store.get_stock_input(999)==new
    assert (await store.get_stock_input(888))['plan_id']==100


@pytest.mark.asyncio
async def test_stock_storage_error_still_offers_exit_and_hides_exception():
    store,tg=Store(FakeD1()),FakeTelegram()
    settings=Settings(999,'0'*16,'fake holder',fake_vault())
    await store.set_stock_input(999,25)
    async def fail(*args):
        raise RuntimeError('synthetic confidential payload')
    store.add_stock=fail
    await process_update(message('vless://synthetic@example.invalid',user_id=999,message_id=100),store,tg,settings)
    assert 'stock:exit:' in str(tg.messages[-1][2])
    assert 'confidential' not in tg.messages[-1][1]
    assert await store.get_stock_input(999)
