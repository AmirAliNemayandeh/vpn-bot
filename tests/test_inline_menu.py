import pytest
from fakes import FakeD1, FakeTelegram, callback, fake_vault, message
from menu import REMOVE_KEYBOARD
from service import Settings, process_update
from store import Store


def context():
    return Store(FakeD1()),FakeTelegram(),Settings(999,'0'*16,'fake',fake_vault(),(888,))


@pytest.mark.asyncio
@pytest.mark.parametrize('user_id',[999,888,42])
async def test_inline_admin_entry_and_return_do_not_reintroduce_bottom_keyboard(user_id):
    store,tg,settings=context()
    await process_update(message('/start',user_id=user_id),store,tg,settings)
    assert tg.messages[-2][2]==REMOVE_KEYBOARD
    home=tg.messages[-1][2]['inline_keyboard']
    entries=[btn for row in home for btn in row if btn['callback_data']=='adm:home']
    assert len(entries)==(1 if user_id in (999,888) else 0)
    if entries:
        assert home[-1]==entries
    await process_update(callback('adm:home',user_id=user_id,query_id='open'),store,tg,settings)
    if user_id==42:
        assert tg.answers[-1][2] is True
    else:
        text,markup=tg.messages[-1][1:]
        assert len(text)<100 and 'مدیریت خصوصی' not in text
        buttons=[btn for row in markup['inline_keyboard'] for btn in row]
        assert {btn['callback_data'] for btn in buttons}-({'web:link'} if user_id==999 else set())=={
            'adm:list:review:0','adm:list:waiting:0','adm:list:issues:0',
            'adm:tickets:0','stock:home','adm:guide','menu:home','wallet:admin:list:0',
            'renew:admin:list:0','acc:home','rs:all'}
        await process_update(callback('menu:home',user_id=user_id,query_id='back'),store,tg,settings)
        assert tg.messages[-1][2]['inline_keyboard']==home
    assert not any('keyboard' in (markup or {}) for _,_,markup in tg.messages)
    assert store.db.count_orders()==0


@pytest.mark.asyncio
@pytest.mark.parametrize('user_id',[999,888,42])
async def test_admin_guide_is_optional_private_and_authorized(user_id):
    store,tg,settings=context()
    if user_id in (999,888):
        await store.set_stock_input(user_id,25)
    await process_update(callback('adm:guide',user_id=user_id),store,tg,settings)
    if user_id==42:
        assert tg.answers[-1][2] is True and not tg.messages
    else:
        assert 'واریز واقعی' in tg.messages[-1][1]
        assert '/deliver' in tg.messages[-1][1]
        assert tg.messages[-1][2]['inline_keyboard'][0][0]['callback_data']=='adm:home'
        assert await store.get_stock_input(user_id) is None
        await store.set_stock_input(user_id,50)
        before=len(tg.messages)
        await process_update(callback('adm:guide',user_id=user_id),store,tg,settings)
        assert len(tg.messages)==before
        assert (await store.get_stock_input(user_id))['plan_id']==50
    before=len(tg.messages)
    await process_update(callback('adm:guide',user_id=user_id,chat_type='group'),store,tg,settings)
    assert len(tg.messages)==before
