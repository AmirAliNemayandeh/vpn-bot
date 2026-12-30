import json

import pytest

import discounts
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
