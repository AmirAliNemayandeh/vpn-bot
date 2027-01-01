import json

import pytest

import discounts
from service import process_update
import shop_api
import wallet_renew
from pasarguard import GIB
from test_accounting_panel import ADMIN
from test_alerts_renewal_trial import delivered


@pytest.mark.asyncio
async def test_a_code_lowers_one_order_only():
    server, store, tg, settings, order_id, user = await delivered()
    await discounts.save_code(store, ADMIN, {'code': 'eid20', 'percent': '20', 'max_uses': '5', 'days': '0'})
    full = (await store.get_plan(10))['price_toman']
    first = await shop_api.create(42, {'plan_id': 10, 'name': 'one', 'method': 'card', 'code': 'EID20'}, store, tg, settings)
    assert first['amount'] == full - full * 20 // 100
    with pytest.raises(shop_api.ShopError, match='bad_code'):
        await shop_api.create(42, {'plan_id': 10, 'name': 'two', 'method': 'card', 'code': 'EID20'}, store, tg, settings)
    again = await shop_api.create(42, {'plan_id': 10, 'name': 'three', 'method': 'card'}, store, tg, settings)
    assert again['amount'] == full
    assert (await discounts.list_codes(store))[0]['used'] == 1


@pytest.mark.asyncio
async def test_wallet_renewal_runs_once_and_is_not_counted_as_new_income():
    server, store, tg, settings, order_id, user = await delivered()
    assert await wallet_renew.set_enabled(store, 42, order_id, True)
    assert not await wallet_renew.set_enabled(store, 43, order_id, False)
    user.update(status='expired', expire='2020-01-01T00:00:00Z')
    assert await wallet_renew.renew_due(store, tg, settings) == 0  # No money yet.
    await store.db.prepare('UPDATE wallet_accounts SET balance_toman=1000000 WHERE user_id=42').bind().run()
    before = (await store.accounting_report(settings.cost_per_gb))['income']
    assert await wallet_renew.renew_due(store, tg, settings) == 1
    price = (await store.get_plan(10))['price_toman']
    assert await store.wallet_balance(42) == 1000000 - price
    assert user['data_limit'] == 20 * GIB and user['status'] == 'active'
    assert await wallet_renew.renew_due(store, tg, settings) == 0
    assert (await store.accounting_report(settings.cost_per_gb))['income'] == before


@pytest.mark.asyncio
async def test_fixed_first_purchase_and_minimum_rules_and_guess_limit():
    server, store, tg, settings, order_id, user = await delivered()
    await discounts.save_code(store, ADMIN, {'code': 'NEW', 'fixed_toman': 5000, 'first_only': True, 'max_uses': 9})
    await discounts.save_code(store, ADMIN, {'code': 'BIG', 'percent': 50, 'cap_toman': 7000, 'min_toman': 1, 'max_uses': 9})
    await discounts.save_code(store, ADMIN, {'code': 'HUGE', 'percent': 10, 'min_toman': 99_000_000, 'max_uses': 9})
    price = (await store.get_plan(10))['price_toman']
    assert (await discounts.check(store, 'NEW', 42, price))[0] is None  # Already a customer.
    assert (await discounts.check(store, 'NEW', 43, price))[0]
    assert (await discounts.check(store, 'HUGE', 42, price))[0] is None
    quote = await shop_api.quote(42, {'plan_id': 10, 'code': 'big'}, store)
    assert quote == {'ok': True, 'price': price, 'off': min(price // 2, 7000)}
    renewal, _ = await store.create_renewal(order_id, 42, 'cb-renew')
    assert renewal['amount_toman'] == price - min(price // 2, 7000)
    for n in range(10):
        await discounts.attempt(store, 44, f'NOPE{n}')
    assert (await discounts.attempt(store, 44, 'BIG'))[0] is None


@pytest.mark.asyncio
async def test_code_is_entered_by_replying_or_by_link():
    server, store, tg, settings, order_id, user = await delivered()
    await discounts.save_code(store, ADMIN, {'code': 'HELLO', 'percent': 10, 'max_uses': 9})
    for message_id, extra in ((1, {'text': 'hello', 'reply_to_message': {'text': discounts.PROMPT}}),
                              (2, {'text': '/start code_HELLO'})):
        await process_update({'message': {'message_id': message_id, 'chat': {'id': 42, 'type': 'private'},
                                          'from': {'id': 42}, **extra}}, store, tg, settings)
        assert 'ثبت شد' in tg.messages[-1][1]
